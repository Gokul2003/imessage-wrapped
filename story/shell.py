"""The story player: collects the cards, and wraps them in a page you tap through.

Cards come from cards_people and cards_habits. A module that is missing, and a card
that returns None or raises, is left out; the others still show.
"""
import importlib
import re
import sys
import traceback
from pathlib import Path

from report import esc
from .words import AVATAR_CSS

CARD_ORDER = ("intro", "total", "split", "guess", "numberone", "topfive", "months", "newcomer",
              "streak", "groups", "busiest", "clock", "reply", "emoji", "phrases", "persona", "summary")
CARD_MODULES = ("cards_people", "cards_habits")

# Same policy as report.py: nothing is ever fetched
CSP = ("default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
       "img-src data: blob:; font-src data:; base-uri 'none'; form-action 'none'")

FALLBACK = {"bg": "#2B4BFF", "ink": "#FFF3E0", "accent": "#D4FF3A"}
DEFAULT_MS, MIN_MS, MAX_MS = 7000, 2500, 30000


CSS = """
*,*::before,*::after{box-sizing:border-box}
html,body{margin:0;background:#0E0E10}
html.js,html.js body{height:100%;overflow:hidden;overscroll-behavior:none}
:root{--font:-apple-system,BlinkMacSystemFont,"SF Pro Display","Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif;--display:var(--font);--font-display:var(--display)}
body{font-family:var(--font);-webkit-font-smoothing:antialiased;-webkit-text-size-adjust:100%;text-size-adjust:100%}
.sr{position:absolute;width:1px;height:1px;margin:-1px;overflow:hidden;clip-path:inset(50%);white-space:nowrap}

/* page: backdrop, back button, stage, next button */
#story{position:fixed;inset:0;overflow:hidden;display:grid;grid-template-columns:minmax(0,1fr) auto minmax(0,1fr);grid-template-rows:minmax(0,1fr);align-items:center;
  color:var(--ink);background:var(--bg);background:color-mix(in srgb,var(--bg) 84%,var(--ink));transition:background-color .3s;
  cursor:pointer;touch-action:pan-y pinch-zoom;user-select:none;-webkit-user-select:none;-webkit-touch-callout:none;-webkit-tap-highlight-color:transparent}
#stage{grid-area:1/2;position:relative;overflow:hidden;container-type:size;background:var(--bg);
  --tallest:min(960px,(100vw - 156px)*16/9); /* leaves room for the round buttons in a narrow window */
  height:min(100vh - 48px,var(--tallest));height:min(100dvh - 48px,var(--tallest));aspect-ratio:9/16;border-radius:28px;isolation:isolate}
#story.is-short #stage{height:600px;transform:scale(var(--fit,1));margin:0 calc(168.75px*(var(--fit,1) - 1))}
.story-backdrop{grid-area:1/1/2/4;align-self:stretch;position:relative;pointer-events:none;overflow:hidden}
.story-backdrop svg{position:absolute;fill:var(--bg);opacity:.55;transition:fill .3s}
.story-backdrop svg:first-child{width:46vw;left:-15vw;top:-9vh;animation:story-drift 16s ease-in-out infinite alternate}
.story-backdrop svg:last-child{width:40vw;right:-13vw;bottom:-12vh;scale:-1 1;animation:story-drift 21s ease-in-out infinite alternate-reverse}
@keyframes story-drift{from{translate:0 0;rotate:-5deg}to{translate:1.5vw 3vh;rotate:4deg}}

/* cards */
.card{--pad:clamp(20px,6.4cqw,36px);position:absolute;inset:0;overflow:hidden;container-type:size;background:var(--bg);color:var(--ink);outline:none}
.card *{margin:0}
.card button{font:inherit;color:inherit;cursor:pointer}
.card [data-stop]{cursor:pointer;touch-action:pan-y pinch-zoom}
.card :focus-visible{outline:3px solid currentColor;outline-offset:3px}
html.js .card{visibility:hidden;opacity:0;z-index:1}
html.js .card.is-leaving{visibility:visible;opacity:1}
html.js .card.is-active{visibility:visible;opacity:1;z-index:2}

/* progress and controls: the top 56px of the stage */
#hud{position:absolute;inset:0 0 auto;height:56px;z-index:10;pointer-events:none;padding:10px 12px 0;color:var(--ink);transition:color .2s,opacity .18s}
#hud::before{content:"";position:absolute;inset:0;z-index:-1;background:linear-gradient(var(--bg) 30%,transparent);opacity:.7;transition:opacity .2s}
#story.is-moving #hud::before{opacity:0;transition:none}
#story.is-bare #hud::before{opacity:0}
#bars{display:flex;gap:3px}
#bars i{flex:1;height:4px;border-radius:4px;overflow:hidden;background:currentColor;background:color-mix(in srgb,currentColor 28%,transparent)}
#bars b{display:block;height:100%;border-radius:4px;background:currentColor;transform:scaleX(0);transform-origin:0 50%}
#hud .row{display:flex;align-items:center;height:40px}
#hud .tag{display:flex;align-items:center;gap:7px;margin-right:auto;font-size:14px;font-weight:800;letter-spacing:-.01em}
#hud .tag svg{width:19px;height:16px;fill:currentColor}
#hud button{pointer-events:auto;width:40px;height:40px;padding:0;border:0;border-radius:50%;background:none;color:inherit;cursor:pointer;display:grid;place-items:center}
#hud button:last-child{margin-right:-6px}
#hud button svg{width:20px;height:20px;fill:currentColor}
#hud button:hover{background:color-mix(in srgb,currentColor 16%,transparent)}
#hud button:active svg{scale:.86}
#pause .play,.is-off #pause .bars{display:none}
.is-off #pause .play{display:block}
html.is-static #pause{display:none}
#story.is-holding #hud{opacity:0}

/* round buttons beside the stage */
.story-nav{grid-row:1;z-index:5;width:60px;height:60px;padding:0;border:0;border-radius:50%;display:grid;place-items:center;cursor:pointer;
  background:var(--ink);color:var(--bg);transition:background-color .3s,color .3s,scale .15s,opacity .2s}
.story-nav svg{width:34px;height:34px;fill:none;stroke:currentColor;stroke-width:2.8;stroke-linecap:round;stroke-linejoin:round}
#prev{grid-column:1;justify-self:end;margin-right:clamp(6px,2vw,28px)}
#next{grid-column:3;justify-self:start;margin-left:clamp(6px,2vw,28px)}
.story-nav:hover{scale:1.08}
.story-nav:active{scale:.94}
.story-nav[aria-disabled=true]{opacity:.25;cursor:default;scale:1}
#story.is-waiting #next{animation:story-nudge 1.8s ease-in-out 1.2s infinite}
@keyframes story-nudge{0%,60%,100%{translate:0 0}75%{translate:9px 0}}
#hud button:focus-visible,.story-nav:focus-visible{outline:3px solid var(--ink);outline-offset:3px}
#hud button:focus-visible{outline-offset:-3px}

/* a phone on its side: the card is small there, so ask for the other way up */
.story-turn{display:none}
@media (orientation:landscape) and (max-height:500px) and (pointer:coarse){
  .story-turn{grid-area:1/1;position:relative;place-self:end center;display:flex;flex-direction:column;align-items:center;gap:6px;max-width:150px;padding:0 10px 14px;text-align:center;
    font-size:15px;font-weight:700;line-height:1.2;text-wrap:balance;pointer-events:none}
  .story-turn svg{width:30px;height:30px;fill:none;stroke:currentColor;stroke-width:2;stroke-linejoin:round;stroke-linecap:round;animation:story-turn 3.2s ease-in-out infinite}
}
@keyframes story-turn{0%,18%{rotate:-90deg}42%,88%{rotate:0deg}100%{rotate:-90deg}}

/* phones: edge to edge; the round buttons stay for screen readers and keyboards */
@media (max-width:600px) and (max-aspect-ratio:3/4){
  #stage{grid-area:1/1/2/4;width:100%;height:100%;aspect-ratio:auto;border-radius:0}
  .story-backdrop{display:none}
  .story-nav{position:absolute;bottom:14px;width:48px;height:48px;margin:0!important;opacity:0;pointer-events:none}
  #prev{left:14px}#next{right:14px}
  .story-nav[aria-disabled=true]{opacity:0}
  .story-nav:focus-visible{opacity:1!important;pointer-events:auto}
}

/* helpers for the cards */
@keyframes story-rise{from{opacity:0;translate:0 26px}to{opacity:1;translate:0 0}}
.card.is-active .r{animation:story-rise .6s cubic-bezier(.2,.9,.25,1) both;animation-delay:calc(var(--d,0)*140ms)}
.cu{font-variant-numeric:tabular-nums}
#story.is-held *,#story.is-held *::before,#story.is-held *::after{animation-play-state:paused!important}
html.is-static *,html.is-static *::before,html.is-static *::after{animation-duration:1ms!important;animation-delay:-1s!important;animation-iteration-count:1!important;transition:none!important}

/* without JavaScript: every card, one after the other */
html:not(.js) #story{position:static;display:block;background:none}
html:not(.js) #stage{height:auto;aspect-ratio:auto;border-radius:0;container-type:normal;max-width:480px;margin:auto}
html:not(.js) .card{position:relative;height:100vh;min-height:568px;max-height:932px}
html:not(.js) :is(#hud,.story-nav,.story-backdrop){display:none}
"""

