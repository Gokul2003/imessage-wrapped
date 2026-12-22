"""The long report: one scrolling page with every number, in the look of the story (story/).

The page is a single file without scripts: charts are HTML and SVG, icons are inline, photos are data
URIs, and a Content-Security-Policy blocks everything else. Each section is one function that returns
its markup, or '' when its numbers are missing; a section that fails is left out, never the page.

Every section says which messages it is about: all of them, one-on-one chats, or group chats.
"""
import calendar
import datetime as _dt
import html as _html
import math
import re
import sys
import unicodedata
from types import SimpleNamespace

import pandas as pd

from config import MIN_TWO_WAY_RATIO, OUTPUT_DIR, UNSAVED_MIN_EACH_WAY

WORDS_PER_NOVEL = 80000     # as in the story

# ---------------------------------------------------------------------------
# Formatting helpers, also used by the story. None in -> None out; callers leave the element out.
# ---------------------------------------------------------------------------

def esc(s):
    return _html.escape('' if s is None else str(s), quote=True)


_EMAIL = re.compile(r'[^\s@]+@[^\s@]+\.[^\s@]+')


def mask_name(name):
    """The name to show for a person. An email address is never shown."""
    if name is None or (not isinstance(name, str) and pd.isna(name)):
        return None
    s = str(name).strip()
    if not s:
        return None
    return 'Unsaved contact' if _EMAIL.search(s) else s


def num(v):
    """float(v), or None for None/NaN/inf/non-numeric."""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def fmt_int(v):
    n = num(v)
    return None if n is None else f"{int(round(n)):,}"


def fmt_compact(v):
    n = num(v)
    if n is None:
        return None
    a = abs(n)
    for div, suf in ((1e9, 'B'), (1e6, 'M'), (1e3, 'k')):
        if a >= div:
            m = n / div
            s = f"{m:.0f}" if abs(m) >= 100 else f"{m:.1f}".rstrip('0').rstrip('.')
            return f"{s}{suf}"
    return f"{int(round(n))}"


def fmt_pct(v):
    n = num(v)
    if n is None:
        return None
    if abs(n) <= 1:
        n *= 100
    return f"{n:.1f}%" if abs(n) < 10 else f"{n:.0f}%"


def fmt_dur(minutes):
    """A reply time as the story shows it: '22 sec', '2 min', '1.5 hours'."""
    n = num(minutes)
    if n is None or n < 0:
        return None
    sec = n * 60
    if sec < 90:
        return f"{max(1, int(round(sec)))} sec"
    if sec < 5400:
        return f"{int(round(n))} min"
    hours = f"{n / 60:.1f}"
    return f"{hours[:-2] if hours.endswith('.0') else hours} hours"


def fmt_hour(h):
    n = num(h)
    if n is None:
        return None
    h = int(n) % 24
    return f"{12 if h % 12 == 0 else h % 12} {'AM' if h < 12 else 'PM'}"


def to_date(v):
    """Coerce str/date/datetime/Timestamp/datetime64 to datetime.date (or None)."""
    if v is None:
        return None
    if isinstance(v, _dt.date) and not isinstance(v, _dt.datetime):
        return v
    try:
        ts = pd.Timestamp(v)
    except (TypeError, ValueError):
        return None
    return None if pd.isna(ts) else ts.date()


def fmt_date(v):
    d = to_date(v)
    return None if d is None else f"{d:%b} {d.day}, {d.year}"


def fmt_month(v):
    d = to_date(v)
    return None if d is None else f"{d:%b %Y}"


def fmt_md(v):
    d = to_date(v)
    return None if d is None else f"{d:%b} {d.day}"


def fmt_range(a, b):
    """'Jan 3 – Aug 4, 2026' or 'Dec 28, 2025 – Jan 4, 2026'."""
    da, db = to_date(a), to_date(b)
    if da is None or db is None:
        return None
    if da == db:
        return fmt_date(da)
    return f"{fmt_md(da) if da.year == db.year else fmt_date(da)} – {fmt_date(db)}"


# ---------------------------------------------------------------------------
# Looks. Palette, type and the chat bubbles are the story's.
# ---------------------------------------------------------------------------

CSP = ("default-src 'none'; style-src 'unsafe-inline'; img-src data:; base-uri 'none'; form-action 'none'")

