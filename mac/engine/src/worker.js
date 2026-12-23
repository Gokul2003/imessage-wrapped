// Runs the project's Python inside the app. No network: the page hands over every engine file.
// app.js starts it from a blob: URL, with these two imports pointed at blob: URLs as well, so that the page's
// Content-Security-Policy applies here too (a worker loaded by its own address would not get it).
// web/files.js is put in front of it: a "File" here is a file of the Mac, read a slice at a time.
import {loadPyodide} from './pyodide.mjs';
import createPyodideModule from './pyodide.asm.mjs';

const HOME = '/mac', MESSAGES = HOME + '/Library/Messages', BOOK = HOME + '/Library/Application Support/AddressBook';
const say = (type, data = {}) => postMessage({type, ...data});
let py, web, fileProblem = null, engine;

// ---------------------------------------------------------------- the files
//
// SQLite needs a folder it may write to, for the shared-memory file it keeps while it reads a -wal file.
// So the folder is an in-memory one, and the big files in it read straight from the File objects,
// a block at a time. Nothing is ever copied whole.

const BLOCK = 1 << 18, BLOCKS_KEPT = 256;
const reader = new FileReaderSync(), stats = {reads: 0, bytes: 0, ms: 0};

function addFile(path, file) {
  if (path.endsWith('-shm')) return;                      // SQLite makes its own from the -wal file, and must write to it
  const FS = py.FS, cut = path.lastIndexOf('/');
  FS.mkdirTree(path.slice(0, cut));
  if (FS.analyzePath(path).exists) FS.unlink(path);
  const node = FS.createFile(path.slice(0, cut), path.slice(cut + 1), {}, true, true), kept = new Map();
  const block = n => {
    let b = kept.get(n);
    if (b) { kept.delete(n); kept.set(n, b); return b; }
    const t = performance.now(), start = n * BLOCK;
    // when the reads run on in order, fetch a few blocks in one go
    const many = kept.has(n - 1) ? 8 : 1, part = file.slice(start, start + many * BLOCK);
    let data;
    try { data = new Uint8Array(reader.readAsArrayBuffer(part)); }
    catch (e) {
      fileProblem = {file: path.slice(cut + 1), error: e.name};
      throw new FS.ErrnoError(29);                                       // EIO
    }
    if (data.length !== part.size) { fileProblem = {file: path.slice(cut + 1), error: 'short read'}; throw new FS.ErrnoError(29); }
    stats.reads++; stats.bytes += data.length; stats.ms += performance.now() - t;
    for (let i = 0; i < many && i * BLOCK < data.length; i++) kept.set(n + i, data.slice(i * BLOCK, (i + 1) * BLOCK));
    while (kept.size > BLOCKS_KEPT) kept.delete(kept.keys().next().value);
    return kept.get(n) || new Uint8Array(0);
  };
  Object.defineProperty(node, 'usedBytes', {get: () => file.size, set() { throw new FS.ErrnoError(69); }});    // EROFS
  node.atime = node.mtime = node.ctime = file.lastModified;
  // The mode says writable because SQLite gives its shared-memory file the same mode, and must write to that
  node.stream_ops = {...node.stream_ops, write() { throw new FS.ErrnoError(69); }, read(stream, buffer, offset, length, position) {
    const end = Math.min(position + length, file.size);
    let at = position;
    while (at < end) {
      const n = Math.floor(at / BLOCK), b = block(n), from = at - n * BLOCK, take = Math.min(b.length - from, end - at);
      if (take <= 0) break;
      buffer.set(b.subarray(from, from + take), offset);
      offset += take; at += take;
    }
    return Math.max(0, at - position);
  }};
  return node;
}

// ---------------------------------------------------------------- pictures: canvas instead of sips
//
// Every frame in the story is filled by cropping, so the SHORT side of a photo decides how sharp it looks (sips -Z, on the
// Mac, limits the long one: a panorama of 320x40 is then blown up). The sizes asked for keep a file small that people send
// around. Here the pictures stay in memory, so they get twice that, which is what a Retina screen shows.

const DENSITY = 2, LONGEST = 4;                           // no frame is longer than 4 times its width: beyond that, cut the ends

async function shrink(bytes, size) {
  let picture;
  try { picture = await createImageBitmap(new Blob([bytes])); } catch { return null; }      // not an image this browser reads
  const {width, height} = picture, short = Math.min(width, height), scale = Math.min(1, size * DENSITY / short);
  const w = Math.min(width, short * LONGEST), h = Math.min(height, short * LONGEST);
  const canvas = new OffscreenCanvas(Math.max(1, Math.round(w * scale)), Math.max(1, Math.round(h * scale)));
  const pen = canvas.getContext('2d');
  pen.fillStyle = '#fff'; pen.fillRect(0, 0, canvas.width, canvas.height);                  // behind a transparent PNG
  pen.imageSmoothingQuality = 'high';
  // The cards show a photo from 34% down, where faces are. Cut there too, and it does not move
  pen.drawImage(picture, (width - w) / 2, (height - h) * .34, w, h, 0, 0, canvas.width, canvas.height);
  picture.close();
  const jpeg = await canvas.convertToBlob({type: 'image/jpeg', quality: .8});
  return new FileReaderSync().readAsDataURL(jpeg);
}