JS = r"""
(()=>{
'use strict';
const root=document.documentElement,$=id=>document.getElementById(id);
const story=$('story'),stage=$('stage'),pauseBtn=$('pause'),prevBtn=$('prev'),nextBtn=$('next'),live=$('live');
const cards=[...stage.querySelectorAll('.card')],fills=[...document.querySelectorAll('#bars b')],N=cards.length;
const forced=new URLSearchParams(location.search).get('static')==='1',motion=matchMedia('(prefers-reduced-motion: reduce)');
const MOVE_MS=300,HOLD_MS=300,SWIPE_PX=36,TAP_PX=18,CONTROL='[data-stop],a[href],button,input,select,textarea,label,summary';
const noop=()=>{};

/* frozen: paused, and no card change since. After one, the new card still plays but the timer waits. */
let cur=-1,elapsed=0,length=0,still=false,answered=false,frozen=false,quiet=false,away=false,unseen=false,autoAt=-1e9,movedAt=-1e9,settle=noop;
const hold={user:false,card:false,hidden:document.hidden,press:false,focus:false};

/* ---- clock: one frame loop drives the progress bar and the count-ups, and sleeps when neither is running ---- */
let raf=0,last=0,counts=[];
const waiting=()=>cards[cur].hasAttribute('data-hold')&&!answered;
const ticking=()=>cur>=0&&!still&&!gesture&&!waiting()&&elapsed<length&&!Object.values(hold).some(Boolean);
const stopped=()=>story.classList.contains('is-held');
function wake(){if(!raf&&(ticking()||(counts.length&&!stopped()))){last=performance.now();raf=requestAnimationFrame(tick)}}
function tick(now){
  raf=0;const dt=Math.max(0,Math.min(now-last,250));last=now;
  if(!stopped())counts=counts.filter(c=>count(c,dt));
  if(ticking()){
    elapsed+=dt;paint();
    if(elapsed>=length&&cur<N-1){autoAt=now;go(cur+1)}
  }
  if(!raf&&(ticking()||(counts.length&&!stopped())))raf=requestAnimationFrame(tick);
}
function paint(){
  const p=still||cards[cur].hasAttribute('data-hold')?1:Math.min(1,elapsed/length);
  fills.forEach((f,i)=>{f.style.transform='scaleX('+(i<cur?1:i>cur?0:p)+')'});
}
function sync(){
  /* press and hold freezes everything. The pause button lets the card finish its way in, so it is never left half empty:
     only the timer and the endless motion stop. */
  const off=hold.user||hold.card,held=!still&&(hold.press||away),calm=held||(!still&&off&&frozen);
  story.classList.toggle('is-held',held);
  story.classList.toggle('is-paused',calm);
  if(calm!==quiet){
    quiet=calm;
    for(const a of story.getAnimations({subtree:true}))if(a.effect.getTiming().iterations===Infinity)quiet?a.pause():a.play();
  }
  story.classList.toggle('is-off',off);
  pauseBtn.setAttribute('aria-label',off?'Play':'Pause');pauseBtn.title=off?'Play (space)':'Pause (space)';
  if(cur>=0)story.classList.toggle('is-waiting',cur===0&&waiting());
  wake();
}

/* ---- count-ups: animate the number inside the final text, then put the exact text back ---- */
function startCounts(card){
  counts=[];if(still||document.hidden)return;
  for(const el of card.querySelectorAll('.cu')){
    const walk=document.createTreeWalker(el,NodeFilter.SHOW_TEXT);let node,m=null;
    while((node=walk.nextNode())&&!(m=node.data.match(/\d[\d,]*(?:\.\d+)?/)));
    const to=m?parseFloat(m[0].replace(/,/g,'')):0;if(!to)continue;
    const row=el.closest('.r'),d=row?parseFloat(getComputedStyle(row).getPropertyValue('--d'))||0:0;
    const c={el,node,text:node.data,at:m.index,len:m[0].length,to,dec:(m[0].split('.')[1]||'').length,group:m[0].includes(','),
      t:-(d*140+(+el.dataset.delay||0)),css:el.style.cssText};
    const w=el.offsetWidth;if(getComputedStyle(el).display==='inline')el.style.display='inline-block';
    el.style.minWidth=w+'px';counts.push(c);count(c,0);
  }
}
function count(c,dt){
  c.t+=dt;const p=Math.min(1,Math.max(0,c.t/1000));
  if(p>=1){c.node.data=c.text;c.el.style.cssText=c.css;return false}
  const v=c.to*(1-Math.pow(1-p,4));
  c.node.data=c.text.slice(0,c.at)+v.toLocaleString('en-US',{minimumFractionDigits:c.dec,maximumFractionDigits:c.dec,useGrouping:c.group})+c.text.slice(c.at+c.len);
  return true;
}
function endCounts(){counts.forEach(c=>count(c,1e9));counts=[]}

/* ---- moving between cards: the state changes at once, the slide is only decoration on top ---- */
const fire=(card,name,detail)=>card.dispatchEvent(new CustomEvent('story:'+name,{bubbles:true,detail}));
function find(i){
  if(typeof i!=='string')return i;
  const s=i.replace(/^#?(?:c-)?/,'');
  return /^\d+$/.test(s)?+s:cards.findIndex(c=>c.id==='c-'+s);
}
function go(target,fromX=0){
  const i=find(target);if(!Number.isInteger(i)||i<0||i>=N)return false;
  const from=cur,old=cards[from],card=cards[i],same=i===from,hadFocus=!!old&&old.contains(document.activeElement);
  settle();endCounts();
  if(old){old.classList.remove('is-active');old.style.transform='';if(!same)old.inert=true}
  cur=i;elapsed=0;length=+card.dataset.duration||7000;answered=false;frozen=away=false;unseen=document.hidden;hold.card=false;hold.focus=false;
  for(const k of ['--bg','--ink','--accent'])story.style.setProperty(k,card.style.getPropertyValue(k));
  $('theme').content=getComputedStyle(card).backgroundColor;
  story.classList.toggle('is-bare',card.hasAttribute('data-bare'));
  void card.offsetWidth;card.inert=false;card.classList.add('is-active');
  if(old&&!same)movedAt=performance.now();
  if(old&&!same&&!still&&!document.hidden)slide(old,card,i<from?-1:1,fromX);
  startCounts(card);
  prevBtn.setAttribute('aria-disabled',i===0);nextBtn.setAttribute('aria-disabled',i===N-1);
  if(hadFocus&&!same)card.focus({preventScroll:true});
  if(old){
    live.textContent=(i+1)+' of '+N+': '+card.getAttribute('aria-label');
    try{history.replaceState(null,'','#'+card.id.slice(2))}catch(e){}
  }
  paint();sync();
  if(old)fire(old,'leave',{index:from,to:i});
  fire(card,'enter',{index:i,from});
  return true;
}
function slide(old,card,dir,fromX){
  const o={duration:MOVE_MS,easing:'cubic-bezier(.22,.88,.26,1)',fill:'both'};
  old.classList.add('is-leaving');story.classList.add('is-moving');
  const moves=[
    card.animate([{transform:'translateX('+dir*100+'%) scale(.88)',borderRadius:'24cqw'},{transform:'none',borderRadius:'0'}],o),
    old.animate([{transform:'translateX('+fromX+'px)',borderRadius:'0'},{transform:'translateX('+dir*-22+'%) scale(.9)',borderRadius:'12cqw'}],o)];
  const timer=setTimeout(()=>settle(),MOVE_MS+10);
  settle=()=>{settle=noop;clearTimeout(timer);moves.forEach(m=>m.cancel());old.classList.remove('is-leaving');story.classList.remove('is-moving')};
}
function bump(dir){
  if(still)return;settle();
  cards[cur].animate([{transform:'none'},{transform:'translateX('+dir*-14+'px)'},{transform:'none'}],{duration:220,easing:'ease-out'});
}
const next=x=>cur<N-1?go(cur+1,x):(bump(1),false);
const prev=x=>cur>0?go(cur-1,x):(bump(-1),false);
/* a tap meant for the old card, landing just after it moved on by itself, must not skip the new one */
const userNext=(x,at=performance.now())=>{if(at-autoAt>180)next(x)};

function setPause(on,who){hold[who]=on;if(!on)hold.user=hold.card=false;frozen=on;sync()}
const toggle=()=>{if(!still)setPause(!(hold.user||hold.card),'user')};
const restart=()=>{hold.user=false;go(0)};

/* ---- pointer: tap, press and hold, swipe ---- */
let gesture=null,surface=false,pressed=null;
function endGesture(){
  const g=gesture;if(!g)return null;gesture=null;clearTimeout(g.timer);
  hold.press=false;story.classList.remove('is-holding');
  const card=cards[g.card],x=g.shift;card.style.transform='';
  g.snap=()=>{if(x)card.animate([{transform:'translateX('+x+'px)'},{transform:'none'}],{duration:180,easing:'ease-out'})};
  sync();return g;
}
const cancelGesture=()=>{const g=endGesture();if(g)g.snap()};
story.addEventListener('pointerdown',e=>{
  if(gesture){cancelGesture();if(!e.isPrimary)return}
  const control=e.target.closest(CONTROL),inCard=!!control&&cards[cur].contains(control);
  /* someone tapping fast through the story did not aim at a button that has only just slid in */
  surface=!control||(inCard&&e.timeStamp-movedAt<250);pressed=null;
  if(!(surface||inCard)||e.button!==0||e.ctrlKey||!e.isPrimary)return;
  const g=gesture={id:e.pointerId,x:e.clientX,y:e.clientY,at:e.timeStamp,dx:0,shift:0,card:cur,touch:e.pointerType!=='mouse',control:!surface,swipe:false,long:false,off:false};
  if(g.control){pressed=control;return} /* a tap belongs to the button; only a swipe that starts on it is ours */
  g.timer=setTimeout(()=>{g.long=true;hold.press=true;story.classList.add('is-holding');sync()},HOLD_MS);
  try{story.setPointerCapture(e.pointerId)}catch(err){}
});
story.addEventListener('pointermove',e=>{
  const g=gesture;if(!g||e.pointerId!==g.id||g.long)return;
  if(!g.touch&&!e.buttons)return cancelGesture();
  const dx=g.dx=e.clientX-g.x,dy=e.clientY-g.y;
  if(!g.swipe&&Math.abs(dy)>TAP_PX&&Math.abs(dy)>Math.abs(dx))g.off=true;
  if(!g.swipe&&!g.off&&Math.abs(dx)>(g.control?TAP_PX:10)&&Math.abs(dx)>Math.abs(dy)){
    g.swipe=true;clearTimeout(g.timer);settle();
    if(g.control){surface=true;try{story.setPointerCapture(e.pointerId)}catch(err){}} /* and its click is swallowed */
  }
  if(g.swipe&&!still){
    const wall=dx>0?g.card===0:g.card===N-1;g.shift=dx*(wall?.15:.6);
    cards[g.card].style.transform='translateX('+g.shift+'px)';
  }
});
story.addEventListener('pointerup',e=>{
  if(!gesture||e.pointerId!==gesture.id)return;
  /* go by the time of the events: on a busy machine the hold timer can fire before a quick release is handled */
  const g=endGesture(),dx=e.clientX-g.x,ms=e.timeStamp-g.at,fast=Math.abs(dx)/ms>.5;
  if(g.swipe||Math.hypot(dx,e.clientY-g.y)>TAP_PX)pressed=null;
  if((ms>=HOLD_MS||g.control)&&!g.swipe||g.off||g.card!==cur)return g.snap();
  if(g.swipe&&Math.abs(dx)>(fast?TAP_PX:SWIPE_PX)){
    if(dx<0?cur<N-1:cur>0)dx<0?next(g.shift):prev(g.shift);else g.snap();
  }else if(Math.abs(dx)<=TAP_PX){
    const box=stage.getBoundingClientRect();
    g.x<box.left+box.width/3?prev():userNext(0,g.at);
  }else g.snap();
});
story.addEventListener('pointercancel',cancelGesture);
/* a swipe that starts on a button takes the capture over from it: only losing it ourselves counts */
story.addEventListener('lostpointercapture',e=>{if(e.target===story)cancelGesture()});
story.addEventListener('contextmenu',e=>{if(gesture&&gesture.touch)e.preventDefault()});
story.addEventListener('dragstart',e=>e.preventDefault());
story.addEventListener('click',e=>{
  /* the click that follows a tap can land on a button of the card that just arrived */
  if(surface&&e.detail>0){e.preventDefault();e.stopPropagation();return}
  /* a button that is still sliding in can move out from under the finger; the tap was for it all the same */
  if(e.detail>0&&pressed&&!pressed.contains(e.target)){const b=pressed;pressed=null;e.preventDefault();e.stopPropagation();b.click();return}
  if(cards[cur].contains(e.target)&&e.target.closest('[data-stop]')){
    if(waiting()){answered=true;elapsed=0}else elapsed=Math.min(elapsed,Math.max(0,length-4500));
    paint();sync();
  }
},true);

/* ---- buttons: a mouse click must not leave focus behind, or space would press the button again ---- */
story.addEventListener('mousedown',e=>{if(e.target.closest('button,a[href],[data-stop]'))e.preventDefault()});
for(const [b,f] of [[prevBtn,()=>prev()],[nextBtn,()=>userNext()],[pauseBtn,toggle],[$('restart'),restart]])b.addEventListener('click',f);

/* ---- keyboard ---- */
const KEYS={ArrowRight:()=>userNext(),PageDown:()=>userNext(),ArrowLeft:()=>prev(),PageUp:()=>prev(),Home:()=>go(0),End:()=>go(N-1)};
addEventListener('keydown',e=>{
  if(e.defaultPrevented||e.metaKey||e.ctrlKey||e.altKey)return;
  const t=e.target instanceof Element?e.target:document.body;
  if(t.closest('input,select,textarea,[contenteditable],[role=slider],[role=radiogroup],[role=listbox]'))return;
  const control=t.closest('button,a[href],summary,[data-stop][tabindex]');
  let f=KEYS[e.key];
  if(e.key===' '&&!control)f=toggle;
  if(e.key==='Enter'&&!control)f=KEYS.ArrowRight;
  if(!f)return;
  e.preventDefault();if(!e.repeat)f();
});
/* keep a card in place while someone is on one of its controls with the keyboard */
const checkFocus=()=>{if(cur<0)return;hold.focus=!!cards[cur].querySelector(':focus-visible');wake()};
document.addEventListener('focusin',checkFocus);
document.addEventListener('focusout',()=>setTimeout(checkFocus));

/* ---- page ---- */
document.addEventListener('visibilitychange',()=>{
  hold.hidden=document.hidden;
  if(document.hidden)cancelGesture();
  else if(unseen)return go(cur); /* opened in a background tab: play the entrance now */
  away=document.hidden;
  sync();
});
addEventListener('blur',cancelGesture);
addEventListener('hashchange',()=>{const i=find(location.hash);if(i!==cur)go(i)});
function fit(){
  if(!innerHeight)return; /* loaded in a frame that is still hidden: a resize comes when it shows */
  const w=innerWidth,h=innerHeight,short=h<616&&!(w<=600&&w/h<=.75);
  story.classList.toggle('is-short',short);story.style.setProperty('--fit',((h-16)/600).toFixed(4));
}
addEventListener('resize',fit);
function setMotion(){
  still=forced||motion.matches;root.classList.toggle('is-static',still);
  if(still){settle();endCounts()}
  if(cur>=0){paint();sync()}
}
motion.addEventListener('change',setMotion);

/* a card may move the story on from its own timer; count that as automatic, a click on its button as the user */
const byUser=()=>/^(click|pointer|mouse|touch|key)/.test((window.event||{}).type||'');
window.Story={next(){if(!byUser())autoAt=performance.now();next()},prev(){prev()},go(i){return go(i)},pause(){setPause(true,'card')},resume(){setPause(false,'card')},restart,
  get index(){return cur},get count(){return N},get still(){return still},get paused(){return hold.user||hold.card}};

/* card scripts come after this one and add their listeners first */
document.addEventListener('DOMContentLoaded',()=>{
  fit();setMotion();cards.forEach(c=>{c.inert=true});
  if(!location.hash||!go(location.hash))go(0);
});
})();
"""