CSS = """
:root{color-scheme:light;
  --cobalt:#2B4BFF;--coral:#FF5A3C;--lime:#D4FF3A;--pink:#FF9BD2;--violet:#6B2BFF;--teal:#00C2A8;--sun:#FFC21A;--ink:#0E0E10;--cream:#FFF3E0;
  --lilac:#C5CBFF;--line:color-mix(in srgb,currentColor 16%,transparent);
  --m:clamp(12px,2.6vw,40px);--pad:clamp(16px,4vw,56px)}
*,*::before,*::after{box-sizing:border-box}
html{-webkit-text-size-adjust:100%;text-size-adjust:100%}
body{margin:0;overflow-x:clip;background:var(--cream);color:var(--ink);-webkit-font-smoothing:antialiased;
  font:500 17px/1.45 -apple-system,BlinkMacSystemFont,"SF Pro Display","Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif}
h1,h2,h3,p,ol,ul,dl,dd{margin:0;padding:0}
ol,ul{list-style:none}
b,h1,h2,h3{font-weight:800}
small{font-size:15px;font-weight:500;line-height:1.35}
.wrap{max-width:1040px;margin:0 auto;container-type:inline-size}
.plain{padding:clamp(72px,10vw,136px) calc(var(--m) + var(--pad)) 0}
.plain + .band{margin-top:clamp(72px,10vw,136px)}

/* type */
h2,.big,h1,.end{font-weight:900;letter-spacing:-.045em;line-height:.95;text-wrap:balance}
h2{font-size:clamp(35px,6.3cqi + 18px,84px);max-width:13em;overflow-wrap:anywhere}
h3{font-size:22px;letter-spacing:-.02em;line-height:1.15}
.big{display:block;font-size:min(var(--max,64px),100cqi/var(--em));font-variant-numeric:tabular-nums;overflow-wrap:anywhere}
b.big{white-space:nowrap}
.scope{display:inline-block;margin-bottom:18px;padding:5px 12px 6px;border-radius:14px 14px 14px 0;background:var(--ink);color:var(--cream);font-size:15px;font-weight:700;line-height:1.2}
.lede{margin-top:20px;text-wrap:pretty;max-width:34em;font-size:clamp(18px,2.2cqi,21px)}
h2 ~ :not(.lede){margin-top:clamp(32px,5cqi,56px)}
.n{font-size:clamp(20px,2.6cqi,26px);font-weight:800;letter-spacing:-.02em;font-variant-numeric:tabular-nums}
bdi{overflow-wrap:anywhere}
.nw{white-space:nowrap}

/* the motif: a chat bubble with its tail on the left (received) or the right (sent) */
.bub,.band{position:relative;border-radius:var(--r);background:var(--c)}
.bub{--r:clamp(22px,3cqi,34px);--t:16px;--c:#fff}
.bub.l,.band.l{border-bottom-left-radius:0}
.bub.r,.band.r{border-bottom-right-radius:0}
.bub::after,.band::after{content:"";position:absolute;bottom:0;width:var(--t);height:var(--t)}
.bub.l::after,.band.l::after{right:calc(100% - .5px);background:radial-gradient(circle at 0 0,transparent calc(var(--t) - .5px),var(--c) var(--t))}
.bub.r::after,.band.r::after{left:calc(100% - .5px);background:radial-gradient(circle at 100% 0,transparent calc(var(--t) - .5px),var(--c) var(--t))}
.band{--r:clamp(32px,4.4vw,64px);--t:calc(var(--m)*.85);margin:var(--m);padding:clamp(48px,7vw,96px) var(--pad)}
.coral{--c:var(--coral)}.violet{--c:var(--violet);color:var(--cream)}.pink{--c:var(--pink)}.ink{--c:var(--ink);color:var(--cream)}
.violet h2{color:var(--lime)}
.ink .scope,.violet .scope{background:var(--cream);color:var(--ink)}

/* faces */
.face{--av:48px;display:inline-flex;flex:none;align-items:center}
.pile{display:flex;gap:6px}
.pile .av{--av:clamp(36px,5cqi,48px)}
.who{min-width:0;font-weight:700;line-height:1.2;letter-spacing:-.01em}
.who small{display:block;margin-top:3px;letter-spacing:0;text-wrap:balance}

/* hero */
.hero{--c:var(--cobalt);color:var(--cream);padding-top:clamp(22px,3vw,36px)}
.hero .top{display:flex;align-items:center;gap:8px;font-size:15px;font-weight:700}
.top svg{width:20px;fill:currentColor}
h1{margin-top:clamp(40px,9cqi,88px);font-size:clamp(30px,6cqi,60px)}
.total{--max:300px;margin:.02em 0 0 -.04em;padding-bottom:.14em;color:var(--lime);line-height:.9;letter-spacing:-.055em}
.under{text-wrap:balance;line-height:1.2;font-size:clamp(20px,3.4cqi,32px);font-weight:800;letter-spacing:-.02em}
.duo{display:flex;gap:20px;margin-top:clamp(36px,6cqi,64px)}
.duo .bub{--max:clamp(44px,6vw,80px);container-type:inline-size;flex:var(--share) 1 0;min-width:300px;padding:22px 26px 24px;color:var(--ink);--c:var(--cream)}
.duo .bub.r{--c:var(--coral)}
.duo .big{margin:18px 0 4px}
.duo p{font-weight:700;text-wrap:balance}

/* who sent what */
.talk{display:grid;gap:12px}
.talk .bub{--max:clamp(44px,9vw,112px);container-type:inline-size;width:max(calc(var(--share)*100%),min(250px,100%));padding:clamp(18px,3cqi,32px) clamp(20px,3.4cqi,36px);font-weight:700;--c:var(--lilac)}
.talk .bub.r{justify-self:end;--c:var(--cobalt);color:var(--cream)}
.talk .big{margin:.06em 0 .1em}
.facts{display:grid;grid-template-columns:repeat(auto-fit,minmax(clamp(110px,22cqi,200px),1fr));gap:28px clamp(16px,3cqi,36px)}
.facts>div{display:flex;flex-direction:column-reverse;justify-content:flex-end;gap:8px;padding-top:16px;border-top:2px solid currentColor;container-type:inline-size}
.facts dt{max-width:15em;line-height:1.3}
.facts .big{--max:56px;line-height:1}

/* people */
.star{--c:var(--violet);--max:160px;display:grid;grid-template-columns:minmax(0,1fr) auto;align-items:center;gap:clamp(20px,5cqi,56px);padding:clamp(24px,5cqi,56px);color:var(--cream)}
.star>div{container-type:inline-size}
.star .face{--av:clamp(120px,30cqi,300px)}
.star .big{color:var(--lime);padding-bottom:.12em}
.name{line-height:.92}
.pills{display:flex;flex-wrap:wrap;gap:8px;margin-top:20px}
.pills:empty{display:none}
.pills span{padding:7px 14px;border-radius:99px;background:var(--cream);color:var(--ink);font-size:15px;font-weight:700;line-height:1.2}
.ranks li,.list li{display:grid;align-items:center;gap:0 16px;padding:12px 0;border-top:1px solid var(--line)}
.ranks li{grid-template-columns:22px 48px minmax(0,5fr) minmax(0,8fr) 5em}
.rank{font-weight:800;font-variant-numeric:tabular-nums}
.ranks .who,.list .who{font-size:19px}
.ranks b,.list b{font-size:19px;text-align:right;font-variant-numeric:tabular-nums}
.bar i{display:block;height:16px;min-width:6px;border-radius:8px;background:var(--violet)}

/* balance */
.ends{display:grid;grid-template-columns:auto 1fr auto 1fr auto;gap:12px;margin-left:calc(26% + 16px);padding-right:calc(3.6em + 16px);font-size:15px;font-weight:600}
.ends span:nth-child(2){text-align:right;padding-right:8px}.ends span:nth-child(4){padding-left:8px}
.ends span:nth-child(odd){font-weight:800}
.ropes{--row:60px;margin-top:8px!important}
.ropes li{display:grid;grid-template-columns:26% minmax(0,1fr) 3.6em;align-items:center;gap:16px}
.ropes b{text-align:right;font-size:19px;font-variant-numeric:tabular-nums}
.rope{position:relative;height:var(--row);margin:0 24px;background:linear-gradient(var(--line),var(--line)) center/100% 2px no-repeat}
.rope::before{content:"";position:absolute;inset:0 auto 0 calc(50% - 1px);width:2px;background:var(--ink)}
.rope i{position:absolute;top:calc(50% - 8px);height:16px;background:var(--lilac)}
.rope i.you{background:var(--cobalt)}
.pos{position:absolute;top:50%;translate:-50% -50%;line-height:0}
.pos .av{box-shadow:0 0 0 3px var(--cream)}

/* groups */
.first{display:flex;align-items:center;gap:clamp(18px,4cqi,44px)}
.first>div{flex:1;min-width:0;container-type:inline-size}
.first .face{--av:clamp(104px,24cqi,232px)}
.first .big{--max:80px;margin-bottom:.14em}
.list{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,400px),1fr));gap:0 clamp(24px,5cqi,56px)}
.list li{grid-template-columns:22px 48px minmax(0,1fr) auto;border-top-width:2px}
.talker{--c:var(--ink);display:flex;align-items:center;gap:18px;width:fit-content;max-width:min(100%,620px);margin-left:auto;padding:18px 26px 18px 20px;color:var(--cream);font-size:19px;line-height:1.35}
.talker .face{--av:72px}
.talker p b{color:var(--lime)}

/* over time */
.cols{display:flex;gap:clamp(3px,1cqi,12px);height:clamp(260px,40cqi,400px)}
.cols li{flex:1;min-width:0;display:flex;flex-direction:column;text-align:center;font-size:15px;font-weight:700}
.cols div{flex:1;display:flex;flex-direction:column;justify-content:flex-end}
.cols b{font-variant-numeric:tabular-nums;white-space:nowrap;margin:0 -8px 6px}
.cols i{flex:none;height:calc((100% - 34px)*var(--h));border-radius:clamp(5px,1cqi,12px) clamp(5px,1cqi,12px) 0 0;
  background:linear-gradient(to top,var(--cobalt) calc(var(--you)*100% - 1px),var(--cream) 0 calc(var(--you)*100% + 1px),var(--lilac) 0)}
.cols li>span{padding-top:8px;border-top:2px solid var(--ink);margin:0 calc(clamp(3px,1cqi,12px)*-.5)}
.best b{justify-self:center;align-self:center;padding:4px 10px;border-radius:12px 12px 12px 0;background:var(--ink);color:var(--cream)}
.key{display:flex;flex-wrap:wrap;gap:6px 20px;margin-top:18px!important;font-size:15px;font-weight:700}
.key span::before{content:"";display:inline-block;width:14px;height:14px;margin-right:8px;border-radius:5px 5px 5px 0;vertical-align:-2px;background:var(--lilac)}
.key .you::before{background:var(--cobalt);border-radius:5px 5px 0}
.tiles{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,230px),1fr));gap:clamp(20px,3cqi,32px) 24px}
.years{grid-template-columns:repeat(3,minmax(0,1fr))}
.tiles>li{display:grid;grid-template:auto auto auto 1fr/auto minmax(0,1fr);column-gap:14px}
.tiles .face{--av:64px;grid-row:1/5;align-self:start}
.tiles .who{font-size:20px}
.count{font-size:15px;font-variant-numeric:tabular-nums}
.tiles .who small{margin:4px 0 2px;font-weight:700;white-space:nowrap}
.more{grid-column:2/-1;margin-top:6px;font-size:15px;line-height:1.45}
.lines li{display:grid;grid-template-columns:48px minmax(0,170px) minmax(0,1fr) 176px;align-items:center;gap:0 16px}
.lines svg{display:block;width:100%;height:76px;fill:var(--cobalt);border-bottom:2px solid var(--ink)}
.lines li + li{margin-top:16px}
.lines .peak{fill:var(--coral)}
.lines .top{display:block;white-space:nowrap;font-size:15px;font-weight:500}
.lines .top b{font-size:19px;font-variant-numeric:tabular-nums}
.axis{position:relative;height:24px;margin:8px 192px 0 250px!important;font-size:15px;font-weight:600}
.axis span{position:absolute;translate:-50% 0}

/* rhythm */
.grid{display:grid;grid-template-columns:3em repeat(24,minmax(0,1fr));gap:clamp(2px,.4cqi,5px);align-items:center;font-size:15px;font-weight:600}
.grid b{font-weight:700}
.grid i{height:clamp(24px,4.4cqi,44px);border-radius:clamp(3px,.7cqi,8px);background:color-mix(in srgb,var(--cream) calc(8% + var(--v)*88%),var(--violet))}
.grid .peak{background:var(--lime);outline:2px solid var(--lime)}
.grid span{padding-top:4px}

/* records */
.cards{display:flex;flex-wrap:wrap;gap:24px}
.cards>.bub{flex:1 1 280px;display:flex;flex-direction:column;align-items:flex-start;padding:26px 26px 28px;container-type:inline-size}
.cards .scope{background:color-mix(in srgb,currentColor 14%,transparent);color:inherit}
.day{--c:var(--ink);color:var(--cream)}.streak{--c:var(--sun)}.reply{--c:var(--teal)}
.leaf{display:flex;flex-direction:column;align-items:center;align-self:stretch;margin:22px 0;border-radius:18px;overflow:hidden;background:var(--cream);color:var(--ink);font-weight:800}
.leaf span:first-child{align-self:stretch;padding:9px;background:var(--coral);text-align:center}
.leaf b{font-size:128px;font-weight:900;line-height:1;letter-spacing:-.06em}
.leaf span:last-child{padding-bottom:14px}
.streak .big{--max:168px;margin-top:22px;letter-spacing:-.06em}
.with{display:flex;align-items:center;gap:12px;margin-top:auto;padding-top:20px;font-weight:700;line-height:1.25}
.reply .bub{--c:var(--ink);--r:22px;margin-top:18px;padding:12px 20px 14px;color:var(--cream);font-weight:700}
.reply .bub.l{--c:var(--cream);color:var(--ink);margin-top:22px}
.reply .bub.r{align-self:flex-end;margin-bottom:22px}
.reply .bub b{display:block;font-size:46px;font-weight:900;line-height:1;letter-spacing:-.05em}

/* emoji */
.giant{font-size:clamp(170px,36cqi,380px);line-height:1.1;margin:8px 0 0 -.06em!important}
.next{justify-self:stretch}
@media (min-width:761px){
  .pink .wrap{display:grid;grid-template-columns:minmax(0,1fr) auto;column-gap:40px;justify-items:start;align-content:center}
  .pink .giant{grid-area:1/2/5/3;align-self:center;margin:0!important}
}
.emojis{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:20px 12px;margin-top:18px!important}
.emojis span{display:block;font-size:clamp(40px,6cqi,56px);line-height:1.2}
.emojis b{font-size:19px;font-variant-numeric:tabular-nums}

/* insights */
.notes{columns:3 280px;column-gap:24px}
.notes>.bub{break-inside:avoid;margin:0 0 24px 0;padding:22px 24px 24px}
.notes header{display:flex;align-items:center;gap:14px;margin-bottom:12px}
.notes small{display:block}
.notes li{display:flex;gap:12px;margin-top:14px}
.notes li .face{--av:40px}
details{margin-top:4px!important}
summary{display:inline-block;margin-bottom:24px;padding:10px 20px;border-radius:99px;background:var(--ink);color:var(--cream);font-weight:700;cursor:pointer;list-style:none}
summary::-webkit-details-marker{display:none}
:focus-visible{outline:3px solid var(--cobalt);outline-offset:3px}

/* ending */
.end{font-size:clamp(29px,6.6cqi + 10px,76px)}
.end span{display:block}
.end em{display:block;font-style:normal;color:var(--lime)}
.method{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,400px),1fr));gap:40px clamp(32px,6cqi,72px);margin-top:clamp(48px,8cqi,88px);font-size:15px}
.method h2,caption{margin:0 0 14px;font-size:20px;font-weight:800;letter-spacing:-.02em;line-height:1.2;text-align:left}
.method p{margin-top:10px!important}
table{width:100%;border-collapse:collapse;align-self:start}
thead :is(th,td){white-space:nowrap}
th,td{padding:9px 0 9px 18px;border-top:1px solid var(--line);font-weight:500;text-align:right;vertical-align:top;font-variant-numeric:tabular-nums}
tbody th{padding-left:0;text-align:left}
thead :is(th,td){border:0;font-weight:700}

@media (max-width:900px){
  .ends{grid-template-columns:auto auto auto;justify-content:space-between}
  .ends span:nth-child(even){display:none}
}
@media (max-width:760px){
  .duo{flex-direction:column;align-items:flex-start;gap:14px}
  .duo .bub{width:max(calc(var(--share)*100%),min(100%,270px));min-width:0;flex:none}
  .duo .bub.r{align-self:flex-end}
  .star{grid-template-columns:minmax(0,1fr)}
  .star .face{grid-row:1;--av:min(56cqi,240px)}
  .ranks li{grid-template-columns:22px 48px minmax(0,1fr) auto;row-gap:8px}
  .ranks .bar{grid-area:2/3/3/5}
  .ends{margin-left:0;padding-right:0}
  .ropes{--row:50px}
  .ropes .face{--av:42px}
  .ropes li{grid-template-columns:minmax(0,1fr) auto;gap:0 12px;padding-top:10px}
  .ropes .rope{grid-area:2/1/3/3}
  .facts>div:nth-child(odd):last-child{grid-column:1/-1;flex-direction:row-reverse;justify-content:flex-end;align-items:center;gap:18px}
  .facts>div:nth-child(odd):last-child .big{font-size:56px}
  .tiles{grid-template-columns:minmax(0,1fr);gap:0}
  .tiles>li{grid-template:auto auto/48px minmax(0,1fr) auto;align-items:center;gap:0 16px;padding:10px 0;border-top:1px solid var(--line)}
  .tiles .face{--av:48px;grid-row:1;align-self:center}
  .more{margin-top:2px}
  .tiles .who{font-size:19px}
  .count{font-size:19px;font-weight:800}
  .count span{display:none}
  .lines li{grid-template-columns:44px minmax(0,1fr)}
  .lines .face{--av:44px;grid-row:1/3}
  .lines .top{grid-area:2/2}
  .lines svg{grid-area:3/1/4/3;height:52px;margin-top:8px}
  .axis.dense span:nth-last-child(even){display:none}
  .axis{margin:8px 0 0!important}
  .many b{visibility:hidden}
  .many .best b{visibility:visible}
  .dense li:nth-last-child(even)>span{color:transparent}
}
@media (max-width:480px){
  .first{flex-direction:column;align-items:flex-start}
  .first>div{flex:none;width:100%}
  .cols li{font-size:13px}
  :is(.ranks,.list) li{grid-template-columns:23px 42px minmax(0,1fr) auto;column-gap:12px}
  :is(.ranks,.list) .face{--av:42px}
  :is(.ranks,.list) .who{font-size:17px}
  .talker{gap:14px;padding:16px 20px 16px 16px;font-size:17px}
  .talker .face{--av:56px}
  tbody th{width:100%}
  th,td{padding-left:12px}
  thead{font-size:13px}
  .grid{grid-template-columns:2.4em repeat(24,minmax(0,1fr))}
}
@media (max-width:360px){
  .many:not(.dense) li>span>span{display:none}
  .list li{grid-template-columns:14px 40px minmax(0,1fr) auto;column-gap:10px}
  .list .face{--av:40px}
  .list :is(.rank,.face){grid-row:1/3}
  .list .who{display:contents;font-size:17px}
  .list bdi{grid-area:1/3;align-self:end}
  .list li>b{grid-area:1/4;align-self:end}
  .list .who small{grid-area:2/3/3/5}
}
@media print{.band,.bub,i,.av,svg{-webkit-print-color-adjust:exact;print-color-adjust:exact}.plain,.band{break-inside:avoid-page}}
"""


