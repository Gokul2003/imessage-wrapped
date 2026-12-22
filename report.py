"""Generate the final HTML report: a dark, Wrapped-style one-page story.

The page is fully self-contained. Plotly is inlined from the installed plotly
package, icons are emoji or inline SVG, and a Content-Security-Policy blocks any
network request. Every section is built by its own function and wrapped in
_safe(), so one bad input can only drop that section, never the whole page.
"""
import calendar
import datetime as _dt
import html as _html
import json
import math
import re
import sys

import pandas as pd
import plotly.graph_objects as go
from plotly.utils import PlotlyJSONEncoder

from config import OUTPUT_DIR
import visualize as viz

# Kept for backwards compatibility with anything importing report.COLORS
COLORS = {
    'green': '#1ED760', 'pink': '#FF5E8A', 'violet': '#B57BFF', 'amber': '#FFC04D',
    'cyan': '#3DD9EB', 'orange': '#FF8A4C', 'sent': viz.SENT, 'received': viz.RECEIVED,
}

# ---------------------------------------------------------------------------
# Formatting helpers. None in -> None out; callers omit the element on None.
# ---------------------------------------------------------------------------

def esc(s):
    return _html.escape('' if s is None else str(s), quote=True)


def mask_name(name):
    """Display name for a contact. Email handles become 'Unsaved contact'."""
    if name is None:
        return None
    try:
        if pd.isna(name):
            return None
    except (TypeError, ValueError):
        pass
    s = str(name).strip()
    if not s:
        return None
    return 'Unsaved contact' if '@' in s else s


def num(v):
    """float(v), or None for None/NaN/inf/non-numeric."""
    if v is None:
        return None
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


def fmt_min(m):
    n = num(m)
    if n is None or n < 0:
        return None
    if n < 1:
        return '<1 min'
    if round(n) < 60:
        return f"{int(round(n))} min"
    total = int(round(n))
    return f"{total // 60} h {total % 60:02d} min"


def fmt_dur(m):
    """Like fmt_min, but shows seconds under a minute (for the reply duel)."""
    n = num(m)
    if n is None or n < 0:
        return None
    if n < 1:
        return f"{max(1, int(round(n * 60)))} sec"
    return fmt_min(n)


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
    if isinstance(v, _dt.datetime):
        return v.date()
    if isinstance(v, _dt.date):
        return v
    try:
        ts = pd.Timestamp(v)
    except (TypeError, ValueError):
        return None
    if ts is pd.NaT or pd.isna(ts):
        return None
    return ts.date()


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
    if da.year == db.year:
        return f"{fmt_md(da)} – {fmt_date(db)}"
    return f"{fmt_date(da)} – {fmt_date(db)}"


_HEX = re.compile(r'^#[0-9A-Fa-f]{6}$')


def _color(c, default='var(--axis)'):
    return c if isinstance(c, str) and _HEX.match(c) else default


_BAD_TOKEN = re.compile(r'(?<![A-Za-z])(?:-?inf|nan|NaN|NaT|None(?! of))(?![A-Za-z])')
_EMAIL = re.compile(r'[\w.+-]+@[\w-]+(?:\.[\w-]+)+')


def _clean_text(s):
    """Sanitize generated prose; None if it still carries a broken number."""
    if s is None:
        return None
    s = str(s)
    s = _EMAIL.sub('Unsaved contact', s)
    s = re.sub(r'(?<![A-Za-z])infx(?![A-Za-z])', 'far', s)
    s = re.sub(r'(?<!\.)\.\.(?!\.)', '.', s)
    s = s.strip()
    if not s or _BAD_TOKEN.search(s):
        return None
    return s


def _safe(fn, *args):
    try:
        return fn(*args) or ''
    except Exception as e:  # one bad section must never kill the page
        print(f"[report] warning: {fn.__name__} skipped ({type(e).__name__}: {e})", file=sys.stderr)
        return ''


def _get(d, key):
    return d.get(key) if isinstance(d, dict) else None


def _df(v):
    return v if isinstance(v, pd.DataFrame) and not v.empty else None


def _fig(charts, key):
    f = charts.get(key) if isinstance(charts, dict) else None
    return f if isinstance(f, go.Figure) and len(f.data) > 0 else None


def _meta(fig):
    try:
        m = fig.layout.meta
    except Exception:
        return {}
    return m if isinstance(m, dict) else {}


# ---------------------------------------------------------------------------
# Static assets: CSS, chart helper, Plotly bundle
# ---------------------------------------------------------------------------

