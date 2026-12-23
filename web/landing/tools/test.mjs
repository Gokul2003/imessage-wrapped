// node shoot.mjs test.mjs <fake Mac folder>   Behaviour of the whole page, with real drops from an invented Mac.
import fs from 'node:fs'; import path from 'node:path'; import os from 'node:os'; import assert from 'node:assert/strict';
const IPHONE = { ua: 'Mozilla/5.0 (iPhone; CPU iPhone OS 19_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/19.1 Mobile/15E148 Safari/604.1', platform: 'iPhone' };
const SAFARI = { ua: 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/19.1 Safari/605.1.15', platform: 'MacIntel' };
export default async ({ page, requests, errors, hooks, base, send, elsewhere, args }) => {
  const mac = path.resolve(args[0]), tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'landing-test-')), lib = mac + '/Library';
  const wrong = tmp + '/Holiday'; fs.mkdirSync(wrong); fs.writeFileSync(wrong + '/a.txt', 'x');
  const fake = tmp + '/fake'; fs.mkdirSync(fake); fs.writeFileSync(fake + '/chat.db', 'this is not a database');
  const zero = tmp + '/zero'; fs.mkdirSync(zero); fs.writeFileSync(zero + '/chat.db', '');
  const urls = new Set(); hooks.push(d => { if (d.method === 'Network.requestWillBeSent') urls.add(d.params.request.method + ' ' + d.params.request.url); });
  let n = 0; const ok = (what, v = true) => { assert.ok(v, what); n++; console.log('  ok', what); };
  const text = (p, sel) => p.js(`document.querySelector(${JSON.stringify(sel)}).textContent`);
  const story = (p, e) => p.js(`(({Story,document})=>(${e}))(document.querySelector('#player iframe.on').contentWindow)`);
  const settled = p => p.until(`!document.getElementById('fx').classList.contains('on')`);
  /* what the browser really downloads, from its own reports. now(): how many since the last look, once they are complete */
  const downloads = []; let looked = 0;
  await send('Browser.setDownloadBehavior', { behavior: 'allow', downloadPath: tmp, eventsEnabled: true });
  hooks.push(d => { if (d.method === 'Browser.downloadWillBegin') downloads.push({ guid: d.params.guid, name: d.params.suggestedFilename, url: d.params.url }); if (d.method === 'Browser.downloadProgress') Object.assign(downloads.find(x => x.guid === d.params.guid) || {}, { state: d.params.state }); });
  const now = async (p, want) => { for (let i = 0; i < 60 && (downloads.length < looked + want || downloads.some(x => x.state !== 'completed')); i++) await p.sleep(50); await p.sleep(250); const n = downloads.length - looked; looked = downloads.length; return n; };

  /* engine.js is a stand-in for now: a Mac gets the app, and the page takes no files. The parts about files wait until it does. */
  const probe = await page(1280, 800); await probe.go(); const takesFiles = await probe.js(`import('./engine.js').then(m=>!m.default.fake)`); await probe.close();
  const mine = takesFiles ? 'drop' : 'get', gets = takesFiles ? 0 : 1;
  if (!takesFiles) { // Dive in: the app comes, and the page says how to open it
    const p = await page(1440, 900); await p.go(); await p.until(`document.querySelector('#land .tap')&&!document.getElementById('open')`, 15000);
    ok('one button on the front page', await p.js(`[...document.querySelectorAll('#land a,#land button')].filter(e=>e.offsetWidth).map(e=>e.textContent.trim()).join()==='Dive in'`));
    ok('it says what a click does', /Downloads the Mac app/.test(await text(p, '#land .receipt')));
    ok('nothing is downloaded before a click', await now(p, 0) === 0);
    await p.clickOn('#dive'); await p.until(`__site.at==='make'`, 15000); await settled(p);
    ok('Dive in downloads the app, once', await now(p, 1) === 1 && downloads.at(-1).name === 'Year-in-Yap.zip' && downloads.at(-1).url === elsewhere);
    ok('and shows how to open it', await p.js(`location.hash==='#make' && __site.step==='get' && /Now open.it/.test(document.getElementById('get-title').textContent)`));
    ok('no second download button', await p.js(`!document.getElementById('get-first').offsetWidth && !!document.getElementById('get-again').offsetWidth`));
    await p.js('history.back()'); await p.until(`__site.at===''`); await settled(p);
    await p.clickOn('#dive'); await p.until(`__site.at==='make'`, 15000); await settled(p); ok('a second Dive in does not download it again', await now(p, 0) === 0);
    await p.js('history.back()'); await p.until(`__site.at===''`); await settled(p); await p.js('history.forward()'); await p.until(`__site.at==='make'`); ok('nor do Back and Forward', await now(p, 0) === 0);
    await p.sleep(700); await p.clickOn('#get-again a'); ok('unless you ask for it', await now(p, 1) === 1 && await p.js(`__site.at==='make'`));
    await p.close();
    const q = await page(1280, 800); await q.go('#make'); await q.until(`__site.at==='make'&&!document.getElementById('open')`, 15000); await q.sleep(600);
    ok('a link to that page downloads nothing by itself', await now(q, 0) === 0 && /Get the.app/.test(await text(q, '#get-title')));
    ok('this browser leaves the zip packed, and the page says so', await q.js(`/Year-in-Yap\\.zip/.test(document.querySelector('[data-pane=get] .how').innerText)`));
    await q.clickOn('#get-first a'); ok('its button does', await now(q, 1) === 1 && /Now open.it/.test(await text(q, '#get-title')) && await q.js(`document.activeElement.id==='get-title'`));
    await q.close();
    const m = await page(1280, 800); await m.go('#make'); await m.until(`__site.at==='make'&&!document.getElementById('open')`, 15000); await m.sleep(600);
    await m.clickOn('#back'); await m.sleep(250); await m.js(`document.getElementById('dive').click()`); await m.sleep(1200);
    ok('a click while the page still moves does nothing, rather than half of it', await now(m, 0) === 0 && await m.js(`__site.at===''`));
    await m.clickOn('#dive'); await m.until(`__site.at==='make'`, 15000); ok('and the next one does all of it', await now(m, 1) === 1); await m.close();
    const s = await page(1280, 800, SAFARI); await s.go('#make'); await s.until(`__site.at==='make'`, 15000);
    ok('Safari unpacks it, so there the step is shorter', await s.js(`(t=>!/zip/.test(t)&&/double-click Year in Yap/.test(t))(document.querySelector('[data-pane=get] .how').innerText.replace(/\\s+/g,' '))`)); await s.close();
  }
  { // the demo, by mouse, to its end and on to Make yours
    const p = await page(1440, 900); await p.go('#make'); await p.until(`__site.at==='make'&&!document.getElementById('open')`, 15000); await p.sleep(700);
    await p.clickOn(`[data-pane=${mine}] [data-demo]`); await p.until(`__site.at==='demo'`, 15000); await settled(p);
    ok('the demo is one click away', await p.js(`location.hash==='#demo' && document.getElementById('land').hidden`));
    ok('the story has the keyboard', await p.js(`document.activeElement.id==='frame'`));
    ok('it is on the first card', await story(p, 'Story.index===0'));
    await p.key('ArrowRight', 'ArrowRight', 39); await p.sleep(400);
    ok('arrow key turns the card', await story(p, 'Story.index===1'));
    ok('looking at the demo downloads nothing', await now(p, 0) === 0);
    await story(p, 'Story.go(Story.count-1)'); await p.sleep(2200);
    const r = await story(p, `(()=>{const r=document.querySelector('#c-yours .go').getBoundingClientRect();return [r.left+r.width/2,r.top+r.height/2]})()`);
    await p.click(...r); await p.until(`__site.at==='make'`, 15000); await settled(p);
    ok('the last card leads to Make yours', await p.js(`location.hash==='#make' && __site.step==='${mine}'`) && await now(p, gets) === gets);
    await p.js('history.back()'); await p.until(`__site.at==='demo'`); ok('Back returns to the demo');
    await p.js('history.back()'); await p.until(`__site.at==='make'`); await settled(p); ok('Back again returns to where you were');
    await p.js('history.forward()'); await p.until(`__site.at==='demo'`); ok('Forward works');
    await p.sleep(400); await p.key('Escape', 'Escape', 27); await p.until(`__site.at==='make'`); await settled(p); ok('Escape inside the story closes it');
    await p.clickOn('#back'); await p.until(`__site.at===''`); await settled(p);
    ok('Back leads to the front page, with the focus on its button', await p.js(`document.activeElement.id==='dive'`));
    await p.close();
  }
  if (!takesFiles) console.log('  -- skipped: everything about dropping files, because the page takes none yet');
  if (takesFiles) { // your own: dropped on the landing page, then contacts, all of it with the network off
    const p = await page(1440, 900); await p.go(); await p.until(`document.querySelector('#land .tap')&&!document.getElementById('open')`, 15000);
    let shown = null;
    await p.drop([lib + '/Messages'], 700, 400, async () => { await p.sleep(350); shown = await p.js(`!document.getElementById('let').hidden`); });
    ok('dragging over the page says Let go', shown);
    await p.until(`__site.step==='names'`); await p.sleep(900);
    ok('a Messages folder dropped on the landing page is taken', await p.js(`__site.at==='make'`));
    ok('it says what it got', /^Got chat\.db, \d+ [KM]B\. $/.test(await text(p, '.got')));
    await p.until('__site.offline'); await p.cmd('Network.emulateNetworkConditions', { offline: true, latency: 0, downloadThroughput: 0, uploadThroughput: 0 });
    ok('once loaded, the page cannot connect to anything', await p.js(`fetch('demo.html?again').then(()=>false,()=>true)`));
    const before = requests.length;
    await p.js(`window.seen=[];import('./engine.js').then(m=>{const s=m.default.start;m.default.start=(f,o)=>{const x={m:f.messages.map(x=>x.path),c:f.contacts.map(x=>x.path)};seen.push(x);Promise.all(['Attachments/00/pic.txt','chat.db','Attachments/../chat.db','Attachments/none'].map(f.open)).then(r=>x.o=r.map(y=>y&&y.name));return s.call(m.default,f,o)}})`);
    await p.drop([wrong]); await p.sleep(500);
    ok('a wrong second folder is refused in place', /Holiday/.test(await text(p, '.oops')) && await p.js(`__site.step==='names'`));
    await p.drop([lib + '/Application Support/AddressBook']); await p.until(`__site.step==='work'`);
    await p.until(`__site.step==='ready'`, 20000);
    const [seen] = await p.js('seen');
    ok('only chat.db and its companions are passed on, never Attachments', seen.m.includes('chat.db') && seen.m.every(x => /^chat\.db(-wal|-shm)?$/.test(x)));
    ok('contacts keep their folders, hidden picture folders too', seen.c.some(x => /^Sources\/.+\/AddressBook-v22\.abcddb$/.test(x)) && seen.c.some(x => x.includes('_SUPPORT/_EXTERNAL_DATA/')));
    ok('an engine can open a group picture, and nothing outside Attachments', JSON.stringify(seen.o) === '["pic.txt",null,null,null]');
    await p.sleep(1200); await p.clickOn('#play'); await p.until(`__site.at==='yours'`, 15000); await settled(p);
    ok('its page may not connect to anything', await p.js(`document.getElementById('own').contentWindow.fetch('/imessage-wrapped/x').then(()=>false,()=>true)`));
    ok('your story plays', await story(p, 'Story.count>5 && Story.index===0'));
    ok('nothing was fetched while offline', requests.length === before);
    await p.js(`window.saved=null;URL.createObjectURL=(o=>b=>{saved=b.type+' '+b.size;return o(b)})(URL.createObjectURL);HTMLAnchorElement.prototype.click=function(){window.name2=this.download}`);
    await p.clickOn('#act'); ok('it can be saved', await p.js(`/^text.html \\d{5,}/.test(saved) && name2==='my-imessage-wrapped.html'`));
    ok('nothing is stored', await p.js(`(async()=>localStorage.length+sessionStorage.length+document.cookie.length+(await indexedDB.databases()).length+(await caches.keys()).length===0)()`));
    await p.close();
  }
  if (takesFiles) { // what goes wrong
    const p = await page(1280, 800); await p.go('#make'); await p.sleep(500);
    for (const [what, dir, want] of [['another folder', wrong, /Not that one/], ['a file that is no database', fake, /Not that one/], ['an empty file', zero, /Nothing in there/], ['contacts first', lib + '/Application Support/AddressBook', /Contacts come second/]]) {
      await p.drop([dir]); await p.until(`__site.step==='oops'`); await settled(p);
      ok(what + ': friendly page', want.test(await p.js(`document.getElementById('oops-title').getAttribute('aria-label')`)));
      await p.sleep(500); await p.clickOn('#retry'); await p.until(`__site.step==='drop'`); await p.sleep(200);
    }
    await p.drop([lib + '/Messages/chat.db']); await p.until(`__site.step==='names'`); await settled(p); ok('chat.db alone is enough');
    await p.sleep(400); await p.clickOn('#skip'); await p.until(`__site.step==='work'`); await settled(p); ok('contacts can be skipped');
    await p.sleep(300); await p.clickOn('#stop'); await p.until(`__site.step==='drop'`); await p.sleep(3500);
    ok('Stop really stops it', await p.js(`__site.step==='drop'`));
    fs.writeFileSync(tmp + '/people.vcf', 'BEGIN:VCARD\nEND:VCARD\n'); await p.drop([lib + '/Messages', tmp + '/people.vcf']); await p.until(`__site.step==='work'`); await settled(p); ok('both at once goes straight to work, exported contacts too');
    await p.sleep(300); await p.clickOn('#stop'); await p.until(`__site.step==='drop'`); await p.sleep(300);
    await p.drop([lib]); await p.until(`__site.step==='names' || __site.step==='work'`); ok('the whole Library folder works too');
    await p.close();
  }
  { // a link to the demo that somebody shared: there is nothing to go back to, so every way out leads to the front page
    for (const [name, size, out] of [['Close beside the story', [1440, 900], p => p.clickOn('#leave')], ['Escape', [1440, 900], p => p.key('Escape', 'Escape', 27)],
      ['Close in the story, on a phone', [390, 844, IPHONE], p => story(p, `document.querySelector('#hud .host:last-child').click()`)]]) {
      const p = await page(...size); await p.go('#demo'); await p.until(`__site.at==='demo'`, 15000); await p.sleep(400);
      await out(p); await p.until(`__site.at===''`); await settled(p); ok(name + ' leads from a shared demo to the front page', await p.js(`!location.hash && document.activeElement.id==='dive'`)); await p.close();
    }
  }
  { // keyboard only
    const p = await page(1280, 800); await p.go(); await p.sleep(300); await p.key('Tab', 'Tab', 9); await p.until(`!document.getElementById('open')`); ok('a key skips the opening');
    await p.js(`document.getElementById('dive').focus()`); await p.key('Enter', 'Enter', 13); await p.until(`__site.at==='make'`, 15000); await settled(p); ok('Enter dives in', await now(p, gets) === gets);
    const order = []; for (let i = 0; i < 6; i++) { await p.key('Tab', 'Tab', 9); order.push(await p.js(`(document.activeElement.innerText||document.activeElement.id).trim().replace(/\\s+/g,' ')`)); }
    ok('Tab goes through: ' + order.slice(0, 4).join(' | '), takesFiles ? order.join().includes('Choose chat.db') : /download it again,Play the demo,What it reads/.test(order.join()));
    await p.key('Escape', 'Escape', 27); await p.until(`__site.at===''`); await settled(p); ok('Escape leaves Make yours');
    await p.close();
  }
  { // less motion
    const p = await page(1280, 800, { reduced: true }); await p.go(); await p.sleep(400);
    ok('no opening', await p.js(`!document.getElementById('open')`)); ok('nothing moves', await p.js(`document.getAnimations().length===0`));
    await p.clickOn('#dive'); await p.until(`__site.at==='make'`); ok('straight to the page', await now(p, gets) === gets && await p.js(`document.getAnimations().length===0`));
    await p.clickOn(`[data-pane=${mine}] [data-demo]`); await p.until(`__site.at==='demo'`, 15000); ok('and to the demo', await story(p, 'Story.still')); await p.close();
  }
  { // phone
    const p = await page(390, 844, IPHONE); await p.go(); await p.until(`document.querySelector('#land .tap')&&!document.getElementById('open')`, 15000);
    ok('a phone is offered the demo, not the app', /Demo first/.test(await text(p, '#land .receipt')) && await p.js(`/demo\\.html$/.test(document.getElementById('dive').href)`));
    await p.clickOn('#dive'); await p.until(`__site.at==='demo'`, 15000); await settled(p); await story(p, 'Story.go(Story.count-1)'); await p.sleep(2200);
    const go = await story(p, `(()=>{const r=document.querySelector('#c-yours .go').getBoundingClientRect();return [r.left+r.width/2,r.top+r.height/2]})()`);
    await p.click(...go); await p.until(`__site.at==='make'`, 15000); await settled(p);
    ok('a phone is told it needs a Mac', await p.js(`__site.step==='phone' && /iPhone/.test(document.getElementById('why').textContent)`));
    await p.sleep(1500); await p.clickOn('#copylink'); await p.sleep(200); ok('the link can be copied', /Copied|imessage-wrapped/.test(await text(p, '#copylink')));
    await p.clickOn('[data-pane=phone] [data-demo]'); await p.until(`__site.at==='demo'`, 15000); await settled(p); ok('and the demo plays');
    ok('the story has its own way out', await story(p, `getComputedStyle(document.querySelector('#hud .host')).display!=='none'`));
    const r = await story(p, `(()=>{const r=document.querySelector('#hud .host:last-child').getBoundingClientRect();return [r.left+r.width/2,r.top+r.height/2]})()`);
    await p.click(...r); await p.until(`__site.at==='make'`); ok('which goes back'); ok('a phone never gets the app', await now(p, 0) === 0); await p.close();
  }
  { // nothing sticks out, at any size
    for (const [w, h, o] of [[390, 844, IPHONE], [390, 664, IPHONE], [320, 568, IPHONE], [768, 1024, {}], [844, 390, IPHONE], [1024, 640, {}], [1440, 900, {}], [1920, 1080, {}]]) {
      const p = await page(w, h, { ...o, reduced: true }); await p.go(); await p.until(`document.querySelector('#land .tap')&&!document.getElementById('open')`, 15000); await p.sleep(300);
      const bad = () => p.js(`[...document.querySelectorAll('.b,.sub,.send,.receipt,.pill,.mark,h2,li,.btn,.catch,.lead,.alt')].filter(e=>e.offsetWidth&&!e.closest('[hidden]')).map(e=>{const r=e.getBoundingClientRect(),s=e.closest('.screen');return [e.textContent.trim().slice(0,24),r.left<-1||r.right>innerWidth+1||(s.id==='land'&&(r.top<-1||r.bottom>innerHeight+1))]}).filter(x=>x[1]).map(x=>x[0])`);
      const out = await bad(), hits = await p.js(`(()=>{const q=s=>document.querySelector('#land '+s).getBoundingClientRect(),o=(a,b)=>a.left<b.right-1&&b.left<a.right-1&&a.top<b.bottom-1&&b.top<a.bottom-1,w=[...document.querySelectorAll('#land .b')].map(x=>x.getBoundingClientRect()),f=['.sub','.send','.receipt','.mark'];return f.filter(s=>w.some(x=>o(x,q(s)))).concat(o(q('.sub'),q('.send'))?['sub/send']:[])})()`);
      assert.deepEqual([out, hits], [[], []], `${w}x${h} landing`);
      for (const s of w > 500 && h > 500 ? [mine, 'names', 'work', 'ready', 'oops'] : ['phone']) { await p.js(`document.getElementById('land').hidden=true;document.getElementById('make').hidden=false;__site.explain('blocked');__site.setStep('${s}')`); await p.sleep(60); assert.deepEqual(await bad(), [], `${w}x${h} ${s}`); }
      ok(`${w}x${h} fits`); await p.close();
    }
  }
  const outside = [...urls].filter(u => !/^GET (http:\/\/127\.0\.0\.1:\d+\/imessage-wrapped\/|data:|blob:|about:)/.test(u) && u !== 'GET ' + elsewhere);
  assert.deepEqual(outside, []); ok(`${urls.size} addresses, all GET, all the page's own, apart from the app on GitHub`);
  for (let i = errors.length; i--;) if (/imessage-wrapped\/x|again|connect-src/.test(errors[i])) errors.splice(i, 1);      // the refused connection above
  assert.ok(!requests.some(r => !r.startsWith('GET ')));
  fs.rmSync(tmp, { recursive: true }); console.log(n + ' checks passed');
};