# ---------------------------------------------------------------------------
# Small pieces of markup
# ---------------------------------------------------------------------------

def _s(n, one, many=None):
    """'1 message', '1,204 messages'."""
    return f"{int(round(n)):,} {one if round(n) == 1 else many or one + 's'}"


def _name(name):
    """A name inside a sentence; bdi keeps Arabic and Hebrew names from turning the sentence around."""
    return f'<bdi>{esc(name)}</bdi>'


def _em(text):
    """Roughly how wide a text is in the heavy display type, in em. CSS divides the room by it."""
    wide = {'W': 1, 'F': 1}
    return sum(.3 if c in " ,.'’-·ijlItf" else .9 if c in 'MWmw' else wide.get(unicodedata.east_asian_width(c), .63)
               for c in str(text)) or 1


def _big(text, tag='b', cls='big'):
    """Text that is as large as its column allows (.big in the CSS). Only names (h3) break between words."""
    em = max(_em(word) for word in str(text).split() or ['0']) if tag == 'h3' else _em(text)
    return f'<{tag} class="{cls}" style="--em:{em:.2f}">{_name(text)}</{tag}>'


def _face(ctx, name, photo=''):
    """Photo or initials next to a name that is written out, so screen readers skip it."""
    return f'<span class="face" aria-hidden="true">{ctx.avatar(name, photo)}</span>'