CSS = """
:root{
  color-scheme:dark;
  --bg:#0B0B12;--card:#15151F;--card-2:#1E1E2B;--line:rgba(255,255,255,.08);
  --grid:#2A2A3A;--axis:#3A3A4D;
  --ink:#F5F5F7;--ink-2:#C4C4D4;--muted:#A1A1B5;
  --green:#1ED760;--pink:#FF5E8A;--violet:#B57BFF;--amber:#FFC04D;--cyan:#3DD9EB;--orange:#FF8A4C;
  --sent:#3D8BFF;--recv:#9A9AAE;--on-accent:#0B0B12;
  --accent:var(--green);
  --font:-apple-system,BlinkMacSystemFont,"SF Pro Display","SF Pro Text","Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif;
}
*,*::before,*::after{box-sizing:border-box}
html{-webkit-text-size-adjust:100%;text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--ink-2);font:16px/1.55 var(--font);
  -webkit-font-smoothing:antialiased;-moz-osx-font-smoothing:grayscale}
h1,h2,h3,p,ul,ol,figure{margin:0}
ul,ol{padding:0;list-style:none}
b,strong{color:var(--ink);font-weight:700}
.wrap{max-width:1080px;margin:0 auto;padding:0 clamp(16px,4vw,40px)}
.muted{color:var(--muted)}
.num{font-variant-numeric:tabular-nums}
:focus-visible{outline:2px solid var(--accent);outline-offset:3px;border-radius:6px}

/* ---------- Hero ---------- */
.hero{position:relative;padding:clamp(64px,13vw,160px) 0 clamp(56px,10vw,120px);
  background:
    radial-gradient(55% 65% at 0% 0%,rgba(30,215,96,.22),transparent 70%),
    radial-gradient(55% 65% at 100% 100%,rgba(181,123,255,.22),transparent 70%),
    var(--bg)}
.hero .wrap{position:relative}
.hero-art{position:absolute;right:clamp(16px,4vw,40px);top:50%;transform:translateY(-50%);width:min(34%,340px);height:auto;display:none}
@media (min-width:900px){.hero-art{display:block}}
.hero-top{display:flex;align-items:center;gap:14px;margin-bottom:clamp(20px,4vw,36px)}
.hero-top svg{flex:none;width:44px;height:44px}
.hero h1{font-size:13px;line-height:1;font-weight:700;letter-spacing:.16em;text-transform:uppercase;color:var(--green)}
.hero-range{font-size:clamp(18px,2.8vw,24px);font-weight:600;color:var(--ink);letter-spacing:-.01em;margin-bottom:10px}
.hero-num{font-size:clamp(56px,16vw,136px);line-height:.9;font-weight:800;letter-spacing:-.045em;
  font-variant-numeric:tabular-nums;color:var(--ink);margin:0 0 20px;
  background:linear-gradient(100deg,var(--green) 0%,var(--cyan) 55%,var(--violet) 100%);
  -webkit-background-clip:text;background-clip:text;-webkit-text-fill-color:transparent}
.hero-sub{font-size:clamp(18px,2.6vw,22px);line-height:1.45;color:var(--ink-2);max-width:40ch}
.hero-sub b{color:var(--ink)}
.hero-pills{display:flex;flex-wrap:wrap;gap:8px;margin-top:20px}
@media (forced-colors:active){.hero-num{background:none;-webkit-text-fill-color:CanvasText}}

.pill{display:inline-flex;align-items:center;gap:6px;padding:6px 12px;border-radius:999px;
  background:var(--card-2);color:var(--amber);font-size:13px;font-weight:600;line-height:1.2;
  box-shadow:inset 0 0 0 1px var(--line);white-space:nowrap}
.pill.neutral{color:var(--ink-2)}

/* ---------- Slides ---------- */
.slide{padding:clamp(48px,8vw,96px) 0;border-top:1px solid var(--line);
  background:radial-gradient(60% 50% at 15% 0%,color-mix(in srgb,var(--accent) 16%,transparent),transparent),var(--bg)}
.kicker{font-size:12px;line-height:1;font-weight:700;text-transform:uppercase;letter-spacing:.14em;color:var(--accent);margin-bottom:14px}
.slide h2{font-size:clamp(28px,6vw,48px);line-height:1.05;font-weight:800;letter-spacing:-.03em;color:var(--ink);margin-bottom:16px;max-width:22ch}
.lede{font-size:18px;line-height:1.5;color:var(--ink-2);max-width:60ch;margin-bottom:clamp(24px,4vw,40px)}
.lede b{color:var(--ink)}
.sub-h{font-size:18px;font-weight:700;color:var(--ink);letter-spacing:-.01em;margin:clamp(32px,5vw,48px) 0 14px}
.note{font-size:13px;color:var(--muted);margin-top:10px}

/* ---------- Stat cards ---------- */
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,var(--stat-min,180px)),1fr));gap:16px}
.stats>*{min-width:0}
.stat{background:var(--card);border-radius:20px;padding:20px 22px;box-shadow:inset 0 0 0 1px var(--line)}
.stat-label{font-size:12px;font-weight:600;text-transform:uppercase;letter-spacing:.08em;color:var(--muted);line-height:1.3}
.stat-value{font-size:clamp(28px,7vw,44px);line-height:1.05;font-weight:800;letter-spacing:-.025em;
  color:var(--accent,var(--ink));font-variant-numeric:tabular-nums;margin:10px 0 6px;overflow-wrap:anywhere}
.stat-sub{font-size:14px;line-height:1.4;color:var(--ink-2)}
.stat.wide{grid-column:1/-1}
.stat.split-card{padding:24px;margin-bottom:16px}
.split-head{display:flex;justify-content:space-between;align-items:flex-end;gap:16px;flex-wrap:wrap;margin-bottom:16px}
.split-head .r{text-align:right}
.split-head .stat-value{color:var(--ink);margin-bottom:0}
@media (max-width:480px){
  .stats{--stat-min:140px !important;gap:12px}
  .stat{padding:16px}
  .stats>.stat:last-child:nth-child(odd){grid-column:1/-1}
  .emoji-row{grid-template-columns:repeat(auto-fill,minmax(60px,1fr));gap:10px}
}

/* ---------- Split bar (you vs them) ---------- */
.split{display:flex;height:10px;border-radius:999px;overflow:hidden;background:var(--card-2);--gap:var(--card)}
.split.lg{height:14px}
.split>span{flex-basis:0;min-width:2px}
.split .you{background:var(--sent)}
.split .them{background:var(--recv)}
.split .you+.them{border-left:2px solid var(--gap)}
.key{display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:6px;vertical-align:-1px;background:var(--sent)}
.key.them{background:var(--recv)}
.cap{font-size:13px;color:var(--ink-2);margin-top:8px;font-variant-numeric:tabular-nums}
.cap .sep{color:var(--muted);margin:0 6px}
.legend{display:flex;flex-wrap:wrap;gap:6px 16px;font-size:13px;color:var(--ink-2);margin-top:12px}
.legend li{display:inline-flex;align-items:center;gap:6px;min-width:0}
.dot{display:inline-block;flex:none;width:10px;height:10px;border-radius:50%;background:var(--axis)}

/* ---------- People ---------- */
.spot{position:relative;background:var(--card);border-radius:20px;padding:clamp(22px,4vw,40px);
  box-shadow:inset 0 0 0 1px var(--line);overflow:hidden;
  background-image:radial-gradient(70% 90% at 100% 0%,color-mix(in srgb,var(--accent) 18%,transparent),transparent)}
.spot-top,.pod-top{flex-wrap:wrap}
.spot-rank{position:absolute;right:clamp(8px,3vw,40px);top:50%;transform:translateY(-50%);font-size:clamp(120px,22vw,260px);
  line-height:1;font-weight:800;letter-spacing:-.06em;color:color-mix(in srgb,var(--accent) 14%,transparent);pointer-events:none;user-select:none}
.spot>*:not(.spot-rank){position:relative}
@media (max-width:640px){.spot-rank{display:none}}
.spot-top{display:flex;align-items:center;gap:10px;font-size:13px;font-weight:700;text-transform:uppercase;letter-spacing:.12em;color:var(--accent)}
.medal{font-size:28px;line-height:1;letter-spacing:0}
.spot-name{font-size:clamp(40px,10vw,72px);line-height:1;font-weight:800;letter-spacing:-.035em;color:var(--ink);
  margin:16px 0 10px;overflow-wrap:anywhere}
.spot-total{font-size:clamp(17px,2.4vw,20px);color:var(--ink-2);margin-bottom:20px}
.spot-total b{font-variant-numeric:tabular-nums}
.spot .split{max-width:640px}
.spot-meta{display:flex;flex-wrap:wrap;gap:8px;margin-top:18px}
.podium{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,300px),1fr));gap:16px;margin-top:16px}
.podium>*{min-width:0}
.pod{background:var(--card);border-radius:20px;padding:22px 24px;box-shadow:inset 0 0 0 1px var(--line)}
.pod-top{display:flex;align-items:center;gap:10px;color:var(--muted);font-size:13px;font-weight:700;letter-spacing:.12em;text-transform:uppercase}
.pod-name{font-size:clamp(24px,4vw,32px);line-height:1.1;font-weight:800;letter-spacing:-.02em;color:var(--ink);margin:12px 0 4px;overflow-wrap:anywhere}
.pod-total{font-size:15px;color:var(--ink-2);margin-bottom:14px;font-variant-numeric:tabular-nums}
.rows{display:grid;gap:6px;margin-top:16px}
.row{display:grid;grid-template-columns:28px 10px minmax(0,220px) minmax(0,1fr) 76px;align-items:center;gap:14px;
  background:var(--card);border-radius:14px;padding:12px 16px;box-shadow:inset 0 0 0 1px var(--line)}
.row .rk{color:var(--muted);font-variant-numeric:tabular-nums;font-weight:700;text-align:right}
.row .nm{color:var(--ink);font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.row .tt{color:var(--ink-2);font-variant-numeric:tabular-nums;text-align:right}
.mag{height:8px;border-radius:999px;background:var(--card-2);overflow:hidden}
.mag>span{display:block;height:100%;border-radius:999px}
@media (max-width:560px){
  .row{grid-template-columns:22px 10px minmax(0,1fr) auto;grid-template-areas:"rk dt nm tt" ". . mg mg";gap:8px 10px}
  .row .rk{grid-area:rk}.row .dot{grid-area:dt}.row .nm{grid-area:nm}.row .tt{grid-area:tt}.row .mag{grid-area:mg}
}

/* ---------- Balance ---------- */
.chips{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:24px}
.chip{display:inline-flex;align-items:center;gap:8px;background:var(--card);border-radius:999px;padding:10px 16px;
  font-size:14px;color:var(--ink-2);box-shadow:inset 0 0 0 1px var(--line);line-height:1.3}
.chip b{color:var(--ink)}
.bal{display:grid;gap:0;background:var(--card);border-radius:20px;padding:8px clamp(16px,3vw,28px);box-shadow:inset 0 0 0 1px var(--line)}
.bal-row{display:grid;grid-template-columns:minmax(0,200px) minmax(0,1fr) 72px;grid-template-areas:"nm bar pc" ". cap cap";
  align-items:center;gap:6px 18px;padding:12px 0;border-bottom:1px solid var(--line)}
.bal-row:last-child{border-bottom:0}
.bal-row .nm{grid-area:nm;color:var(--ink);font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.bal-row .barw{grid-area:bar;position:relative}
.bal-row .barw::after{content:"";position:absolute;left:50%;top:-4px;bottom:-4px;width:2px;margin-left:-1px;background:var(--ink);opacity:.55;border-radius:2px}
.bal-row .pc{grid-area:pc;text-align:right;font-variant-numeric:tabular-nums;color:var(--ink);font-weight:700}
.bal-row .cap{grid-area:cap;margin-top:0}
.bal-head{display:grid;grid-template-columns:minmax(0,200px) minmax(0,1fr) 72px;gap:18px;font-size:12px;color:var(--muted);
  text-transform:uppercase;letter-spacing:.08em;font-weight:600;padding:12px 0 4px}
.bal-head .mid{text-align:center}
.bal-head .r{text-align:right}
@media (max-width:560px){
  .bal-row{grid-template-columns:minmax(0,1fr) auto;grid-template-areas:"nm pc" "bar bar" "cap cap"}
  .bal-head{display:none}
}

/* ---------- Panels, charts, tiles ---------- */
.panel{background:var(--card);border-radius:20px;padding:clamp(14px,2.6vw,24px);box-shadow:inset 0 0 0 1px var(--line);margin-bottom:20px}
.panel-head{display:flex;justify-content:space-between;align-items:baseline;gap:4px 16px;flex-wrap:wrap;margin-bottom:10px}
.panel-head h3{font-size:17px;font-weight:700;color:var(--ink);letter-spacing:-.01em}
.panel-head .note{margin:0}
.chart-wrap{margin:0}
.chart{width:100%;height:var(--h)}
@media (max-width:480px){.chart{height:var(--hm,var(--h))}}
.chart-fail{padding:24px 0;text-align:center}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,var(--tile-min,160px)),1fr));gap:12px}
@media (max-width:480px){
  .tiles{--tile-min:140px !important}
  .tiles.months{--tile-min:96px !important;gap:8px}
  .tiles.months .tile{padding:12px}
  .tiles.months .tile-name{font-size:16px;gap:6px}
  .tiles.months .tile-count{font-size:12px}
}
.tiles>*{min-width:0}
.tiles{margin-bottom:24px}
.tile{background:var(--card);border-radius:14px;padding:16px;box-shadow:inset 0 0 0 1px var(--line)}
.tile-k{display:flex;align-items:center;justify-content:space-between;gap:6px;min-height:20px;font-size:12px;font-weight:700;letter-spacing:.12em;text-transform:uppercase;color:var(--accent);line-height:1.2}
.tag{font-size:11px;line-height:1;letter-spacing:.04em;text-transform:none;color:var(--amber);background:var(--card-2);border-radius:999px;padding:4px 8px;font-weight:600;white-space:nowrap}
.tile-name{display:flex;align-items:baseline;gap:8px;font-size:20px;line-height:1.15;font-weight:700;color:var(--ink);margin:12px 0 4px;overflow-wrap:anywhere;min-width:0}
.tile-name .dot{transform:translateY(-2px)}
.tile-name span:last-child{min-width:0}
.tile-count{font-size:13px;color:var(--muted);font-variant-numeric:tabular-nums}
.tile-more{margin-top:12px;padding-top:10px;border-top:1px solid var(--line);font-size:13px;color:var(--ink-2);display:grid;gap:4px}
.tile-more li{display:flex;gap:8px;min-width:0}
.tile-more .r{color:var(--muted);font-variant-numeric:tabular-nums}
.tile-more .n{flex:1;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.tile-more .c{color:var(--muted);font-variant-numeric:tabular-nums}

/* ---------- Moments ---------- */
.moments{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,320px),1fr));gap:16px}
.moments>*{min-width:0}
.moment{background:var(--card);border-radius:20px;padding:clamp(20px,3vw,28px);box-shadow:inset 0 0 0 1px var(--line)}
.moment .big{font-size:clamp(40px,8vw,64px);line-height:1;font-weight:800;letter-spacing:-.035em;color:var(--accent);font-variant-numeric:tabular-nums;margin:14px 0 8px}
.moment .big small{font-size:.42em;letter-spacing:-.01em;color:var(--ink-2);font-weight:700;margin-left:6px}
.moment .what{font-size:16px;color:var(--ink-2)}
.duel{display:grid;grid-template-columns:1fr 1fr;gap:16px;margin-top:16px}
.duel>div{background:var(--card);border-radius:20px;padding:clamp(20px,3vw,28px);box-shadow:inset 0 0 0 1px var(--line);min-width:0}
.duel .big{font-size:clamp(34px,7vw,56px);line-height:1;font-weight:800;letter-spacing:-.03em;color:var(--ink);margin-top:12px;font-variant-numeric:tabular-nums}
.duel .you .big{color:var(--cyan)}
@media (max-width:480px){.duel{grid-template-columns:1fr}}

/* ---------- Emoji ---------- */
.emoji-top{display:flex;align-items:center;gap:24px;flex-wrap:wrap;margin-bottom:24px}
.emoji-big{font-size:96px;line-height:1}
.emoji-top .stat-value{margin:0 0 4px;color:var(--ink)}
.emoji-row{display:grid;grid-template-columns:repeat(auto-fill,minmax(76px,1fr));gap:12px}
.emoji-cell{background:var(--card);border-radius:14px;padding:12px 8px;text-align:center;box-shadow:inset 0 0 0 1px var(--line)}
.emoji-cell .e{font-size:40px;line-height:1.15}
.emoji-cell .c{font-size:13px;color:var(--muted);font-variant-numeric:tabular-nums;margin-top:4px}

/* ---------- Insights ---------- */
.insights{columns:300px 3;column-gap:16px}
.insight{display:block;width:100%;break-inside:avoid;margin:0 0 16px;background:var(--card);border-radius:20px;padding:24px;box-shadow:inset 0 0 0 1px var(--line)}
.insight-k .nw{white-space:nowrap}
.insight-k{font-size:12px;line-height:1.3;font-weight:700;text-transform:uppercase;letter-spacing:.12em;color:var(--accent)}
.insight-name{font-size:22px;line-height:1.15;font-weight:800;letter-spacing:-.02em;color:var(--ink);margin:10px 0 8px;overflow-wrap:anywhere}
.insight-body{font-size:15px;line-height:1.55;color:var(--ink-2)}
.insight-list{display:grid;gap:10px;margin-top:14px}
.insight-list li{padding-top:10px;border-top:1px solid var(--line);font-size:14px;line-height:1.45}
.insight-list b{display:block;font-size:16px}
details.more{margin-top:12px}
details.more>summary{display:inline-flex;align-items:center;gap:8px;cursor:pointer;list-style:none;padding:10px 18px;border-radius:999px;
  background:var(--card-2);color:var(--ink);font-weight:600;font-size:14px;box-shadow:inset 0 0 0 1px var(--line)}
details.more>summary::-webkit-details-marker{display:none}
details.more>summary::after{content:"+";color:var(--accent);font-weight:800}
details.more[open]>summary::after{content:"\\2212"}
details.more>.insights{margin-top:16px}

/* ---------- Legacy two-list sections ---------- */
.pair{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,300px),1fr));gap:16px}
.pair>*{min-width:0}
.list-card{background:var(--card);border-radius:20px;padding:24px;box-shadow:inset 0 0 0 1px var(--line)}
.list-card h3{font-size:18px;color:var(--ink);font-weight:700}
.list-card .note{margin:4px 0 12px}
.list-card li{display:flex;justify-content:space-between;gap:12px;padding:10px 0;border-top:1px solid var(--line)}
.list-card li .n{color:var(--ink);font-weight:600;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.list-card li .v{color:var(--muted);font-variant-numeric:tabular-nums;white-space:nowrap}
.words{display:flex;flex-wrap:wrap;gap:8px 14px;align-items:baseline}
.words span{color:var(--ink);font-weight:700;line-height:1.2}

/* ---------- Outro ---------- */
.outro{padding:clamp(56px,9vw,112px) 0 clamp(40px,6vw,72px);border-top:1px solid var(--line);
  background:radial-gradient(60% 60% at 50% 100%,rgba(30,215,96,.14),transparent 70%),var(--bg)}
.outro-line{font-size:clamp(28px,5.5vw,48px);line-height:1.1;font-weight:800;letter-spacing:-.03em;color:var(--ink);max-width:22ch}
.outro-line span{color:var(--green)}
.method{margin-top:36px;max-width:75ch;font-size:13px;line-height:1.6;color:var(--muted)}
.method h2{font-size:12px;text-transform:uppercase;letter-spacing:.12em;color:var(--ink-2);margin-bottom:8px;font-weight:700}
.method p+p{margin-top:6px}

@media (prefers-reduced-motion:no-preference){
  .stat,.tile,.insight,.pod,.moment,.emoji-cell{transition:transform .18s ease}
  .stat:hover,.tile:hover,.insight:hover,.pod:hover,.moment:hover,.emoji-cell:hover{transform:translateY(-2px)}
}
@media print{.slide,.hero,.outro{break-inside:avoid-page}}
"""

