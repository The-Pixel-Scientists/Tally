// Runs in the room's worker: starts Python (Pyodide) from the parts it was
// handed, adds the plugin's files and asks tally_plugin for the answer. The
// room has no network, so anything Pyodide would fetch is found in the parts.
onmessage = async ({ data: { parts, libraries, files, request } }) => {
  onmessage = null;
  try {
    const part = (name) => new Blob([parts[name]], { type: name.endsWith('js') ? 'text/javascript' : name.endsWith('.wasm') ? 'application/wasm' : 'application/octet-stream' });
    const module = (name) => import(URL.createObjectURL(part(name)));
    const network = self.fetch;
    self.fetch = async (from) => new Response(part(decodeURIComponent(String(from.url ?? from).split('/').pop())));
    // Pyodide asks whether importScripts works, to tell an ordinary worker, which it does not want, from a
    // module one, which a page with no origin cannot start.
    self.importScripts = () => {
      throw new Error('not here');
    };
    const { loadPyodide } = await module('pyodide.mjs');
    const { default: createPyodideModule } = await module('pyodide.asm.mjs');
    const python = await loadPyodide({ indexURL: 'https://room.invalid/', packageBaseUrl: 'https://room.invalid/', lockFileContents: await part('pyodide-lock.json').text(), createPyodideModule, stdout() {}, stderr() {} });
    // The parts came with Tally's own signed download, which was checked when it was installed.
    // Pyodide goes on without a library it could not load, so what it says is kept and stops the run here.
    const missing = [];
    if (libraries.length) await python.loadPackage(libraries, { checkIntegrity: false, messageCallback() {}, errorCallback: (why) => missing.push(why) });
    if (missing.length) throw new Error(missing.join(' '));
    self.fetch = network;
    for (const [name, text] of Object.entries(files)) {
      const path = `/home/pyodide/${name}`;
      python.FS.mkdirTree(path.slice(0, path.lastIndexOf('/')));
      python.FS.writeFile(path, text);
    }
    python.globals.set('request', request);
    postMessage(python.runPython('import tally_plugin; tally_plugin.answer(request)'));
  } catch (error) {
    postMessage(JSON.stringify({ room: 'failed', why: String(error).slice(-1000) }));
  }
};
