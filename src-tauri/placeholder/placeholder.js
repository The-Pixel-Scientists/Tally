// Stand-in page: shows the engine's state and exercises cancel and restart.
const invoke = (cmd) => window.__TAURI_INTERNALS__.invoke(cmd);
const $ = (id) => document.getElementById(id);
let engine = { state: "starting" };

async function call(path) {
  if (engine.state !== "ready") throw new Error("engine not ready");
  const res = await fetch(engine.baseUrl + path, { headers: { Authorization: `Bearer ${engine.token}` } });
  return `${res.status} ${await res.text()}`;
}

async function refresh() {
  const next = await invoke("engine_info");
  const changed = next.state !== engine.state || next.baseUrl !== engine.baseUrl;
  engine = next;
  $("state").textContent = engine.state + (engine.message ? `: ${engine.message}` : "");
  $("address").textContent = engine.baseUrl ?? "none yet";
  if (changed && engine.state === "ready") {
    $("health").textContent = await call("/health").catch((e) => e.message);
  }
}

$("slow").addEventListener("click", async () => {
  $("health").textContent = "running a 30 second job";
  $("health").textContent = await call("/slow?seconds=30").catch((e) => `stopped: ${e.message}`);
});
$("cancel").addEventListener("click", () => invoke("engine_cancel"));
$("restart").addEventListener("click", () => invoke("engine_restart"));

setInterval(() => refresh().catch(console.error), 500);
refresh().catch(console.error);
