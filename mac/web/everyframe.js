// Runs first in every frame of the app (AppDelegate adds it). It takes away the two kinds of connection no page policy
// covers, calls and links, and in the story it turns "Save image" from a browser download into the normal Mac save dialog.
(() => {
  for (const name of ['RTCPeerConnection', 'webkitRTCPeerConnection']) delete window[name];
  // A click on a link makes WebKit connect to its address before the app can say no. The app has no links, so none may work.
  for (const kind of ['click', 'auxclick']) addEventListener(kind, e => { if (e.composedPath().some(el => /^(a|area)$/.test(el.localName))) e.preventDefault(); }, true);
  if (window === top) return;
  // While the Mac asks for the group photos the story waits. One that the person had stopped stays stopped.
  let waits = false;
  addEventListener('message', e => {
    if (e.source !== top) return;
    if (e.data === 'wait' && !Story.paused) { Story.pause(); waits = true; }
    if (e.data === 'go on' && waits) { Story.resume(); waits = false; }
  });
  const mac = webkit.messageHandlers.mac, made = new Map(), create = URL.createObjectURL, revoke = URL.revokeObjectURL;
  URL.createObjectURL = blob => { const url = create.call(URL, blob); made.set(url, blob); return url; };
  URL.revokeObjectURL = url => { made.delete(url); revoke.call(URL, url); };
  const base64 = blob => new Promise((ok, no) => { const r = new FileReader(); r.onload = () => ok(r.result.split(',')[1]); r.onerror = no; r.readAsDataURL(blob); });
  addEventListener('click', e => {
    const link = e.target.closest?.('a[download]'), blob = link && made.get(link.href);
    if (!blob) return;
    e.preventDefault(); e.stopImmediatePropagation();
    const button = document.querySelector('#c-summary .sv'), status = document.querySelector('#c-summary [role=status]');
    const say = (label, spoken) => { if (button) button.textContent = label; if (status) status.textContent = spoken; };
    // The story says "Saved" as soon as it has made the picture. Here it is only saved once the person says where.
    setTimeout(() => say('Saving…', ''));
    base64(blob).then(data => mac.postMessage({ask: 'save', name: link.download, data})).catch(() => false)
      .then(saved => { say(saved ? 'Saved' : 'Save image', saved ? 'Image saved' : ''); if (saved) setTimeout(() => say('Save image', ''), 1800); });
  }, true);
})();