def _facts(items):
    """A row of plain figures. items: (value, text under it)."""
    return '<dl class="facts">' + ''.join(
        f'<div><dt>{esc(text)}</dt><dd>{_big(value)}</dd></div>' for value, text in items if value) + '</dl>'


ALL, ONE, GROUP = 'All messages', 'One-on-one', 'Group chats'
ONE_ON_ONE = '<span class="nw">one-on-one</span>'       # browsers break lines at its hyphens


def _section(key, scope, title, body, lede='', band=''):
    """title and lede are markup. band: classes of a coloured section, which looks like one big message."""
    scope = f'<p class="scope">{scope}</p>' if scope else ''
    lede = f'<p class="lede">{lede}</p>' if lede else ''
    return (f'<section id="{key}" class="{band or "plain"}" aria-labelledby="h-{key}"><div class="wrap">'
            f'{scope}<h2 id="h-{key}">{title}</h2>{lede}{body}</div></section>\n')


# ---------------------------------------------------------------------------
# What the sections work with
# ---------------------------------------------------------------------------

def _rows(table):
    """A DataFrame as a list of dicts; [] when there is none."""
    return table.to_dict('records') if isinstance(table, pd.DataFrame) else []


def _build_ctx(stats, top_contacts, top_groups, top_by_year, monthly_top, charts=None, emojis=None, insights=None,
               photos=None, initials=None, top_photo=None):
    from story.words import avatar      # late: the story package imports this module

    faces = {'photos': photos or {}, 'initials': initials or {}}
    is_year = stats.get('mode') == 'year'
    first, last = to_date(stats.get('first_date')), to_date(stats.get('last_date'))
    people = [dict(name=mask_name(r['contact_name']), total=int(r['total_messages']), sent=int(r['sent']),
                   first=to_date(r.get('first_message'))) for r in _rows(top_contacts)]
    people.sort(key=lambda p: -p['total'])

    groups = _rows(top_groups) or stats['group'].get('top') or []
    groups = [{**g, 'photo': g['photo'] if isinstance(g.get('photo'), str) else None} for g in groups]    # no NaN

    # Who was first in each period: [(period, [(name, messages), ...])], periods as in the story
    leaders = {}
    if is_year:
        for r in _rows(monthly_top):
            leaders.setdefault(int(r['month']), []).append((mask_name(r['contact_name']), int(r['count'])))
    else:
        for r in _rows(top_by_year):
            leaders.setdefault(int(r['year']), []).append((mask_name(r['contact_name']), int(r['total_messages'])))
    leaders = [(k, sorted(v, key=lambda x: (-x[1], x[0]))[:3]) for k, v in sorted(leaders.items())]

    return SimpleNamespace(
        stats=stats, is_year=is_year, year=stats.get('focus_year'), first=first, last=last,
        total=stats['total_messages'], sent=stats['total_sent'], received=stats['total_received'],
        direct=stats['direct'], group=stats['group'], groups=groups,
        people=people, top_photo=top_photo or '', leaders=leaders, charts=charts or {}, emojis=emojis, insights=insights,
        partial_year=bool(last) and (last.month, last.day) != (12, 31),
        partial_month=bool(last) and last.day != calendar.monthrange(last.year, last.month)[1],
        zone=str(stats.get('timezone') or '').replace('_', ' '),
        avatar=lambda name, photo='': avatar(faces, name, photo=photo))


