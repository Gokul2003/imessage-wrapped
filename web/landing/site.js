import engine from './engine.js';

const $ = id => document.getElementById(id), root = document.documentElement;
const land = $('land'), make = $('make'), player = $('player'), fx = $('fx'), opening = $('open'), live = $('live');
const C = { cobalt: '#2B4BFF', coral: '#FF5A3C', lime: '#D4FF3A', pink: '#FF9BD2', violet: '#6B2BFF', teal: '#00C2A8', sun: '#FFC21A', ink: '#0E0E10', cream: '#FFF3E0' };
const reduce = matchMedia('(prefers-reduced-motion: reduce)'), still = () => reduce.matches;
const SPRING = 'cubic-bezier(.3,1.5,.5,1)', OUT = 'cubic-bezier(.2,.9,.25,1)';
const wait = ms => new Promise(r => setTimeout(r, ms));
const frames = n => new Promise(r => { const f = () => n-- > 0 ? requestAnimationFrame(f) : r(); f(); });
const centre = r => ({ x: r.left + r.width / 2 - innerWidth / 2, y: r.top + r.height / 2 - innerHeight / 2 });
const theme = c => { $('theme').content = c; };

/* ---------------------------------------------------------------- what are we on? */
const ua = navigator.userAgent, touchMac = /Mac/.test(navigator.platform) && navigator.maxTouchPoints > 1;
const device = /iPhone|iPod/.test(ua) ? 'iPhone' : /iPad/.test(ua) || touchMac ? 'iPad' : /Android/.test(ua) ? 'phone'
  : /Mac/.test(navigator.platform) ? 'Mac' : /Win/.test(navigator.platform) ? 'Windows PC' : 'computer';
const oldBrowser = () => typeof WebAssembly !== 'object' || typeof Worker !== 'function' || typeof DataTransferItem === 'undefined'
  || !DataTransferItem.prototype.webkitGetAsEntry || !CSS.supports('container-type', 'size') || !!engine.check?.();

/* Until this page can make the story itself (engine.js), a Mac gets the app and the page takes no files */
const inPage = !engine.fake, APP = 'Year-in-Yap.zip';      /* vercel.json says where that file really is */
const first = () => device !== 'Mac' ? 'phone' : !inPage ? 'get' : oldBrowser() ? 'oops' : 'drop';

/* ---------------------------------------------------------------- big words */
function fit() {
  for (const el of document.querySelectorAll('.words')) {
    const pane = el.closest('.screen,[data-pane]'); if (!el.offsetWidth) continue;
    el.style.setProperty('--k', 1);
    /* other systems have wider heavy type than a Mac: shrink the words until they fit */
    const limit = pane.getBoundingClientRect().right - 14, box = el.getBoundingClientRect();
    const right = Math.max(...[...el.querySelectorAll('.w')].map(w => w.offsetLeft + w.offsetWidth)) + (el.offsetParent ? el.offsetParent.getBoundingClientRect().left : 0);
    if (right > limit) el.style.setProperty('--k', ((limit - box.left) / (right - box.left) * .985).toFixed(4));
  }
}
addEventListener('resize', fit);

/* tap a word and it gets a reaction */
const REACTIONS = [['!!', C.lime], ['HA', C.pink], ['heart', C.sun], ['?', C.lime]];
const HEART = '<svg viewBox="0 0 24 24"><path d="M12 21C5 15.500 2 12 2 8a5.300 5.300 0 0 1 10-2.600A5.300 5.300 0 0 1 22 8c0 4-3 7.500-10 13z"/></svg>';
function react(word, k = (+(word.dataset.k ?? -1) + 1) % REACTIONS.length) {
  word.dataset.k = k; word.querySelector('.tap')?.remove();
  const [sign, colour] = REACTIONS[k], t = document.createElement('span');
  t.className = 'tap'; t.style.background = colour;
  if (sign === 'heart') t.innerHTML = HEART; else t.textContent = sign;
  word.querySelector('.b').append(t);
  if (!still()) t.animate([{ transform: 'scale(0) rotate(-40deg)' }, { transform: 'none' }], { duration: 420, easing: SPRING });
}
for (const w of land.querySelectorAll('.w')) w.addEventListener('click', () => {
  react(w);
  if (!still()) w.firstElementChild.animate([{ transform: 'none' }, { transform: 'scale(.93,.96)' }, { transform: 'none' }], { duration: 260, easing: 'ease-out' });
});

/* words land one by one; the older ones move up to make room, as in any chat */
function arrive(el, first = 0, gap = 150) {
  const words = [...el.querySelectorAll('.w')], tops = [...new Set(words.map(w => w.offsetTop))], row = w => tops.indexOf(w.offsetTop), rows = tops.length;
  const at = words.map((_, i) => first + i * gap), rowAt = tops.map((_, r) => at[words.findIndex(w => row(w) === r)]);
  const runs = [];
  words.forEach((w, i) => {
    const from = row(w), y = r => tops[from] === undefined ? 0 : tops[rows - 1 - (r - from)] - tops[from];
    for (let r = from + 1; r < rows; r++) runs.push(w.animate([{ transform: `translateY(${y(r - 1)}px)` }, { transform: `translateY(${y(r)}px)` }], { delay: rowAt[r], duration: 230, easing: OUT, fill: r === from + 1 ? 'both' : 'forwards' }));
    runs.push(w.firstElementChild.animate([{ transform: 'scale(0)', opacity: 0 }, { opacity: 1, offset: .2 }, { transform: 'none', opacity: 1 }], { delay: at[i], duration: 420, easing: SPRING, fill: 'backwards' }));
  });
  return { runs, end: at.at(-1) + 420 };
}
const popIn = (el, delay, origin) => el.animate([{ transform: 'translate(12%,30%) scale(0)' }, { transform: 'none' }], { delay, duration: 480, easing: SPRING, fill: 'backwards' });
const fadeUp = (el, delay) => el.animate([{ transform: 'translateY(16px)', opacity: 0 }, { transform: 'none', opacity: 1 }], { delay, duration: 400, easing: OUT, fill: 'backwards' });