def _say(msg):
    print(f"story: {msg}", file=sys.stderr)


def _css_value(v, default):
    v = str(v or default)
    return default if re.search(r'[;<>{}"\\]', v) else v


def _clamp_ms(v):
    try:
        return int(min(MAX_MS, max(MIN_MS, float(v))))
    except (TypeError, ValueError):
        return DEFAULT_MS


def _load_modules(debug=False):
    mods = []
    for name in CARD_MODULES:
        try:
            mods.append(importlib.import_module(f".{name}", __package__))
        except Exception as e:
            missing = isinstance(e, ModuleNotFoundError) and e.name == f"{__package__}.{name}"
            _say(f"{name} {'is missing' if missing else 'failed to load: ' + type(e).__name__}")
            if debug and not missing:
                traceback.print_exc()
    return mods


def collect_cards(S, only=None, debug=False, modules=None):
    """Build every card in story order. Returns (cards, css list, js list)."""
    mods = _load_modules(debug) if modules is None else modules
    makers = {}
    for m in mods:
        makers.update(getattr(m, "CARDS", {}))
    cards, skipped = [], []
    for cid in CARD_ORDER:
        if only and cid not in only:
            continue
        fn = makers.get(cid)
        if fn is None:
            skipped.append(f"{cid} (not built)")
            continue
        try:
            card = fn(S)
        except Exception as e:
            skipped.append(f"{cid} ({type(e).__name__})")
            if debug:
                traceback.print_exc()
            continue
        if not card or not card.get("html"):
            skipped.append(f"{cid} (no data)")
            continue
        cards.append({**card, "id": cid})
    if skipped:
        _say("skipped cards: " + ", ".join(skipped))
    return cards, [getattr(m, "CSS", "") for m in mods], [getattr(m, "JS", "") for m in mods]