WR_JS = """
window.WR={plot:function(id,s){
  var el=document.getElementById(id);if(!el)return;
  function fail(){var p=document.createElement('p');p.className='muted chart-fail';p.textContent='Chart unavailable';
    if(el.parentNode)el.parentNode.replaceChild(p,el);}
  function put(o,path,v){var k=path.split('.'),i=0;for(;i<k.length-1;i++){if(typeof o[k[i]]!=='object'||o[k[i]]===null)o[k[i]]={};o=o[k[i]];}o[k[i]]=v;}
  if(typeof Plotly==='undefined'){fail();return;}
  try{
    var layout=s.layout||{},data=s.data||[];
    if(el.clientWidth<520){
      var m=s.m||{};for(var k in m)put(layout,k,m[k]);
      var r=s.mr||{};for(var j=0;j<data.length;j++)for(var q in r)put(data[j],q,r[q]);
    }
    var p=Plotly.newPlot(el,data,layout,{responsive:true,displayModeBar:false,scrollZoom:false,doubleClick:false,showTips:false});
    if(p&&p.catch)p.catch(fail);
  }catch(e){fail();}
}};
"""

CSP = ("default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
       "img-src data: blob:; font-src data:; connect-src 'none'")

BUBBLE_SVG = (
    '<svg viewBox="0 0 64 64" aria-hidden="true" focusable="false">'
    '<defs><linearGradient id="wr-g" x1="0" y1="0" x2="1" y2="1">'
    '<stop offset="0" stop-color="#1ED760"/><stop offset="1" stop-color="#3DD9EB"/></linearGradient></defs>'
    '<path fill="url(#wr-g)" d="M32 6C17.1 6 5 16.3 5 29c0 7.1 3.8 13.4 9.7 17.6-.6 3.7-2.4 7-5.2 9.4 '
    '5.2.3 10.2-1.4 14-4.6 2.7.7 5.5 1 8.5 1 14.9 0 27-10.3 27-23S46.9 6 32 6z"/>'
    '<circle cx="20" cy="29" r="3.2" fill="#0B0B12"/><circle cx="32" cy="29" r="3.2" fill="#0B0B12"/>'
    '<circle cx="44" cy="29" r="3.2" fill="#0B0B12"/></svg>'
)

HERO_ART = (
    '<svg class="hero-art" viewBox="0 0 320 300" aria-hidden="true" focusable="false">'
    '<rect x="0" y="0" width="196" height="52" rx="26" fill="#1E1E2B"/>'
    '<rect x="96" y="70" width="224" height="52" rx="26" fill="#3D8BFF"/>'
    '<rect x="0" y="140" width="150" height="52" rx="26" fill="#1E1E2B"/>'
    '<rect x="56" y="210" width="264" height="52" rx="26" fill="#3D8BFF" opacity=".85"/>'
    '<circle cx="36" cy="166" r="6" fill="#A1A1B5"/><circle cx="58" cy="166" r="6" fill="#A1A1B5" opacity=".7"/>'
    '<circle cx="80" cy="166" r="6" fill="#A1A1B5" opacity=".45"/>'
    '<text x="300" y="290" text-anchor="end" font-size="12" fill="#A1A1B5" '
    'font-family="-apple-system,BlinkMacSystemFont,sans-serif">Delivered</text></svg>'
)

_PLOTLY_JS = None


def _plotly_js():
    """The installed plotly.js bundle (matches what plotly.py serializes), cached."""
    global _PLOTLY_JS
    if _PLOTLY_JS is None:
        from plotly.offline import get_plotlyjs
        _PLOTLY_JS = get_plotlyjs().replace('</script', '<\\/script')
    return _PLOTLY_JS


# ---------------------------------------------------------------------------
# Chart embedding
# ---------------------------------------------------------------------------

def embed_plotly_chart(fig, div_id, height=400, mobile_height=None, aria='Chart',
                       mobile_layout=None, mobile_restyle=None, hide_legend=False):
    """Render a figure into a themed, self-contained <figure> + WR.plot() call."""
    f = go.Figure(fig)
    f.update_layout(
        template=viz.WRAPPED_TEMPLATE, title_text='', height=None, width=None, autosize=True,
        paper_bgcolor='rgba(0,0,0,0)', plot_bgcolor='rgba(0,0,0,0)', dragmode=False,
        font=dict(family=viz.FONT, color=viz.INK_2),
    )
    # Section copy explains the units; drop axis titles (e.g. main.py's xaxis_title='Month')
    f.update_xaxes(fixedrange=True, title_text='')
    f.update_yaxes(fixedrange=True, title_text='')
    if hide_legend:
        f.update_layout(showlegend=False)
    spec = f.to_plotly_json()
    layout = spec.get('layout', {})
    layout.pop('meta', None)
    payload = {'data': spec.get('data', []), 'layout': layout}
    if mobile_layout:
        payload['m'] = mobile_layout
    if mobile_restyle:
        payload['mr'] = mobile_restyle
    js = json.dumps(payload, cls=PlotlyJSONEncoder).replace('</', '<\\/')
    did = re.sub(r'[^A-Za-z0-9_-]', '-', str(div_id))
    hm = int(mobile_height or height)
    return (f'<figure class="chart-wrap"><div class="chart" id="{did}" role="img" aria-label="{esc(aria)}" '
            f'style="--h:{int(height)}px;--hm:{hm}px"></div></figure>'
            f'<script>WR.plot("{did}",{js});</script>')


