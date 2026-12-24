'use strict';
// The app around the engine: one button, macOS's own questions, then the story. The counting and the story are the
// project's own Python code (engine/); this file only starts it, hands it the files and shows what it says.
const $ = id => document.getElementById(id);
const mac = (ask, more) => window.webkit.messageHandlers.mac.postMessage({ask, ...more});
const app = window.app = {screen: 'home', stories: {}, log: []};       // the self test looks here
const wait = ms => new Promise(r => setTimeout(r, ms));
const still = matchMedia('(prefers-reduced-motion: reduce)').matches;
const THIS_MAC = mac('hello');

/* ---------------------------------------------------------------- the engine */
let worker, hear = {};
const answers = {};
const answer = type => new Promise(ok => { answers[type] = ok; });

async function loadEngine() {
  const {zone} = await THIS_MAC, get = async (name, how) => (await fetch(name))[how]();
  const manifest = await get('engine/manifest.json', 'json');
  const assets = Object.fromEntries(await Promise.all(Object.keys(manifest.assets).map(async n => [n, await get('engine/' + n, 'arrayBuffer')])));
  // A worker made from a blob: address gets this page's policy, so it cannot connect either
  const text = name => { const t = new TextDecoder().decode(assets[name]); delete assets[name]; return t; };
  const blob = code => URL.createObjectURL(new Blob([code], {type: 'text/javascript'}));
  const code = text('worker.js').replace(/(from ')\.\/([\w.]+)(')/g, (_, a, name, b) => a + blob(text(name)) + b);
  worker = new Worker(blob(await get('files.js', 'text') + code), {type: 'module'});
  const failed = new Promise((_, no) => { worker.onerror = e => no(new Error('engine: ' + (e.message || 'did not start'))); });
  worker.onmessage = ({data}) => { app.last = data.type; hear[data.type]?.(data); answers[data.type]?.(data); };
  hear.log = d => { app.log.push(d.line); };
  const awake = answer('awake'), ready = answer('ready');
  await Promise.race([awake, failed]);
  worker.postMessage({type: 'start', assets, manifest, zone: zone || Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC'}, Object.values(assets));
  await Promise.race([ready, failed]);
}
const lacks = !(window.CSS && CSS.supports('container-type', 'size') && 'OffscreenCanvas' in window && window.WebAssembly);
const tooOld = THIS_MAC.then(({os}) => os[0] < 13 ? 'old' : lacks ? 'update' : null);
const engine = lacks ? null : loadEngine();
engine?.catch(() => {});                                                // said when it is needed

/* ---------------------------------------------------------------- screens */
async function show(screen, from) {
  if (screen === app.screen) return;
  const colour = {home: '#FF5A3C', work: '#6B2BFF', oops: '#FFC21A', player: '#2B4BFF'}[screen], wipe = $('wipe');
  const r = from?.getBoundingClientRect(), x = r?.width ? r.x + r.width / 2 : innerWidth / 2, y = r?.width ? r.y + r.height / 2 : innerHeight / 2;
  if (!still) {
    wipe.style.background = colour; wipe.style.visibility = 'visible';
    const grow = wipe.animate([{transform: `translate(${x}px,${y}px) scale(0)`}, {transform: `translate(${x}px,${y}px) scale(${Math.hypot(innerWidth, innerHeight) / 45})`}], {duration: 520, easing: 'cubic-bezier(.6,.02,.3,1)', fill: 'forwards'});
    await Promise.race([grow.finished, wait(800)]);
  }
  for (const id of ['home', 'work', 'oops', 'player']) $(id).hidden = id !== screen;
  app.screen = document.body.dataset.screen = screen;
  wipe.style.visibility = 'hidden';
  const words = $(screen).querySelector('.words');
  if (words) arrive(words);
  if (screen !== 'player') $(screen).querySelector('h2')?.focus({preventScroll: true});
}
function arrive(words) {
  if (still) return;
  const pop = (el, delay) => el.animate([{transform: 'scale(0)', opacity: 0}, {opacity: 1, offset: .2}, {transform: 'none', opacity: 1}], {delay, duration: 420, easing: 'cubic-bezier(.3,1.5,.5,1)', fill: 'backwards'});
  const list = [...words.querySelectorAll('.b')], end = list.length * 150;
  list.forEach((b, i) => pop(b, i * 150));
  const foot = words.nextElementSibling;
  pop(foot.querySelector('.send'), end + 60);
  foot.querySelectorAll('.sub,.receipt,.how').forEach(el => el.animate([{opacity: 0, transform: 'translateY(16px)'}, {opacity: 1, transform: 'none'}], {delay: end + 120, duration: 400, fill: 'backwards'}));
}

const TICK = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4.500 12.500l5 5 10-11"/></svg>', DOTS = '<span class="dots" aria-hidden="true"><i></i><i></i><i></i></span>';
const STEPS = ['Ask', 'Count', 'Draw'];
function working(step, title, note = '', count = '') {
  $('thread').innerHTML = STEPS.map((name, i) => i < step ? `<li>${TICK}${name}</li>` : i === step ? `<li class="now">${name}${DOTS}</li>` : `<li class="next">${name}</li>`).join('');
  $('now').textContent = $('live').textContent = title; $('note').textContent = note; $('count').textContent = count;
}
const messages = n => n.toLocaleString('en-US') + (n === 1 ? ' message' : ' messages');
const size = n => n >= 1e9 ? (n / 1e9).toFixed(1) + ' GB' : Math.max(1, Math.round(n / 1e6)) + ' MB';

/* ---------------------------------------------------------------- the one button */
let busy = false, names = null;
async function start(from) {
  if (busy) return;
  busy = true;
  try {
    if (await tooOld) return await explain(await tooOld, from);
    working(0, 'Your Mac is asking.', 'Contacts are for the names. If you say no, people show up as “Unsaved”.');
    await show('work', from);
    names ??= await mac('contacts');
    $('note').textContent = 'Now your messages.';                           // the question for them is Card.swift
    await tell(await mac('messages', {anew: true}));
  } catch (e) { await explain('broken', null, e); }
  finally { busy = false; }
}
async function tell({state, files, detail}) {
  if (state === 'ok') return count(files);
  if (state === 'cancelled') { $('homenote').textContent = $('live').textContent = 'No texts were read. Whenever you’re ready.'; return show('home'); }
  await explain(state, null, detail);
  if (state !== 'refused') return;
  // Goes on by itself as soon as chat.db can be read
  app.waiting = true;
  if (!await mac('wait')) return;
  app.waiting = false;
  working(0, 'Your Mac said yes.');
  await show('work');
  return tell(await mac('messages'));
}

// The engine can hold 4 GB and never gives any back. Near that, whatever goes wrong is because of it, in odd words
const full = d => /memory/i.test(d.error) || app.loaded?.heap > 2500;
async function count(files, tries = 0) {
  working(1, 'Counting your messages.', 'Everything happens on this Mac.');
  await show('work');
  await engine;
  hear.reading = d => { $('count').textContent = size(d.bytes) + ' read'; };
  const {now} = await THIS_MAC, done = Promise.race([answer('loaded'), answer('failed')]);
  worker.postMessage({type: 'run', files, book: names, now});
  const d = app.loaded = await done;
  if (d.type === 'failed') {
    // Messages wrote to its files at the wrong moment: take them again
    if ((d.fileProblem || /different moments|half copied/.test(d.error)) && tries < 3) {
      const again = await mac('messages');
      return again.state === 'ok' ? count(again.files, tries + 1) : tell(again);
    }
    return explain(d.fileProblem ? 'changing' : /is empty/.test(d.error) ? 'missing' : /no conversations/.test(d.error) ? 'nobody' : full(d) ? 'limit' : 'broken', null, d.error);
  }
  names = names.length ? names : null;                                    // a no can become a yes next time
  hear.reading = null;
  working(2, 'Drawing your story.', 'Everything happens on this Mac.', messages(d.total));
  const today = now ? new Date(now) : new Date(), y = today.getFullYear(), of = n => d.years[n] || 0;
  // "This year" is what people want, except in January, when it has barely begun
  const first = today.getMonth() === 0 && of(y - 1) > of(y) || !of(y) && of(y - 1) ? y - 1 : of(y) ? y : 'all';
  $('years').replaceChildren(...[y, y - 1, 'all'].filter(n => n === 'all' || of(n)).map(n => {
    const b = document.createElement('button');
    b.type = 'button'; b.textContent = n === 'all' ? 'All time' : n; b.dataset.year = n; b.onclick = () => play(n);
    return b;
  }));
  app.stories = {};
  return play(first);
}

/* ---------------------------------------------------------------- the story */
let drawing = false, shut = [];                                         // shut: group photos macOS did not let the app open
hear.need = async ({paths}) => {
  const {files, closed} = await mac('attachments', {paths}).catch(() => ({files: [], closed: []}));
  shut = closed;
  worker.postMessage({type: 'files', files});
};
/** before: the same story without the group photos. If the new one does not work out, that one simply stays. */
async function play(year, before) {
  if (drawing || !before && app.year === year && app.screen === 'player') return;
  drawing = true;
  try {
    if (!app.stories[year]) {
      $('drawing').hidden = false;
      shut = [];
      const done = Promise.race([answer('story'), answer('failed')]);
      worker.postMessage({type: 'story', year: year === 'all' ? undefined : year, photos: true});
      const d = await done;
      if (d.type === 'failed') {
        if (before) { app.stories[year] = before; return; }
        return await explain(full(d) ? 'limit' : 'broken', null, d.error);
      }
      app.stories[year] = {...d, closed: shut};
    }
    app.year = year;
    for (const b of $('years').children) b.setAttribute('aria-pressed', b.dataset.year === String(year));
    const frame = $('story'), loaded = new Promise(r => { frame.onload = r; });
    frame.srcdoc = app.stories[year].html;
    await Promise.race([loaded, wait(5000)]);
    $('drawing').hidden = true;
    offerPhotos();
    await show('player');
    $('live').textContent = 'Your story is ready';
    frame.focus();
  } finally { drawing = false; $('drawing').hidden = true; }
}

/* ---------------------------------------------------------------- group photos, when macOS kept them closed */
const ADD = '+ Add group photos', button = $('photos');
let noThanks = false;
function offerPhotos() {
  button.hidden = noThanks || !app.stories[app.year]?.closed.length;
  button.textContent = ADD; button.disabled = false;
}
button.onclick = async () => {
  if (drawing) return;                                                    // by keyboard: the dots cover the button
  const year = app.year, before = app.stories[year], story = $('story').contentWindow;
  button.disabled = true;
  story.postMessage('wait', '*');                                         // nobody sees it under the question
  const answer = await mac('photos', {paths: before.closed}).catch(() => 'cancelled');
  if (answer !== 'ok') story.postMessage('go on', '*');
  if (answer === 'wrong') { button.textContent = $('live').textContent = 'Not that folder. Try again'; button.disabled = false; return; }
  noThanks = true;                                                        // asked and answered, whatever the answer was
  if (answer === 'ok') {
    for (const y in app.stories) if (app.stories[y].closed.length) delete app.stories[y];     // the other years get theirs when they are next opened
    await play(year, before);
    story.postMessage('go on', '*');                                      // if it could not be made again, the old one is still there
  } else if (answer !== 'cancelled') {
    button.textContent = $('live').textContent = answer === 'missing' ? 'Those photos are not on this Mac' : 'macOS kept them closed';
    await wait(5000);
  }
  offerPhotos();
};

/* ---------------------------------------------------------------- when something is in the way */
const again = ['Try again', '', b => start(b)], quit = ['Quit', '', () => mac('quit')];
const settings = hint => ['Open Settings', hint, () => mac('settings')];
function reason(why, os) {
  const newer = os[0] > 27 || os[0] === 27 && os[1] >= 3;
  return {
    refused: newer ? [['Your Mac wants', 'it by hand.'], 'macOS did not accept that click for Messages. In Privacy & Security:', settings('Once it is open again, it carries on by itself.'),
        ['Click Full Disk Access, then the + button', 'Choose Year in Yap and click Add', 'Click Bypass System Protections', 'Three warnings: click OK on each. Scroll down for the third',
          'Click Turn On Full Disk Access, type your password, click Modify Settings', 'Quit Year in Yap and open it again']]
      : [['Your Mac wants', 'it by hand.'], 'macOS did not accept that click for Messages. In the list that opens:', settings('This window carries on by itself.'),
        ['Switch on Year in Yap', 'Not in the list? Add it with the + button', 'If it asks to quit and reopen, say yes']],
    wrong: [['Not that', 'folder.'], 'It has to be the Messages folder of this Mac. It is already chosen when we ask, so just click Allow.', again],
    missing: [['Nothing', 'in there.'], 'This Mac has no saved messages. Open Messages, sign in, turn on Messages in iCloud, and come back once your texts show up.', again],
    nobody: [['Nobody', 'in there yet.'], 'This Mac has messages, but no conversations with people, only things like codes and notifications. Text somebody and come back.', again],
    changing: [['Messages', 'was typing.'], 'The Messages app kept saving while this was reading. Quit Messages, then try again.', again],
    // the page itself was stopped, most likely by macOS: other apps matter here
    memory: [['That’s a lot', 'of texts.'], 'The counting was stopped, most likely because this Mac ran out of memory. Close some other apps, then try again.', again],
    // the engine's own 4 GB are full: other apps do not matter. Once it has counted everything, an empty engine may manage one year.
    limit: app.loaded?.type === 'loaded' ? [['That’s a lot', 'of texts.'], 'That was more than this app can hold at once, and closing other apps does not change that. Start over and pick just one year.', ['Start over', '', () => location.replace('index.html')]]
      : [['That’s a lot', 'of texts.'], 'Your history is bigger than this app can hold at once. Closing other apps does not change that, and trying again does not either.', quit],
    leftover: [['One copy', 'is left.'], 'This app reads from a copy that it deletes at once. This time your Mac did not let it, so it stopped. Drag the copy to the Trash and empty it.', ['Show it', '', b => { mac('show'); b.textContent = 'Try again'; b.onclick = () => start(b); }]],
    old: [['This needs', 'macOS 13.'], `This Mac has macOS ${os.join('.')}, and that is too old for the story. Update it in System Preferences > Software Update, or use a newer Mac.`, quit],
    update: [['Your Mac needs', 'an update.'], `The story uses parts that this macOS ${os.join('.')} does not have yet. Install the newest update in System Settings > General > Software Update.`, quit],
    broken: [['Something', 'broke.'], 'That was us, not you. Your messages are untouched. Try once more.', again],
  }[why] || reason('broken', os);
}
async function explain(why, from, detail) {
  app.reason = why; app.detail = String(detail?.message || detail || '');
  const [title, text, [label, hint, act], steps = []] = reason(why, (await THIS_MAC).os);
  $('title').setAttribute('aria-label', title.join(' '));
  $('title').replaceChildren(...title.map((t, i) => { const w = document.createElement('span'), b = document.createElement('span'); w.className = 'w'; w.setAttribute('aria-hidden', 'true'); b.className = 'b' + (i === title.length - 1 ? ' tail' : ''); b.textContent = t; w.append(b); return w; }));
  $('text').textContent = text; $('hint').textContent = hint; $('fix').textContent = label; $('fix').onclick = () => act($('fix'));
  $('how').replaceChildren(...steps.map(s => { const li = document.createElement('li'); li.textContent = s; return li; }));
  $('live').textContent = title.join(' ') + ' ' + text;
  await show('oops', from);
}

/* ---------------------------------------------------------------- begin */
$('go').onclick = e => start(e.currentTarget);
addEventListener('contextmenu', e => e.preventDefault());
arrive(document.querySelector('#home .words'));
tooOld.then(async why => {
  if (why || location.search === '?memory') return explain(why || 'memory');
  if (await mac('resume')) start();                                       // the app was opened again after the permission was given
});
