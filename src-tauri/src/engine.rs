// SPDX-License-Identifier: AGPL-3.0-or-later
//! Starts the engine as its own process and keeps it running.
//!
//! The engine listens on a free port on 127.0.0.1 that the shell picks at
//! each launch, and answers only requests that carry the one-time token the
//! shell gives it. The launch contract is in `ENGINE.md`.
//!
//! The supervisor:
//! - starts the engine and waits for `GET /health` to answer 200;
//! - restarts it, with a short back-off, if it exits on its own, and gives up
//!   after too many failures in a short time until asked to try again;
//! - cancels a long analysis by killing the engine and starting a new one;
//! - stops it with the app, by closing its stdin first and killing it if it
//!   has not gone after a grace period.
//!
//! Nothing here depends on Tauri, so the tests drive it directly.

use std::collections::VecDeque;
use std::ffi::OsString;
use std::io::{BufRead, BufReader, Read, Write};
use std::net::{Ipv4Addr, SocketAddr, TcpListener, TcpStream};
use std::path::PathBuf;
use std::process::{Child, ChildStdin, Command, Stdio};
use std::sync::{Arc, Condvar, Mutex, MutexGuard};
use std::thread::{self, JoinHandle};
use std::time::{Duration, Instant};

use serde::Serialize;

/// The only address the engine may listen on.
pub const HOST: Ipv4Addr = Ipv4Addr::LOCALHOST;

const POLL: Duration = Duration::from_millis(100);
const HEALTH_TIMEOUT: Duration = Duration::from_millis(500);

/// The program that runs the engine, with its arguments and extra
/// environment. The shell adds the host, port and token itself.
#[derive(Clone, Debug)]
pub struct EngineCommand {
    pub program: PathBuf,
    pub args: Vec<OsString>,
    pub env: Vec<(OsString, OsString)>,
}

#[derive(Clone, Debug)]
pub struct Config {
    /// How long a new engine has to answer `/health`. The first launch after
    /// install is the slowest, while Python compiles the libraries.
    pub ready_timeout: Duration,
    /// More unplanned exits than this within `crash_window` and the
    /// supervisor stops trying until asked to.
    pub max_crashes: usize,
    pub crash_window: Duration,
    /// How long the engine has to exit after its stdin closes at shutdown.
    pub stop_grace: Duration,
}

impl Default for Config {
    fn default() -> Self {
        Self {
            ready_timeout: Duration::from_secs(60),
            max_crashes: 3,
            crash_window: Duration::from_secs(60),
            stop_grace: Duration::from_secs(3),
        }
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize)]
#[serde(rename_all = "lowercase")]
pub enum EngineState {
    /// First launch, not answering yet.
    Starting,
    /// Answering at `base_url`.
    Ready,
    /// A new engine is on its way after a cancel or a failure.
    Restarting,
    /// Too many failures; waiting for `restart`.
    Failed,
    /// Shut down with the app.
    Stopped,
}

/// What the interface needs to reach the engine. `base_url` and `token` are
/// set only while the engine is ready, and change at every restart.
#[derive(Clone, Debug, PartialEq, Eq, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct EngineStatus {
    pub state: EngineState,
    pub base_url: Option<String>,
    pub token: Option<String>,
    pub message: Option<String>,
}

impl EngineStatus {
    fn new(state: EngineState) -> Self {
        Self {
            state,
            base_url: None,
            token: None,
            message: None,
        }
    }
}

type Notify = Box<dyn Fn(&EngineStatus) + Send + Sync>;

struct Flags {
    status: EngineStatus,
    cancel: bool,
    restart: bool,
    shutdown: bool,
}

struct Inner {
    command: EngineCommand,
    config: Config,
    flags: Mutex<Flags>,
    changed: Condvar,
    notify: Notify,
}

impl Inner {
    fn lock(&self) -> MutexGuard<'_, Flags> {
        self.flags
            .lock()
            .unwrap_or_else(|poisoned| poisoned.into_inner())
    }

    fn set_status(&self, status: EngineStatus) {
        {
            let mut flags = self.lock();
            if flags.status == status {
                return;
            }
            flags.status = status.clone();
        }
        self.changed.notify_all();
        (self.notify)(&status);
    }

    /// Waits up to `timeout`, returning early on cancel or shutdown.
    fn pause(&self, timeout: Duration) {
        let flags = self.lock();
        let _ = self
            .changed
            .wait_timeout_while(flags, timeout, |f| !f.shutdown && !f.cancel);
    }
}

/// Owns the engine process for the life of the app.
pub struct Supervisor {
    inner: Arc<Inner>,
    worker: Mutex<Option<JoinHandle<()>>>,
}