def _legend_html(items):
    """items: [(label, color)] -> HTML legend list (identity = dot + name)."""
    lis = ''.join(f'<li><span class="dot" style="background:{_color(c)}"></span>{esc(n)}</li>'
                  for n, c in items if n)
    return f'<ul class="legend" aria-label="Legend">{lis}</ul>' if lis else ''


# ---------------------------------------------------------------------------
# Normalizing figures (accepts figures from older visualize.py versions too)
# ---------------------------------------------------------------------------

def _norm_stacked(fig):
    if fig is None:
        return None
    if _meta(fig).get('wr') == 'stacked_area':
        return fig
    rows = []
    for t in fig.data:
        if getattr(t, 'type', None) != 'scatter' or t.x is None or t.y is None:
            continue
        for x, y in zip(t.x, t.y):
            rows.append((x, t.name, y))
    if not rows:
        return None
    return viz.create_stacked_area(pd.DataFrame(rows, columns=['year_month', 'contact_name', 'count']))


def _norm_heatmap(fig):
    if fig is None:
        return None
    if _meta(fig).get('wr') == 'heatmap':
        return fig
    t = next((t for t in fig.data if getattr(t, 'type', None) == 'heatmap'), None)
    if t is None or t.z is None:
        return None
    hours = []
    for i, x in enumerate(t.x if t.x is not None else range(len(t.z[0]))):
        m = re.match(r'^\s*(\d{1,2})', str(x))
        hours.append(int(m.group(1)) if m else i)
    df = pd.DataFrame([list(r) for r in t.z], index=list(t.y), columns=hours)
    return viz.create_hour_day_heatmap(df)


def _norm_volume(fig):
    if fig is None:
        return None
    if _meta(fig).get('wr') == 'yearly_volume':
        return fig
    bars = [t for t in fig.data if getattr(t, 'type', None) == 'bar']
    sent = next((t for t in bars if 'sent' in str(t.name).lower()), None)
    recv = next((t for t in bars if 'rece' in str(t.name).lower()), None)
    if sent is None or recv is None:
        return None
    df = pd.DataFrame({'year': list(sent.x), 'sent': list(sent.y), 'received': list(recv.y)})
    return viz.create_yearly_volume_bar(df)


def _trace_xy(fig, i):
    t = fig.data[i]
    return [str(x) for x in t.x], [num(y) or 0 for y in t.y]


# ---------------------------------------------------------------------------
# Context
# ---------------------------------------------------------------------------

class Ctx(dict):
    __getattr__ = dict.get


def _people(df):
    if _df(df) is None or 'contact_name' not in df.columns:
        return []
    out = []
    for r in df.to_dict('records'):
        name = mask_name(r.get('contact_name'))
        total, sent, recv = num(r.get('total_messages')), num(r.get('sent')), num(r.get('received'))
        if total is None and sent is not None and recv is not None:
            total = sent + recv
        if name is None or total is None or total <= 0:
            continue
        if recv is None and sent is not None:
            recv = total - sent
        if sent is None and recv is not None:
            sent = total - recv
        out.append(dict(name=name, total=total, sent=sent, received=recv,
                        years_active=num(r.get('years_active')),
                        first=to_date(r.get('first_message')), last=to_date(r.get('last_message'))))
    out.sort(key=lambda p: -p['total'])
    return out


def _build_ctx(kw):
    stats = kw.get('stats')
    stats = stats if isinstance(stats, dict) else {}
    year_mode = bool(kw.get('year_mode'))
    mode = stats.get('mode') if stats.get('mode') in ('all', 'year') else ('year' if year_mode else 'all')
    is_year = mode == 'year'
    fy = num(stats.get('focus_year')) or num(kw.get('focus_year'))
    fy = int(fy) if fy else None

    tc = _people(kw.get('top_contacts'))
    tby = _df(kw.get('top_by_year'))
    tby_years = []
    if tby is not None and 'year' in tby.columns:
        tby_years = sorted({int(y) for y in tby['year'].tolist() if num(y) is not None})

    fd, ld = to_date(stats.get('first_date')), to_date(stats.get('last_date'))
    first_year = fd.year if fd else (tby_years[0] if tby_years else None)
    last_year = ld.year if ld else (tby_years[-1] if tby_years else None)
    if is_year and fy:
        first_year = first_year or fy
        last_year = last_year or fy
    # Fallback dates from the top contacts, only when consistent with the year range
    if fd is None and tc:
        firsts = [p['first'] for p in tc if p['first']]
        cand = min(firsts) if firsts else None
        if cand and (first_year is None or cand.year == first_year):
            fd = cand
            first_year = first_year or cand.year
    if ld is None and tc:
        lasts = [p['last'] for p in tc if p['last']]
        cand = max(lasts) if lasts else None
        if cand and (last_year is None or cand.year == last_year):
            ld = cand
            last_year = last_year or cand.year

    years_covered = num(stats.get('years_covered'))
    if years_covered is None:
        if is_year:
            years_covered = 1
        elif tby_years:
            years_covered = len(tby_years)
        elif first_year and last_year:
            years_covered = last_year - first_year + 1

    total = num(stats.get('total_messages'))
    total = total if total is not None else num(kw.get('total_messages'))
    sent = num(stats.get('total_sent'))
    sent = sent if sent is not None else num(kw.get('total_sent'))
    recv = num(stats.get('total_received'))
    recv = recv if recv is not None else num(kw.get('total_received'))
    if recv is None and total is not None and sent is not None:
        recv = total - sent
    if sent is None and total is not None and recv is not None:
        sent = total - recv
    if total is None and sent is not None and recv is not None:
        total = sent + recv
    contacts = num(stats.get('total_contacts'))
    contacts = contacts if contacts is not None else num(kw.get('total_contacts'))

    partial_year = bool(ld and (ld.month, ld.day) != (12, 31))
    partial_month = bool(ld and ld.day != calendar.monthrange(ld.year, ld.month)[1])

    charts = kw.get('charts') if isinstance(kw.get('charts'), dict) else {}
    stacked = _safe_val(_norm_stacked, _fig(charts, 'stacked_area'))
    colors = dict(_meta(stacked).get('colors') or {}) if stacked is not None else {}

    return Ctx(
        kw=kw, stats=stats, mode=mode, is_year=is_year, fy=fy,
        first_date=fd, last_date=ld, first_year=first_year, last_year=last_year,
        years_covered=years_covered, total=total, sent=sent, received=recv, contacts=contacts,
        partial_year=partial_year, partial_month=partial_month,
        people=tc, top_by_year=tby, charts=charts, stacked=stacked, colors=colors,
    )


def _safe_val(fn, *args):
    try:
        return fn(*args)
    except Exception as e:
        print(f"[report] warning: {fn.__name__} failed ({type(e).__name__}: {e})", file=sys.stderr)
        return None


def _person_color(ctx, name):
    return _color(ctx.colors.get(name)) if ctx.colors else 'var(--axis)'


def _split_bar(sent, received, size=''):
    s, r = num(sent), num(received)
    if s is None or r is None or s < 0 or r < 0 or s + r <= 0:
        return ''
    pct = s / (s + r) * 100
    segs = ''
    if s > 0:
        segs += f'<span class="you" style="flex-grow:{s:.0f}"></span>'
    if r > 0:
        segs += f'<span class="them" style="flex-grow:{r:.0f}"></span>'
    return f'<div class="split {size}" role="img" aria-label="You sent {pct:.0f}%">{segs}</div>'


def _split_caption(sent, received):
    s, r = fmt_int(sent), fmt_int(received)
    if s is None or r is None:
        return ''
    return (f'<p class="cap"><span class="key"></span>You {s}<span class="sep">·</span>'
            f'<span class="key them"></span>Them {r}</p>')


def _stat(label, value, sub=None, accent=None, cls=''):
    if value is None:
        return ''
    style = f' style="--accent:var(--{accent})"' if accent else ''
    sub_html = f'<div class="stat-sub">{esc(sub)}</div>' if sub else ''
    return (f'<div class="stat {cls}"{style}><div class="stat-label">{esc(label)}</div>'
            f'<div class="stat-value">{esc(value)}</div>{sub_html}</div>')


def _tile_grid_style(n):
    """Pick a column count that leaves no ragged last row at full desktop width."""
    cols = next((c for c in (6, 5, 4, 3) if n % c == 0), None)
    if cols is None:
        cols = max((6, 5, 4, 3), key=lambda c: (n % c, c))
    cols = max(1, min(cols, n))
    width = int((1000 - (cols - 1) * 12) / cols) - 1
    return f' style="--tile-min:{width}px"'


def _stat_grid_style(n):
    cols = next((c for c in (5, 4, 3) if n % c == 0), None)
    if cols is None:
        cols = max((5, 4, 3), key=lambda c: (n % c, c))
    cols = max(1, min(cols, n))
    width = int((1000 - (cols - 1) * 16) / cols) - 1
    return f' style="--stat-min:{width}px"'


def _period_word(ctx):
    return 'of your one-on-one messages'


# ---------------------------------------------------------------------------
# Sections. Each returns (kicker, title, lede_html, body_html) or None.
# ---------------------------------------------------------------------------