/* ---------------------------------------------------------------- opening */
const words = land.querySelector('.words'), sub = land.querySelector('.sub'), send = $('dive'), receipt = land.querySelector('.receipt'), bar = land.querySelector('.bar');
let intro = null;
async function open() {
  opening.style.animation = 'none';
  if (still() || location.hash) { opening.remove(); react(words.lastElementChild, 0); return; }
  if (document.hidden) await new Promise(r => document.addEventListener('visibilitychange', r, { once: true }));
  const all = []; let skipped = false, skip;
  const skipping = new Promise(r => { skip = () => { skipped = true; r(); }; });
  for (const e of ['pointerdown', 'keydown', 'wheel']) addEventListener(e, skip, { once: true, passive: true });
  intro = { skip };
  const pause = ms => Promise.race([wait(ms), skipping]);

  /* where the first message will land: the typing bubble shrinks to that spot */
  const list = [...words.querySelectorAll('.w')], last = list.at(-1), slot = list.find(w => w.offsetTop === last.offsetTop).getBoundingClientRect();
  const h = slot.height, w = h * 1.62, D = Math.max(innerHeight * 1.25, innerWidth * 1.25 / 1.62), shape = opening.querySelector('.o-b'), dots = opening.querySelector('.o-d');
  opening.style.setProperty('--h', D + 'px'); opening.style.setProperty('--w', D * 1.62 + 'px');
  const to = { x: slot.left + w / 2 - innerWidth / 2, y: slot.top + h / 2 - innerHeight / 2 };
  await pause(640);
  if (!skipped) {
    opening.classList.add('zoom'); theme(C.coral);
    const o = { duration: 560, easing: 'cubic-bezier(.72,0,.18,1)', fill: 'both' };
    all.push(shape.animate([{ transform: 'none' }, { transform: `translate(${to.x}px,${to.y}px) scale(${h / D})` }], o));
    all.push(dots.animate([{ transform: 'none' }, { transform: `translate(${to.x}px,${to.y}px) scale(${w * .5 / dots.offsetWidth})` }], o));
    [bar, sub, send, receipt].forEach(el => all.push(el.animate([{ opacity: 0 }, { opacity: 0 }], { duration: 1200, fill: 'both' })));
    list.forEach(el => all.push(el.firstElementChild.animate([{ opacity: 0 }, { opacity: 0 }], { duration: 760 })));
    await pause(740);
  }
  theme(C.coral);
  all.slice(2).forEach(a => a.cancel());      /* the typing bubble stays until the first word has taken its place */
  if (skipped) opening.remove();
  else {
    const { runs, end } = arrive(words, 0, 165);
    setTimeout(() => opening.remove(), 110);
    runs.push(popIn(send, end - 180), fadeUp(sub, end), fadeUp(receipt, end + 90), fadeUp(bar, end + 90));
    skipping.then(() => runs.forEach(a => { try { a.finish(); } catch { /* already over */ } }));
    await pause(end + 330);
  }
  react(words.lastElementChild, 0);
  intro = null;
}

/* the words lean a little towards the mouse */
if (matchMedia('(hover:hover) and (pointer:fine)').matches) {
  let tx = 0, ty = 0, x = 0, y = 0, raf = 0;
  const step = () => {
    x += (tx - x) * .12; y += (ty - y) * .12;
    [...words.children].forEach((w, i) => { const d = [10, 17, 14, 22][i]; w.style.setProperty('--px', (x * d).toFixed(2) + 'px'); w.style.setProperty('--py', (y * d * .7).toFixed(2) + 'px'); });
    raf = Math.abs(tx - x) + Math.abs(ty - y) > .004 ? requestAnimationFrame(step) : 0;
  };
  addEventListener('pointermove', e => {
    if (still() || land.hidden || diving) return;
    tx = e.clientX / innerWidth * 2 - 1; ty = e.clientY / innerHeight * 2 - 1;
    if (!raf) raf = requestAnimationFrame(step);
  }, { passive: true });
}

/* ---------------------------------------------------------------- the dive: the button grows, and inside it is another bubble, and another */
let diving = false;
function layer(colour, k, D) {
  const l = document.createElement('i');
  l.className = 'l' + (k % 2 ? ' in' : ''); l.style.setProperty('--c', colour); l.style.setProperty('--t', D * .12 + 'px');
  Object.assign(l.style, { width: D * 1.18 + 'px', height: D + 'px', marginLeft: -D * .59 + 'px', marginTop: -D / 2 + 'px' });
  return l;
}
/* from: an element, or {left, top, width, height, colour, text} for something inside the player. It is what grows.
   colours: the bubbles inside it, the last one is where you end up. scatter: words that get out of the way.
   behind: puts the next screen in place while everything is covered. */
