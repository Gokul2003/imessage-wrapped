"""Build demo.html: the story player with an invented year in it, plus one last card that offers "Make yours".

    python build_demo.py --repo PATH_TO_IMESSAGE_WRAPPED --out ../demo.html

PATH is a checkout with the story/ package. Nothing in it is changed; the extra card is added in memory.
Never build the public demo from a real history, not even with the names swapped: the numbers are personal too.
"""
import argparse
import re
import sys
import types
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

CORAL, CREAM, INK, COBALT = "#FF5A3C", "#FFF3E0", "#0E0E10", "#2B4BFF"

HTML = """<div class="wr"><h2 aria-label="That was all made up."><span class="b">That</span><span class="b">was all</span><span class="b last">made up.</span></h2>
<div class="re"><a class="go" data-stop href="./#make" target="_top">Make yours</a><p class="r" style="--d:9">With your own texts, on a Mac.</p></div></div>"""

CSS = """
#c-yours{--f:min(18.6cqw,13.4cqh)}
#c-yours .wr{position:absolute;inset:0;padding:64px 6cqw max(4cqh,20px) 9cqw;display:flex;flex-direction:column;justify-content:space-between;gap:2cqh}
#c-yours h2{flex:1;display:flex;flex-direction:column;justify-content:center;align-items:flex-start;gap:1.1cqh;font-size:var(--f);font-weight:900;letter-spacing:-.05em;line-height:.9}
#c-yours .b{padding:.13em .3em .2em .24em;border-radius:.36em;background:#FFF3E0;color:#0E0E10;white-space:nowrap;transform-origin:0 100%}
#c-yours .last,#c-yours .go{position:relative;--t:.2em}
#c-yours .last{border-bottom-left-radius:0}
#c-yours .last::after,#c-yours .go::after{content:"";position:absolute;bottom:0;width:var(--t);height:var(--t)}
#c-yours .last::after{right:calc(100% - .5px);background:radial-gradient(circle at 0 0,transparent calc(var(--t) - .5px),#FFF3E0 var(--t))}
#c-yours .re{display:flex;flex-direction:column;align-items:flex-end;gap:1.6cqh}
#c-yours .go{margin-right:4cqw;padding:.24em .42em .3em;border-radius:.5em;border-bottom-right-radius:0;background:#2B4BFF;color:#FFF3E0;font-size:min(13.4cqw,9cqh);font-weight:900;letter-spacing:-.045em;line-height:1;text-decoration:none;white-space:nowrap;transform-origin:100% 100%;transition:transform .16s}
#c-yours .go::after{left:calc(100% - .5px);background:radial-gradient(circle at 100% 0,transparent calc(var(--t) - .5px),#2B4BFF var(--t))}
#c-yours .go:hover{transform:scale(1.04)}#c-yours .go:active{transform:scale(.96)}
#c-yours .re p{margin-right:4cqw;font-size:clamp(15px,4.2cqw,24px);font-weight:700;text-align:right;text-wrap:balance}
@keyframes yo-pop{from{transform:scale(0)}}
#c-yours.is-active .b{animation:yo-pop .5s cubic-bezier(.3,1.5,.5,1) both}
#c-yours.is-active .b:nth-child(1){animation-delay:.15s}#c-yours.is-active .b:nth-child(2){animation-delay:.42s}#c-yours.is-active .b:nth-child(3){animation-delay:.69s}
#c-yours.is-active .go{animation:yo-pop .55s 1.15s cubic-bezier(.3,1.5,.5,1) backwards}
"""

JS = r"""
(()=>{const a=document.querySelector('#c-yours .go');if(!a)return;
a.addEventListener('click',e=>{if(parent===window)return;
  const r=a.getBoundingClientRect();e.preventDefault();
  parent.postMessage({wrapped:'make',rect:[r.left,r.top,r.width,r.height]},'*')});
})();
"""


def build(repo):
    sys.path.insert(0, str(Path(repo).resolve()))
    from story import shell
    import demo_data
    extra = types.SimpleNamespace(CSS=CSS, JS=JS, CARDS={"yours": lambda S: {
        "html": HTML, "bg": CORAL, "ink": INK, "accent": COBALT, "duration": 30000, "label": "That was all made up. Make yours."}})
    order = shell.CARD_ORDER
    shell.CARD_ORDER = tuple(order) + ("yours",)
    try:
        html = shell.render_story(demo_data.build(), debug=True, modules=shell._load_modules(True) + [extra])
    finally:
        shell.CARD_ORDER = order
    html, n = re.subn(r"<title>.*?</title>", '<title>Demo: a made-up 2026 in texts</title>\n<meta name="robots" content="noindex">', html, count=1)
    html, m = re.subn(r'(<span class="tag"[^>]*>.*?</svg>)2026</span>', r"\1Demo 2026</span>", html, count=1, flags=re.S)
    assert n == 1 and m == 1, "the story page changed: check the title and the tag in story/shell.py"
    missing = [c for c in shell.CARD_ORDER if f'id="c-{c}"' not in html]
    assert not missing, f"cards missing from the demo: {missing}"
    return html


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--repo", required=True)
    p.add_argument("--out", required=True)
    a = p.parse_args()
    page = build(a.repo)
    Path(a.out).write_text(page, encoding="utf-8")
    print(f"{a.out}: {len(page.encode()) // 1024} KB")