impl Supervisor {
    /// Starts the engine on a thread of its own and returns at once.
    /// `notify` is called on that thread at every change of status.
    pub fn start(
        command: EngineCommand,
        config: Config,
        notify: impl Fn(&EngineStatus) + Send + Sync + 'static,
    ) -> Self {
        let inner = Arc::new(Inner {
            command,
            config,
            flags: Mutex::new(Flags {
                status: EngineStatus::new(EngineState::Starting),
                cancel: false,
                restart: false,
                shutdown: false,
            }),
            changed: Condvar::new(),
            notify: Box::new(notify),
        });
        let worker = {
            let inner = Arc::clone(&inner);
            thread::Builder::new()
                .name("engine-supervisor".into())
                .spawn(move || supervise(&inner))
                .expect("could not start the engine supervisor thread")
        };
        Self {
            inner,
            worker: Mutex::new(Some(worker)),
        }
    }

    pub fn status(&self) -> EngineStatus {
        self.inner.lock().status.clone()
    }

    /// Kills the engine, which ends any analysis it is running, and starts a
    /// new one. Requests in flight fail; the next `Ready` status carries the
    /// new address and token.
    pub fn cancel(&self) {
        let mut flags = self.inner.lock();
        if flags.status.state != EngineState::Failed && !flags.shutdown {
            flags.cancel = true;
        }
        drop(flags);
        self.inner.changed.notify_all();
    }

    /// Tries again after the supervisor gave up. Does nothing otherwise.
    pub fn restart(&self) {
        self.inner.lock().restart = true;
        self.inner.changed.notify_all();
    }

    /// Stops the engine and waits for it to go. Safe to call more than once.
    pub fn shutdown(&self) {
        self.inner.lock().shutdown = true;
        self.inner.changed.notify_all();
        let worker = self.worker.lock().unwrap_or_else(|p| p.into_inner()).take();
        if let Some(worker) = worker {
            let _ = worker.join();
        }
    }

    /// Waits until the status matches `want`, for up to `timeout`.
    pub fn wait_for(
        &self,
        timeout: Duration,
        want: impl Fn(&EngineStatus) -> bool,
    ) -> Option<EngineStatus> {
        let flags = self.inner.lock();
        let (flags, _) = self
            .inner
            .changed
            .wait_timeout_while(flags, timeout, |f| !want(&f.status))
            .unwrap_or_else(|p| p.into_inner());
        want(&flags.status).then(|| flags.status.clone())
    }
}

impl Drop for Supervisor {
    fn drop(&mut self) {
        self.shutdown();
    }
}

enum Outcome {
    Shutdown,
    Cancelled,
    Failed(String),
}

fn supervise(inner: &Inner) {
    let mut crashes: VecDeque<Instant> = VecDeque::new();
    let mut first = true;

    loop {
        if inner.lock().shutdown {
            break;
        }
        inner.set_status(EngineStatus::new(if first {
            EngineState::Starting
        } else {
            EngineState::Restarting
        }));
        first = false;

        let outcome = match Engine::launch(&inner.command) {
            Ok(mut engine) => {
                let outcome = watch(inner, &mut engine);
                match outcome {
                    Outcome::Shutdown => engine.stop(inner.config.stop_grace),
                    _ => engine.kill(),
                }
                outcome
            }
            Err(error) => Outcome::Failed(error),
        };

        match outcome {
            Outcome::Shutdown => break,
            Outcome::Cancelled => {
                inner.lock().cancel = false;
            }
            Outcome::Failed(message) => {
                crate::log::shell(format!("engine failed: {message}"));
                let now = Instant::now();
                crashes.push_back(now);
                while crashes
                    .front()
                    .is_some_and(|t| now.duration_since(*t) > inner.config.crash_window)
                {
                    crashes.pop_front();
                }
                if crashes.len() > inner.config.max_crashes {
                    let mut status = EngineStatus::new(EngineState::Failed);
                    status.message = Some(message);
                    inner.set_status(status);
                    let flags = inner.lock();
                    let mut flags = inner
                        .changed
                        .wait_while(flags, |f| !f.shutdown && !f.restart)
                        .unwrap_or_else(|p| p.into_inner());
                    flags.restart = false;
                    flags.cancel = false;
                    drop(flags);
                    crashes.clear();
                } else {
                    // 250 ms, 500 ms, 1 s ... capped at 4 s.
                    let step = (crashes.len() as u32).saturating_sub(1).min(4);
                    inner.pause(Duration::from_millis(250) * 2u32.pow(step));
                    inner.lock().cancel = false;
                }
            }
        }
    }
    inner.set_status(EngineStatus::new(EngineState::Stopped));
}

/// Watches one engine until it exits, is cancelled or the app shuts down.
fn watch(inner: &Inner, engine: &mut Engine) -> Outcome {
    let deadline = Instant::now() + inner.config.ready_timeout;
    let mut ready = false;
    loop {
        {
            let flags = inner.lock();
            if flags.shutdown {
                return Outcome::Shutdown;
            }
            if flags.cancel {
                return Outcome::Cancelled;
            }
        }
        if let Some(code) = engine.exited() {
            return Outcome::Failed(format!("the engine exited ({code})"));
        }
        if !ready {
            if health(engine.port, &engine.token) {
                ready = true;
                inner.set_status(EngineStatus {
                    state: EngineState::Ready,
                    base_url: Some(format!("http://{HOST}:{}", engine.port)),
                    token: Some(engine.token.clone()),
                    message: None,
                });
            } else if Instant::now() > deadline {
                return Outcome::Failed(format!(
                    "the engine did not answer within {} seconds",
                    inner.config.ready_timeout.as_secs()
                ));
            }
        }
        inner.pause(POLL);
    }
}