def _series(ctx, key):
    """The series of a chart (see visualize.py), or [] when there is none."""
    return list(getattr(ctx.charts.get(key), 'data', None) or [])


def _period(ctx):
    return str(ctx.year) if ctx.is_year else str(ctx.first.year) if ctx.first.year == ctx.last.year \
        else f'{ctx.first.year}–{ctx.last.year}'


# ---------------------------------------------------------------------------
# Sections, in page order
# ---------------------------------------------------------------------------

BUBBLE = ('<svg viewBox="0 0 24 20" aria-hidden="true"><path d="M5 0h14a5 5 0 0 1 5 5v6a5 5 0 0 1-5 5H8c-1 2.200-3.400 4-7 4 '
          '1.400-1.300 2-3 2-4.600A5 5 0 0 1 0 11V5a5 5 0 0 1 5-5z"/></svg>')


def _hero(ctx):
    d, g = ctx.direct, ctx.group
    ends = [(fmt_md if ctx.is_year else fmt_month)(day) for day in (ctx.first, ctx.last)]
    when = ' to '.join(dict.fromkeys(ends))
    parts = []
    for kind, n, text, faces in (
            ('l', d['total'], f"{ONE_ON_ONE}, with {_s(d['people'], 'person', 'people')}",
             [ctx.avatar(p['name']) for p in ctx.people[:5]]),
            ('r', g['total'], f"in {_s(g['chats'], 'group chat')}",
             [ctx.avatar(x['name'], x['photo']) for x in ctx.groups[:5]])):
        if n:
            parts.append(f'<div class="bub {kind}" style="--share:{n / ctx.total:.4f}"><span class="pile" aria-hidden="true">'
                         f'{"".join(faces)}</span>{_big(fmt_int(n))}<p>{text}</p></div>')
    return (f'<header class="band l hero"><div class="wrap"><p class="top">{BUBBLE}iMessage Wrapped</p>'
            f'<h1>Your <span class="nw">{_period(ctx)}</span> in iMessage</h1>{_big(fmt_int(ctx.total), "p", "big total")}'
            f'<p class="under">message{"" if ctx.total == 1 else "s"} sent and received, <span class="nw">{when}</span></p>'
            f'<div class="duo">{"".join(parts)}</div></div></header>\n')


def _numbers(ctx):
    s, r, st = ctx.sent, ctx.received, ctx.stats
    share = s / ctx.total
    if s == r:
        title = 'Exactly one in for every one out.'
    elif not s or not r:
        title = f'Every one of them came from {"you" if s else "them"}.'
    elif abs(share - .5) <= .03:
        title = 'About one in for every one out.'
    else:       # a fact about all messages; the story and the balance section speak about one-on-one chats
        times = max(s, r) / min(s, r)
        times = f'{times:.1f}'.replace('.0', '') if times < 10 else fmt_int(times)
        title = f'{times} out for every one in.' if s > r else f'{times} in for every one out.'
    talk = ''.join(
        f'<div class="bub {kind}" style="--share:{part:.4f}"><p>{who}</p>{_big(fmt_int(n))}<p>{fmt_pct(part)}</p></div>'
        for kind, who, n, part in (('l', 'They sent', r, 1 - share), ('r', 'You sent', s, share)) if n)

    words, days, span, avg = st.get('words_sent'), st.get('active_days'), st.get('days_in_range'), num(st.get('avg_per_day'))
    novels = (words or 0) / WORDS_PER_NOVEL
    facts = [(fmt_int(words) if words else None, f'words you typed, about {novels:.1f} novels' if novels >= 1.05 else 'words you typed')]
    if span and span > 1:
        facts.insert(0, (f'{avg:.1f}' if avg < 10 else fmt_int(avg), 'messages a day, on average'))
        facts.append((fmt_int(days), 'days with messages: every single one' if days >= span else
                      f'days with messages, out of {span:,}'))
    if not ctx.is_year and ctx.last.year > ctx.first.year:
        facts.append((fmt_int(st['years_covered']), f'years with messages, since {fmt_month(ctx.first)}'))
    return _section('numbers', ALL, title, f'<div class="talk">{talk}</div>{_facts(facts)}')


def _people(ctx):
    if not ctx.people:
        return ''
    top, rest = ctx.people[0], ctx.people[1:10]
    pills = []
    at_top = sum(who[0][0] == top['name'] for _, who in ctx.leaders)
    if at_top and len(ctx.leaders) > 1:
        pills.append(f'#1 in {at_top} of {len(ctx.leaders)} {"months" if ctx.is_year else "years"}')
    if not ctx.is_year and top['first']:
        pills.append(f"First message {fmt_month(top['first'])}")
    card = (f'<article class="bub l star"><div>{_big(top["name"], "h3", "big name")}'
            f'<p class="n">{_s(top["total"], "message")}</p>'
            f'<p>That’s {fmt_pct(top["total"] / ctx.direct["total"])} of your {ONE_ON_ONE} messages.</p>'
            f'<p class="pills">{"".join(f"<span>{p}</span>" for p in pills)}</p></div>{_face(ctx, top["name"], ctx.top_photo)}</article>')
    rows = ''.join(
        f'<li><span class="rank">{i}</span>{_face(ctx, p["name"])}<span class="who">{_name(p["name"])}</span>'
        f'<span class="bar"><i style="width:{p["total"] / top["total"]:.2%}"></i></span><b>{p["total"]:,}</b></li>'
        for i, p in enumerate(rest, 2))
    title = f'Your top\u00a0{len(rest) + 1}.' if rest else 'It was all one person.'
    return _section('people', ONE, title, card + (f'<ol class="ranks" start="2">{rows}</ol>' if rows else ''))


def _balance(ctx):
    people = ctx.people[:10]
    if len(people) < 2:
        return ''
    shares = [p['sent'] / p['total'] for p in people]
    you, they = sum(x > .5 for x in shares), sum(x < .5 for x in shares)
    # The scale is as wide as the most uneven chat needs, in steps of ten percent
    reach = min(50, max(10, math.ceil(max(abs(x - .5) for x in shares) * 10 - 1e-9) * 10))
    rows = ''
    for p, x in zip(people, shares):
        at = 50 + (x - .5) * 100 / reach * 50
        lo, hi = sorted((50, at))
        rows += (f'<li><span class="who">{_name(p["name"])}</span><span class="rope"><i class="{"you" if x > .5 else "they"}" '
                 f'style="left:{lo:.2f}%;width:{hi - lo:.2f}%"></i><span class="pos" style="left:{at:.2f}%">{_face(ctx, p["name"])}</span></span>'
                 f'<b>{fmt_pct(x)}</b></li>')
    ends = (f'<p class="ends" aria-hidden="true"><span>{50 - reach}%</span><span>They send more</span><span>50 / 50</span>'
            f'<span>You send more</span><span>{50 + reach}%</span></p>')
    return _section('balance', ONE, f'{"You" if you >= they else "They"} send more in {max(you, they)} of your top {len(people)} chats.', f'{ends}<ol class="ropes">{rows}</ol>',
                    'How much of each chat comes from you. A face on the right means you write more, on the left means they do.')


