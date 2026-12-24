// Drives the page in one headless Chrome. node shoot.mjs <script.mjs> ; the script default-exports async (api) => {}
import { spawn } from 'node:child_process'; import fs from 'node:fs'; import os from 'node:os'; import path from 'node:path'; import http from 'node:http';
const here = path.dirname(new URL(import.meta.url).pathname), site = path.resolve(here, '..');
const TYPES = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.css': 'text/css', '.svg': 'image/svg+xml', '.png': 'image/png', '.wasm': 'application/wasm' };
export const requests = [];
/* The app is not part of the site: vercel.json sends its address on to GitHub. A second server plays GitHub, with a small file. */
const APP = 'Year-in-Yap.dmg', sentOn = JSON.parse(fs.readFileSync(path.join(site, 'vercel.json'))).redirects.some(r => r.source === '/' + APP && /^https:\/\/github\.com\/.+\/releases\/latest\/download\/Year-in-Yap\.dmg$/.test(r.destination));
const github = http.createServer((q, r) => { r.writeHead(200, { 'content-type': 'application/octet-stream', 'content-disposition': 'attachment; filename=' + APP }); r.end('stand-in for the app'); });
await new Promise(ok => github.listen(0, '127.0.0.1', ok));
export const elsewhere = `http://127.0.0.1:${github.address().port}/${APP}`;
const server = http.createServer((q, r) => {
  const p = decodeURIComponent(q.url.split('?')[0]); requests.push(q.method + ' ' + p);
  if (sentOn && p === '/imessage-wrapped/' + APP) { r.writeHead(307, { location: elsewhere }); return r.end(); }
  if (!p.startsWith('/imessage-wrapped/')) { r.writeHead(404); return r.end(); }           // the path GitHub Pages serves it under
  const f = path.join(site, p.slice('/imessage-wrapped/'.length) || 'index.html');
  if (!f.startsWith(site) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { r.writeHead(404); return r.end(); }
  r.writeHead(200, { 'content-type': TYPES[path.extname(f)] || 'application/octet-stream', 'cache-control': 'max-age=600' }); fs.createReadStream(f).pipe(r);
});
await new Promise(ok => server.listen(0, '127.0.0.1', ok));
const base = `http://127.0.0.1:${server.address().port}/imessage-wrapped/`;
const prof = fs.mkdtempSync(path.join(os.tmpdir(), 'landing-chrome-'));
const ch = spawn('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', ['--headless=new', '--remote-debugging-port=0', '--user-data-dir=' + prof, '--no-first-run', '--hide-scrollbars', '--disable-backgrounding-occluded-windows', '--disable-renderer-backgrounding', '--disable-background-timer-throttling', '--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE 127.0.0.1', 'about:blank'], { stdio: ['ignore', 'ignore', 'pipe'] });
const quit = async c => { try { await send('Browser.close'); } catch {} server.close(); github.close(); await sleep(300); ch.kill(); try { fs.rmSync(prof, { recursive: true, force: true, maxRetries: 8, retryDelay: 250 }); } catch {} process.exit(c); };
const sleep = ms => new Promise(r => setTimeout(r, ms));
setTimeout(() => { console.error('TIMEOUT'); ch.kill('SIGKILL'); process.exit(2); }, 240000);
const wsurl = await new Promise(r => { let b = ''; ch.stderr.on('data', d => { b += d; const m = b.match(/ws:\/\/\S+/); if (m) r(m[0]); }); });
const ws = new WebSocket(wsurl); await new Promise(r => { ws.onopen = r; });
let id = 0; const pend = new Map(), hooks = []; export const errors = [];
ws.onmessage = m => {
  const d = JSON.parse(m.data);
  if (d.id) { const p = pend.get(d.id); pend.delete(d.id); d.error ? p[1](new Error(d.error.message)) : p[0](d.result); return; }
  hooks.forEach(h => h(d));
  if (d.method === 'Runtime.exceptionThrown') errors.push('EXC ' + (d.params.exceptionDetails.exception?.description || d.params.exceptionDetails.text));
  else if (d.method === 'Log.entryAdded' && d.params.entry.level === 'error') errors.push('LOG ' + d.params.entry.text + ' ' + (d.params.entry.url || ''));
  else if (d.method === 'Runtime.consoleAPICalled' && ['error', 'warning'].includes(d.params.type)) errors.push('CON ' + d.params.args.map(x => x.value).join(' '));
};
const send = (method, params = {}, sessionId) => new Promise((r, j) => { pend.set(++id, [r, j]); ws.send(JSON.stringify({ id, method, params, sessionId })); });
await send('Browser.setDownloadBehavior', { behavior: 'allow', downloadPath: prof });      // never into the Downloads of whoever runs this
async function page(w, h, { mobile = w < 600, ua, platform, touch = mobile, reduced = false, dpr = w < 600 ? 2 : 1, hash = '' } = {}) {
  const { targetId } = await send('Target.createTarget', { url: 'about:blank' }); const { sessionId: s } = await send('Target.attachToTarget', { targetId, flatten: true });
  const cmd = (m, p) => send(m, p, s);
  for (const d of ['Page', 'Runtime', 'Log', 'Network']) await cmd(d + '.enable');
  await cmd('Emulation.setDeviceMetricsOverride', { width: w, height: h, deviceScaleFactor: dpr, mobile });
  if (touch) await cmd('Emulation.setTouchEmulationEnabled', { enabled: true, maxTouchPoints: 5 });
  if (ua) await cmd('Emulation.setUserAgentOverride', { userAgent: ua, platform });
  if (reduced) await cmd('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-motion', value: 'reduce' }] });
  await cmd('Emulation.setFocusEmulationEnabled', { enabled: true });
  const js = async e => { if (process.env.V) console.error(e.slice(0,90)); const r = await cmd('Runtime.evaluate', { expression: e, returnByValue: true, awaitPromise: true, userGesture: true }); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); return r.result.value; };
  const p = {
    cmd, js, w, h, sleep, close: () => send('Target.closeTarget', { targetId }),
    go: async (x = hash) => { await cmd('Page.navigate', { url: base + x }); await sleep(80); },
    shot: async f => { const { data } = await cmd('Page.captureScreenshot', { format: 'png' }); fs.mkdirSync(path.dirname(f), { recursive: true }); fs.writeFileSync(f, Buffer.from(data, 'base64')); },
    click: async (x, y) => { for (const type of ['mousePressed', 'mouseReleased']) await cmd('Input.dispatchMouseEvent', { type, x, y, button: 'left', clickCount: 1, buttons: type === 'mousePressed' ? 1 : 0 }); },
    clickOn: async sel => { const [x, y] = await js(`(()=>{const r=document.querySelector(${JSON.stringify(sel)}).getBoundingClientRect();return[r.left+r.width/2,r.top+r.height/2]})()`); await p.click(x, y); },
    key: async (key, c = key, code = 0) => { await cmd('Input.dispatchKeyEvent', { type: 'keyDown', key, code: c, windowsVirtualKeyCode: code, ...(key === 'Enter' ? { text: '\r' } : key === ' ' ? { text: ' ' } : {}) }); await cmd('Input.dispatchKeyEvent', { type: 'keyUp', key, code: c, windowsVirtualKeyCode: code }); },
    drop: async (paths, x = w / 2, y = h / 2, hold = 0) => { const data = { items: [], files: paths, dragOperationsMask: 19 }; await cmd('Input.dispatchDragEvent', { type: 'dragEnter', x, y, data }); await cmd('Input.dispatchDragEvent', { type: 'dragOver', x, y, data }); if (hold) await hold(); await cmd('Input.dispatchDragEvent', { type: 'drop', x, y, data }); },
    until: async (e, ms = 8000) => { for (const t = Date.now(); Date.now() - t < ms; await sleep(40)) if (await js(`!!(${e})`)) return true; throw new Error('never: ' + e); },
  };
  return p;
}
const run = (await import(path.resolve(process.argv[2]))).default;
try { await run({ page, sleep, base, site, requests, errors, send, hooks, elsewhere, args: process.argv.slice(3) }); console.log(errors.length ? 'ERRORS\n' + [...new Set(errors)].join('\n') : 'no console errors'); await quit(0); } catch (e) { console.error(e); console.log([...new Set(errors)].join('\n')); await quit(1); }