def _sec_numbers(ctx):
    st = ctx.stats
    cards = []
    split = ''
    if ctx.sent is not None and ctx.received is not None and (ctx.sent + ctx.received) > 0:
        share = ctx.sent / (ctx.sent + ctx.received)
        split = (
            '<div class="stat split-card">'
            '<div class="split-head">'
            f'<div><div class="stat-label"><span class="key"></span>You sent</div>'
            f'<div class="stat-value">{esc(fmt_int(ctx.sent))}</div></div>'
            f'<div class="r"><div class="stat-label"><span class="key them"></span>You received</div>'
            f'<div class="stat-value">{esc(fmt_int(ctx.received))}</div></div>'
            '</div>'
            f'{_split_bar(ctx.sent, ctx.received, "lg")}'
            f'<p class="cap">{esc(fmt_pct(share))} of all messages came from you.</p>'
            '</div>')
    cards.append(_stat('People', fmt_int(ctx.contacts), 'in one-on-one chats', 'pink'))
    apd = num(st.get('avg_per_day'))
    if apd is not None:
        cards.append(_stat('A day, on average', f"{apd:.1f}" if apd < 10 else fmt_int(apd), 'messages', 'cyan'))
    cards.append(_stat('Words you typed', fmt_compact(st.get('words_sent')), None, 'violet'))
    te = _get(st, 'top_emoji') or {}
    emoji = str(te.get('emoji')).strip() if isinstance(te, dict) and te.get('emoji') else None
    if emoji and not _EMOJI_JUNK.match(emoji):
        cnt = fmt_int(te.get('count'))
        sub = (f"{cnt} times" + (' in texts you sent' if te.get('scope') == 'sent' else '')) if cnt else None
        cards.append(_stat('Top emoji', emoji, sub, 'amber'))
    ad, dr = num(st.get('active_days')), num(st.get('days_in_range'))
    if ad is not None and ad > 0:
        if dr and ad >= dr:
            sub = 'every single day'
        elif dr:
            sub = f"of {fmt_int(dr)} ({fmt_pct(ad / dr)})"
        else:
            sub = None
        cards.append(_stat('Days with messages', fmt_int(ad), sub, 'green'))
    if not ctx.is_year and ctx.years_covered:
        since = fmt_month(ctx.first_date) or (str(ctx.first_year) if ctx.first_year else None)
        cards.append(_stat('Years', fmt_int(ctx.years_covered), f"since {since}" if since else None, 'orange'))
    cards = [c for c in cards if c]
    grid = ''.join(cards)
    body = split + (f'<div class="stats"{_stat_grid_style(len(cards))}>{grid}</div>' if grid else '')
    if not body:
        return None
    return ('💬 By the numbers', 'The big picture', '', body)


def _sec_people(ctx):
    people = ctx.people
    if not people:
        return None
    total = num((ctx.stats.get('direct') or {}).get('total')) or ctx.total  # a person's share is of one-on-one messages
    top = people[0]
    pct = fmt_pct(top['total'] / total) if total else None
    lede = f'<b>{esc(top["name"])}</b> was your #1: {esc(fmt_int(top["total"]))} messages'
    lede += f', {esc(pct)} {esc(_period_word(ctx))}.' if pct else '.'

    if len(people) < 3:
        return ('🏆 Your people', 'Your people', f'<p class="lede">{lede}</p>', _rows(ctx, people, 1))

    meta = []
    if ctx.is_year:
        mt = _df(ctx.kw.get('monthly_top_2025'))
        if mt is not None and 'contact_name' in mt.columns:
            n = sum(1 for c in mt['contact_name'].tolist() if mask_name(c) == top['name'])
            if n:
                meta.append(f'#1 in {n} of {len(mt)} months')
    else:
        fm = fmt_month(top['first'])
        if fm:
            meta.append(f'first message {fm}')
        ya = fmt_int(top['years_active'])
        if ya:
            meta.append(f'{ya} years active' if ya != '1' else '1 year active')
    meta_html = ''.join(f'<span class="pill neutral">{esc(m)}</span>' for m in meta)
    spot = (
        '<article class="spot"><span class="spot-rank" aria-hidden="true">1</span>'
        '<div class="spot-top"><span class="medal" aria-hidden="true">🥇</span>Number one'
        f'<span class="dot" style="background:{_person_color(ctx, top["name"])}" aria-hidden="true"></span></div>'
        f'<h3 class="spot-name">{esc(top["name"])}</h3>'
        f'<p class="spot-total"><b>{esc(fmt_int(top["total"]))}</b> messages'
        + (f' · {esc(pct)} {esc(_period_word(ctx))}' if pct else '') + '</p>'
        f'{_split_bar(top["sent"], top["received"], "lg")}{_split_caption(top["sent"], top["received"])}'
        + (f'<div class="spot-meta">{meta_html}</div>' if meta_html else '') +
        '</article>')
    pods = ''
    for medal, label, p in (('🥈', 'Number two', people[1]), ('🥉', 'Number three', people[2])):
        pods += (
            '<article class="pod">'
            f'<div class="pod-top"><span class="medal" aria-hidden="true">{medal}</span>{label}'
            f'<span class="dot" style="background:{_person_color(ctx, p["name"])}" aria-hidden="true"></span></div>'
            f'<h3 class="pod-name">{esc(p["name"])}</h3>'
            f'<p class="pod-total">{esc(fmt_int(p["total"]))} messages</p>'
            f'{_split_bar(p["sent"], p["received"])}{_split_caption(p["sent"], p["received"])}'
            '</article>')
    body = spot + f'<div class="podium">{pods}</div>' + _rows(ctx, people[3:10], 4, people[0]['total'])
    return ('🏆 Your people', 'Your people', f'<p class="lede">{lede}</p>', body)


def _rows(ctx, people, start_rank, scale=None):
    if not people:
        return ''
    scale = scale or max(p['total'] for p in people)
    lis = ''
    for i, p in enumerate(people, start=start_rank):
        color = _person_color(ctx, p['name'])
        w = max(2.0, min(100.0, p['total'] / scale * 100)) if scale else 0
        fill = color if color.startswith('#') else 'var(--muted)'
        lis += (
            f'<li class="row"><span class="rk">{i}</span>'
            f'<span class="dot" style="background:{color}" aria-hidden="true"></span>'
            f'<span class="nm" title="{esc(p["name"])}">{esc(p["name"])}</span>'
            f'<span class="mag" aria-hidden="true"><span style="width:{w:.1f}%;background:{fill}"></span></span>'
            f'<span class="tt">{esc(fmt_int(p["total"]))}</span></li>')
    return f'<ol class="rows" start="{start_rank}">{lis}</ol>'


def _sec_balance(ctx):
    people = [p for p in ctx.people[:10] if p['sent'] is not None and p['received'] is not None]
    if not people:
        return None
    more = sum(1 for p in people if p['sent'] > p['received'])
    rows = ''
    for p in people:
        tot = p['sent'] + p['received']
        if tot <= 0:
            continue
        share = p['sent'] / tot * 100
        rows += (
            '<div class="bal-row">'
            f'<span class="nm" title="{esc(p["name"])}">{esc(p["name"])}</span>'
            f'<div class="barw">{_split_bar(p["sent"], p["received"], "lg")}</div>'
            f'<span class="pc">{share:.0f}%</span>'
            f'{_split_caption(p["sent"], p["received"])}'
            '</div>')
    head = ('<div class="bal-head" aria-hidden="true"><span>Person</span><span class="mid">50 / 50</span>'
            '<span class="r">You sent</span></div>')
    chips = [f'<span class="chip">⚖️ You send more in <b>{more} of your top {len(people)}</b></span>']
    if ctx.sent is not None and ctx.received is not None and ctx.sent + ctx.received > 0:
        chips.append(f'<span class="chip"><span class="key"></span>Overall you sent '
                     f'<b>{esc(fmt_pct(ctx.sent / (ctx.sent + ctx.received)))}</b></span>')
    lede = ('<p class="lede">Each bar splits one conversation: <span class="key"></span>blue is what you sent, '
            '<span class="key them"></span>gray is what they sent. The tick marks an even 50 / 50.</p>')
    body = f'<div class="chips">{"".join(chips)}</div><div class="bal">{head}{rows}</div>'
    return ('⚖️ Balance', 'Who carries the conversation', lede, body)


def _partial_volume(fig, ctx):
    """Fade + asterisk the last bar when its period is still in progress."""
    ld = ctx.last_date
    if ld is None or not fig.data:
        return fig, '', None
    x = [str(v) for v in fig.data[0].x]
    if not x:
        return fig, '', None
    last = x[-1]
    if ctx.is_year:
        matches = last in (ld.strftime('%b'), ld.strftime('%B'), str(ld.month))
        partial = ctx.partial_month
    else:
        matches = last == str(ld.year)
        partial = ctx.partial_year
    if not (matches and partial):
        return fig, '', x
    fig = go.Figure(fig)
    for t in fig.data:
        t.marker.opacity = [1] * (len(x) - 1) + [0.55]
    fig.update_xaxes(tickmode='array', tickvals=x, ticktext=x[:-1] + [last + '*'])
    return fig, f'*{last} is through {fmt_md(ld)}', x