def _groups(ctx):
    g, tops = ctx.group, ctx.groups[:9]
    if not g['total'] or not tops:
        return ''

    def about(x):
        people = f'You + {x["members"]:,}, ' if x.get('members') else ''
        return people + (f'{fmt_pct(x["sent"] / x["total"])} yours' if x['sent'] else 'nothing from you')

    top = tops[0]
    card = (f'<article class="first">{_face(ctx, top["name"], top["photo"])}<div>{_big(top["name"], "h3", "big name")}'
            f'<p class="n">{_s(top["total"], "message")}</p><p>{about(top)}</p></div></article>')
    rows = ''.join(
        f'<li><span class="rank">{i}</span>{_face(ctx, x["name"], x["photo"])}<span class="who">{_name(x["name"])}<small>{about(x)}</small></span>'
        f'<b>{x["total"]:,}</b></li>' for i, x in enumerate(tops[1:], 2))
    talker = g.get('top_talker')
    said = ''
    if talker:
        who = mask_name(talker['name'])
        said = (f'<aside class="bub r talker">{_face(ctx, who)}<p><b>{_name(who)}</b> wrote the most across your groups: '
                f'{_s(talker["count"], "message")} in {_s(talker["chats"], "group chat")}.</p></aside>')
    lede = f'{_s(g["total"], "message")} in {_s(g["chats"], "group chat")}. '
    lede += f'You wrote {fmt_pct(g["sent"] / g["total"])} of them.' if g['sent'] else 'You just read along.'
    title = f'{fmt_pct(g["total"] / ctx.total)} happened in group chats.' if ctx.direct['total'] else 'It all happened in group chats.'
    return _section('groups', GROUP, title, card + (f'<ol class="list" start="2">{rows}</ol>' if rows else '') + said, lede, 'band l coral')


def _volume(ctx):
    """Messages per month or per year, as columns."""
    series = _series(ctx, 'yearly_volume')
    if len(series) != 2:
        return ''
    sent, received = ({str(x): int(y) for x, y in zip(t.x, t.y)} for t in series)
    if ctx.is_year:
        months = [calendar.month_abbr[m] for m in range(ctx.first.month, ctx.last.month + 1)]
        columns = [(m, m, calendar.month_name[i]) for i, m in enumerate(months, ctx.first.month)]
    else:       # quiet years in between get their empty column
        columns = [(str(y), f'’{y % 100:02d}', str(y)) for y in range(ctx.first.year, ctx.last.year + 1)]
    if len(columns) < 2:
        return ''
    count = {key: sent.get(key, 0) + received.get(key, 0) for key, _, _ in columns}
    best = max(count, key=count.get)
    partial = ctx.partial_month if ctx.is_year else ctx.partial_year
    bars = ''
    for key, short, name in columns:
        n = count[key]
        mark = '*' if partial and key == columns[-1][0] else ''
        label = '' if not n else fmt_compact(n) if n < 10000 else f'{n / 1000:.0f}k' if n < 1e6 else fmt_compact(n)
        bars += (f'<li{" class=best" if key == best else ""} title="{name}: {_s(n, "message")}, {sent.get(key, 0):,} from you" '
                 f'style="--h:{n / count[best]:.4f};--you:{sent.get(key, 0) / n if n else 0:.4f}"><div><b>{label}</b><i></i></div>'
                 f'<span>{short[0]}<span>{short[1:]}</span>{mark}</span></li>')
    best_name = next(name for key, _, name in columns if key == best)
    lede = f'{_s(count[best], "message")}, sent and received.'
    note = f' * {columns[-1][2]} is only counted through {fmt_md(ctx.last)}.' if partial else ''
    return _section('volume', ALL, f'{best_name} was your busiest {"month" if ctx.is_year else "year"}.',
                    f'<ol class="cols{" many" if len(columns) > 8 else ""}{" dense" if len(columns) > 12 else ""}">{bars}</ol><p class="key"><span class="you">You sent</span>'
                    f'<span class="they">They sent</span><small>{note}</small></p>', lede)


def _leaders(ctx):
    """The top person of each month, or the top three of each year."""
    if len(ctx.leaders) < 2:
        return ''
    n = len({who[0][0] for _, who in ctx.leaders})
    unit = 'month' if ctx.is_year else 'year'
    title = f'{n} people took a turn at #1.' if n > 1 else f'{_name(ctx.leaders[0][1][0][0])} was #1 every {unit}.'
    partial = ctx.partial_month if ctx.is_year else ctx.partial_year
    tiles = ''
    for i, (key, who) in enumerate(ctx.leaders):
        label = calendar.month_name[key] if ctx.is_year else str(key)
        if partial and i == len(ctx.leaders) - 1:
            label += ', so\u00a0far'
        more = '' if ctx.is_year else ''.join(f'<li>{j}. {_name(name)}, {c:,}</li>' for j, (name, c) in enumerate(who[1:], 2))
        more = f'<ol class="more">{more}</ol>' if more else ''
        name, count = who[0]
        tiles += (f'<li>{_face(ctx, name)}<span class="who"><small>{label}</small>{_name(name)}</span>'
                  f'<span class="count">{count:,}<span> message{"" if count == 1 else "s"}</span></span>{more}</li>')
    return _section('leaders', ONE, title, f'<ol class="tiles{"" if ctx.is_year else " years"}">{tiles}</ol>')


def _timeline(ctx):
    """One small chart per person, each as tall as that person's biggest month."""
    known = {p['name'] for p in ctx.people}
    lines = [(mask_name(t.name), [to_date(x) for x in t.x], [int(y) for y in t.y]) for t in _series(ctx, 'stacked_area')]
    lines = [line for line in lines if line[0] in known and len(line[1]) > 2]
    if not lines:
        return ''
    months = lines[0][1]
    n = len(months)
    gap = .12 if n <= 24 else 0
    rows = ''
    for who, _, ys in lines:
        peak = ys.index(max(ys))
        bars = [f'M{i + gap:.2f} 100V{100 - max(1.5, y / ys[peak] * 100):.1f}H{i + 1 - gap:.2f}V100Z' if y else '' for i, y in enumerate(ys)]
        when = f'{months[peak]:%b}' if ctx.is_year else fmt_month(months[peak])
        rows += (f'<li>{_face(ctx, who)}<span class="who">{_name(who)}</span><svg viewBox="0 0 {n} 100" preserveAspectRatio="none" aria-hidden="true">'
                 f'<path d="{"".join(bars[:peak] + bars[peak + 1:])}"/><path class="peak" d="{bars[peak]}"/></svg>'
                 f'<span class="top"><b>{ys[peak]:,}</b> in {when}</span></li>')
    ticks = [(i, f'{m:%b}'[0] if ctx.is_year else f'’{m:%y}') for i, m in enumerate(months) if ctx.is_year or m.month == 1]
    axis = ''.join(f'<span style="left:{(i + (.5 if ctx.is_year else 0)) / n:.2%}">{t}</span>' for i, t in ticks)
    return _section('timeline', ONE, f'Your top\u00a0{len(lines)} over time.', f'<ol class="lines">{rows}</ol><p class="axis{" dense" if not ctx.is_year and len(ticks) > 9 else ""}" aria-hidden="true">{axis}</p>',
                    'Each row is scaled to that person’s biggest month, so compare the shapes, not the heights.')