BUBBLE = ('<svg viewBox="0 0 200 170" aria-hidden="true" focusable="false"><path d="M50 0h100a50 50 0 0 1 50 50v45a50 50 0 0 1-50 '
          '50H72c-13 15-32 23-58 25 12-10 17-20 15-31A50 50 0 0 1 0 95V50A50 50 0 0 1 50 0z"/></svg>')


def _icon(path, cls=""):
    return f'<svg class="{cls}" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="{path}"/></svg>'


def _card_html(c):
    bg, ink, accent = (_css_value(c.get(k), FALLBACK[k]) for k in ("bg", "ink", "accent"))
    ms = _clamp_ms(c.get("duration"))
    # The first card, and any card with 'hold': True, waits for a tap
    flags = " data-hold" if c["id"] == "intro" or c.get("hold") else ""
    # 'bare': True leaves out the soft band of card colour behind the header, for art that runs up there
    flags += " data-bare" if c.get("bare") else ""
    return (f'<section class="card" id="c-{c["id"]}" role="group" aria-roledescription="card" tabindex="-1" '
            f'aria-label="{esc(c.get("label") or c["id"])}" data-duration="{ms}"{flags} '
            f'style="--bg:{bg};--ink:{ink};--accent:{accent};--dur:{ms}ms">{c["html"]}</section>')