// ---------------------------------------------------------------- steps

async function start({assets, manifest, zone}) {
  const t = performance.now();
  // Pyodide asks for its files with fetch(). Answer from memory; there is no way to the network.
  const type = {wasm: 'application/wasm', json: 'application/json'};
  self.fetch = async url => {
    const name = String(url.url || url).split('/').pop(), data = assets[name];
    if (!data) throw new TypeError('not part of the engine: ' + name);
    return new Response(data, {headers: {'content-type': type[name.split('.').pop()] || 'application/octet-stream'}});
  };
  py = await loadPyodide({
    indexURL: 'https://engine.invalid/', createPyodideModule,
    env: {HOME, TZ: 'UTC', PYTHONDONTWRITEBYTECODE: '1'},
    stdout: line => say('log', {line}), stderr: line => say('log', {line}),
  });
  const loaded = performance.now();
  for (const name of manifest.packages) { py.unpackArchive(assets[name], 'zip', {extractDir: '/lib/python3.14/site-packages'}); delete assets[name]; }
  py.unpackArchive(assets['app.zip'], 'zip', {extractDir: '/app'});
  py.unpackArchive(assets['words.zip'], 'zip', {extractDir: '/usr/share/dict'});
  let before = '';                                        // see word_list in build.py
  py.FS.writeFile('/usr/share/dict/words', py.FS.readFile('/usr/share/dict/words', {encoding: 'utf8'}).split('\n')
    .map(w => before = before.slice(0, w.charCodeAt(0) - 48) + w.slice(1)).join('\n'));
  for (const k of Object.keys(assets)) delete assets[k];
  engine = {pyodide: Math.round(loaded - t), unpack: Math.round(performance.now() - loaded)};
  py.runPython('import os, sys; sys.path.insert(0, "/app")');
  const environ = py.runPython('os.environ');
  environ.set('WRAPPED_TIMEZONE', zone); environ.set('WRAPPED_OUTPUT_DIR', '/out');
  environ.destroy();
  const t2 = performance.now();
  web = py.pyimport('webstory');
  engine.imports = Math.round(performance.now() - t2);
  engine.total = Math.round(performance.now() - t);
  say('ready', {engine, heap: heap()});
}

const heap = () => Math.round(py._module.HEAP8.length / 2 ** 20);
const call = (name, ...args) => JSON.parse(web[name](...args.map(a => a ?? undefined)));     // JS null is not None

/** Forget the folders of an earlier run, with whatever SQLite left beside them. */
function clear(path) {
  const FS = py.FS;
  if (!FS.analyzePath(path).exists) return;
  for (const name of FS.readdir(path)) if (name !== '.' && name !== '..') {
    const p = path + '/' + name;
    if (FS.isDir(FS.stat(p).mode)) { clear(p); FS.rmdir(p); } else FS.unlink(p);
  }
}

async function run({files, book = [], now}) {
  const t = performance.now(), times = {};
  fileProblem = null;
  web.forget();
  clear(HOME);
  if (now) py.runPython(`os.environ['WRAPPED_NOW'] = ${JSON.stringify(now)}`);
  for (const {path, file} of files) addFile(MESSAGES + '/' + path, file);
  for (const {path, file} of book) addFile((/\.vcf$/i.test(path) ? HOME + '/cards' : BOOK) + '/' + path, file);
  const answer = call('load');
  times.load = Math.round(performance.now() - t);
  if (answer.error || fileProblem) return say('failed', {error: answer.error, fileProblem, times});
  say('loaded', {...answer, times, heap: heap(), io: {...stats}});
}

async function story({year = null, photos = true}) {
  const t = performance.now(), times = {};
  const first = call('prepare', year, photos);
  times.numbers = Math.round(performance.now() - t);
  if (first.error) return say('failed', {error: first.error, fileProblem, times});
  if (first.attachments.length) {
    // Group photos sit deep inside Attachments; the page opens just these
    say('need', {paths: first.attachments});
    const got = await new Promise(done => { gotFiles = done; });
    for (const {path, file} of got) addFile(MESSAGES + '/' + path, file);
  }
  const wanted = web.wanted_images(), pictures = {};
  let made = 0;
  for (const [key, bytes, size] of wanted.toJs({create_pyproxies: false})) { const p = await shrink(bytes, size); if (p) { pictures[key] = p; made++; } }
  const asked = wanted.length; wanted.destroy();
  const html = web.render(JSON.stringify(pictures));
  times.total = Math.round(performance.now() - t);
  say('story', {html, times, pictures: {asked, made}, heap: heap(), io: {...stats}, numbers: JSON.parse(web.numbers())});
}

let gotFiles = null, queue = Promise.resolve();
const steps = {start, run, story};
self.onmessage = ({data}) => {
  if (data.type === 'files') return gotFiles && gotFiles(data.files);
  queue = queue.then(() => steps[data.type](data)).catch(e => say('failed', {error: String(e && (e.message || e.errno && 'file system error ' + e.errno) || e).slice(-1500), fileProblem}));
};
say('awake');
