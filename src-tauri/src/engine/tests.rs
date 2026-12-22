// SPDX-License-Identifier: AGPL-3.0-or-later
//! Drives the supervisor against the stub engine. Needs Python 3 on PATH.

use super::*;
use std::net::UdpSocket;
use std::sync::atomic::{AtomicUsize, Ordering};

const WAIT: Duration = Duration::from_secs(20);

fn python() -> PathBuf {
    if let Some(p) = std::env::var_os("TALLY_PYTHON") {
        return p.into();
    }
    if cfg!(windows) {
        "python".into()
    } else {
        "python3".into()
    }
}

fn stub_script() -> OsString {
    PathBuf::from(env!("CARGO_MANIFEST_DIR"))
        .join("stub-engine")
        .join("stub_engine.py")
        .into_os_string()
}

fn stub() -> EngineCommand {
    EngineCommand {
        program: python(),
        args: vec![stub_script()],
        env: vec![],
    }
}

fn quick() -> Config {
    Config {
        ready_timeout: Duration::from_secs(15),
        max_crashes: 3,
        crash_window: Duration::from_secs(60),
        stop_grace: Duration::from_secs(3),
    }
}

fn ready(sup: &Supervisor) -> (u16, String) {
    let status = sup
        .wait_for(WAIT, |s| s.state == EngineState::Ready)
        .expect("engine never became ready");
    let port = status
        .base_url
        .unwrap()
        .rsplit(':')
        .next()
        .unwrap()
        .parse()
        .unwrap();
    (port, status.token.unwrap())
}

fn gone(port: u16) -> bool {
    let deadline = Instant::now() + WAIT;
    while Instant::now() < deadline {
        if TcpStream::connect_timeout(&SocketAddr::from((HOST, port)), HEALTH_TIMEOUT).is_err() {
            return true;
        }
        thread::sleep(Duration::from_millis(100));
    }
    false
}

#[test]
fn tokens_are_long_random_and_hex() {
    let a = new_token();
    let b = new_token();
    assert_eq!(a.len(), 64);
    assert!(a.chars().all(|c| c.is_ascii_hexdigit()));
    assert_ne!(a, b);
}

#[test]
fn starts_and_answers_only_with_the_token() {
    let sup = Supervisor::start(stub(), quick(), |_| {});
    let (port, token) = ready(&sup);

    assert_eq!(get(port, "/health", Some(&token)).map(|r| r.0), Some(200));
    assert_eq!(get(port, "/health", None).map(|r| r.0), Some(401));
    assert_eq!(
        get(port, "/health", Some(&new_token())).map(|r| r.0),
        Some(401)
    );
}

#[test]
fn refuses_a_foreign_host_header() {
    let sup = Supervisor::start(stub(), quick(), |_| {});
    let (port, token) = ready(&sup);

    let mut s = TcpStream::connect((HOST, port)).unwrap();
    write!(
        s,
        "GET /health HTTP/1.1\r\nHost: evil.example:{port}\r\nAuthorization: Bearer {token}\r\nConnection: close\r\n\r\n"
    )
    .unwrap();
    let mut response = String::new();
    s.read_to_string(&mut response).unwrap();
    assert!(
        response.starts_with("HTTP/1.0 421") || response.starts_with("HTTP/1.1 421"),
        "{response}"
    );
}

#[test]
fn cannot_be_reached_from_another_address() {
    // The machine's own outward address, found without sending anything.
    let Ok(probe) = UdpSocket::bind("0.0.0.0:0") else {
        return;
    };
    if probe.connect("192.0.2.1:9").is_err() {
        return; // no network at all, so nothing outside could reach it either
    }
    let outward = probe.local_addr().unwrap().ip();
    if outward.is_loopback() || outward.is_unspecified() {
        return;
    }

    let sup = Supervisor::start(stub(), quick(), |_| {});
    let (port, _) = ready(&sup);
    let attempt = TcpStream::connect_timeout(&SocketAddr::new(outward, port), HEALTH_TIMEOUT);
    assert!(attempt.is_err(), "engine answered on {outward}:{port}");
}

#[test]
fn restarts_after_a_crash_with_a_new_port_and_token() {
    let events = Arc::new(Mutex::new(Vec::new()));
    let seen = Arc::clone(&events);
    let sup = Supervisor::start(stub(), quick(), move |s| seen.lock().unwrap().push(s.state));
    let (port, token) = ready(&sup);

    let _ = get(port, "/crash", Some(&token));
    sup.wait_for(WAIT, |s| s.state != EngineState::Ready)
        .unwrap();
    let (port2, token2) = ready(&sup);
    assert_ne!(token, token2);
    assert!(health(port2, &token2));
    assert!(!health(port2, &token), "old token still accepted");
    assert!(events.lock().unwrap().contains(&EngineState::Restarting));
}