def _sec_time(ctx):
    charts = ctx.charts
    parts = []
    lede = ''
    vol = _safe_val(_norm_volume, _fig(charts, 'yearly_volume'))
    if vol is not None:
        vol, note, xs = _partial_volume(vol, ctx)
        # Lede: busiest period
        try:
            sx, sy = _trace_xy(vol, 0)
            _, ry = _trace_xy(vol, 1)
            tots = [a + b for a, b in zip(sy, ry)]
            if tots:
                i = max(range(len(tots)), key=tots.__getitem__)
                label = 'month' if ctx.is_year else 'year'
                name = sx[i]
                if ctx.is_year:
                    try:
                        name = _dt.datetime.strptime(sx[i], '%b').strftime('%B')
                    except ValueError:
                        pass
                lede = (f'<p class="lede">Your busiest {label} was <b>{esc(name)}</b>, '
                        f'with {esc(fmt_int(tots[i]))} messages.</p>')
        except Exception:
            pass
        mobile = {'legend.font.size': 11, 'xaxis.tickangle': 0}
        if xs:
            if ctx.is_year:
                short = [s[:1] for s in xs]
            else:
                short = ["'" + s[-2:] if len(s) == 4 and s.isdigit() else s for s in xs]
            if note:
                short[-1] += '*'
            mobile.update({'xaxis.tickmode': 'array', 'xaxis.tickvals': xs, 'xaxis.ticktext': short})
        title = 'Messages per month' if ctx.is_year else 'Messages per year'
        head = (f'<div class="panel-head"><h3>{title}</h3>'
                + (f'<p class="note">{esc(note)}</p>' if note else '') + '</div>')
        aria = f"{title}, you sent vs you received" + (f" ({note.lstrip('*')})" if note else '')
        parts.append('<div class="panel">' + head
                     + embed_plotly_chart(vol, 'chart-volume', 340, 280, aria, mobile, hide_legend=True)
                     + _legend_html([('You sent', viz.SENT), ('You received', viz.RECEIVED)]) + '</div>')

    tiles = _person_of_month(ctx) if ctx.is_year else _year_tiles(ctx)
    if tiles:
        parts.append(tiles)

    st = ctx.stacked
    if st is not None:
        st = go.Figure(st)
        ld = ctx.last_date
        note = ''
        try:
            xs = [pd.Timestamp(x) for x in st.data[0].x]
            if ld and ctx.partial_month and xs and (xs[-1].year, xs[-1].month) == (ld.year, ld.month):
                prev = xs[-2] if len(xs) > 1 else xs[-1] - pd.Timedelta(days=30)
                x0 = prev + (xs[-1] - prev) / 2
                x1 = xs[-1]
                rng = st.layout.xaxis.range
                if rng and len(rng) == 2 and pd.Timestamp(rng[1]) > x1:
                    x1 = pd.Timestamp(rng[1])
                st.add_shape(type='rect', xref='x', yref='paper', x0=x0, x1=x1, y0=0, y1=1,
                             fillcolor='rgba(255,255,255,0.06)', line_width=0, layer='below')
                st.add_annotation(x=x1, xref='x', y=1, yref='paper', text='partial month',
                                  showarrow=False, xanchor='right', yanchor='bottom',
                                  font=dict(size=11, color=viz.MUTED))
                st.update_layout(margin=dict(t=26))
                note = f'{fmt_month(ld)} is through {fmt_md(ld)}'
        except Exception:
            pass
        names = [t.name for t in st.data]
        legend = _legend_html([(t.name, getattr(t, 'fillcolor', None)) for t in st.data])
        mobile = {'xaxis.dtick': 'M2' if ctx.is_year else 'M24'}
        aria = f"Monthly messages, top {min(len(names), 7)} people" + (" plus others" if len(names) > 7 else '')
        head = ('<div class="panel-head"><h3>Your top people, month by month</h3>'
                + (f'<p class="note">{esc(note)}</p>' if note else '') + '</div>')
        parts.append('<div class="panel">' + head
                     + embed_plotly_chart(st, 'chart-stacked', 420, 300, aria, mobile, hide_legend=True)
                     + legend + '</div>')
    if not parts:
        return None
    title = f'{ctx.fy}, month by month' if ctx.is_year and ctx.fy else 'Over time'
    return ('📈 Over time', title, lede, ''.join(parts))


def _year_tiles(ctx):
    tby = ctx.top_by_year
    if tby is None or not {'year', 'contact_name', 'total_messages'} <= set(tby.columns):
        return ''
    d = tby.copy()
    if 'rank' not in d.columns:
        d['rank'] = d.groupby('year')['total_messages'].rank(ascending=False, method='first')
    tiles = ''
    for year in sorted({int(y) for y in d['year'].tolist() if num(y) is not None}):
        yd = d[d['year'] == year].sort_values(['rank', 'total_messages'], ascending=[True, False]).head(3)
        recs = [(mask_name(r['contact_name']), num(r['total_messages'])) for r in yd.to_dict('records')]
        recs = [(n, c) for n, c in recs if n and c is not None]
        if not recs:
            continue
        so_far = ctx.partial_year and ctx.last_date and year == ctx.last_date.year
        tag = '<span class="tag">so far</span>' if so_far else ''
        n1, c1 = recs[0]
        more = ''.join(
            f'<li><span class="r">{i}</span><span class="n">{esc(n)}</span><span class="c">{esc(fmt_compact(c))}</span></li>'
            for i, (n, c) in enumerate(recs[1:], start=2))
        tiles += (
            '<div class="tile">'
            f'<div class="tile-k"><span>{year}</span>{tag}</div>'
            f'<div class="tile-name"><span class="dot" style="background:{_person_color(ctx, n1)}" aria-hidden="true"></span>'
            f'<span>{esc(n1)}</span></div>'
            f'<div class="tile-count">{esc(fmt_int(c1))} messages</div>'
            + (f'<ol class="tile-more">{more}</ol>' if more else '') + '</div>')
    if not tiles:
        return ''
    n = tiles.count('<div class="tile">')
    return f'<h3 class="sub-h">#1 of each year</h3><div class="tiles"{_tile_grid_style(n)}>{tiles}</div>'


def _person_of_month(ctx):
    mt = _df(ctx.kw.get('monthly_top_2025'))
    if mt is not None and {'contact_name', 'count'} <= set(mt.columns):
        d = mt.copy()
        if 'month' in d.columns:
            d = d.sort_values('month')
        tiles = ''
        ld = ctx.last_date
        for r in d.to_dict('records'):
            name, cnt = mask_name(r.get('contact_name')), num(r.get('count'))
            if not name or cnt is None:
                continue
            m = num(r.get('month'))
            label = r.get('month_name') or (calendar.month_abbr[int(m)] if m else '')
            so_far = bool(ld and ctx.partial_month and m and int(m) == ld.month
                          and (ctx.fy is None or ctx.fy == ld.year))
            tag = '<span class="tag">so far</span>' if so_far else ''
            tiles += (
                '<div class="tile">'
                f'<div class="tile-k"><span>{esc(label)}</span>{tag}</div>'
                f'<div class="tile-name"><span class="dot" style="background:{_person_color(ctx, name)}" aria-hidden="true"></span>'
                f'<span>{esc(name)}</span></div>'
                f'<div class="tile-count">{esc(fmt_int(cnt))} messages</div></div>')
        if tiles:
            n = tiles.count('<div class="tile">')
            return f'<h3 class="sub-h">Person of the month</h3><div class="tiles months"{_tile_grid_style(n)}>{tiles}</div>'
    # Fallback: the legacy bar chart, restyled
    fig = _fig(ctx.charts, 'monthly_top')
    if fig is None:
        return ''
    t = fig.data[0]
    df = pd.DataFrame({'month_name': list(t.x), 'contact_name': list(t.text or t.customdata or []),
                       'count': list(t.y)})
    f2 = viz.create_monthly_top_contacts(df, color_map=ctx.colors or None)
    return ('<h3 class="sub-h">Person of the month</h3><div class="panel">'
            + embed_plotly_chart(f2, 'chart-monthly-top', 360, 300, 'Top person each month',
                                 {'xaxis.tickangle': 0}) + '</div>')


def _sec_rhythm(ctx):
    st = ctx.stats
    hm = _safe_val(_norm_heatmap, _fig(ctx.charts, 'heatmap'))
    hour = num(st.get('most_active_hour'))
    weekday = st.get('most_active_weekday') if isinstance(st.get('most_active_weekday'), str) else None
    late = num(st.get('late_night_pct'))
    lede = ''
    if hm is not None:
        z = [[num(v) or 0 for v in row] for row in hm.data[0].z]
        days = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
        total = sum(sum(r) for r in z)
        if total > 0 and len(z) == 7 and all(len(r) == 24 for r in z):
            di, hi = max(((d, h) for d in range(7) for h in range(24)), key=lambda p: z[p[0]][p[1]])
            lede = (f'<p class="lede">The busiest hour of your week: <b>{days[di]}s around {fmt_hour(hi)}</b>. '
                    'Brighter squares mean more messages, sent and received.</p>')
            if hour is None:
                hour = max(range(24), key=lambda h: sum(z[d][h] for d in range(7)))
            if weekday is None:
                weekday = days[max(range(7), key=lambda d: sum(z[d]))]
            if late is None:
                late = sum(z[d][h] for d in range(7) for h in range(4)) / total
    chips = []
    if hour is not None:
        chips.append(f'<span class="chip">🕒 Peak hour <b>{esc(fmt_hour(hour))}</b></span>')
    if weekday:
        wd = weekday.strip().capitalize()
        chips.append(f'<span class="chip">📅 Busiest weekday <b>{esc(wd if wd.endswith("s") else wd + "s")}</b></span>')
    if late is not None:
        chips.append(f'<span class="chip">🌙 <b>{esc(fmt_pct(late))}</b> between 12 and 4 AM</span>')
    body = f'<div class="chips">{"".join(chips)}</div>' if chips else ''
    if hm is not None:
        body += ('<div class="panel"><div class="panel-head"><h3>Day of week × hour</h3>'
                 f'<p class="note">{esc(_zone(ctx))}</p></div>'
                 + embed_plotly_chart(hm, 'chart-heatmap', 300, 240,
                                      'Heatmap of messages by day of week and hour of day',
                                      {'margin.r': 4}, {'showscale': False})
                 + '</div>')
    if not body:
        return None
    return ('🕒 Your rhythm', 'When the conversations happen', lede, body)