def _inline(text, tag):
    """Keep a closing tag inside the text from ending the block early."""
    return re.sub(rf"</(?={tag})", r"<\\/", text, flags=re.I)


def _page(cards, css, js, title, tag):
    first = cards[0]
    colours = ";".join(f"--{k}:{_css_value(first.get(k), FALLBACK[k])}" for k in ("bg", "ink", "accent"))
    # Each script is separate, so an error in one cannot stop the others
    scripts = "\n".join(f"<script>{_inline(s, 'script')}</script>" for s in [JS, *js] if s.strip())
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="{CSP}">
<meta name="theme-color" id="theme" content="{_css_value(first.get('bg'), FALLBACK['bg'])}">
<link rel="icon" href="data:,">
<title>{esc(title)}</title>
<script>document.documentElement.className='js'</script>
<style>{_inline(chr(10).join([CSS, AVATAR_CSS, *css]), 'style')}</style>
</head>
<body>
<main id="story" style="{colours}" aria-label="{esc(title)}">
<div class="story-backdrop" aria-hidden="true">{BUBBLE}{BUBBLE}</div>
<div id="stage">
<div id="hud">
<div id="bars" aria-hidden="true">{'<i><b></b></i>' * len(cards)}</div>
<div class="row"><span class="tag" aria-hidden="true">{BUBBLE}{esc(tag)}</span>
<button type="button" id="restart" data-stop aria-label="Start again" title="Start again">{_icon('M12 5V1.6L6.6 6 12 10.4V7.2a5.7 5.7 0 1 1-5.7 5.7H4.1A7.9 7.9 0 1 0 12 5z')}</button>
<button type="button" id="pause" data-stop aria-label="Pause" title="Pause (space)">{_icon('M7 4.5h3.4v15H7zm6.6 0H17v15h-3.4z', 'bars')}{_icon('M7.5 4.2v15.6L20 12z', 'play')}</button></div>
</div>
{chr(10).join(_card_html(c) for c in cards)}
</div>
<button type="button" class="story-nav" id="prev" data-stop aria-label="Previous card">{_icon('M14.5 5.5 8 12l6.5 6.5')}</button>
<button type="button" class="story-nav" id="next" data-stop aria-label="Next card">{_icon('M9.5 5.5 16 12l-6.5 6.5')}</button>
<div class="story-turn" aria-hidden="true">{_icon('M8.5 2.5h7a2 2 0 0 1 2 2v15a2 2 0 0 1-2 2h-7a2 2 0 0 1-2-2v-15a2 2 0 0 1 2-2zM11 18.6h2')}Turn your phone upright</div>
<div id="live" class="sr" aria-live="polite" aria-atomic="true"></div>
</main>
{scripts}
</body>
</html>
"""


def render_story(S, report_href=None, only=None, debug=False, modules=None):
    """Turn the story data dict into one self-contained HTML page."""
    S = dict(S)
    if report_href:
        S["report_href"] = str(report_href)
    cards, css, js = collect_cards(S, only=only, debug=debug, modules=modules)
    if not cards:
        raise ValueError("No story cards could be built from this data")
    period = str(S.get("period_label") or "")
    return _page(cards, css, js, f"Your {period} in texts".replace("  ", " "), period or "Your texts")


def generate_story(report_kwargs, df=None, df_all=None, report_href=None, photos=True):
    """Build the story page from the same inputs as report.generate_report.

    photos=False: no pictures of people or groups anywhere in the page, only initials.
    """
    from .data import build_story_data
    S = build_story_data(report_kwargs, df=df, df_all=df_all, photos=photos)
    return render_story(S, report_href=report_href)


def save_story(html, filename="story.html"):
    """Write the page to the output folder and return its path."""
    from config import OUTPUT_DIR
    path = Path(OUTPUT_DIR) / filename
    path.write_text(html, encoding="utf-8")
    print(f"Story saved to: {path}")
    return path
