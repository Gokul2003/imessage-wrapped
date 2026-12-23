// node shoot.mjs test.mjs <fake Mac folder>   Behaviour of the whole page, with real drops from an invented Mac.
import fs from 'node:fs'; import path from 'node:path'; import os from 'node:os'; import assert from 'node:assert/strict';
const IPHONE = { ua: 'Mozilla/5.0 (iPhone; CPU iPhone OS 19_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/19.1 Mobile/15E148 Safari/604.1', platform: 'iPhone' };
export default async ({ page, requests, errors, hooks, base, send, args }) => {
  const mac = path.resolve(args[0]), tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'landing-test-')), lib = mac + '/Library';
  const wrong = tmp + '/Holiday'; fs.mkdirSync(wrong); fs.writeFileSync(wrong + '/a.txt', 'x');
  const fake = tmp + '/fake'; fs.mkdirSync(fake); fs.writeFileSync(fake + '/chat.db', 'this is not a database');
  const zero = tmp + '/zero'; fs.mkdirSync(zero); fs.writeFileSync(zero + '/chat.db', '');
  const urls = new Set(); hooks.push(d => { if (d.method === 'Network.requestWillBeSent') urls.add(d.params.request.method + ' ' + d.params.request.url); });
  let n = 0; const ok = (what, v = true) => { assert.ok(v, what); n++; console.log('  ok', what); };
  const text = (p, sel) => p.js(`document.querySelector(${JSON.stringify(sel)}).textContent`);
  const story = (p, e) => p.js(`(({Story,document})=>(${e}))(document.querySelector('#player iframe.on').contentWindow)`);
  const settled = p => p.until(`!document.getElementById('fx').classList.contains('on')`);

  { // the demo, by mouse, to its end and on to Make yours
    const p = await page(1440, 900); await p.go(); await p.until(`document.querySelector('#land .tap')&&!document.getElementById('open')`, 15000);
    await p.clickOn('#dive'); await p.until(`__site.at==='demo'`, 15000); await settled(p);
    ok('Dive in opens the demo', await p.js(`location.hash==='#demo' && document.getElementById('land').hidden`));
    ok('the story has the keyboard', await p.js(`document.activeElement.id==='frame'`));
    ok('it is on the first card', await story(p, 'Story.index===0'));
    await p.key('ArrowRight', 'ArrowRight', 39); await p.sleep(400);
    ok('arrow key turns the card', await story(p, 'Story.index===1'));
    await story(p, 'Story.go(Story.count-1)'); await p.sleep(2200);
    const r = await story(p, `(()=>{const r=document.querySelector('#c-yours .go').getBoundingClientRect();return [r.left+r.width/2,r.top+r.height/2]})()`);
    await p.click(...r); await p.until(`__site.at==='make'`, 15000); await settled(p);
    ok('the last card leads to Make yours', await p.js(`location.hash==='#make' && __site.step==='drop'`));
    await p.js('history.back()'); await p.until(`__site.at==='demo'`); ok('Back returns to the demo');
    await p.js('history.back()'); await p.until(`__site.at===''`); await settled(p); ok('Back again returns to the landing page');
    await p.js('history.forward()'); await p.until(`__site.at==='demo'`); ok('Forward works');
    await p.sleep(400); await p.key('Escape', 'Escape', 27); await p.until(`__site.at===''`); await settled(p); ok('Escape inside the story closes it');
    ok('focus is back on the button', await p.js(`document.activeElement.id==='dive'`));
    await p.close();
  }
  /* engine.js is a stand-in for now, so the page takes no files. These parts wait until it does. */
  const probe = await page(1280, 800); await probe.go(); const takesFiles = await probe.js(`import('./engine.js').then(m=>!m.default.fake)`); await probe.close();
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
  { // keyboard only
    const p = await page(1280, 800); await p.go(); await p.sleep(300); await p.key('Tab', 'Tab', 9); await p.until(`!document.getElementById('open')`); ok('a key skips the opening');
    await p.js(`document.getElementById('dive').focus()`); await p.key('Enter', 'Enter', 13); await p.until(`__site.at==='demo'`, 15000); await settled(p); ok('Enter dives in');
    await p.js(`document.getElementById('act').focus()`); await p.key('Enter', 'Enter', 13); await p.until(`__site.at==='make'`, 15000); await settled(p);
    const order = []; for (let i = 0; i < 6; i++) { await p.key('Tab', 'Tab', 9); order.push(await p.js(`(document.activeElement.innerText||document.activeElement.id).trim().replace(/\\s+/g,' ')`)); }
    ok('Tab goes through: ' + order.slice(0, 4).join(' | '), order.join().includes('Copy') && (!takesFiles || order.join().includes('Choose chat.db')));
    await p.key('Escape', 'Escape', 27); await p.until(`__site.at==='demo'`); ok('Escape leaves Make yours');
    await p.close();
  }
  { // less motion
    const p = await page(1280, 800, { reduced: true }); await p.go(); await p.sleep(400);
    ok('no opening', await p.js(`!document.getElementById('open')`)); ok('nothing moves', await p.js(`document.getAnimations().length===0`));
    await p.clickOn('#dive'); await p.until(`__site.at==='demo'`); ok('straight to the demo', await story(p, 'Story.still')); await p.close();
  }
  { // phone
    const p = await page(390, 844, IPHONE); await p.go(); await p.until(`document.querySelector('#land .tap')&&!document.getElementById('open')`, 15000);
    await p.clickOn('#dive'); await p.until(`__site.at==='demo'`, 15000); await settled(p); await story(p, 'Story.go(Story.count-1)'); await p.sleep(2200);
    const go = await story(p, `(()=>{const r=document.querySelector('#c-yours .go').getBoundingClientRect();return [r.left+r.width/2,r.top+r.height/2]})()`);
    await p.click(...go); await p.until(`__site.at==='make'`, 15000); await settled(p);
    ok('a phone is told it needs a Mac', await p.js(`__site.step==='phone' && /iPhone/.test(document.getElementById('why').textContent)`));
    await p.sleep(1500); await p.clickOn('#copylink'); await p.sleep(200); ok('the link can be copied', /Copied|imessage-wrapped/.test(await text(p, '#copylink')));
    await p.clickOn('[data-demo]'); await p.until(`__site.at==='demo'`, 15000); await settled(p); ok('and the demo plays');
    ok('the story has its own way out', await story(p, `getComputedStyle(document.querySelector('#hud .host')).display!=='none'`));
    const r = await story(p, `(()=>{const r=document.querySelector('#hud .host:last-child').getBoundingClientRect();return [r.left+r.width/2,r.top+r.height/2]})()`);
    await p.click(...r); await p.until(`__site.at==='make'`); ok('which goes back'); await p.close();
  }
  { // nothing sticks out, at any size
    for (const [w, h, o] of [[390, 844, IPHONE], [390, 664, IPHONE], [320, 568, IPHONE], [768, 1024, {}], [844, 390, IPHONE], [1024, 640, {}], [1440, 900, {}], [1920, 1080, {}]]) {
      const p = await page(w, h, { ...o, reduced: true }); await p.go(); await p.until(`document.querySelector('#land .tap')&&!document.getElementById('open')`, 15000); await p.sleep(300);
      const bad = () => p.js(`[...document.querySelectorAll('.b,.sub,.send,.receipt,.pill,.mark,h2,li,.btn,.catch,.lead,.alt')].filter(e=>e.offsetWidth&&!e.closest('[hidden]')).map(e=>{const r=e.getBoundingClientRect(),s=e.closest('.screen');return [e.textContent.trim().slice(0,24),r.left<-1||r.right>innerWidth+1||(s.id==='land'&&(r.top<-1||r.bottom>innerHeight+1))]}).filter(x=>x[1]).map(x=>x[0])`);
      const out = await bad(), hits = await p.js(`(()=>{const q=s=>document.querySelector('#land '+s).getBoundingClientRect(),o=(a,b)=>a.left<b.right-1&&b.left<a.right-1&&a.top<b.bottom-1&&b.top<a.bottom-1,w=[...document.querySelectorAll('#land .b')].map(x=>x.getBoundingClientRect()),f=['.sub','.send','.receipt','.mark'];return f.filter(s=>w.some(x=>o(x,q(s)))).concat(o(q('.sub'),q('.send'))?['sub/send']:[])})()`);
      assert.deepEqual([out, hits], [[], []], `${w}x${h} landing`);
      for (const s of w > 500 && h > 500 ? ['drop', 'names', 'work', 'ready', 'oops'] : ['phone']) { await p.js(`document.getElementById('land').hidden=true;document.getElementById('make').hidden=false;__site.explain('blocked');__site.setStep('${s}')`); await p.sleep(60); assert.deepEqual(await bad(), [], `${w}x${h} ${s}`); }
      ok(`${w}x${h} fits`); await p.close();
    }
  }
  const outside = [...urls].filter(u => !/^GET (http:\/\/127\.0\.0\.1:\d+\/imessage-wrapped\/|data:|blob:|about:)/.test(u));
  assert.deepEqual(outside, []); ok(`${urls.size} requests, all GET, all to the page's own address`);
  for (let i = errors.length; i--;) if (/imessage-wrapped\/x|again|connect-src/.test(errors[i])) errors.splice(i, 1);      // the refused connection above
  assert.ok(!requests.some(r => !r.startsWith('GET ')));
  fs.rmSync(tmp, { recursive: true }); console.log(n + ' checks passed');
};