def _rhythm(ctx):
    st, grid = ctx.stats, _series(ctx, 'heatmap')
    if not grid:
        return ''
    z = [[int(v) for v in row] for row in grid[0].z]
    peak, day, hour = max((z[d][h], d, h) for d in range(7) for h in range(24))
    if ctx.total < 20:      # too few to speak of a habit
        return ''
    cells = ''
    for d, row in enumerate(z):
        cells += f'<b>{calendar.day_abbr[d]}</b>' + ''.join(
            f'<i{" class=peak" if (d, h) == (day, hour) else ""} style="--v:{v / peak:.2f}" title="{calendar.day_name[d]}, {fmt_hour(h)}: {_s(v, "message")}"></i>'
            for h, v in enumerate(row))
    hours = ''.join(f'<span style="grid-column:{h + 2}/span 6">{fmt_hour(h)}</span>' for h in (0, 6, 12, 18))
    facts = [(fmt_hour(st.get('most_active_hour')), 'is your busiest hour of the day'), (st.get('most_active_weekday'), 'is your busiest day of the week'),
             (fmt_pct(st.get('late_night_pct') or None), 'of messages are from midnight to 4\u00a0AM')]
    at = fmt_hour(hour).replace(' ', '\u00a0')
    label = f'Messages by weekday and hour. The most, {peak:,}, are on {calendar.day_name[day]}s from {fmt_hour(hour)}.'
    zone = f' Hours are in <span class="nw">{esc(ctx.zone)}</span> time.' if ctx.zone else ''
    return _section('rhythm', ALL, f'{calendar.day_name[day]}s at {at} are your rush hour.',
                    f'<div class="grid" role="img" aria-label="{label}">{cells}<b></b>{hours}</div>{_facts(facts)}',
                    f'Brighter means more messages, sent and received.{zone}', 'band r violet')


def _moments(ctx):
    st, cards = ctx.stats, ''
    b = st.get('busiest_day')
    if b:
        d = to_date(b['date'])
        group = b.get('top_kind') == 'group'
        who = b.get('top_contact') if group else mask_name(b.get('top_contact'))
        photos = [x['photo'] for x in ctx.groups if x['name'] == who]     # two groups may share a name
        photo = '' if not group else photos[0] if len(photos) == 1 else None
        part = f'{b["top_contact_count"]:,} of them ' if b['top_contact_count'] < b['count'] else ''
        cards += (f'<article class="bub l day"><p class="scope">{ALL}</p><h3>Your biggest day</h3><p class="leaf"><span>{d:%B} {d.year}</span>'
                  f'<b>{d.day}</b><span>{d:%A}</span></p><p class="n">{_s(b["count"], "message")}</p>'
                  f'<p class="with">{_face(ctx, who, photo)}<span>{part}{"in" if group else "with"} {_name(who)}</span></p></article>')
    k = st.get('longest_streak')
    if k and k['days'] > 1:
        who = mask_name(k['contact'])
        cards += (f'<article class="bub l streak"><p class="scope">{ONE}</p><h3>Your longest streak</h3>{_big(k["days"])}<p class="n">days in a row</p>'
                  f'<p>{fmt_range(k["start"], k["end"])}. You both texted, every single day.</p>'
                  f'<p class="with">{_face(ctx, who)}<span>with {_name(who)}</span></p></article>')
    you, them = fmt_dur(st.get('median_reply_min_you')), fmt_dur(st.get('median_reply_min_them'))
    if you and them:
        n = st.get('reply_counts') or {}
        cards += (f'<article class="bub l reply"><p class="scope">{ONE}</p><h3>Typical reply time</h3>'
                  f'<p class="bub l">They take<b>{them}</b></p><p class="bub r">You take<b>{you}</b></p>'
                  f'<p>The median of {_s(n.get("you", 0), "reply", "replies")} from you and {n.get("them", 0):,} from them, within 24 hours.</p></article>')
    return _section('moments', '', 'For the record.', f'<div class="cards">{cards}</div>') if cards else ''


def _emoji(ctx):
    top = ctx.stats.get('top_emoji')
    if not top:
        return ''
    texts = top.get('texts')
    table = ctx.emojis
    unit = 'texts' if texts and isinstance(table, pd.DataFrame) and 'texts' in table.columns else 'count'
    rest = []
    if isinstance(table, pd.DataFrame) and len(table):
        sums = table.groupby('emojis')[unit].sum().sort_values(ascending=False, kind='stable')
        rest = [(e, int(n)) for e, n in sums.items() if e != top['emoji'] and not _HALF_EMOJI.match(e)]
        rest = rest[:8 if len(rest) >= 8 else 4]        # whole rows of four
    said = f'You sent it in {_s(texts, "text")}.' if texts else f'You sent it {_s(top["count"], "time")}.'
    row = ''.join(f'<li><span>{esc(e)}</span><b>{n:,}</b></li>' for e, n in rest)
    after = f'<div class="next"><h3>Next in line, by {"texts they are in" if unit == "texts" else "times sent"}</h3><ol class="emojis">{row}</ol></div>' if row else ''
    return _section('emoji', 'All messages you sent', 'Your <span class="nw">go-to</span> emoji.', f'<p class="giant" role="img" aria-label="{esc(top["emoji"])}">{esc(top["emoji"])}</p>{after}',
                    said, 'band l pink')


_HALF_EMOJI = re.compile('^[\U0001F3FB-\U0001F3FF\u200d\ufe0e\ufe0f\u20e3\\s]*$')      # a skin tone or joiner on its own


def _parse_insights(items):
    """[(title, text)] -> cards. A text that ends in ':' introduces the 'Kind: name' entries after it."""
    cards, group = [], None
    for title, text in items:
        kind, _, name = title.rpartition(': ')
        if text.rstrip().endswith(':'):
            group = dict(kind=None, name=title, text=text.rstrip().rstrip(':') + '.', members=[], of=None)
            cards.append(group)
        elif group and kind and group['of'] in (None, kind):
            group['of'] = kind
            group['members'].append((name, text))
        else:
            group = None
            cards.append(dict(kind=kind, name=name, text=text, members=[]))
    return cards


def _insights(ctx):
    cards = _parse_insights((ctx.insights or {}).get('ai_insights') or [])
    if not cards:
        return ''

    def card(c):
        face = _face(ctx, c['name']) if c['kind'] else ''
        kind = f'<small>{esc(c["kind"])}</small>' if c['kind'] else ''
        members = ''.join(f'<li>{_face(ctx, n)}<span class="who">{_name(n)}<small>{esc(t)}</small></span></li>' for n, t in c['members'])
        members = f'<ul>{members}</ul>' if members else ''
        return (f'<article class="bub l"><header>{face}<div>{kind}<h3>{_name(c["name"])}</h3></div></header>'
                f'<p>{esc(c["text"])}</p>{members}</article>')

    shown, rest = (cards, []) if len(cards) <= 7 else (cards[:6], cards[6:])
    body = f'<div class="notes">{"".join(card(c) for c in shown)}</div>'
    if rest:
        body += f'<details><summary>{len(rest)} more</summary><div class="notes">{"".join(card(c) for c in rest)}</div></details>'
    years = ctx.stats.get('insight_window') or {}
    a, b = years.get('start_year'), years.get('end_year')
    lede = '' if ctx.is_year or not a else f'From {a} to {b}, unless a note says otherwise.' if a != b else f'From {a}.'
    return _section('insights', 'One-on-one and overall', 'What stands out.', body, lede)


