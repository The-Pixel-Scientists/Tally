// The sealed room's own page (plugins.py says what the room is for). Tally's
// window opens it in a hidden frame and sends it Python, one plugin and the
// chosen variables. It starts one worker, where all of the plugin's code runs,
// and passes back the one answer, as text. Taking the frame away ends it all.
let worker;
addEventListener('message', (event) => {
  if (worker || event.source !== parent) return;
  const code = document.getElementById('worker').textContent;
  worker = new Worker(URL.createObjectURL(new Blob([code], { type: 'text/javascript' })));
  worker.onmessage = (said) => parent.postMessage(String(said.data), '*');
  worker.onerror = (said) => parent.postMessage(JSON.stringify({ room: 'failed', why: String(said.message) }), '*');
  worker.postMessage(event.data, Object.values(event.data.parts));
});
parent.postMessage('open', '*');
