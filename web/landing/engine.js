/* The engine turns dropped files into a story. This file is the interface plus a stand-in.

   Replace it with the real one: keep the default export and these names.

     engine.start(files, {onProgress, signal}) -> Promise<string>
         Resolves to one complete, self-contained HTML page (what story.render_story returns).

         files.messages  [{path, file}]   chat.db, and chat.db-wal / chat.db-shm when they were there
         files.contacts  [{path, file}]   everything in the AddressBook folder, or exported .vcf files, or [] when skipped
         files.open(path) -> Promise<File|null>   one file under "Attachments/" of the dropped Messages folder. Only for the
                 picture of a group chat: the page promises that no other attachment is opened. null when only chat.db came.
           path  where it was inside the dropped folder, e.g. "chat.db" or
                 "Sources/1F…/AddressBook-v22.abcddb" or "Sources/1F…/.AddressBook-v22_SUPPORT/_EXTERNAL_DATA/9C…"
           file  a File. chat.db can be well over 1 GB: read it in slices (Blob.slice), never whole.

         onProgress({step, done, total, unit})
           step   'load' while the engine itself is still arriving (prepare() has not finished), then
                  'open' | 'read' | 'names' | 'count' | 'draw', in that order; a step may be left out
           done, total, unit   optional, and only when they are really known. unit: 'messages' or 'bytes'.
                 The page shows exactly what it is told and never makes up a percentage.

         signal  an AbortSignal; reject when it fires. The page has already moved on by then.

     engine.prepare() -> Promise   (optional)
         Called when "Make yours" opens, so the runtime can load while the person finds the folder.
         Resolve only once nothing more has to be fetched: the page then adds the policy connect-src 'none' to itself,
         and says that it has cut its connection and works without Wi-Fi. A blob: worker started after that inherits it.

     engine.check() -> string|null (optional)
         An error code if this browser cannot run the engine, otherwise null.

     engine.fake   true only here. The page then says that the demo will play instead of your own story.

   Failing: reject with an Error whose `code` is one of
     'not-messages'  the file is not a Messages database
     'changed'       the file changed while it was being read (NotReadableError half way)
     'empty'         it is one, but there is nothing to count
     'blocked'       macOS would not let the browser read the file
     'memory'        ran out of memory
     'browser'       this browser is too old
     anything else   shown as "Something broke", with a way to try again

   Privacy, so that what the page says stays true: no request may carry anything from these files, and nothing from them
   may be stored (no IndexedDB, Cache, OPFS or localStorage). index.html has a Content-Security-Policy that allows no
   other origin. A worker started from a URL does not inherit that policy, one started from a blob: URL does.
*/

const wait = (ms, signal) => new Promise((ok, no) => {
  const t = setTimeout(ok, ms);
  signal?.addEventListener('abort', () => { clearTimeout(t); no(signal.reason); }, { once: true });
});

let demo = null;

export default {
  fake: true,

  check() { return null; },

  prepare() {
    demo ??= fetch('demo.html').then(r => { if (!r.ok) throw new Error('demo ' + r.status); return r.text(); });
    demo.catch(() => { demo = null; });
    return demo;
  },

  /* Reads the real file, slice by slice, so the byte counts on screen are true. It learns nothing from them. */
  async start(files, { onProgress = () => {}, signal } = {}) {
    onProgress({ step: 'open' });
    const { file } = files.messages.find(f => /chat\.db$/i.test(f.path));
    await wait(700, signal);
    const SLICE = 16 << 20;
    for (let at = 0; at < file.size; at += SLICE) {
      signal?.throwIfAborted();
      onProgress({ step: 'read', done: at, total: file.size, unit: 'bytes' });
      await file.slice(at, at + SLICE).arrayBuffer();
      await wait(120, signal);
    }
    onProgress({ step: 'read', done: file.size, total: file.size, unit: 'bytes' });
    if (files.contacts.length) { onProgress({ step: 'names' }); await wait(900, signal); }
    onProgress({ step: 'count' }); await wait(1100, signal);
    onProgress({ step: 'draw' }); await wait(900, signal);
    return this.prepare();
  },
};