# Why a row of the Messages database is not counted (keys of analysis.summary.EXCLUDED_KEYS)
LEFT_OUT = {
    'reactions': 'Tapbacks and other reactions',
    'system_events': 'Notices, like “Ana named the conversation”',
    'stickers_app_updates': 'Stickers put on a message, app updates',
    'duplicates': 'Second copies of the same message',
    'empty_msgs': 'Empty entries',
    'unnamed_contact_msgs': 'Businesses, codes and unsaved numbers without a real back-and-forth',
    'one_sided_msgs': 'Chats where nearly everything goes one way',
    'unknown_group_msgs': 'Groups with nobody you know, where you never wrote',
    'self_chat_msgs': 'Notes to yourself',
    'excluded_contact_msgs': 'People and groups you chose to leave out',
    'no_chat_msgs': 'Entries that belong to no chat, like some deleted ones',
    'unsent_msgs': 'Taken back with “Undo Send”',
    'not_sent_msgs': 'Never sent, because something went wrong',
    'scheduled_msgs': 'Scheduled, not sent yet',
    'future_msgs': 'Dated in the future',
    'no_date_msgs': 'Without a date',
    'before_min_year_msgs': 'Older than the first year you set',
}


def _outro(ctx):
    d, g = ctx.direct, ctx.group
    sums = [f'{_s(ctx.total, "message")}.'] + ([f'{_s(d["people"], "person", "people")}.'] if d['people'] else []) \
        + ([f'{_s(g["chats"], "group chat")}.'] if g['chats'] else [])
    by = ctx.stats.get('excluded_by_kind') or {}
    one, many = by.get('direct') or {}, by.get('group') or {}
    left = sorted(((one.get(k, 0), many.get(k, 0), text) for k, text in LEFT_OUT.items() if one.get(k) or many.get(k)),
                  key=lambda x: -x[0] - x[1])
    table = ''
    if left:
        rows = ''.join(f'<tr><th scope="row">{text}</th><td>{a:,}</td><td>{b:,}</td></tr>' for a, b, text in left)
        table = (f'<table><caption>Left out</caption><thead><tr><td></td><th scope="col">One-on-one</th><th scope="col">Groups</th></tr></thead>'
                 f'<tbody>{rows}</tbody></table>')
    zone = f' Times are in <span class="nw">{esc(ctx.zone)}</span> time.' if ctx.zone else ''
    rules = (
        f'<p><b>Counted:</b> {_s(ctx.total, "message")} from {" to ".join(dict.fromkeys((fmt_date(ctx.first), fmt_date(ctx.last))))}: '
        f'{d["total"]:,} {ONE_ON_ONE} and {g["total"]:,} in group chats.{zone}</p>'
        '<p><b>A message</b> is one text, photo, video, voice message or other attachment, sent or received.</p>'
        '<p><b>One-on-one</b> is a chat with one other person: somebody in your contacts, or an unsaved number with at least '
        f'{UNSAVED_MIN_EACH_WAY} messages each way. In both, {fmt_pct(MIN_TWO_WAY_RATIO).replace(".0", "")} or more has to go each way. A person’s numbers and shares are {ONE_ON_ONE} only.</p>'
        '<p><b>A group chat</b> counts when you ever wrote in it, or when somebody in it is in your contacts.</p>'
        f'<p><b>Reply times</b> are medians of {ONE_ON_ONE} replies within 24 hours.</p>')
    return (f'<footer class="band r ink"><div class="wrap"><p class="end">{" ".join(f"<span>{x}</span>" for x in sums)} <em>Nothing left this Mac.</em></p>'
            f'<div class="method"><div><h2>How this was counted</h2>{rules}</div>{table}</div></div></footer>\n')


SECTIONS = (_numbers, _people, _balance, _groups, _volume, _leaders, _timeline, _rhythm, _moments, _emoji, _insights)


def generate_report(stats, top_contacts=None, top_groups=None, top_by_year=None, monthly_top_2025=None, charts=None,
                    emojis_df=None, insights=None, photos=None, initials=None, top_photo=None, **unused):
    """The complete, self-contained HTML page.

    stats: analysis.summary.build_stats. The tables and charts are those of analysis.report_inputs.
    photos: {name as shown: data URI} of people; initials: {name as shown: 'AC'} for who has no photo;
    top_photo: your number one again, but large. top_groups may have a 'photo' column. story.add_photos fills
    in all of them. Other report inputs are accepted and ignored.
    """
    from story.words import AVATAR_CSS      # late: the story package imports this module

    ctx = _build_ctx(stats, top_contacts, top_groups, top_by_year, monthly_top_2025, charts, emojis_df, insights, photos,
                     initials, top_photo)

    def draw(section):
        try:
            return section(ctx)
        except Exception as e:  # one bad section must never cost the page
            print(f"[report] warning: {section.__name__[1:]} skipped ({type(e).__name__}: {e})", file=sys.stderr)
            return ''

    return (
        '<!DOCTYPE html>\n<html lang="en">\n<head>\n<meta charset="UTF-8">\n'
        '<meta name="viewport" content="width=device-width,initial-scale=1">\n'
        f'<meta http-equiv="Content-Security-Policy" content="{CSP}">\n<link rel="icon" href="data:,">\n'
        '<meta name="color-scheme" content="light">\n<meta name="theme-color" content="#FFF3E0">\n'
        f'<title>iMessage Wrapped {_period(ctx)}</title>\n<style>{AVATAR_CSS}{CSS}</style>\n</head>\n<body>\n'
        f'{draw(_hero)}<main>\n{"".join(draw(x) for x in SECTIONS)}</main>\n{draw(_outro)}</body>\n</html>\n')


def names_shown(stats, top_contacts=None, top_by_year=None, monthly_top_2025=None, insights=None, **unused):
    """Everybody the report puts a face next to, your number one first. Load photos for these."""
    ctx = _build_ctx(stats, top_contacts, None, top_by_year, monthly_top_2025)
    day, streak, talker = (stats.get('busiest_day') or {}, stats.get('longest_streak') or {}, ctx.group.get('top_talker') or {})
    names = [p['name'] for p in ctx.people[:10]] + [who[0][0] for _, who in ctx.leaders]
    names += [mask_name(day.get('top_contact')) if day.get('top_kind') == 'person' else None,
              mask_name(streak.get('contact')), mask_name(talker.get('name'))]
    for card in _parse_insights((insights or {}).get('ai_insights') or []):
        names += [card['name'] if card['kind'] else None] + [name for name, _ in card['members']]
    return list(dict.fromkeys(name for name in names if name))


def save_report(html, filename="wrapped.html"):
    """Save HTML report to file."""
    output_path = OUTPUT_DIR / filename
    output_path.write_text(html, encoding='utf-8')
    print(f"Report saved to: {output_path}")
    return output_path