async function dive(from, colours, { scatter = [], behind }) {
  if (diving) return false;
  diving = true;
  theme(colours.at(-1));
  if (still()) { await behind(); diving = false; return true; }
  const el = from instanceof Element ? from : null, box = el ? el.getBoundingClientRect() : from, c = centre(box);
  const D = Math.hypot(innerWidth, innerHeight) * 1.12, STEP = 130, GROW = 620, FIRST = 170, runs = [];
  fx.replaceChildren(); fx.classList.add('on');

  const seed = document.createElement('span'); seed.className = 'seed';
  Object.assign(seed.style, { left: box.left + 'px', top: box.top + 'px', width: box.width + 'px', height: box.height + 'px' });
  if (el) { const css = getComputedStyle(el); Object.assign(seed.style, { background: css.backgroundColor === 'rgba(0, 0, 0, 0)' ? css.color : css.backgroundColor, color: css.color, borderRadius: css.borderRadius, font: css.font, letterSpacing: css.letterSpacing }); seed.textContent = el.classList.contains('link') ? '' : el.textContent.trim(); el.style.visibility = 'hidden'; }
  else Object.assign(seed.style, { background: from.colour || colours[0], color: C.cream, borderRadius: box.height * .35 + 'px', font: `900 ${box.height * .66}px/1 ${getComputedStyle(document.body).fontFamily}`, letterSpacing: '-.05em' }), seed.textContent = from.text || '';
  fx.append(seed);
  const big = Math.max(innerHeight / box.height, innerWidth / box.width) * 1.7;
  runs.push(seed.animate([{ transform: 'none' }, { transform: 'scale(.92)', offset: .14, easing: 'cubic-bezier(.65,0,.4,1)' }, { transform: `translate(${-c.x}px,${-c.y}px) scale(${big})` }], { duration: 640, fill: 'both' }));

  colours.forEach((colour, k) => {
    const l = layer(colour, k, D), part = Math.max(0, .42 - k * .16);
    fx.append(l);
    runs.push(l.animate([{ transform: `translate(${c.x * part}px,${c.y * part}px) scale(0)` }, { transform: 'none' }], { delay: FIRST + k * STEP, duration: GROW, easing: 'cubic-bezier(.6,.02,.3,1)', fill: 'both' }));
  });
  /* a crowd of small bubbles parts to let you through: near ones are large and fast */
  const palette = [C.cream, C.lime, C.pink, C.sun, C.teal, C.coral, C.violet], many = innerWidth < 700 ? 34 : 64, span = FIRST + (colours.length - 1) * STEP;
  for (let i = 0; i < many; i++) {
    const s = document.createElement('i'), a = i * 2.39996 + .6, near = (i * 29 % 32) / 31, late = i / many, z = 54 + near * 96, q = Math.max(0, .8 - late * 1.4);
    s.className = 's' + (i % 2 ? ' in' : ''); s.style.setProperty('--c', palette[i % palette.length]); s.style.setProperty('--z', z + 'px');
    if (i % 3 === 0) s.innerHTML = '<b></b><b></b><b></b>';
    const at = r => `translate(${innerWidth / 2 + c.x * q + Math.cos(a) * r}px,${innerHeight / 2 + c.y * q + Math.sin(a) * r}px)`, turn = (i % 2 ? 1 : -1) * (8 + near * 22);
    fx.append(s);
    runs.push(s.animate([{ transform: `${at(D * .02)} scale(0)` }, { transform: `${at(D * (.13 + near * .1))} scale(.5) rotate(${turn / 3}deg)`, offset: .42 }, { transform: `${at(D * .86)} scale(${1.7 + near * 1.6}) rotate(${turn}deg)` }],
      { delay: 40 + late * span, duration: 820 - near * 160, easing: 'cubic-bezier(.4,.1,.8,.7)', fill: 'both' }));
  }
  for (const w of scatter) {
    const q = centre(w.getBoundingClientRect()), dx = q.x - c.x, dy = q.y - c.y, len = Math.hypot(dx, dy) || 1;
    runs.push(w.animate([{ transform: 'none' }, { transform: `translate(${dx / len * D * .8}px,${dy / len * D * .8}px) rotate(${dx < 0 ? -28 : 28}deg)` }], { delay: 60, duration: 560, easing: 'cubic-bezier(.5,0,.9,.5)', fill: 'forwards' }));
  }
  await wait(span + GROW * .8);
  const slow = setTimeout(() => { const d = document.createElement('span'); d.className = 'o-d'; d.innerHTML = '<i></i><i></i><i></i>'; fx.append(d); }, 420);
  await behind();
  clearTimeout(slow);
  await frames(1);
  await fx.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 200, easing: 'ease-in', fill: 'forwards' }).finished;
  fx.classList.remove('on'); fx.getAnimations().forEach(a => a.cancel()); fx.replaceChildren(); runs.forEach(a => a.cancel());
  if (el) el.style.visibility = '';
  diving = false;
  return true;
}
/* and back out: the page shrinks into the button it came from */
async function surface(colour, to, behind) {
  if (still() || diving) return behind();
  diving = true;
  const D = Math.hypot(innerWidth, innerHeight) * 1.12, l = layer(colour, 0, D);
  fx.replaceChildren(l); fx.classList.add('on');
  await l.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 110, fill: 'forwards' }).finished;
  behind(); await frames(1);
  const r = to.getBoundingClientRect(), c = centre(r);
  await l.animate([{ transform: 'none' }, { transform: `translate(${c.x}px,${c.y}px) scale(${r.height / D})` }], { duration: 480, easing: 'cubic-bezier(.7,0,.2,1)', fill: 'forwards' }).finished;
  fx.classList.remove('on'); fx.replaceChildren();
  to.animate([{ transform: 'scale(.9)' }, { transform: 'none' }], { duration: 360, easing: SPRING });
  diving = false;
}