#[test]
fn cancel_ends_a_long_request_and_brings_a_fresh_engine() {
    let sup = Arc::new(Supervisor::start(stub(), quick(), |_| {}));
    let (port, token) = ready(&sup);

    let slow = thread::spawn(move || {
        let started = Instant::now();
        let addr = SocketAddr::from((HOST, port));
        let mut s = TcpStream::connect(addr).unwrap();
        write!(
            s,
            "GET /slow?seconds=60 HTTP/1.1\r\nHost: {HOST}:{port}\r\nAuthorization: Bearer {token}\r\nConnection: close\r\n\r\n"
        )
        .unwrap();
        let mut out = String::new();
        let _ = s.read_to_string(&mut out);
        (started.elapsed(), out)
    });
    thread::sleep(Duration::from_millis(500));
    sup.cancel();

    let (took, out) = slow.join().unwrap();
    assert!(
        took < Duration::from_secs(10),
        "slow request ran for {took:?}"
    );
    assert!(!out.contains("\"done\""), "slow request finished: {out}");
    assert!(gone(port), "old engine still listening");
    sup.wait_for(WAIT, |s| s.state != EngineState::Ready)
        .unwrap();
    let (_, fresh) = ready(&sup);
    assert_ne!(fresh, "");
}

#[test]
fn shutdown_stops_the_engine() {
    let sup = Supervisor::start(stub(), quick(), |_| {});
    let (port, _) = ready(&sup);
    sup.shutdown();
    assert_eq!(sup.status().state, EngineState::Stopped);
    assert!(gone(port), "engine still listening after shutdown");
    sup.shutdown(); // a second call is harmless
}

#[test]
fn engine_exits_when_the_shell_goes() {
    // Simulates a shell killed too hard to stop the engine: only the pipe closes.
    let port = free_port().unwrap();
    let token = new_token();
    let mut child = Command::new(python())
        .arg(stub_script())
        .env("TALLY_ENGINE_HOST", HOST.to_string())
        .env("TALLY_ENGINE_PORT", port.to_string())
        .env("TALLY_ENGINE_TOKEN", &token)
        .stdin(Stdio::piped())
        .stderr(Stdio::null())
        .spawn()
        .unwrap();
    let deadline = Instant::now() + WAIT;
    while !health(port, &token) {
        assert!(Instant::now() < deadline, "stub never answered");
        thread::sleep(Duration::from_millis(100));
    }
    drop(child.stdin.take());
    let deadline = Instant::now() + Duration::from_secs(5);
    loop {
        if child.try_wait().unwrap().is_some() {
            break;
        }
        if Instant::now() > deadline {
            let _ = child.kill();
            panic!("engine kept running after its stdin closed");
        }
        thread::sleep(Duration::from_millis(50));
    }
}

#[test]
fn gives_up_after_repeated_failures_until_asked_again() {
    let broken = EngineCommand {
        program: python(),
        args: vec!["-c".into(), "import sys; sys.exit(2)".into()],
        env: vec![],
    };
    let calls = Arc::new(AtomicUsize::new(0));
    let counted = Arc::clone(&calls);
    let config = Config {
        max_crashes: 2,
        ..quick()
    };
    let sup = Supervisor::start(broken, config, move |_| {
        counted.fetch_add(1, Ordering::SeqCst);
    });
    let failed = sup
        .wait_for(WAIT, |s| s.state == EngineState::Failed)
        .expect("never gave up");
    assert!(failed.message.unwrap().contains("exited"));

    sup.cancel(); // ignored while failed
    thread::sleep(Duration::from_millis(300));
    assert_eq!(sup.status().state, EngineState::Failed);

    sup.restart();
    sup.wait_for(WAIT, |s| s.state == EngineState::Restarting)
        .expect("restart ignored");
    sup.wait_for(WAIT, |s| s.state == EngineState::Failed)
        .expect("did not fail again");
    // The status is set, and this test woken, just before the call that reports it.
    let deadline = Instant::now() + WAIT;
    while calls.load(Ordering::SeqCst) < 4 && Instant::now() < deadline {
        thread::sleep(Duration::from_millis(10));
    }
    assert!(calls.load(Ordering::SeqCst) >= 4);
}

#[test]
fn a_missing_program_fails_cleanly() {
    let missing = EngineCommand {
        program: "tally-no-such-program".into(),
        args: vec![],
        env: vec![],
    };
    let sup = Supervisor::start(
        missing,
        Config {
            max_crashes: 0,
            ..quick()
        },
        |_| {},
    );
    let failed = sup
        .wait_for(WAIT, |s| s.state == EngineState::Failed)
        .unwrap();
    assert!(failed.message.unwrap().contains("could not start"));
}