/// One running engine process.
struct Engine {
    child: Child,
    stdin: Option<ChildStdin>,
    port: u16,
    token: String,
}

impl Engine {
    fn launch(command: &EngineCommand) -> Result<Self, String> {
        let port = free_port().map_err(|e| format!("no free port on {HOST}: {e}"))?;
        let token = new_token();

        let mut cmd = Command::new(&command.program);
        cmd.args(&command.args)
            .envs(command.env.iter().map(|(k, v)| (k, v)))
            .env("TALLY_ENGINE_HOST", HOST.to_string())
            .env("TALLY_ENGINE_PORT", port.to_string())
            .env("TALLY_ENGINE_TOKEN", &token)
            .env("PYTHONUNBUFFERED", "1")
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped());
        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            const CREATE_NO_WINDOW: u32 = 0x0800_0000;
            cmd.creation_flags(CREATE_NO_WINDOW);
        }

        let mut child = cmd
            .spawn()
            .map_err(|e| format!("could not start {}: {e}", command.program.display()))?;
        if let Some(out) = child.stdout.take() {
            forward_output(out);
        }
        if let Some(err) = child.stderr.take() {
            forward_output(err);
        }
        let stdin = child.stdin.take();
        Ok(Self {
            child,
            stdin,
            port,
            token,
        })
    }

    fn exited(&mut self) -> Option<String> {
        match self.child.try_wait() {
            Ok(Some(status)) => Some(status.to_string()),
            Ok(None) => None,
            Err(e) => Some(e.to_string()),
        }
    }

    fn kill(mut self) {
        let _ = self.child.kill();
        let _ = self.child.wait();
    }

    /// Closes stdin, which asks the engine to exit, then kills it if it has
    /// not gone within `grace`.
    fn stop(mut self, grace: Duration) {
        drop(self.stdin.take());
        let deadline = Instant::now() + grace;
        while Instant::now() < deadline {
            if !matches!(self.child.try_wait(), Ok(None)) {
                return;
            }
            thread::sleep(Duration::from_millis(50));
        }
        self.kill();
    }
}

/// Copies the engine's output to the log, a line at a time.
fn forward_output(stream: impl Read + Send + 'static) {
    let _ = thread::Builder::new()
        .name("engine-output".into())
        .spawn(move || {
            for line in BufReader::new(stream).lines().map_while(Result::ok) {
                crate::log::line("engine", &line);
            }
        });
}

/// A port on 127.0.0.1 that is free now. Another program could take it
/// before the engine binds it; the engine then fails to start and the
/// supervisor tries again on a new port.
pub fn free_port() -> std::io::Result<u16> {
    Ok(TcpListener::bind((HOST, 0))?.local_addr()?.port())
}

/// 32 random bytes from the operating system, as 64 hex characters.
pub fn new_token() -> String {
    let mut bytes = [0u8; 32];
    getrandom::fill(&mut bytes).expect("the operating system gave no random bytes");
    bytes.iter().map(|b| format!("{b:02x}")).collect()
}

/// True when `GET /health` answers 200 with the token.
pub fn health(port: u16, token: &str) -> bool {
    get(port, "/health", Some(token)).is_some_and(|(code, _)| code == 200)
}

/// A minimal HTTP/1.1 GET to the engine. Returns the status code and body.
pub fn get(port: u16, path: &str, token: Option<&str>) -> Option<(u16, String)> {
    let addr = SocketAddr::from((HOST, port));
    let mut stream = TcpStream::connect_timeout(&addr, HEALTH_TIMEOUT).ok()?;
    stream.set_read_timeout(Some(HEALTH_TIMEOUT)).ok()?;
    stream.set_write_timeout(Some(HEALTH_TIMEOUT)).ok()?;
    let auth = token
        .map(|t| format!("Authorization: Bearer {t}\r\n"))
        .unwrap_or_default();
    write!(
        stream,
        "GET {path} HTTP/1.1\r\nHost: {HOST}:{port}\r\n{auth}Connection: close\r\n\r\n"
    )
    .ok()?;
    let mut response = String::new();
    stream.take(64 * 1024).read_to_string(&mut response).ok()?;
    let code = response.split_whitespace().nth(1)?.parse().ok()?;
    let body = response
        .split_once("\r\n\r\n")
        .map(|(_, b)| b.to_string())
        .unwrap_or_default();
    Some((code, body))
}

#[cfg(test)]
mod tests;