/* ---------------------------------------------------------------- the player */
/* Two frames: the demo, and one for your own story. The second is player.html, whose policy allows no connection of any
   kind. It is loaded while you look for the folder, so that everything after that works without a network. */
const frameOf = { demo: $('frame'), mine: $('own') }, loading = {};
let current = 'demo', mine = null;
const inside = (what = current) => { try { return frameOf[what].contentWindow.Story ? frameOf[what].contentWindow : null; } catch { return null; } };
function fetchFrame(what) {
  return loading[what] ??= new Promise((ok, no) => {
    const f = frameOf[what], late = setTimeout(() => no(new Error('slow')), 20000);
    f.addEventListener('load', () => { clearTimeout(late); try { f.contentDocument.body ? ok() : no(new Error('blank')); } catch (e) { no(e); } }, { once: true });
    f.src = what === 'demo' ? 'demo.html' : 'player.html';
  }).catch(e => { delete loading[what]; throw e; });
}
async function load(what) {
  const fresh = !loading[what];
  await fetchFrame(what);
  if (what === 'mine') { const d = frameOf.mine.contentDocument; d.open(); d.write(mine); d.close(); }
  for (let i = 0; i < 200 && !inside(what); i++) await wait(50);
  if (!inside(what)) throw new Error('no story');
  if (fresh || what === 'mine') dress(what);
}
/* On a phone the story fills the screen, so its own header gets the way out. */
function dress(what) {
  const d = inside(what).document, row = d.querySelector('#hud .row');
  d.addEventListener('keydown', e => { if (e.key === 'Escape') { e.preventDefault(); leave(); } });
  if (!row) return;
  const button = (label, icon, act) => {
    const b = d.createElement('button'); b.type = 'button'; b.className = 'host'; b.dataset.stop = ''; b.title = label; b.setAttribute('aria-label', label);
    b.innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${icon}"/></svg>`; b.addEventListener('click', act); row.append(b);
  };
  const css = d.createElement('style');
  css.textContent = '#hud .host svg{fill:none;stroke:currentColor;stroke-width:3;stroke-linecap:round;stroke-linejoin:round}@media (min-width:1000px) and (min-aspect-ratio:11/10){#hud .host{display:none}}';
  d.head.append(css);
  if (what === 'mine') button('Save this story', 'M12 4v10m-4.500-4 4.500 4.500L16.500 10M5 19.500h14', save);
  button('Close', 'M6.500 6.500l11 11M17.500 6.500l-11 11', leave);
}
function save() {
  const a = document.createElement('a'), u = URL.createObjectURL(new Blob([mine], { type: 'text/html' }));
  a.href = u; a.download = 'my-imessage-wrapped.html'; a.click(); setTimeout(() => URL.revokeObjectURL(u), 20000);
}
$('leave').addEventListener('click', leave);
$('act').addEventListener('click', e => { if (current === 'mine') save(); else toMake(e.currentTarget); });
addEventListener('message', e => {
  if (e.source !== frameOf[current].contentWindow || diving || e.data?.wrapped !== 'make' || !Array.isArray(e.data.rect)) return;
  const [left, top, width, height] = e.data.rect.map(Number);
  toMake({ left, top, width, height, colour: C.cobalt, text: 'Make yours' });
});