def _sec_moments(ctx):
    st = ctx.stats
    cards = []
    bd = _get(st, 'busiest_day')
    if isinstance(bd, dict) and fmt_int(bd.get('count')):
        who = mask_name(bd.get('top_contact'))
        when = fmt_date(bd.get('date'))
        tcc = fmt_int(bd.get('top_contact_count'))
        with_who = (f'{tcc} of them with {who}' if tcc else f'mostly with {who}') if who else None
        what = ' · '.join(x for x in (when, with_who) if x)
        cards.append('<div class="moment" style="--accent:var(--orange)"><div class="stat-label">🔥 Busiest day</div>'
                     f'<div class="big">{esc(fmt_int(bd.get("count")))}<small>messages</small></div>'
                     f'<p class="what">{esc(what)}</p></div>')
    ls = _get(st, 'longest_streak')
    if isinstance(ls, dict) and fmt_int(ls.get('days')):
        who = mask_name(ls.get('contact'))
        rng = fmt_range(ls.get('start'), ls.get('end'))
        days = num(ls.get('days'))
        what = ' · '.join(x for x in (f'in a row with {who}' if who else 'in a row', rng) if x)
        cards.append('<div class="moment" style="--accent:var(--pink)"><div class="stat-label">📆 Longest streak</div>'
                     f'<div class="big">{esc(fmt_int(days))}<small>{"day" if days == 1 else "days"}</small></div>'
                     f'<p class="what">{esc(what)}</p></div>')
    you, them = fmt_dur(st.get('median_reply_min_you')), fmt_dur(st.get('median_reply_min_them'))
    duel = ''
    if you or them:
        halves = ''
        if you:
            halves += f'<div class="you"><div class="stat-label">⏱️ You reply in</div><div class="big">{esc(you)}</div></div>'
        if them:
            halves += f'<div class="them"><div class="stat-label">⏱️ They reply in</div><div class="big">{esc(them)}</div></div>'
        rc = _get(st, 'reply_counts') or {}
        basis = ''
        if isinstance(rc, dict) and fmt_int(rc.get('you')) and fmt_int(rc.get('them')):
            basis = f" Based on {fmt_int(rc.get('you'))} of your replies and {fmt_int(rc.get('them'))} of theirs."
        duel = (f'<div class="duel">{halves}</div>'
                f'<p class="note">Median reply time, counting replies within 24 h.{esc(basis)}</p>')
    if not cards and not duel:
        return None
    body = (f'<div class="moments">{"".join(cards)}</div>' if cards else '') + duel
    return ('🔥 Big moments', 'Big moments', '', body)


_EMOJI_JUNK = re.compile('^[\U0001F3FB-\U0001F3FF\u200d\ufe0e\ufe0f\u20e3\\s]+$')


def _sec_emoji(ctx):
    edf = _df(ctx.kw.get('emojis_df'))
    items = []
    if edf is not None and {'emojis', 'count'} <= set(edf.columns):
        d = edf.copy()
        if ctx.is_year and ctx.fy and 'year' in d.columns:
            d = d[d['year'] == ctx.fy]
        d = d[d['emojis'].map(lambda e: isinstance(e, str) and e.strip() != '' and not _EMOJI_JUNK.match(e))]
        if not d.empty:
            agg = d.groupby('emojis')['count'].sum().sort_values(ascending=False)
            items = [(e, num(c)) for e, c in agg.items() if num(c)]
    te = _get(ctx.stats, 'top_emoji')
    if isinstance(te, dict) and te.get('emoji') and not _EMOJI_JUNK.match(str(te.get('emoji'))):
        e = str(te['emoji']).strip()
        items = [(e, num(te.get('count')))] + [(x, c) for x, c in items if x != e]
    if not items:
        return None
    e0, c0 = items[0]
    scope = ' (texts you sent)' if isinstance(te, dict) and te.get('scope') == 'sent' else ''
    top = ('<div class="emoji-top">'
           f'<div class="emoji-big" role="img" aria-label="Top emoji">{esc(e0)}</div>'
           f'<div><div class="stat-label">Your most-used emoji{esc(scope)}</div>'
           + (f'<div class="stat-value">{esc(fmt_int(c0))}</div><div class="stat-sub">times</div>' if c0 else '')
           + '</div></div>')
    row = ''.join(f'<div class="emoji-cell"><div class="e">{esc(e)}</div><div class="c">{esc(fmt_int(c)) or ""}</div></div>'
                  for e, c in items[1:10])
    body = top + (f'<div class="emoji-row">{row}</div>' if row else '')
    title = f'Your {ctx.fy} in emoji' if ctx.is_year and ctx.fy else 'Your emoji'
    return ('😀 Emoji', title, '', body)


def _first_sentence(s):
    m = re.match(r'^(.+?[a-z0-9%)])\.(\s|$)', s)
    return (m.group(1) + '.') if m else s


def _parse_insights(insights):
    items = insights.get('ai_insights') if isinstance(insights, dict) else None
    if not items:
        return []
    clean = []
    for it in items:
        if not isinstance(it, (list, tuple)) or len(it) < 2:
            continue
        try:
            title, body = _clean_text(it[0]), _clean_text(it[1])
        except (TypeError, IndexError, KeyError):
            continue
        if title and body:
            clean.append((title, body))
    cards, i = [], 0
    while i < len(clean):
        title, body = clean[i]
        if body.rstrip().endswith(':') and ': ' not in title:
            members, j, kind = [], i + 1, None
            while j < len(clean):
                t, b = clean[j]
                if ': ' not in t:
                    break
                k, n = t.split(': ', 1)
                kind = kind or k
                if k != kind:
                    break
                members.append((n.strip(), _first_sentence(b)))
                j += 1
            if members:
                cards.append(dict(kind='group', name=title, body=body.rstrip().rstrip(':').strip() + '.',
                                  members=members))
            i = j
            continue
        if ': ' in title:
            k, n = title.split(': ', 1)
            cards.append(dict(kind='single', kicker=k.strip(), name=n.strip(), body=body))
        else:
            cards.append(dict(kind='single', kicker=None, name=title, body=body))
        i += 1
    return cards


def _sec_insights(ctx):
    cards = _parse_insights(ctx.kw.get('insights'))
    if not cards:
        return None
    iw = _get(ctx.stats, 'insight_window')
    ws, we = (num(iw.get('start_year')), num(iw.get('end_year'))) if isinstance(iw, dict) else (None, None)
    if ws and we:
        period = f'In {int(we)}' if int(ws) == int(we) else f'{int(ws)} → {int(we)}'
    elif ctx.is_year and ctx.fy:
        period = f'In {ctx.fy}'
    else:
        fy = num(ctx.kw.get('focus_year')) or ctx.last_year
        period = f'{int(fy) - 2} → {int(fy)}' if fy else None

    def card(c):
        if c['kind'] == 'group':
            lis = ''.join(f'<li><b>{esc(n)}</b>{esc(s)}</li>' for n, s in c['members'])
            return ('<article class="insight"><div class="insight-k">Pattern</div>'
                    f'<h3 class="insight-name">{esc(c["name"])}</h3>'
                    f'<p class="insight-body">{esc(c["body"])}</p><ul class="insight-list">{lis}</ul></article>')
        bits = [f'<span>{esc(c["kicker"])}</span>'] if c['kicker'] else []
        if period:
            bits.append(f'<span class="nw">{esc(period)}</span>')
        k = ' · '.join(bits) or 'Insight'
        return ('<article class="insight">'
                f'<div class="insight-k">{k}</div><h3 class="insight-name">{esc(c["name"])}</h3>'
                f'<p class="insight-body">{esc(c["body"])}</p></article>')

    shown, rest = (cards[:8], cards[8:]) if len(cards) > 10 else (cards, [])
    body = '<div class="insights">' + ''.join(card(c) for c in shown) + '</div>'
    if rest:
        body += (f'<details class="more"><summary>{len(rest)} more</summary>'
                 '<div class="insights">' + ''.join(card(c) for c in rest) + '</div></details>')
    return ('💡 Plot twists', 'Plot twists', '', body)


# ---- Legacy optional sections (only when main.py passes their data) ----

def _list_card(title, note, items):
    lis = ''.join(f'<li><span class="n">{esc(n)}</span><span class="v">{esc(v)}</span></li>'
                  for n, v in items if n and v)
    if not lis:
        return ''
    return (f'<div class="list-card"><h3>{esc(title)}</h3>'
            + (f'<p class="note">{esc(note)}</p>' if note else '') + f'<ul>{lis}</ul></div>')


def _sec_vocab(ctx):
    old, new = ctx.kw.get('wordcloud_old'), ctx.kw.get('wordcloud_new')
    if not old or not new:
        return None

    def cloud(words):
        spans = ''
        for i, w in enumerate(list(words)[:12]):
            word = w[0] if isinstance(w, (list, tuple)) else w
            size = max(15, 30 - i * 1.4)
            spans += f'<span style="font-size:{size:.0f}px">{esc(word)}</span>'
        return f'<div class="words">{spans}</div>'

    y0 = ctx.first_year or ''
    y1 = ctx.last_year or ''
    body = ('<div class="pair">'
            f'<div class="list-card"><h3>{esc(y0)}</h3><p class="note">Then</p>{cloud(old)}</div>'
            f'<div class="list-card"><h3>{esc(y1)}</h3><p class="note">Now</p>{cloud(new)}</div></div>')
    return ('🗣️ Vocabulary', f'Your words, {y0} → {y1}' if y0 and y1 else 'Your words',
            '<p class="lede">How your words changed (filler words excluded).</p>', body)


def _sec_grammar(ctx):
    f, c = ctx.kw.get('formal_contacts'), ctx.kw.get('casual_contacts')
    if not f and not c:
        return None
    fi = [(mask_name(n), f"score {num(s):.1f}" if num(s) is not None else None) for n, s in (f or [])[:5]]
    ci = [(mask_name(n), f"{num(p):.0f}% lowercase" if num(p) is not None else None) for n, p in (c or [])[:5]]
    body = ('<div class="pair">' + _list_card('📝 Most formal', 'Proper punctuation, longer sentences', fi)
            + _list_card('🔥 Most casual', 'All lowercase, slang-heavy', ci) + '</div>')
    return ('✍️ Grammar', 'Who gets your best English', '', body)


def _sec_debate(ctx):
    a, d = ctx.kw.get('agreers'), ctx.kw.get('debaters')
    if not a and not d:
        return None
    ai = [(mask_name(n), f"{num(r):.1f}% agreement" if num(r) is not None else None) for n, r in (a or [])[:3]]
    di = [(mask_name(n), f"{num(r):.1f}% debate" if num(r) is not None else None) for n, r in (d or [])[:3]]
    body = ('<div class="pair">' + _list_card('🤝 You agree with', '"totally", "exactly", "so true"', ai)
            + _list_card('⚡ You debate with', '"actually", "but", "not sure"', di) + '</div>')
    return ('💬 Agreement vs debate', 'Who brings out your "actually…"', '', body)


