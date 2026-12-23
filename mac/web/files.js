// Put in front of the engine's worker.js by app.js. The worker reads chat.db through File objects, a slice at a time.
// Here a slice comes from the app instead: a request to wrapped://app/data/..., which is answered inside this app.
// So the engine itself only ever sees files, wherever they come from.
{
  let bytes = 0, told = 0;
  class Slice { constructor(url, from, to) { this.url = url; this.from = from; this.to = to; this.size = to - from; } }
  class MacFile {
    constructor({url, size, lastModified}) { this.url = url; this.size = size; this.lastModified = lastModified; }
    slice(from, to) { return new Slice(this.url, Math.min(from, this.size), Math.min(to, this.size)); }
  }
  const original = FileReaderSync.prototype.readAsArrayBuffer;
  FileReaderSync.prototype.readAsArrayBuffer = function (part) {
    if (!(part instanceof Slice)) return original.call(this, part);
    if (!part.size) return new ArrayBuffer(0);
    const x = new XMLHttpRequest();
    x.open('GET', part.url, false);
    x.responseType = 'arraybuffer';
    x.setRequestHeader('Range', `bytes=${part.from}-${part.to - 1}`);
    x.send();
    if (x.status !== 206) throw new DOMException('status ' + x.status, x.status === 409 ? 'AbortError' : 'NotReadableError');
    bytes += part.size;
    if (performance.now() - told > 120) { told = performance.now(); postMessage({type: 'reading', bytes}); }
    return x.response;
  };
  addEventListener('message', ({data}) => { for (const list of [data.files, data.book]) for (const f of list || []) if (f.file.url) f.file = new MacFile(f.file); });
}