/* ---------------------------------------------------------------- where you are: '' | demo | make | yours */
let at = '', cameFrom = send;
function show(where) {
  at = where;
  const playing = where === 'demo' || where === 'yours';
  land.hidden = where !== ''; make.hidden = where !== 'make';
  player.classList.toggle('on', playing); player.inert = !playing;
  if (playing) { current = where === 'yours' ? 'mine' : 'demo'; for (const [k, f] of Object.entries(frameOf)) f.classList.toggle('on', k === current); }
  $('act').textContent = where === 'yours' ? 'Save story' : 'Make yours';
  if (playing) { theme(C.cobalt); const w = inside(); w?.Story.restart(); frameOf[current].focus({ preventScroll: true }); w?.focus(); }
  else inside()?.Story.go(0);           /* the first card waits for a tap, so nothing runs unseen */
  if (where === '') { theme(C.coral); fit(); }
  if (where === 'make') { fit(); paint(); }
}
const push = where => history.pushState({ where }, '', where ? '#' + where : location.pathname + location.search);
async function toDemo() {
  intro?.skip(); await frames(1);
  const go = load('demo');
  const ok = await dive(send, [C.lime, C.pink, C.sun, C.cobalt], { scatter: [...words.children], behind: async () => {
    try { await go; push('demo'); show('demo'); } catch { location.href = 'demo.html'; await wait(4000); }
  } });
  if (ok && at === 'demo') cameFrom = send;
}
async function toMake(from) {
  if (diving) return;
  intro?.skip();
  if (step !== 'work' && step !== 'ready') setStep(first(), true);
  if (step === 'get') fetchApp();
  await dive(from, [C.lime, C.pink, TONE[step] || C.sun], { scatter: land.hidden ? [] : [...words.children], behind: async () => { push('make'); show('make'); enter(); warm(); } });
}
async function toYours() {
  const go = load('mine');
  await dive($('play'), [C.pink, C.sun, C.coral, C.cobalt], { scatter: [...make.querySelectorAll('[data-pane=ready] .w')], behind: async () => {
    try { await go; push('yours'); show('yours'); } catch (e) { fail(e); }
  } });
}
/* back to the front page. The colour that shrinks into the button is the one on screen */
function toFront() {
  let colour = at === 'make' ? getComputedStyle(make).backgroundColor : C.cobalt;
  try { colour = at === 'demo' ? inside().document.getElementById('story').style.getPropertyValue('--bg').trim() || colour : colour; } catch { /* keep cobalt */ }
  return surface(colour, send, () => { show(''); send.focus({ preventScroll: true, focusVisible: false }); });
}
/* one step back. Whoever came here by a direct link has nothing to go back to on this site */
function leave() {
  if (history.state?.where) return history.back();
  history.replaceState(null, '', location.pathname + location.search); toFront();
}
addEventListener('popstate', () => {
  const where = location.hash.slice(1), was = at;
  const next = where === 'yours' ? (mine ? 'yours' : 'make') : ['demo', 'make'].includes(where) ? where : '';
  if (next === was) return;
  if (next === '') toFront();
  else if (next === 'make') { show('make'); enter(); warm(); }
  else load(next === 'yours' ? 'mine' : 'demo').then(() => show(next));
});
/* on a Mac you get the app, everywhere else the demo */
if (first() === 'get') { send.href = APP; receipt.textContent = 'Downloads the Mac app. Your texts stay on your Mac.'; }
send.addEventListener('click', e => { if (e.metaKey || e.ctrlKey || e.shiftKey) return; e.preventDefault(); if (first() === 'get') toMake(send); else toDemo(); });
for (const a of make.querySelectorAll('[data-demo]')) a.addEventListener('click', async e => { e.preventDefault(); const b = e.currentTarget, go = load('demo');
  await dive(b, [C.lime, C.pink, C.cobalt], { behind: async () => { try { await go; push('demo'); show('demo'); } catch { location.href = 'demo.html'; } } }); });
$('back').addEventListener('click', () => {
  if (step === 'names') return go('drop');
  if (step === 'work') job?.abort();
  leave();
});
addEventListener('keydown', e => { if (e.key === 'Escape' && at === 'make' && !$('let').offsetWidth) $('back').click(); if (e.key === ' ' && e.target === send) { e.preventDefault(); send.click(); } });

/* ---------------------------------------------------------------- make yours */
const panes = Object.fromEntries([...make.querySelectorAll('[data-pane]')].map(p => [p.dataset.pane, p]));
const TONE = { get: C.sun, drop: C.sun, names: C.pink, work: C.violet, ready: C.lime, phone: C.sun, oops: C.coral };
const nothing = () => ({ messages: [], contacts: [], open: async () => null });
let step = '', got = nothing(), job = null, offline = false;
make.querySelector('.segs').hidden = !inPage;