def _sec_churn(ctx):
    fo, nf = ctx.kw.get('fadeouts'), ctx.kw.get('new_friends')
    if not fo and not nf:
        return None
    fi = []
    for row in (fo or [])[:4]:
        try:
            n, o, w = row
        except (TypeError, ValueError):
            continue
        if num(o) and num(w) is not None:
            fi.append((mask_name(n), f"{fmt_int(o)} → {fmt_int(w)}"))
    ni = []
    for row in (nf or [])[:4]:
        try:
            n, o, w = row
        except (TypeError, ValueError):
            continue
        if num(o) is not None and num(w) is not None:
            ni.append((mask_name(n), f"{fmt_int(o)} → {fmt_int(w)}"))
    body = ('<div class="pair">' + _list_card('🌙 Fadeouts', 'Active before, quiet now', fi)
            + _list_card('☀️ New friends', 'Barely there before, central now', ni) + '</div>')
    return ('🔄 Social churn', 'Who faded, who arrived', '', body)


# ---- Hero and footer ----

def _group_bits(ctx):
    n = fmt_int((ctx.stats.get('group') or {}).get('chats'))
    return [f'<b>{esc(n)}</b> group {"chat" if n == "1" else "chats"}'] if n and n != '0' else []


def _hero(ctx):
    top = f'{HERO_ART}<div class="hero-top">{BUBBLE_SVG}<h1>iMessage Wrapped</h1></div>'
    if ctx.is_year and ctx.fy:
        pills = ''
        ld = ctx.last_date
        if ld and ld.year == ctx.fy and ctx.partial_year:
            pills = f'<div class="hero-pills"><span class="pill">through {esc(fmt_md(ld))}</span></div>'
        bits = []
        if fmt_int(ctx.total):
            bits.append(f'<b>{esc(fmt_int(ctx.total))}</b> messages')
        if fmt_int(ctx.contacts):
            bits.append(f'<b>{esc(fmt_int(ctx.contacts))}</b> people')
        bits += _group_bits(ctx)
        sub = f'<p class="hero-sub">{" · ".join(bits)}</p>' if bits else ''
        return (f'<header class="hero"><div class="wrap">{top}'
                f'<p class="hero-num">{ctx.fy}</p>{sub}{pills}</div></header>')
    a = fmt_month(ctx.first_date) or (str(ctx.first_year) if ctx.first_year else None)
    b = fmt_month(ctx.last_date) or (str(ctx.last_year) if ctx.last_year else None)
    rng = f'<p class="hero-range">{esc(a)} – {esc(b)}</p>' if a and b else ''
    big = f'<p class="hero-num">{esc(fmt_int(ctx.total))}</p>' if fmt_int(ctx.total) else ''
    bits = []
    if fmt_int(ctx.contacts):
        bits.append(f'with <b>{esc(fmt_int(ctx.contacts))}</b> people')
    bits += [f'and {b}' for b in _group_bits(ctx)]
    if ctx.years_covered:
        yc = int(ctx.years_covered)
        bits.append(f'across <b>{yc}</b> {"year" if yc == 1 else "years"}')
    sub = f'<p class="hero-sub">messages {" ".join(bits)}</p>' if big else ''
    return f'<header class="hero"><div class="wrap">{top}{rng}{big}{sub}</div></header>'


def _zone(ctx):
    return str(ctx.stats.get('timezone') or 'local time').replace('_', ' ')


def _footer(ctx, reply_shown):
    tm, tc = fmt_int(ctx.total), fmt_int(ctx.contacts)
    line = ''
    if tm and tc:
        line = (f'<p class="outro-line">{esc(tm)} messages. {esc(tc)} people. '
                '<span>Built on this Mac. Nothing left it.</span></p>')
    a, b = fmt_date(ctx.first_date), fmt_date(ctx.last_date)
    span = f', {a} – {b}' if a and b else (f', {ctx.first_year} – {ctx.last_year}' if ctx.first_year and ctx.last_year else '')
    first = (f'<p><b>Counted:</b> one-on-one and group messages{esc(span)}. Everything about a person uses '
             f'one-on-one chats only. Times: {esc(_zone(ctx))}.</p>')
    ex = _get(ctx.stats, 'excluded')
    second = ''
    if isinstance(ex, dict):
        clauses = []
        for key, label in (('group_chat_msgs', 'group-chat messages'),
                           ('reactions', 'reactions (tapbacks)'),
                           ('unnamed_contact_msgs', 'messages with unsaved numbers, emails or short codes'),
                           ('one_sided_msgs', 'messages from one-way senders like notifications')):
            v = num(ex.get(key))
            if v is not None and v >= 0:
                clauses.append(f'{fmt_int(v)} {label}')
        for key, label in (('self_chat_msgs', 'messages to yourself'),
                           ('excluded_contact_msgs', 'messages with contacts you excluded'),
                           ('stickers_app_updates', 'stickers and app updates'),
                           ('duplicates', 'duplicates')):
            v = num(ex.get(key))
            if v is not None and v > 0:
                clauses.append(f'{fmt_int(v)} {label}')
        if clauses:
            second = f'<p><b>Not counted:</b> {esc(" · ".join(clauses))}.</p>'
    third = '<p>Reply times are medians of replies within 24 h.</p>' if reply_shown else ''
    return (f'<footer class="outro"><div class="wrap">{line}'
            f'<aside class="method" aria-labelledby="h-method"><h2 id="h-method">🧾 How this was counted</h2>'
            f'{first}{second}{third}</aside></div></footer>')


SECTION_ACCENTS = {
    'numbers': 'green', 'people': 'pink', 'balance': 'cyan', 'time': 'violet', 'rhythm': 'amber',
    'moments': 'orange', 'emoji': 'pink', 'vocab': 'violet', 'grammar': 'cyan', 'debate': 'amber',
    'churn': 'orange', 'insights': 'green',
}


def _render_section(key, fn, ctx):
    try:
        return _slide(key, fn(ctx))
    except Exception as e:
        print(f"[report] warning: section '{key}' skipped ({type(e).__name__}: {e})", file=sys.stderr)
        return ''


def _slide(key, result):
    if not result:
        return ''
    kicker, title, lede, body = result
    if not body:
        return ''
    accent = SECTION_ACCENTS.get(key, 'green')
    hid = f'h-{key}'
    return (f'<section class="slide" id="{key}" aria-labelledby="{hid}" style="--accent:var(--{accent})">'
            f'<div class="wrap"><p class="kicker">{esc(kicker)}</p><h2 id="{hid}">{esc(title)}</h2>'
            f'{lede}{body}</div></section>')


def generate_report(total_messages, total_sent, total_received, total_contacts,
                    top_contacts, charts, phrases_df, emojis_df, topics_df, insights,
                    top_2025=None, df_2025=None, top_by_year=None, monthly_top_2025=None,
                    wordcloud_old=None, wordcloud_new=None,
                    formal_contacts=None, casual_contacts=None,
                    agreers=None, debaters=None,
                    fadeouts=None, new_friends=None,
                    year_mode=False, focus_year=None, stats=None, **extra):
    """Generate the complete, self-contained HTML report."""
    kw = dict(
        total_messages=total_messages, total_sent=total_sent, total_received=total_received,
        total_contacts=total_contacts, top_contacts=top_contacts, charts=charts or {},
        phrases_df=phrases_df, emojis_df=emojis_df, topics_df=topics_df, insights=insights,
        top_2025=top_2025, top_by_year=top_by_year, monthly_top_2025=monthly_top_2025,
        wordcloud_old=wordcloud_old, wordcloud_new=wordcloud_new,
        formal_contacts=formal_contacts, casual_contacts=casual_contacts,
        agreers=agreers, debaters=debaters, fadeouts=fadeouts, new_friends=new_friends,
        year_mode=year_mode, focus_year=focus_year, stats=stats,
    )
    ctx = _safe_val(_build_ctx, kw) or Ctx(kw=kw, stats={}, mode='year' if year_mode else 'all',
                                            is_year=bool(year_mode), fy=focus_year, people=[], charts={},
                                            colors={}, total=num(total_messages), contacts=num(total_contacts))

    order = [
        ('numbers', _sec_numbers), ('people', _sec_people), ('balance', _sec_balance),
        ('time', _sec_time), ('rhythm', _sec_rhythm), ('moments', _sec_moments),
        ('emoji', _sec_emoji), ('vocab', _sec_vocab), ('grammar', _sec_grammar),
        ('debate', _sec_debate), ('churn', _sec_churn), ('insights', _sec_insights),
    ]
    sections = ''.join(_safe(_render_section, key, fn, ctx) for key, fn in order)
    hero = _safe(_hero, ctx)
    st = ctx.stats or {}
    reply_shown = bool(fmt_min(st.get('median_reply_min_you')) or fmt_min(st.get('median_reply_min_them')))
    footer = _safe(_footer, ctx, reply_shown)

    if ctx.is_year and ctx.fy:
        title = f'iMessage Wrapped {ctx.fy}'
    elif ctx.first_year and ctx.last_year:
        title = f'iMessage Wrapped · {ctx.first_year}–{ctx.last_year}'
    else:
        title = 'iMessage Wrapped'

    has_chart = 'WR.plot(' in sections
    head_scripts = ''
    if has_chart:
        head_scripts = f'<script>{_plotly_js()}</script>\n<script>{WR_JS}</script>'

    return (
        '<!DOCTYPE html>\n<html lang="en">\n<head>\n'
        '<meta charset="UTF-8">\n'
        '<meta name="viewport" content="width=device-width,initial-scale=1">\n'
        f'<meta http-equiv="Content-Security-Policy" content="{CSP}">\n'
        '<link rel="icon" href="data:,">\n'
        '<meta name="color-scheme" content="dark">\n'
        f'<title>{esc(title)}</title>\n'
        f'<style>{CSS}</style>\n'
        f'{head_scripts}\n'
        '</head>\n<body>\n'
        f'{hero}\n<main>\n{sections}\n</main>\n{footer}\n'
        '</body>\n</html>\n'
    )


def save_report(html, filename="wrapped.html"):
    """Save HTML report to file."""
    output_path = OUTPUT_DIR / filename
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(html)
    print(f"Report saved to: {output_path}")
    return output_path


if __name__ == "__main__":
    print("Report module loaded successfully")