/* The app. It starts to download with the click that leads here, once per visit. Safari unpacks it, other browsers do not. */
let fetched = false;
function fetchApp() {
  if (fetched) return;
  const a = document.createElement('a'); a.href = APP; a.download = ''; a.click();
  onItsWay();
}
function onItsWay() {
  fetched = true; live.textContent = 'The app is downloading';
  $('get-title').textContent = 'Now open\u00a0it.'; $('get-first').hidden = true; $('get-again').hidden = false;
}
$('get-first').firstElementChild.addEventListener('click', () => { onItsWay(); $('get-title').focus({ preventScroll: true }); });
make.querySelector(/Safari\//.test(ua) && !/Chrom|Edg|OPR|Android/.test(ua) ? '.zipped' : '.unzipped').remove();

function setStep(s, quiet) {
  step = s; make.dataset.step = s;
  for (const [k, p] of Object.entries(panes)) p.hidden = k !== s;
  const segs = [...make.querySelectorAll('.segs b')], full = { drop: 0, names: 1, work: 2, ready: 3 }[s] ?? 0;
  segs.forEach((b, i) => { b.style.transform = `scaleX(${i < full ? 1 : 0})`; });
  make.querySelector('.fine').hidden = s === 'work' || s === 'ready'; make.querySelector('.fine').open = false;
  if (s === 'oops' && !$('oops-title').childElementCount) explain('browser');
  if (!quiet) { fit(); paint(); enter(); }
}
const paint = () => theme(TONE[step] || C.sun);
/* what is new on this step comes in; the heading takes the focus so a screen reader starts there */
function enter() {
  const p = panes[step]; if (!p) return;
  make.scrollTop = 0;
  p.querySelector('h2').focus({ preventScroll: true });
  if (still()) return;
  const big = p.querySelector('.words');
  if (big) { const { end } = arrive(big, 80, 170); const b = p.querySelector('.send'); if (b) popIn(b, end - 160); p.querySelectorAll('.sub,.acts,.receipt').forEach((el, i) => fadeUp(el, Math.min(end - 60, 330) + i * 70)); }
  else { const s = p.querySelector('.say'); s.classList.remove('rise'); void s.offsetWidth; s.classList.add('rise'); }
  const c = p.querySelector('.catch'); if (c) c.animate([{ transform: 'scale(.6)', opacity: 0 }, { transform: 'none', opacity: 1 }], { duration: 480, easing: SPRING });
}
/* a new step: its colour grows out of the last thing touched */
async function go(s, from) {
  if (still() || !from) return setStep(s);
  await dive(from, [TONE[s]], { behind: async () => setStep(s) });
}
/* start loading the engine while the person looks for the folder */
let warmed = null;
function cutOff() {      /* a second policy can only make the first one stricter: from here on this page cannot send or fetch */
  const m = document.createElement('meta'); m.httpEquiv = 'Content-Security-Policy'; m.content = "connect-src 'none'; img-src data: blob:"; document.head.append(m);
}
function warm() {
  if (!inPage || device !== 'Mac' || oldBrowser() || warmed) return;
  warmed = Promise.all([engine.prepare?.(), fetchFrame('mine')]).then(() => { if (engine.prepare) { offline = true; cutOff(); $('offline').textContent = 'Everything is loaded, and the page has cut its own connection. Turn off the Wi-Fi and it still works. '; } }, () => { warmed = null; });
}

/* ---- copy, share ---- */
async function copy(text) {
  try { await navigator.clipboard.writeText(text); return true; } catch { /* older way below */ }
  const t = document.createElement('textarea'); t.value = text; t.style.cssText = 'position:fixed;opacity:0'; document.body.append(t); t.select();
  let ok = false; try { ok = document.execCommand('copy'); } catch { /* no clipboard at all */ } t.remove(); return ok;
}
for (const b of make.querySelectorAll('.copy')) b.addEventListener('click', async () => {
  const ok = await copy(b.dataset.copy), say = b.querySelector('b'); say.textContent = ok ? 'Copied' : 'Select it'; live.textContent = ok ? 'Copied' : '';
  if (!ok) getSelection().selectAllChildren(b.querySelector('code'));
  setTimeout(() => { say.textContent = 'Copy'; }, 1800);
});
const address = () => location.origin + location.pathname;
$('copylink').addEventListener('click', async e => { const b = e.currentTarget, ok = await copy(address()); b.textContent = ok ? 'Copied' : address().replace(/^https?:\/\//, ''); live.textContent = ok ? 'Link copied' : ''; if (ok) setTimeout(() => { b.textContent = 'Copy link'; }, 1800); });
if (navigator.share && ['iPhone', 'iPad'].includes(device)) { $('share').hidden = false; $('share').addEventListener('click', () => navigator.share({ title: 'Year in Yap', url: address() }).catch(() => {})); }
$('why').textContent = { iPhone: 'No website can read texts on an iPhone. Open this page on your Mac instead.', iPad: 'No website can read texts on an iPad. Open this page on your Mac instead.' }[device]
  || `Your iMessage history lives on a Mac, not on this ${device}. Open this page there.`;
$('anyway').hidden = !inPage || !['Windows PC', 'computer'].includes(device);
$('anyway').addEventListener('click', e => go('drop', e.currentTarget));

/* ---- taking the files ---- */
const MESSAGES = /^chat\.db(-wal|-shm)?$/i, CONTACTS = /\.(abcddb(-wal|-shm)?|vcf)$/i;
const list = dir => new Promise((ok, no) => { const r = dir.createReader(), all = []; const more = () => r.readEntries(b => b.length ? (all.push(...b), more()) : ok(all), no); more(); });
const asFile = entry => new Promise((ok, no) => entry.file(ok, no));
const code = (c, detail) => Object.assign(new Error(c), { code: c, detail });

async function walk(dir, path, out, depth) {
  for (const e of await list(dir)) {
    if (out.length >= 6000) return;
    if (e.isFile) out.push({ path: path + e.name, file: await asFile(e) });
    else if (depth) await walk(e, path + e.name + '/', out, depth - 1);
  }
}
/* Takes what is needed and leaves the rest alone: from Messages only chat.db and its two companions, never Attachments. */
async function sort(entries) {
  const out = { messages: [], contacts: [], folder: null, seen: entries[0]?.name || '' };
  const messagesIn = async (items, folder = null) => { for (const e of items) if (e.isFile && MESSAGES.test(e.name)) { out.messages.push({ path: e.name, file: await asFile(e) }); out.folder = folder; } };
  await messagesIn(entries);
  for (const e of entries) if (e.isDirectory) {
    if (/^AddressBook/i.test(e.name)) { await walk(e, '', out.contacts, 6); continue; }
    const kids = await list(e);
    await messagesIn(kids, e);
    const inner = n => kids.find(k => k.isDirectory && k.name === n);
    if (!out.messages.length && inner('Messages')) await messagesIn(await list(inner('Messages')), inner('Messages'));
    if (inner('AddressBook')) await walk(inner('AddressBook'), '', out.contacts, 6);
    if (/^Sources$/i.test(e.name) || kids.some(k => CONTACTS.test(k.name))) await walk(e, /^Sources$/i.test(e.name) ? 'Sources/' : '', out.contacts, 5);
  }
  for (const e of entries) if (e.isFile && CONTACTS.test(e.name)) out.contacts.push({ path: e.name, file: await asFile(e) });
  if (!out.contacts.some(f => CONTACTS.test(f.path))) out.contacts = [];
  return out;
}
/* A Messages database starts with a fixed line of text. Reading it also shows whether macOS lets the browser in. */
async function look(file) {
  let head; try { head = new Uint8Array(await file.slice(0, 16).arrayBuffer()); } catch { throw code('blocked'); }
  if (!file.size) throw code('empty');
  if (String.fromCharCode(...head) !== 'SQLite format 3\0') throw code('not-messages', file.name);
}
/* The one other thing an engine may ask for: the picture of a group chat, by its place under Attachments. */
const opener = folder => path => new Promise(ok => folder && /^Attachments\//.test(path) && !path.includes('..') ? folder.getFile(path, {}, e => e.file(ok, () => ok(null)), () => ok(null)) : ok(null));
async function take(entries, from) {
  if (step === 'work') return;
  try {
    const found = await sort(entries).catch(e => { throw e.code && typeof e.code === 'string' ? e : code('blocked'); });
    if (found.contacts.length) got.contacts = found.contacts;
    const db = found.messages.find(f => /\.db$/i.test(f.path));
    if (db) { await look(db.file); got.messages = found.messages; got.open = opener(found.folder); }
    else if (step !== 'names' && !(found.contacts.length && got.messages.length)) throw code(found.contacts.length ? 'only-contacts' : 'not-messages', found.seen);
    if (!got.messages.length) throw code('only-contacts');
    if (got.contacts.length) return work(from);
    if (step === 'names' && !db) {
      make.querySelector('.oops').textContent = `That was “${found.seen.slice(0, 40)}”. It has to be the AddressBook folder.`;
      return;
    }
    const size = got.messages.reduce((n, f) => n + f.file.size, 0);
    make.querySelector('.got').textContent = `Got chat.db, ${bytes(size)}. `; make.querySelector('.oops').textContent = '';
    await go('names', from);
  } catch (e) { fail(e, from); }
}
const bytes = n => n >= 1e9 ? (n / 1e9).toFixed(1) + ' GB' : n >= 1e6 ? Math.round(n / 1e6) + ' MB' : Math.max(1, Math.round(n / 1e3)) + ' KB';

/* ---- dropping, anywhere on the page ---- */
const dropping = e => e.dataTransfer && [...e.dataTransfer.types].includes('Files');
const accepts = () => inPage && !diving && device === 'Mac' | step === 'drop' && at !== 'demo' && at !== 'yours' && step !== 'work' && !oldBrowser();
let away = 0;
const letGo = on => { $('let').hidden = !on; };
addEventListener('dragover', e => { if (!dropping(e)) return; e.preventDefault(); const ok = accepts(); e.dataTransfer.dropEffect = ok ? 'copy' : 'none'; clearTimeout(away); if (ok && $('let').hidden) letGo(true); away = setTimeout(() => letGo(false), 700); });
addEventListener('dragleave', e => { if (!e.relatedTarget) letGo(false); });
addEventListener('drop', e => {
  if (!dropping(e)) return;
  e.preventDefault(); letGo(false); clearTimeout(away);
  if (!accepts()) return;
  /* the entries have to be taken before anything is awaited */
  const entries = [...e.dataTransfer.items].map(i => i.webkitGetAsEntry?.()).filter(Boolean), spot = { left: e.clientX - 30, top: e.clientY - 20, width: 60, height: 40, colour: C.lime };
  if (at !== 'make') { intro?.skip(); setStep('drop', true); push('make'); show('make'); warm(); }
  take(entries, spot);
});
/* the way in without a mouse: an ordinary file dialog */
const pick = $('pick');
make.querySelector('[data-pick]')?.addEventListener('click', () => { pick.value = ''; pick.click(); });
pick.addEventListener('change', () => { if (pick.files.length) take([...pick.files].map(f => ({ isFile: true, name: f.name, file: ok => ok(f) }))); });

/* ---- the work, step by step, as the engine reports it ---- */
const STEPS = { open: ['Opening your history', 'Open'], read: ['Reading your messages', 'Read'], names: ['Matching names and faces', 'Names'], count: ['Counting everything', 'Count'], draw: ['Drawing your story', 'Draw'] };
const TICK = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4.500 12.500l5 5 10-11"/></svg>', TYPING = '<span class="st" aria-hidden="true"><i></i><i></i><i></i></span>';
function track() {
  const order = Object.keys(STEPS).filter(k => k !== 'names' || got.contacts.length), rows = {};
  $('thread').replaceChildren(...order.map(k => { const li = document.createElement('li'); li.className = 'next'; li.textContent = STEPS[k][1]; rows[k] = li; return li; }));
  let now = '';
  const seg = make.querySelectorAll('.segs b')[2];
  return ({ step: k, done, total, unit }) => {
    if (k === 'load' && !now) { $('now').textContent = 'Loading the counting part'; $('count').textContent = total > 0 ? `${bytes(done || 0)} of ${bytes(total)}` : ''; return; }
    if (!rows[k]) return;
    if (k !== now) {
      const from = order.indexOf(now), to = order.indexOf(k); if (to < from) return;
      order.forEach((s, i) => { const li = rows[s]; if (i < to && li.className !== 'done') { li.className = 'done'; li.innerHTML = TICK; li.append(STEPS[s][1]); } });
      rows[k].className = 'now'; rows[k].innerHTML = TYPING; rows[k].prepend(STEPS[k][1]);
      if (!still()) rows[k].animate([{ transform: 'scale(.7)' }, { transform: 'none' }], { duration: 380, easing: SPRING });
      now = k; $('now').textContent = STEPS[k][0]; live.textContent = STEPS[k][0]; $('count').textContent = '';
      seg.style.transform = `scaleX(${to / order.length})`;
    }
    if (total > 0) {
      const show = unit === 'bytes' ? bytes : n => Math.round(n).toLocaleString('en-US'), small = document.createElement('small');
      small.textContent = `of ${show(total)}${unit === 'messages' ? ' messages' : ''}`;
      $('count').replaceChildren(show(done || 0), small);
      seg.style.transform = `scaleX(${(order.indexOf(k) + Math.min(1, (done || 0) / total)) / order.length})`;
    }
  };
}
async function work(from) {
  const files = got, my = job = new AbortController();
  $('now').textContent = STEPS.open[0]; $('count').textContent = '';
  $('note').textContent = engine.fake ? 'Practice run: this build has no engine yet, so the demo will play at the end instead of your story.' : 'Keep this tab open. Everything happens on this Mac.';
  const report = track();
  await go('work', from);
  try {
    const html = await engine.start(files, { onProgress: p => { if (job === my && !my.signal.aborted) report(p); }, signal: my.signal });
    if (job !== my || my.signal.aborted) return;
    if (typeof html !== 'string' || !/<html/i.test(html)) throw code('broken');
    mine = html; got = nothing();
    if (engine.fake) $('readynote').textContent = 'Practice run: what plays now is the demo, not your messages.';
    if (at === 'make') setStep('ready'); else step = 'ready';
    live.textContent = 'Your story is ready';
  } catch (e) { if (job === my && !my.signal.aborted) fail(e); }
  finally { if (job === my) job = null; }
}
make.querySelector('.fine').addEventListener('toggle', e => { if (e.target.open) make.scrollTo({ top: make.scrollHeight, behavior: still() ? 'auto' : 'smooth' }); });
$('skip').addEventListener('click', e => work(e.currentTarget));
$('stop').addEventListener('click', () => { job?.abort(); job = null; setStep('drop'); });
$('play').addEventListener('click', toYours);

/* ---- when it goes wrong ---- */
const REPO = 'https://github.com/Gokul2003/imessage-wrapped';
const again = ['Try again', () => setStep('drop')], app = ['Run it on your Mac instead', REPO];
const OOPS = {
  'not-messages': d => [['Not that', 'one.'], `${d ? `“${d.slice(0, 40)}” has` : 'That has'} no message history in it. It should be the folder called Messages, inside your Library folder.`, again],
  'only-contacts': () => [['Contacts', 'come second.'], 'Good folder, wrong moment: those are your contacts. Drop the Messages folder first, then this one.', ['OK', () => setStep('drop')]],
  changed: () => [['Messages', 'was typing.'], 'The Messages app saved something while this page was reading. Quit Messages, then drop the folder again.', again],
  empty: () => [['Nothing', 'in there.'], 'This Mac has no saved messages. Open Messages, sign in, and turn on Messages in iCloud. Once your texts show up there, come back.', again],
  blocked: () => [['Your Mac', 'said no.'], 'macOS kept the browser out of that folder. Open it in Finder, copy chat.db and chat.db-wal to your desktop, and drag in those two. Delete the copies afterwards.', again, app],
  memory: () => [['That’s a lot', 'of texts.'], 'The browser ran out of memory. Close other tabs and try again, or run it on your Mac without a browser.', again, app],
  browser: () => [['This browser', 'is too old.'], 'It is missing something this page needs. An up to date Safari, Chrome, Edge or Firefox should do.', ['Copy link', async b => { b.textContent = await copy(address()) ? 'Copied' : address(); }], app],
  broken: () => [['Something', 'broke.'], 'That was us, not you. Your files are untouched. Try once more, or run it on your Mac without a browser.', again, app],
};
function explain(c, detail) {
  const [title, text, main, other] = (OOPS[c] || OOPS.broken)(detail);
  const h = $('oops-title'); h.setAttribute('aria-label', title.join(' '));
  h.replaceChildren(...title.map(t => { const w = document.createElement('span'), b = document.createElement('span'); w.className = 'w'; w.setAttribute('aria-hidden', 'true'); b.className = 'b'; b.textContent = t; w.append(b); return w; }));
  const mark = document.createElement('span'); mark.className = 'tap'; mark.style.background = C.sun; mark.textContent = '!'; h.lastElementChild.firstElementChild.append(mark);
  $('oops-text').textContent = text;
  $('retry').textContent = main[0]; $('retry').onclick = e => main[1](e.currentTarget);
  $('other').hidden = !other; if (other) { $('other').textContent = other[0]; $('other').href = other[1]; $('other').rel = 'noopener'; }
}
function fail(e, from) {
  const c = e?.code && typeof e.code === 'string' ? e.code : /memory|allocation/i.test(e?.message || '') ? 'memory' : 'broken';
  if (c === 'broken') console.warn('Story failed:', e?.name);   /* never the message: it could quote a file */
  got = nothing();
  explain(c, e?.detail); return go('oops', from);
}

/* ---------------------------------------------------------------- start */
setStep(first(), true); fit();
const begin = location.hash.slice(1);
if (begin === 'make') { show('make'); warm(); open(); enter(); }
else if (begin === 'demo') { opening.style.animation = 'none'; load('demo').then(() => { opening.remove(); show('demo'); }, () => { location.href = 'demo.html'; }); }
else {
  if (begin) history.replaceState(null, '', location.pathname + location.search);
  open().then(() => { if (!at && first() !== 'get') load('demo').catch(() => {}); });   /* fetched once the opening is over, so nothing stutters */
}
reduce.addEventListener('change', fit);
/* for tests only: jump to a state without files */
if (/^(localhost|127\.0\.0\.1)$/.test(location.hostname)) window.__site = { setStep, explain, dive, track, setFiles: g => { got = g; }, get step() { return step; }, get at() { return at; }, get offline() { return offline; } };
