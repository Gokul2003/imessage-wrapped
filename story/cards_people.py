"""People cards for the click-through story.

Owns: intro, guess, numberone, topfive, months, newcomer, streak, summary.

Exports CARDS (id -> fn(S) returning a card dict or None), CSS and JS. Every length is in
container units of the card, so one layout serves phones and the desktop stage. Python picks
type sizes from a width table of a heavy system face; the script only shrinks what still
overflows with another font.
"""
import math
import random

from report import esc, fmt_date, fmt_int, fmt_md, fmt_month, fmt_pct, to_date

from .words import avatar, count, nb, plural

INK, CREAM = '#0E0E10', '#FFF3E0'
COBALT, CORAL, LIME, PINK = '#2B4BFF', '#FF5A3C', '#D4FF3A', '#FF9BD2'
VIOLET, TEAL, SUN = '#6B2BFF', '#00C2A8', '#FFC21A'

# One colour per person, shared by the top five, the monthly sequence and the poster.
# Ink text is readable on all of them.
_TOP_COLOURS = [CORAL, TEAL, PINK, SUN, LIME]
_MORE_COLOURS = [CREAM, '#B9A3FF', '#8FD8FF', '#FFB38A', '#B8F0CF', '#F3C6FF', '#D9D3C4']

# ── Type fitting ──────────────────────────────────────────────────────────────────────────
_EM = {}
for _w, _chars in {
    26: ' ,.:;ij|’‘', 28: "'", 29: 'Il', 32: '/\\', 35: '!', 39: 'ft', 40: 'r', 42: '()[]{}',
    45: '-', 48: '*', 50: '1`"', 53: 'z', 55: 's', 57: '?FLvckxy', 58: 'ae7E', 60: 'Jo',
    61: '_hnu', 62: 'Tdgpq', 64: '2bPZ', 65: '35', 67: '#BSR–', 69: '$+4689<=>^~0K', 70: 'Y',
    72: 'DUV&NX', 74: 'ACGH', 77: 'OQ', 84: 'w', 90: 'Mm@', 95: '%', 99: 'W',
}.items():
    for _c in _chars:
        _EM[_c] = _w / 100
_TRACK = 0.045


def _em(text):
    """Width of a line of display type, in em."""
    w = 0.0
    for ch in str(text):
        o = ord(ch)
        if o in (0x200D, 0xFE0F) or 0x300 <= o < 0x370:
            continue
        w += _EM.get(ch, 1.15 if o >= 0x2600 else 0.68) - _TRACK
    return max(w, 0.3)


def _fs(text, avail, cap):
    """Font size (cqw) at which `text` fills `avail` cqw, no larger than `cap`."""
    size = avail / (_em(text) * 1.02)
    if size < 12:  # the system face gets looser as it gets smaller
        size *= .975
    return round(min(cap, size), 2)


def _fsn(v, avail, cap):
    """The same for a number, whose digits all take the width of a zero."""
    return _fs(''.join('0' if c.isdigit() else c for c in fmt_int(v)), avail, cap)


def _tokens(name):
    out = []
    for word in str(name).split():
        if '-' in word.strip('-') and len(word) > 9:
            head, tail = word.split('-', 1)
            out += [(head + '-', ''), (tail, ' ')]
        else:
            out.append((word, ' '))
    # An emoji stays on the line of the word before it
    merged = out[:1]
    for tok, gap in out[1:]:
        if any(ch.isalnum() for ch in tok):
            merged.append((tok, gap))
        else:
            merged[-1] = (f'{merged[-1][0]} {tok}', gap)
    return merged


def _lines(name, avail, cap, most=3):
    """Break a name into up to `most` lines so that it can be set as large as possible."""
    toks = _tokens(name) or [(str(name), ' ')]
    best = None
    n = len(toks)
    for cuts in range(1 << (n - 1)) if n <= 7 else [0]:
        if bin(cuts).count('1') >= most:
            continue
        lines, cur = [], ''
        for i, (t, gap) in enumerate(toks):
            cur += t
            if i == n - 1 or cuts >> i & 1:
                lines.append(cur)
                cur = ''
            else:
                cur += gap
        size = min(_fs(x, avail, cap) for x in lines)
        score = size * (1 - 0.06 * (len(lines) - 1))
        if len(lines) > 1 and len(lines[-1]) < 4:       # "Jr" or "III" alone on a line looks like a mistake
            score *= .75
        if best is None or score > best[0] + 1e-6:
            best = (score, lines, size)
    return best[1], best[2]


def _name(name, avail, cap, most=2):
    """Name markup plus its font size, broken where that lets it be larger."""
    lines, size = _lines(name, avail, cap, most)
    return '<br>'.join(esc(x) for x in lines), size


def _colours(S):
    """name -> colour for everybody who can appear on more than one card."""
    out = {}
    for i, p in enumerate((S.get('top_people') or [])[:5]):
        if p.get('name'):
            out.setdefault(p['name'], _TOP_COLOURS[i])
    spare = list(_MORE_COLOURS)
    for it in ((S.get('periods') or {}).get('items') or []):
        n = it.get('name')
        if n and n not in out:
            out[n] = spare.pop(0) if spare else CREAM
    return out


def _cu(v):
    return f'<span class="cu" data-to="{int(round(v))}">{fmt_int(v)}</span>'


def _span(S):
    """'Jan 1 to Dec 22' for a year, 'Mar 2018 to Dec 22, 2026' for all time."""
    a, b = to_date(S.get('first_date')), to_date(S.get('last_date'))
    if a is None or b is None:
        return None
    if S.get('mode') == 'all' or a.year != b.year:
        return f'{fmt_date(a) if a.year == b.year else fmt_month(a)} to {fmt_date(b)}'
    return f'{fmt_md(a)} to {fmt_md(b)}'


def _photo(S, *names):
    """True when at least one of these people has a contact photo."""
    have = S.get('photos') or {}
    return any(have.get(n) for n in names)


# ── Cards ─────────────────────────────────────────────────────────────────────────────────
def card_intro(S):
    label = str(S.get('period_label') or S.get('year') or '').strip()
    if not label:
        return None
    parts = [p.strip() for p in label.replace('-', '–').split('–') if p.strip()]
    if len(parts) == 2:
        top, bottom = parts[0] + '–', parts[1]
    elif len(label) == 4 and label.isdigit():
        top, bottom = label[:2], label[2:]
    else:
        top, bottom = 'All', label
    size = min(_fs(top, 76, 60), _fs(bottom, 76, 60))
    span = f'Since {fmt_month(S["first_date"])}' if len(parts) == 2 and to_date(S.get('first_date')) else _span(S)
    when = f'<p class="when r" style="--d:11">{esc(span)}</p>' if span else '<span></span>'
    html = (
        '<div class="art" aria-hidden="true"><i class="bub tl g1"></i><i class="bub tr g2"></i></div>'
        f'<h1 class="po" aria-label="Your {esc(label)} in iMessage" style="--fs:{size}">'
        '<span class="w1 dsp">Your</span>'
        f'<span class="bub tl b1 dsp"><span>{esc(top)}</span></span>'
        '<span class="bub tr b2 dsp"><span class="dots" aria-hidden="true"><i></i><i></i><i></i></span>'
        f'<span class="yy">{esc(bottom)}</span><span class="tapb{" out" if len(bottom) > 2 else ""}" aria-hidden="true">!!</span></span>'
        '<span class="w2 dsp">in iMessage</span></h1>'
        f'<div class="ft">{when}<p class="cue r" style="--d:12">Tap to start'
        '<span class="go" aria-hidden="true"><svg viewBox="0 0 24 24"><path d="M9 5l7 7-7 7"/></svg></span></p></div>'
    )
    return {'html': html, 'bg': COBALT, 'ink': CREAM, 'accent': LIME, 'duration': 7000,
            'label': f'Your {label} in iMessage. Tap to start.'}


def card_guess(S):
    g = S.get('guess') or {}
    options = [o for o in (g.get('options') or []) if o]
    answer = g.get('answer')
    if len(options) < 2 or answer not in options or not S.get('number_one'):
        return None
    options = options[:4]
    faces = _photo(S, *options)
    btns = []
    for i, name in enumerate(options):
        if faces:
            # A picture message with the name as its caption
            txt, size = _name(name, 34, 7.6, 1)
            if size < 6:
                txt, size = _name(name, 34, 5.6)
            btns.append(
                f'<li style="--k:{i}"><button type="button" data-stop class="bub {"tr" if i % 2 else "tl"} op" '
                f'data-n="{esc(name)}" data-k="{int(name == answer)}" aria-label="{esc(name)}" style="--fs:{size}">{avatar(S, name, "sq")}<span class="cp"><span data-w="36">{txt}</span></span></button></li>')
            continue
        size = _fs(name, 66, 11.5)
        txt = esc(name)
        if size < 7:
            txt, size = _name(name, 66, 6.7)
        btns.append(
            f'<li style="--k:{i}"><button type="button" data-stop class="bub {"tr" if i % 2 else "tl"} op" '
            f'data-n="{esc(name)}" data-k="{int(name == answer)}" style="--fs:{size}"><span data-w="70">{txt}</span></button></li>')
    when = 'over the years' if S.get('mode') == 'all' else f'in {S.get("period_label") or "this year"}'
    ask = f'Your most one-on-one messages {esc(when)} were with…'
    pops = ''.join(
        f'<i class="bub {"tl" if i % 2 else "tr"}" style="--a:{i * 30 + 8}deg;--c:{c}"></i>'
        for i, c in enumerate([LIME, CORAL, SUN, TEAL, CREAM, VIOLET] * 2))
    html = (
        '<div class="hd">'
        '<h2 class="tt dsp"><span class="ask"><span class="s1">Who’s your</span><span class="s2">#1?</span></span>'
        '<span class="yes" aria-hidden="true"><span class="s1">Well well</span><span class="s2">Yes!</span></span>'
        '<span class="no" aria-hidden="true"><span class="s1">Oof</span><span class="s2">Nope</span></span></h2>'
        f'<div class="pops" aria-hidden="true">{pops}</div></div>'
        f'<p class="sub" aria-live="polite" '
        'data-yes="You know your own thumbs." data-no="Good guess, though. The answer’s next.">'
        f'{nb(ask)}</p>'
        f'<ul class="ops{f" fc n{len(options)}" if faces else ""}">{"".join(btns)}</ul>'
        f'<p class="hint" aria-hidden="true"><span></span>Tap {"a face" if faces else "a name"} to lock it in</p>'
    )
    return {'html': html, 'bg': PINK, 'ink': INK, 'accent': CORAL, 'duration': 2600, 'hold': True, 'cls': 'ph' if faces else '',
            'label': 'Guess your number one'}


def _pile():
    """Confetti made of chat bubbles: a heap along the bottom and a few still in the air."""
    rnd = random.Random(7)
    cols = [PINK, SUN, CORAL, TEAL, CREAM, COBALT, LIME]
    out = []

    def add(x, y, w, rot, i, air=False):
        c = cols[i % len(cols)]
        dots = '<b></b><b></b><b></b>' if i % 3 == 0 else ''
        out.append(
            f'<i class="bub {"tl" if rnd.random() < .5 else "tr"}{" air" if air else ""}" style="--x:{x:.1f};--y:{y:.1f};'
            f'--w:{w:.1f};--rot:{rot:.0f}deg;--c:{c};--dl:{rnd.random() * .9 if air else .3 + rnd.random() * .55:.2f}s">{dots}</i>')

    i = 0
    for row, (n, y, lo, hi) in enumerate([(8, 7.2, 13, 18), (8, 2.6, 15, 21), (7, -1.6, 17, 23)]):
        for k in range(n):
            x = (k + .5) * 100 / n + rnd.uniform(-4, 4)
            add(x, y + rnd.uniform(-1.2, 1.2), rnd.uniform(lo, hi), rnd.uniform(-38, 38), i)
            i += 1
    heap, out[:] = ''.join(out), []
    for x, y, w in [(76, -1.2, 16), (93, -3.4, 11), (60, .6, 7.5)]:
        add(x, y, w, rnd.uniform(-22, 22), i, True)
        i += 1
    return heap, ''.join(out)


def _pace(S):
    """(messages a day, first date) of the newcomer, when the first message ever is from this year."""
    n = S.get('newcomer') or {}
    since, pace = to_date(n.get('first_date')), n.get('per_day')
    return (pace, since) if n.get('before') == 0 and since and pace and pace >= 10 else (None, None)


def card_numberone(S):
    n = S.get('number_one') or {}
    name, total = n.get('name'), n.get('total')
    if not name or not total:
        return None
    face = _photo(S, name)
    # Under a photo the name takes at most two lines, and a short one stays small enough to leave the face alone
    lines, base = _lines(name, 88, 38, 2) if face else _lines(name, 88, 60, 3)
    rows, k, height = [], 0, 0.0
    for ln in lines:
        size = min(_fs(ln, 88, 38 if face else 60), base * 1.7)
        height += size * .86
        if ln.isascii():
            inner = ''
            for word in ln.split(' '):
                chars = ''.join(f'<span style="--k:{k + j}">{esc(ch)}</span>' for j, ch in enumerate(word))
                k += len(word)
                inner += (' ' if inner else '') + chars
        else:
            inner = f'<span style="--k:{k}">{esc(ln)}</span>'
            k += 3
        rows.append(f'<span class="ln" data-fit data-t="{esc(ln)}" style="--fs:{size}">{inner}</span>')
    # The last line again, squashed further each time: it fills whatever height is left over
    echo = ''.join(f'<span style="--e:{j}">{esc(lines[-1])}</span>' for j in range(3))
    stretch = max(1.0, min(3.1, 76 / height))
    share, per_day = n.get('share'), n.get('per_day')
    bits = []
    if share:
        bits.append(f'{fmt_pct(share)} of your one-on-one messages')
    # The newcomer card gives this person's pace since the first message; two daily averages would confuse
    if per_day and per_day >= 1 and not (_pace(S)[0] and S['newcomer'].get('name') == name):
        bits.append(f'about {fmt_int(per_day)} a day')
    line = f'<p class="r" style="--d:17">That’s {nb(esc(", ".join(bits)))}.</p>' if bits else ''
    heap, air = _pile()
    if face:
        html = (
            f'<div class="pile" aria-hidden="true">{heap}</div>'
            '<p class="kk r" style="--d:0">Your #1 is</p>'
            f'<div class="pic"><i class="bub tl bk" aria-hidden="true"></i>{avatar(S, name, "sq")}'
            '<span class="ty" aria-hidden="true"><b></b><b></b><b></b></span></div>'
            f'<h2 class="nm dsp" aria-label="{esc(name)}">{"".join(rows)}</h2>'
            f'<div class="st{" lo" if any(c in "gjpqyQ" for c in lines[-1]) else ""}"><p class="big dsp r" style="--d:15;--fs:{_fsn(total, 80, 23)}">{_cu(total)}</p>'
            f'<p class="r" style="--d:16"><strong>{plural(total, "message")} between you two.</strong></p>{line}</div>'
        )
        return {'html': html, 'bg': VIOLET, 'ink': CREAM, 'accent': LIME, 'duration': 8500, 'cls': 'ph',
                'label': f'Your number one is {name}, {count(total, "message")} between you two'}
    html = (
        f'<div class="pile" aria-hidden="true">{heap}</div>'
        f'<div class="kr"><p class="kk r" style="--d:0">Your #1 is</p><div class="pile" aria-hidden="true">{air}</div></div>'
        f'<div class="nw"><h2 class="nm dsp" aria-label="{esc(name)}" style="--sy:{stretch:.2f}">{"".join(rows)}</h2>'
        f'<div class="ec dsp" aria-hidden="true">{echo}</div></div>'
        f'<div class="st"><p class="big dsp r" style="--d:15;--fs:{_fsn(total, 80, 23)}">{_cu(total)}</p>'
        f'<p class="r" style="--d:16"><strong>{plural(total, "message")} between you two.</strong></p>{line}</div>'
    )
    return {'html': html, 'bg': VIOLET, 'ink': CREAM, 'accent': LIME, 'duration': 8500,
            'label': f'Your number one is {name}, {count(total, "message")} between you two'}


def _beside_bar(name, bar, total, edge):
    """Where the rank and name of a runner-up go: on its bar if they fit there, or else after it, so
    the end of a bar does not cut through a word. All in cqw: (rank x, name x, room, markup, size)."""
    end = edge - _count_w(total) - 2.4                        # where the count starts
    rank = 5 if bar >= 13 else bar + 5
    after = max(bar + 6.4, rank + 10)
    best = max(((left, room, *_name(name, room, 11, 2)) for left, room in ((15, min(bar - 3, end) - 15), (after, end - after)) if room > 8),
               key=lambda o: o[3], default=None)
    if best and best[3] >= 4.6:
        return rank, *best
    return 5, 15, end - 15, *_name(name, end - 15, 11, 2)     # a long name: let it run across the end


def _count_w(total):
    """Width of a count at body size, in cqw."""
    return 5.2 * _em(''.join('0' if c.isdigit() else c for c in fmt_int(total)))


def _count_edge(bar_end, total):
    """Where a count ends, in cqw: at the margin, or inside its bar when the end of the bar would cut through it."""
    return bar_end - 3 if 93.5 - _count_w(total) < bar_end < 97.5 else 94.5


def _first(p, txt, size, room, lead):
    """The words on the bar of #1: rank and count on one line, then the name, then how far ahead it is."""
    lines = min(3, 1 + txt.count('<br>'))
    return (f'<span class="hr"><span class="rk dsp" aria-hidden="true">1</span><span class="ct">{fmt_int(p["total"])}</span></span>'
            f'<span class="nm dsp" data-w="{room + 1:.1f}" style="--fs:{size};--mh:{(11, 7.6, 5.4)[lines - 1]}">{txt}</span><span class="ct">{lead}</span>')


_TILE, _TILE1 = 19, 43     # cqw: the pictures of #2 to #5, and of #1


def _photo_row(S, p, i, n, top, lead, colour):
    """A row that starts with a picture. Every bar is measured from the edge of the small pictures."""
    bar, end = (94 - _TILE) * p['total'] / top, 94.5
    if i == 0:
        rank, left, room = 0, _TILE1 + 4, 94 - _TILE1 - 8
        txt, size = _name(p['name'], room, 19, 3)
    else:
        end = _count_edge(_TILE + bar, p['total'])
        room_end = end - _count_w(p['total']) - 2.8
        on = bar >= 9                                        # the rank stands on the bar
        rank = _TILE + (3 if on else bar + 2)
        after = max(_TILE + bar + 2.6, rank + 7)

        def fit(left, room):
            txt, size = _name(p['name'], room, 9.6, 1)
            return (left, room, txt, size) if size >= 6.6 else (left, room, *_name(p['name'], room, 8.4, 2))

        best = max((fit(left, room) for left, room in ((_TILE + 10, min(bar - 2, room_end - _TILE) - 10), (after, room_end - after))
                    if room > 8), key=lambda o: o[3], default=None)
        # A long name: let it run across the end of the bar
        left, room, txt, size = best if best and best[3] >= 3.9 else fit(_TILE + 10, room_end - _TILE - 10)
    words = _first(p, txt, size, room, lead) if i == 0 else (
        f'<span class="rk dsp" aria-hidden="true">{i + 1}</span><span class="nm dsp" data-w="{room + 1:.1f}" style="--fs:{size}">{txt}</span>'
        f'<span class="ct">{fmt_int(p["total"])}</span>')
    return (
        f'<li style="--w:{bar:.1f};--c:{colour};--k:{n - 1 - i};--rx:{rank:.1f};--nx:{left:.1f};--cr:{100 - end:.1f}">'
        f'<i class="bub tr bar" aria-hidden="true"></i>{avatar(S, p["name"], "sq")}{words}</li>')


def card_topfive(S):
    people = [p for p in (S.get('top_people') or []) if p.get('name') and p.get('total')][:5]
    if len(people) < 2:
        return None
    colours = _colours(S)
    top = max(p['total'] for p in people)
    word = {2: 'two', 3: 'three', 4: 'four', 5: 'five'}[len(people)]
    a, b, others = people[0]['total'], people[1]['total'], sum(p['total'] for p in people[1:])
    if len(people) > 2 and a > others:
        lead = f'More than #2 to #{len(people)} combined'
    elif a >= 1.5 * b:
        lead = f'{a / b:.1f}'.removesuffix('.0') + '× as many as #2'
    else:
        lead = f'{fmt_int(a - b)} ahead of #2' if a > b else 'Tied with #2'
    faces = _photo(S, *(p['name'] for p in people))
    rows = []
    for i, p in enumerate(people):
        first = i == 0
        if faces:
            rows.append(_photo_row(S, p, i, len(people), top, lead, colours[p['name']]))
            continue
        if first:
            txt, size = _name(p['name'], 79, 22, 2)
            rows.append(f'<li style="--w:1;--c:{colours[p["name"]]};--k:{len(people) - 1}"><i class="bub tr bar" aria-hidden="true"></i>'
                        f'{_first(p, txt, size, 79, lead)}</li>')
            continue
        edge = _count_edge(94 * p['total'] / top, p['total'])
        rank, left, room, txt, size = _beside_bar(p['name'], 94 * p['total'] / top, p['total'], edge)
        rows.append(
            f'<li style="--w:{p["total"] / top:.4f};--c:{colours[p["name"]]};--k:{len(people) - 1 - i};--at:{rank:.1f};--gap:{left - rank - 7.6:.1f};--cr:{100 - edge:.1f}">'
            f'<i class="bub tr bar" aria-hidden="true"></i><span class="rk dsp" aria-hidden="true">{i + 1}</span>'
            f'<span class="nm dsp" data-w="{room + 1:.1f}" style="--fs:{size}">{txt}</span><span class="ct">{fmt_int(p["total"])}</span></li>')
    html = (f'<h2 class="tt dsp"><span class="r" style="--d:0">Your</span> <span class="r" style="--d:1">top {word}</span></h2>'
            f'<p class="sub r" style="--d:2">{nb("By one-on-one messages")}</p><ol class="rows">{"".join(rows)}</ol>')
    return {'html': html, 'bg': CREAM, 'ink': INK, 'accent': CORAL, 'duration': 9000, 'cls': 'ph' if faces else '',
            'label': f'Your top {word} people by messages'}


def card_months(S):
    per = S.get('periods') or {}
    items = [it for it in (per.get('items') or []) if it.get('label')]
    named = [it for it in items if it.get('name')]
    if len(named) < 2:
        return None
    unit = per.get('unit') or 'month'
    colours = _colours(S)
    runs = []
    for i, it in enumerate(items):
        if runs and runs[-1]['name'] == it.get('name'):
            runs[-1]['n'] += 1
        else:
            runs.append({'name': it.get('name'), 'at': i, 'n': 1})
    wide = max(len(str(it['label'])) for it in items) > 3
    faces = _photo(S, *(r['name'] for r in runs))
    marks = ''.join(f'<span class="mo" style="grid-row:{i + 1};--k:{i}">{esc(it["label"])}</span>' for i, it in enumerate(items))
    blocks = []
    for r in runs:
        if not r['name']:
            continue
        room = 71 if wide else 74
        face = ''
        if _photo(S, r['name']):
            # The picture is as tall as the block and a little wider than that, up to 34cqw. The fewer rows, the taller each
            face = avatar(S, r['name'], 'sq')
            room -= min(34, 19 * r['n'] * max(1, 12 / len(items))) + 2
        txt, size = esc(r['name']), _fs(r['name'], room, 24)
        if r['n'] >= 3 and size < 9:
            txt, size = _name(r['name'], room, 24)
        note = f'<small>{r["n"]} {unit}s straight</small>' if r['n'] >= 3 else ''
        blocks.append(
            f'<div class="bub tl run{" lg" if note else ""}{" fa" if face else ""}" style="grid-row:{r["at"] + 1}/span {r["n"]};--n:{r["n"]};--k:{r["at"]};'
            f'--c:{colours.get(r["name"], CREAM)};--fs:{size}"><span class="nm dsp" data-w="{room + 1}" style="--l:{1 + txt.count("<br>")}">{txt}</span>{note}{face}</div>')
    leaders = len({it['name'] for it in named})
    if leaders == 1:
        sub = f'One person every {unit}, one-on-one.'
    elif leaders == len(named):
        sub = f'One-on-one, a new #1 every {unit}.'
    else:
        sub = f'{leaders} people took a turn at #1, one-on-one.'
    html = (f'<h2 class="tt dsp r" style="--d:0">Who ran<br>each {unit}</h2><p class="sub r" style="--d:2">{nb(esc(sub))}</p>'
            f'<div class="seq{" wide" if wide else ""}" style="--N:{len(items)}">{marks}{"".join(blocks)}</div>')
    return {'html': html, 'bg': COBALT, 'ink': CREAM, 'accent': LIME, 'duration': 9000, 'cls': 'ph' if faces else '',
            'label': f'Who you messaged most in each {unit}'}


def card_newcomer(S):
    n = S.get('newcomer') or {}
    name, before, now = n.get('name'), n.get('before'), n.get('now')
    if not name or before is None or not now or now <= before:
        return None
    bl, nl = str(n.get('before_label') or 'before'), str(n.get('now_label') or 'now')
    ratio = before / now
    # Bubble areas are proportional: the small one is last time, the large one is now. A huge
    # jump lets the large bubble run off the card; a modest one keeps both whole.
    big = 112.0 if ratio == 0 else min(112.0, 38 / math.sqrt(ratio))
    small = 6.0 if before == 0 else max(4.0, big * math.sqrt(ratio))
    whole = big < 90
    room = big - 12 if whole else 77
    txt, size = _name(name, 88, 30, 2)
    # Someone who was around in a group chat last year had a voice there: then it has to say what the zero is about
    alone = ' one-on-one' if n.get('before_in_groups') else ''
    kick = f'Zero{alone} texts in {bl}. Then came' if before == 0 else f'Quiet{alone} in {bl}. Then came'
    last = to_date(S.get('last_date'))
    so_far = ' so far' if not n.get('comparable_note') and last and str(last.year) == nl and (last.month, last.day) != (12, 31) else ''
    dots = '<b></b><b></b><b></b>' if big > 90 else ''
    note = f'<p class="nt r" style="--d:18">Counting {esc(n["comparable_note"])}</p>' if n.get('comparable_note') else ''
    figure, unit = now, f'<p class="r" style="--d:16">{nb("one-on-one messages")} in {esc(nl)}{so_far}</p>'
    pace, since = _pace(S)
    if pace:
        # Usually this is also the number one, whose total was shown a moment ago: give the pace instead
        figure = pace
        unit = f'<p class="r un" style="--d:16">messages a day between you two,<br>since your first on {esc(fmt_md(since))}.</p>'
        note = '' if name == (S.get('number_one') or {}).get('name') else (
            f'<p class="nt xt r" style="--d:18">{fmt_int(now)} so far.</p>')
    # The line above the name already says zero, so there is no small bubble to show then
    was = '' if before == 0 else (
        f'<div class="was"><i class="bub tl s" style="--w:{small:.1f}" aria-hidden="true"></i>'
        f'<p class="r" style="--d:5"><b class="dsp">{fmt_int(before)}</b> {plural(before, "message")} in {esc(bl)}</p></div>')
    face = _photo(S, name)
    if face:
        # One big picture message with the figure as its caption; last time was a small message above it
        txt, size = _name(name, 88, 30 if before == 0 else 22, 1)
        if size < 13:
            txt, size = _name(name, 88, 22 if before == 0 else 15, 2)
        was = was and f'<div class="was"><b class="bub tl dsp">{fmt_int(before)}</b><p class="r" style="--d:5">in {esc(bl)}</p></div>'
        fig = f'<p class="big dsp r" style="--d:14;--fs:{_fsn(figure, 77, 46 if pace else 34)}">{_cu(figure)}</p>'
        now_html = (f'<div class="now fa tall" style="--w:112;--from:.24"><div class="bub tl b"><div class="pc">{avatar(S, name, "sq")}'
                    f'<span class="ty" aria-hidden="true"><b></b><b></b><b></b></span></div><div class="in">{fig}{unit}{note}</div></div></div>')
    html = (
        f'<p class="kk r" style="--d:0">{nb(esc(kick)).replace("Then came", "<span>Then came</span>")}</p>'
        f'<h2 class="nm dsp r" data-w="89" style="--d:2;--fs:{size}">{txt}</h2>{was}'
    )
    html += now_html if face else (
        f'<div class="now{" whole" if whole else "" if before else " tall"}" style="--w:{big:.1f};--from:{max(small / big, .04):.3f}"><i class="bub tl b" aria-hidden="true">{dots}</i>'
        f'<div class="in"><p class="big dsp r" style="--d:14;--fs:{_fsn(figure, room, 46 if pace else 34)}">{_cu(figure)}</p>'
        f'{unit}{note}</div></div>'
    )
    return {'html': html, 'bg': CORAL, 'ink': INK, 'accent': LIME, 'duration': 8000, 'cls': 'ph' if face else '',
            'label': f'{name}: {fmt_int(pace)} messages a day since {fmt_md(since)}' if pace else f'{name} went from {fmt_int(before)} to {fmt_int(now)} messages'}


def _snake(days, ongoing, tall):
    """One unbroken line that folds back and forth, with one dot per day, in about this height to width."""
    def shape(cols):
        rows = math.ceil((days + 3 * ongoing) / cols)
        return (rows * 10 + 4) / ((cols - 1) * 10 + (19 if days > cols else 10))
    cols = min(range(min(days, 3), min(days, 40) + 1), key=lambda n: abs(math.log(shape(n) / tall)))
    rows = math.ceil(days / cols)

    def at(i):
        r, c = divmod(i, cols)
        return (c if r % 2 == 0 else cols - 1 - c) * 10, r * 10

    d = ['M0 0']
    for r in range(rows):
        last = min(days, (r + 1) * cols) - 1
        d.append(f'H{at(last)[0]}')
        if r < rows - 1:
            d.append(f'a5 5 0 0 {1 if r % 2 == 0 else 0} 0 10')
    step = 2.1 / days
    dots = ''.join(
        f'<circle cx="{at(i)[0]}" cy="{at(i)[1]}" r="1.7" style="--t:{.5 + i * step:.2f}s"/>' for i in range(days - 1))
    hx, hy = at(days - 1)
    ghosts, tail_rows = '', rows
    if ongoing:
        for j in range(3):
            gx, gy = at(days + j)
            tail_rows = max(tail_rows, gy // 10 + 1)
            ghosts += f'<circle class="gh" cx="{gx}" cy="{gy}" r="2.6" style="--j:{j}"/>'
    left, right = (9.5, 9.5) if rows > 1 else (4, 6)
    w, h = (cols - 1) * 10 + left + right, (tail_rows - 1) * 10 + 14
    return (
        f'<svg class="sn s{1 if tall < 1 else 2}" viewBox="-{left} -7 {w} {h}" preserveAspectRatio="xMinYMid meet" aria-hidden="true">{ghosts}'
        f'<path class="ln" d="{" ".join(d)}" pathLength="1"/><g class="dd">{dots}</g>'
        f'<g transform="translate({hx} {hy})"><circle class="pu" r="5"/><circle class="hd" r="5"/><circle class="hc" r="1.9"/></g></svg>')


def _thread(days, tall):
    """The same line, ending in a picture: one dot per day, and the last day is the face. Returns
    (svg, shape), where the shape is what the page needs to put the face and the text in place."""
    n, best = days - 1, None
    for cols in range(min(n, 3 if n < 13 else 4), min(n, 40) + 1):
        rows = math.ceil(n / cols)
        w = max((cols - 1) * 10 + 17, 37)
        r = w * .17
        # Rows move apart to fill the height that is left
        drop = 3.3 + max(4.5, w * .045)                      # from the last row to the top of the face
        gap = min(20, max(10, (tall * w - 2 * r - drop - 3.5) / (rows - 1))) if rows > 1 else 10
        h = (rows - 1) * gap + 2 * r + drop + 3.5
        off = abs(math.log(h / w / tall)) + (gap - 10) * .02
        if best is None or off < best[0]:
            best = (off, cols, rows, w, r, h, gap, drop)
    _, cols, rows, w, r, h, gap, drop = best
    # The first row is the short one, so that the last always ends on the right, above the face
    short, pts = n - (rows - 1) * cols, []
    for k in range(rows):
        cells = list(range(cols)) if (rows - 1 - k) % 2 == 0 else list(range(cols))[::-1]
        pts += [(x * 10, round(k * gap, 1)) for x in (cells[-short:] if k == 0 else cells)]
    d = [f'M{pts[0][0]} 0']
    for k in range(rows):
        right = (rows - 1 - k) % 2 == 0
        edge = (cols - 1) * 10 if right else 0
        d.append(f'H{edge}')
        if k < rows - 1:
            turn, out = (1, 5) if right else (0, -5)
            d.append(f'a5 5 0 0 {turn} {out} 5v{gap - 10:.1f}a5 5 0 0 {turn} {-out} 5')
    fx, fy = edge - r - max(1, w * .02), (rows - 1) * gap + drop + r
    d.append(f'a5 5 0 0 1 5 5V{fy - 5:.1f}a5 5 0 0 1 -5 5H{fx:.1f}')
    step = 2.1 / days
    dots = ''.join(f'<circle cx="{x}" cy="{y}" r="1.7" style="--t:{.5 + i * step:.2f}s"/>' for i, (x, y) in enumerate(pts))
    svg = (f'<svg class="sn s{1 if tall < 1 else 2}" viewBox="-8.5 -3.5 {w:.1f} {h:.1f}" aria-hidden="true">'
           f'<path class="ln" d="{" ".join(d)}" pathLength="1"/><g class="dd">{dots}</g></svg>')
    v = '' if tall < 1 else '2'
    shape = (f'--ar{v}:{w / h:.4f};--fx{v}:{(fx + 8.5) / w * 100:.2f}%;--fy{v}:{(fy + 3.5) / h * 100:.2f}%;--tw{v}:{(fx - r + 8.5) / w * 100 - 5:.1f}%;')
    return svg, shape


def card_streak(S):
    s = S.get('streak') or {}
    name, days = s.get('name'), s.get('days')
    if not name or not days or days < 2:
        return None
    days = int(days)
    a, b = to_date(s.get('start')), to_date(s.get('end'))
    when = ''
    if s.get('ongoing'):
        when = f'Since {fmt_md(a) if b and a.year == b.year and S.get("mode") != "all" else fmt_date(a)}, and still going' if a else 'And still going'
    elif a and b:
        # A streak that ended may be with somebody from another time: months are enough
        when = fmt_month(a) if fmt_month(a) == fmt_month(b) else f'{fmt_month(a)} to {fmt_month(b)}'
    who, size = _name(f'with {name}', 88, 13, 2)
    foot = f'<p class="fo r" style="--d:17">{esc(when)}.</p>' if when else ''
    face, going = _photo(S, name), bool(s.get('ongoing'))
    line = f'<div class="sw">{_snake(days, going, .92)}{_snake(days, going, 1.25)}</div>{foot}'
    if face:
        (flat, a1), (tall, a2) = _thread(days, .95), _thread(days, 1.45)
        line = (f'<div class="sw"><div class="sx" style="{a1}{a2}">{flat}{tall}<i class="pu" aria-hidden="true"></i>'
                f'{avatar(S, name, "hp")}{foot}</div></div>')
    html = (
        f'<div class="top" style="--fs:{_fsn(days, 57, 50)}"><p class="big dsp">{_cu(days)}</p>'
        '<p class="un dsp r" style="--d:2">days<br>in a<br>row</p></div>'
        f'<p class="wh dsp r" data-w="89" style="--d:3;--fs:{size}">{who}</p>'
        f'<p class="bo r" style="--d:4">{nb("Both of you, one-on-one, every day.")}</p>{line}'
    )
    return {'html': html, 'bg': SUN, 'ink': INK, 'accent': CORAL, 'duration': 8500, 'cls': 'ph' if face else '',
            'label': f'{days} days in a row with {name}, both of you texting every single day'}


def _uses(S, n):
    if (S.get('emoji') or {}).get('unit') == 'texts':
        return count(n, 'text')
    return count(n, 'time')


def card_summary(S):
    people = [p for p in (S.get('top_people') or []) if p.get('name') and p.get('total')][:5]
    total = S.get('total')
    if not total and not people:
        return None
    label = str(S.get('period_label') or S.get('year') or '').strip()
    span = _span(S)
    # The dates say which years, and leave no room to say it twice
    title = 'iMessage' if span and S.get('mode') == 'all' else f'{label} in iMessage'.strip()
    out = [f'<header><b class="dsp" style="--fs:{6 if span else _fs(title, 82, 9)}">{esc(title)}</b>'
           + (f'<span>{esc(span)}</span>' if span else '') + '</header>']
    groups = S.get('groups') or {}
    group = next((g for g in (groups.get('top') or []) if g.get('name') and g.get('total')), None)
    faces = _photo(S, *(p['name'] for p in people)) or bool(group and group.get('photo'))
    if total:
        one, many = (S.get('direct') or {}).get('total'), groups.get('total')
        big = _fs(fmt_int(total), 46 if one and many else 66, 19 if one and many else 22)
        if one and many:
            parts = [f'{fmt_int(one)} one-on-one', f'{fmt_int(many)} in groups']
            small = min(4.4, 69 / sum(_em(t) + _TRACK * len(t) for t in parts))
            out.append(f'<div class="bub tr p1 sp" style="--k:0;--ss:{small:.2f}"><div><b class="big dsp" style="--fs:{big}">{fmt_int(total)}</b><b>{plural(total, "message")}</b></div>'
                       f'<div><span>{parts[0]}</span><span>{parts[1]}</span></div></div>')
        else:
            out.append(f'<div class="bub tr p1" style="--k:0"><b class="big dsp" style="--fs:{big}">{fmt_int(total)}</b>'
                       f'<span>{"in group chats" if many else "one-on-one " + plural(total, "message")}</span></div>')
    if people:
        p = people[0]
        own = _photo(S, p['name'])
        txt, size = _name(p['name'], 39 if own else 70, 17 if own else 20, 2)
        rest = ''.join(
            f'<li><i>{i}</i>{avatar(S, q["name"]) if faces else ""}<b>{esc(q["name"])}</b><span>{fmt_int(q["total"])}</span></li>' for i, q in enumerate(people[1:], 2))
        head = f'<b class="dsp" style="--fs:{size}">{txt}</b>'
        head = (f'<span>#1 one-on-one</span>{head}<span>{count(p["total"], "message")}</span>{avatar(S, p["name"], "sq")}' if own
                else f'<i class="dsp">#1 one-on-one</i><span>{fmt_int(p["total"])}</span>{head}')
        out.append(f'<div class="bub tl p2" style="--k:1"><div class="one{" wf" if own else ""}">{head}</div>'
                   + (f'<ol>{rest}</ol>' if rest else '') + '</div>')
    if group:
        room = 54 if faces else 68
        txt, size = _name(group['name'], room, 7, 1)
        if size < 5:
            txt, size = _name(group['name'], room, 5, 2)
        out.append(f'<div class="bub tr p5" style="--k:2">{avatar(S, group["name"], photo=group.get("photo")) if faces else ""}'
                   f'<div><p><span>Top group</span><span>{fmt_int(group["total"])}</span></p>'
                   f'<b class="dsp" style="--fs:{size}">{txt}</b></div></div>')
    s, e = S.get('streak') or {}, ((S.get('emoji') or {}).get('top') or [None])[0]
    streak = s.get('name') and (s.get('days') or 0) >= 2
    if streak or e:
        row = ''
        if e and e.get('e'):
            row += (f'<div class="em" style="--k:3"><b>{esc(e["e"])}</b>'
                    + (f'<span>{_uses(S, e["n"])}</span>' if e.get('n') else '') + '</div>')
        if streak:
            days = f'{fmt_int(s["days"])} days'
            # This card gets saved and shared, so it only names the streak when it belongs to the number one
            who = 'your\u00a0#1' if people and s['name'] == people[0]['name'] else 'one\u00a0person'
            row += (f'<div class="bub tr p3" style="--k:4"><b class="dsp" style="--fs:{_fs(days, 38, 12)}">{days}</b>'
                    f'<span>in a row with {esc(who)}</span></div>')
        out.append(f'<div class="rw">{row}</div>')
    pe = S.get('persona') or {}
    if pe.get('title'):
        txt, size = esc(pe['title']), _fs(pe['title'], 72, 9.4)
        if size < 6:
            txt, size = _name(pe['title'], 72, 7.4, 2)
        out.append(f'<div class="bub tl p4" style="--k:5"><span>You are</span><b class="dsp" style="--fs:{size}">{txt}</b></div>')
    href = S.get('report_href')
    full = f'<a class="bt" data-stop href="{esc(href)}">Full report</a>' if href else ''
    slug = ''.join(c if c.isalnum() else '-' for c in label.replace('–', '-')).strip('-') or 'story'
    html = (f'<div class="ps{" wp" if faces else ""}">{"".join(out)}</div>'
            f'<div class="bts"><button type="button" class="bt sv" data-stop data-file="imessage-wrapped-{esc(slug)}.png">Save image</button>'
            f'<button type="button" class="bt rp" data-stop>Replay</button>{full}</div>'
            '<p class="sr" role="status" aria-live="polite"></p>')
    return {'html': html, 'bg': INK, 'ink': CREAM, 'accent': LIME, 'duration': 30000,
            'label': f'Your {label} recap'}


def _wrapped(fn):
    """Container units ignore padding, so the padding goes on a wrapper, never on the card."""
    def make(S):
        card = fn(S)
        if not card:
            return None
        cls = f'wr {card.pop("cls", "")}'.strip()
        return {**card, 'html': f'<div class="{cls}">{card["html"]}</div>'}
    make.__name__ = fn.__name__
    return make


CARDS = {name: _wrapped(fn) for name, fn in {
    'intro': card_intro, 'guess': card_guess, 'numberone': card_numberone, 'topfive': card_topfive,
    'months': card_months, 'newcomer': card_newcomer, 'streak': card_streak, 'summary': card_summary,
}.items()}

# ── Styles ────────────────────────────────────────────────────────────────────────────────
# "@@" stands for "any card of this module"; everything else is scoped under its own #c-<id>.
_ALL = ':is(' + ','.join(f'#c-{i}' for i in CARDS) + ')'

CSS = r'''
@@{--top:62px;--sp:cubic-bezier(.2,1.55,.4,1);--out:cubic-bezier(.16,1,.3,1)}
@@ .wr{position:absolute;inset:0;overflow:hidden;display:flex;flex-direction:column;font-size:clamp(15px,4.35cqw,24px);line-height:1.3;font-weight:600}
@@ :is(h1,h2,p,ul,ol,li,header){margin:0;padding:0;list-style:none}
@@ .dsp{font-family:var(--font-display,-apple-system,BlinkMacSystemFont,system-ui,"Segoe UI Black","Arial Black",Roboto,sans-serif);
  font-weight:900;letter-spacing:-.045em;line-height:.88}
@@ .big{font-size:calc(var(--fs)*1cqw);font-variant-numeric:tabular-nums;white-space:nowrap}
@@ .nm,@@ .wh,@@ [data-w]{width:max-content;white-space:nowrap}
@@ i{font-style:normal}
@@ .sr{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}
/* The motif: a chat bubble with a tail on the left (tl, received) or right (tr, sent). */
@@ .bub{position:relative;background:var(--c);color:#0E0E10;border-radius:var(--rd,7cqw);--t:4.6cqw}
@@ .bub.tl{border-bottom-left-radius:0}
@@ .bub.tr{border-bottom-right-radius:0}
@@ .bub::after{content:"";position:absolute;bottom:0;width:var(--t);height:var(--t)}
/* A picture that fills its box; without one, the initials do */
@@ .av.sq{width:100%;height:100%;aspect-ratio:auto;border-radius:0}
@@ .av.sq img{object-position:50% 34%}
@@ .ty{display:flex;align-items:center;justify-content:center;gap:4%}
@@ .ty b{width:11%;aspect-ratio:1;border-radius:50%;background:currentColor}
@@ .bub.tl::after{right:calc(100% - .5px);background:radial-gradient(circle at 0 0,transparent calc(var(--t) - .5px),var(--c) var(--t))}
@@ .bub.tr::after{left:calc(100% - .5px);background:radial-gradient(circle at 100% 0,transparent calc(var(--t) - .5px),var(--c) var(--t))}
@keyframes pp-pop{from{transform:scale(0)}}
@keyframes pp-fade{from{opacity:0}}

/* intro: the title is one sentence, and the year is two messages in it */
#c-intro .wr{padding:var(--top) 6cqw 3.4cqh;justify-content:space-between}
#c-intro .art i{position:absolute;--c:#2340E0;animation:pi-dr 14s ease-in-out infinite}
#c-intro .g1{width:120cqw;height:62cqw;left:30cqw;top:-9cqh;--rd:30cqw;--t:20cqw}
#c-intro .g2{width:110cqw;height:70cqw;right:42cqw;bottom:-7cqh;--rd:34cqw;--t:22cqw;animation-delay:-5s}
@keyframes pi-dr{50%{transform:translate(-5cqw,2cqh) rotate(-3deg)}}
#c-intro .po{position:relative;flex:1;display:flex;flex-direction:column;justify-content:center;gap:1.5cqh;
  --f:min(calc(var(--fs)*1cqw),25.5cqh);font-size:inherit}
#c-intro .w1{font-size:min(20cqw,10cqh)}
#c-intro .w2{font-size:min(17.4cqw,10cqh);white-space:nowrap;align-self:flex-end}
#c-intro .b1,#c-intro .b2{font-size:var(--f);padding:.1em .2em .12em .17em;--rd:.3em;--t:.17em;font-variant-numeric:tabular-nums}
#c-intro .b1{--c:#FFF3E0;align-self:flex-start;transform-origin:0 100%}
#c-intro .b2{--c:#D4FF3A;align-self:flex-end;transform-origin:100% 100%;display:grid;place-items:center}
#c-intro .b2>*{grid-area:1/1}
#c-intro .dots{display:flex;gap:.09em;opacity:0}
#c-intro .dots i{width:.17em;height:.17em;border-radius:50%;background:#0E0E10}
#c-intro .tapb{position:absolute;left:-.75em;top:-.6em;width:1.65em;height:1.65em;border-radius:50%;background:#FF5A3C;color:#0E0E10;
  display:grid;place-items:center;letter-spacing:-.02em;box-shadow:0 0 0 .14em #2B4BFF;font-size:min(8cqw,4.4cqh)}
#c-intro .tapb.out{left:-1.15em;top:-.85em}
#c-intro .ft{position:relative;display:flex;justify-content:space-between;align-items:center;min-height:13cqw}
#c-intro .ft p{white-space:nowrap}
#c-intro .cue{display:flex;align-items:center;gap:3cqw;font-weight:800;font-size:clamp(17px,5cqw,28px)}
#c-intro .go{position:relative;width:12.5cqw;height:12.5cqw;border-radius:50%;background:#D4FF3A;display:grid;place-items:center}
#c-intro .go::before{content:"";position:absolute;inset:0;border-radius:50%;border:.8cqw solid #D4FF3A;opacity:0;animation:pi-ring 1.8s 2.4s ease-out infinite}
#c-intro .go svg{width:56%;fill:none;stroke:#0E0E10;stroke-width:3.4;stroke-linecap:round;stroke-linejoin:round;animation:pi-nudge 1.8s 2.4s ease-in-out infinite}
@keyframes pi-ring{0%{opacity:.9;transform:none}80%,100%{opacity:0;transform:scale(1.75)}}
@keyframes pi-nudge{0%,60%,100%{transform:none}20%{transform:translateX(12%)}}
#c-intro.is-active .w1{animation:pi-up .6s .1s var(--out) both}
#c-intro.is-active .b1{animation:pp-pop .7s .35s var(--sp) both}
#c-intro.is-active .b2{animation:pp-pop .6s .85s var(--sp) both}
#c-intro.is-active .dots{animation:pi-dots .95s .85s linear both}
#c-intro.is-active .dots i{animation:pi-dot .45s ease-in-out infinite alternate}
#c-intro.is-active .dots i:nth-child(2){animation-delay:.15s}
#c-intro.is-active .dots i:nth-child(3){animation-delay:.3s}
#c-intro.is-active .yy{animation:pp-pop .5s 1.75s var(--sp) both}
#c-intro.is-active .w2{animation:pi-up .6s 1.95s var(--out) both}
#c-intro.is-active .tapb{animation:pp-pop .5s 2.5s var(--sp) both}
@keyframes pi-up{from{opacity:0;transform:translateY(60%)}}
@keyframes pi-dots{0%,92%{opacity:1}100%{opacity:0}}
@keyframes pi-dot{to{transform:translateY(-35%);opacity:.45}}

/* guess: a four-message thread of suspects */
#c-guess .wr{padding:var(--top) 6cqw 2.6cqh}
#c-guess .hd{position:relative}
#c-guess .tt{display:grid;margin-left:-.3cqw}
#c-guess .tt>span{grid-area:1/1;display:block}
#c-guess .tt .s1,#c-guess .tt .s2{display:block}
#c-guess .s1{font-size:min(13cqw,7cqh)}
#c-guess .s2{font-size:min(54cqw,25cqh);line-height:.84;letter-spacing:-.065em;margin-left:-.02em}
#c-guess .yes,#c-guess .no{visibility:hidden}
#c-guess .sub{margin-top:1.6cqh;min-height:2.6em;max-width:80cqw;text-wrap:balance}
#c-guess .ops{flex:1;display:flex;flex-direction:column;justify-content:space-evenly;gap:.8cqh;padding:0 3cqw}
#c-guess .ops li{display:flex}
#c-guess .ops li:nth-child(even){justify-content:flex-end}
#c-guess .op span{display:block}
#c-guess .op{--c:#0E0E10;color:#FFF3E0;border:0;cursor:pointer;min-width:54cqw;min-height:max(46px,9.4cqh);padding:1cqh 6cqw;--rd:6.4cqw;
  font:900 calc(var(--fs)*1cqw)/1 var(--font-display,-apple-system,BlinkMacSystemFont,system-ui,"Segoe UI Black","Arial Black",Roboto,sans-serif);
  letter-spacing:-.03em;text-align:left;transition:transform .18s,opacity .3s,background-color .15s,color .15s;-webkit-tap-highlight-color:transparent}
#c-guess .ops .tl{transform-origin:0 100%}
#c-guess .ops .tr{transform-origin:100% 100%}
#c-guess .op:active{transform:scale(.95)}
#c-guess .op:focus-visible{outline:3px solid #0E0E10;outline-offset:3px}
@media (hover:hover){#c-guess:not(.done) .op:hover{transform:scale(1.05)}}
/* with faces: four picture messages, the name is the caption */
#c-guess .ph .s1{font-size:min(12cqw,6cqh)}
#c-guess .ph .s2{font-size:min(50cqw,18.5cqh)}
#c-guess .ph .sub{margin-top:1.2cqh}
#c-guess .fc{display:grid;grid-template-columns:1fr 1fr;grid-auto-rows:minmax(0,1fr);gap:2cqh 3.4cqw;padding:0 2.4cqw;margin:1.4cqh 0 1.6cqh;min-height:0}
#c-guess .fc .op{display:flex;flex-direction:column;width:100%;height:100%;min-width:0;min-height:0;padding:0;--rd:6cqw;letter-spacing:-.04em}
#c-guess .fc .av{display:grid;flex:1;min-height:0;height:auto;border-radius:6cqw 6cqw 0 0}
#c-guess .fc .av b{font-size:min(56cqh,40cqw)}
#c-guess .fc .cp{flex:none;height:max(30px,6.4cqh);display:flex;align-items:center;padding:0 3.4cqw;line-height:.95}
#c-guess .fc.n3 li:last-child{grid-column:1/3}
#c-guess .hint{display:flex;align-items:center;gap:2.4cqw;font-weight:700}
#c-guess .hint span{width:3cqw;height:3cqw;border-radius:50%;background:#0E0E10;animation:pg-bl 1.1s ease-in-out infinite}
@keyframes pg-bl{50%{transform:scale(.45)}}
#c-guess .pops{position:absolute;left:44cqw;top:50%}
#c-guess .pops i{position:absolute;width:9cqw;height:6.4cqw;margin:-3.2cqw -4.5cqw;--rd:2.6cqw;--t:2cqw;opacity:0;transform:rotate(var(--a)) translateX(46cqw) rotate(calc(var(--a)*-1.2))}
#c-guess.is-active .ask .s1{animation:pi-up .5s .1s var(--out) both}
#c-guess.is-active .ask .s2{animation:pg-drop .7s .3s var(--sp) both;transform-origin:0 100%}
@keyframes pg-drop{from{opacity:0;transform:translateY(-30%) rotate(-9deg) scale(1.25)}}
#c-guess.is-active .ops li{animation:pg-in .5s calc(.35s + var(--k)*.1s) cubic-bezier(.2,1.25,.4,1) both}
#c-guess .ops li:nth-child(odd){transform-origin:0 100%}
#c-guess .ops li:nth-child(even){transform-origin:100% 100%}
@keyframes pg-in{from{opacity:0;transform:scale(.2);visibility:hidden}} /* hidden: not there to be tapped before it shows */
#c-guess.done .ask{visibility:hidden}
#c-guess.done .hint{visibility:hidden}
#c-guess.done .op{cursor:default}
#c-guess.done .op:not(.me){opacity:.28}
#c-guess.right .yes,#c-guess.wrong .no{visibility:visible}
#c-guess.right .yes .s2{animation:pg-drop .55s var(--sp) both;transform-origin:0 100%}
#c-guess.wrong .no .s2{animation:pg-no .6s ease-out both;transform-origin:0 100%}
@keyframes pg-no{0%{transform:rotate(0)}30%{transform:rotate(-6.5deg)}60%{transform:rotate(-3.2deg)}100%{transform:rotate(-4deg)}}
#c-guess.wrong .no .s2{transform:rotate(-4deg);font-size:min(36cqw,19.4cqh);line-height:1.02}
#c-guess.right .yes .s2{font-size:min(43cqw,24cqh)}
#c-guess.wrong .ph .no .s2{font-size:min(30cqw,13cqh)}
#c-guess.right .ph .yes .s2{font-size:min(36cqw,16cqh)}
#c-guess.right .me{--c:#D4FF3A;color:#0E0E10;transform:scale(1.14)}
#c-guess.right .fc .me{transform:scale(1.05)}
#c-guess.wrong .me{--c:#FF5A3C;color:#0E0E10;animation:pg-shake .45s linear}
@keyframes pg-shake{0%,100%{transform:none}20%{transform:translateX(-3cqw)}40%{transform:translateX(3cqw)}60%{transform:translateX(-2cqw)}80%{transform:translateX(1.4cqw)}}
#c-guess.right .pops i{animation:pg-burst .95s ease-out both}
@keyframes pg-burst{0%{opacity:1;transform:rotate(var(--a)) translateX(4cqw) scale(.3)}60%{opacity:1}100%{opacity:0}}

/* numberone: the name, stretched to fill the poster, over a heap of bubbles */
#c-numberone .wr{padding:var(--top) 6cqw 16.5cqh}
#c-numberone .kr{position:relative}
#c-numberone .kr .pile{position:absolute;inset:0 -6cqw}
#c-numberone.told .kr .pile i:last-child{visibility:hidden}
#c-numberone .kk{position:relative;font-weight:800;font-size:clamp(18px,6.4cqw,34px);line-height:1.1}
#c-numberone .nw{position:relative;flex:1;min-height:0;margin:1.6cqh 0 2.4cqh}
#c-numberone .nm{color:#D4FF3A;transform:scaleY(var(--sy));transform-origin:0 0;width:max-content;max-width:none}
#c-numberone .ec{visibility:hidden}
#c-numberone .ec.on{visibility:visible}
#c-numberone .ec span{position:absolute;left:0;top:0;width:max-content;white-space:nowrap;line-height:.86;letter-spacing:-.05em;transform-origin:0 0;color:#9F78FF}
#c-numberone .ec span:nth-child(2){color:#8A58FF}
#c-numberone .ec span:nth-child(3){color:#7A3FFF}
#c-numberone.is-active .ec span{animation:pn-echo .5s calc(1.75s + var(--e)*.14s) var(--out) both}
@keyframes pn-echo{from{opacity:0;translate:0 -7cqh}}
#c-numberone .ln{display:block;width:max-content;white-space:nowrap;font-size:calc(var(--fs)*1cqw);line-height:.86;letter-spacing:-.05em}
#c-numberone .ln span{display:inline-block;transform-origin:50% 88%}
/* with a photo: the picture is the poster and the name stands in front of it */
#c-numberone .ph{padding-bottom:16cqh}
@container (min-aspect-ratio:1/2){#c-numberone .ph .big{font-size:min(calc(var(--fs)*1cqw),20cqw)}}
#c-numberone .pic{position:relative;flex:1;min-height:0;max-height:92cqw;margin:1.6cqh 1cqw 0;transform-origin:0 100%}
#c-numberone .pic .av{position:absolute;inset:0;border-radius:11cqw}
#c-numberone .pic .bk{position:absolute;inset:0;--c:#FF9BD2;--rd:11cqw;--t:7cqw;transform:rotate(3.5deg)}
#c-numberone .pic .bk{border-radius:11cqw}
#c-numberone .pic .bk::after{visibility:hidden}
#c-numberone .pic .ty{position:absolute;inset:0;color:#0E0E10;visibility:hidden}
#c-numberone .ph .nm{position:relative;isolation:isolate;transform:none;margin-top:min(-6cqw,-3.4cqh)}
#c-numberone .ph .ln{position:relative;font-kerning:none}
#c-numberone .ph .ln::before{content:attr(data-t);position:absolute;left:0;top:0;z-index:-1;color:#6B2BFF;-webkit-text-stroke:.13em #6B2BFF;stroke-linejoin:round}
#c-numberone .ph .st{margin-top:1.4cqh}
#c-numberone .ph .lo{margin-top:max(1.4cqh,5.6cqw)}
#c-numberone .st{position:relative}
#c-numberone .st .big{padding-bottom:.1em}
#c-numberone .st p:not(.big){text-wrap:pretty}
#c-numberone .pile i{position:absolute;left:calc(var(--x)*1cqw);bottom:calc(var(--y)*1cqh);width:calc(var(--w)*1cqw);height:calc(var(--w)*.68cqw);margin-left:calc(var(--w)*-.5cqw);
  --rd:calc(var(--w)*.27cqw);--t:calc(var(--w)*.2cqw);transform:rotate(var(--rot));display:flex;align-items:center;justify-content:center;gap:9%}
#c-numberone .pile b{width:13%;aspect-ratio:1;border-radius:50%;background:#0E0E10}
#c-numberone.is-active .pic{animation:pn-pic 1.5s .35s both}
@keyframes pn-pic{0%{transform:scale(0);animation-timing-function:var(--sp)}22%,56%{transform:scale(.26);animation-timing-function:cubic-bezier(.3,1.35,.5,1)}100%{transform:none}}
#c-numberone.is-active .pic .bk{animation:pn-bk 1.5s .35s both}
@keyframes pn-bk{0%,56%{transform:none;border-bottom-left-radius:0}}
#c-numberone.is-active .pic .bk::after{animation:pn-tail 1.5s .35s both}
@keyframes pn-tail{0%,56%{visibility:visible}57%{visibility:hidden}}
#c-numberone.is-active .pic .av{animation:pn-av 1.5s .35s both}
@keyframes pn-av{0%,56%{opacity:0}68%{opacity:1}}
#c-numberone.is-active .pic .av img{animation:pn-zoom 1.5s 1.1s var(--out) both}
@keyframes pn-zoom{from{transform:scale(1.35)}}
#c-numberone.is-active .pic .ty{animation:pn-ty 1.5s .35s both}
@keyframes pn-ty{0%,62%{visibility:visible;opacity:1}66%,100%{visibility:hidden;opacity:0}}
#c-numberone.is-active .pic .ty b{animation:pc-type .7s calc(.4s + var(--j,0s)) ease-in-out 2}
#c-numberone .ty b:nth-child(2),#c-newcomer .ty b:nth-child(2){--j:.12s}
#c-numberone .ty b:nth-child(3),#c-newcomer .ty b:nth-child(3){--j:.24s}
#c-numberone.is-active .ph .ln::before{animation:pp-fade .25s 1.75s both}
#c-numberone.is-active .ph .ln span{animation-delay:calc(1.6s + var(--k)*.06s)}
#c-numberone.is-active .ph .pile i{animation-delay:calc(1.1s + var(--dl))}
#c-numberone.is-active .ln span{animation:pn-grow .85s calc(.7s + var(--k)*.075s) var(--sp) both}
@keyframes pn-grow{from{opacity:0;transform:scaleY(.04)}25%{opacity:1}}
#c-numberone.is-active .pile i{animation:pn-fall 1s calc(.7s + var(--dl)) cubic-bezier(.3,.1,.5,1) both}
@keyframes pn-fall{0%{transform:translateY(-112cqh) rotate(calc(var(--rot) + 300deg));animation-timing-function:cubic-bezier(.5,.05,.9,.6)}
  68%{transform:translateY(0) rotate(calc(var(--rot) - 9deg))}82%{transform:translateY(-2.6cqh) rotate(calc(var(--rot) + 5deg))}100%{transform:rotate(var(--rot))}}
#c-numberone.is-active .pile .air{animation:pp-pop .6s calc(1.2s + var(--dl)) var(--sp) both,pn-air 5s calc(2s + var(--dl)) ease-in-out infinite}
@keyframes pn-air{0%,100%{translate:0 0}50%{translate:0 -1.6cqh}}

/* topfive: names sit on bars whose length is the message count */
#c-topfive .wr{padding:var(--top) 0 2.4cqh}
#c-topfive .tt{padding:0 6cqw 2.2cqh;font-size:min(17cqw,9cqh)}
#c-topfive .tt span{display:block}
#c-topfive .rows{flex:1;min-height:0;display:flex;flex-direction:column;gap:1.1cqh}
#c-topfive li{position:relative;flex:1 1 0;min-height:0;display:grid;grid-template-columns:7.6cqw 1fr auto;align-items:center;padding:0 calc(var(--cr)*1cqw) 0 calc(var(--at)*1cqw)}
#c-topfive li:first-child{flex-grow:2.3;display:flex;flex-direction:column;justify-content:space-evenly;align-items:stretch;padding:1cqh 9.5cqw 1cqh 6cqw}
#c-topfive .hr{display:flex;align-items:baseline;justify-content:space-between}
#c-topfive .bar{position:absolute;left:0;top:0;bottom:0;width:calc(var(--w)*94cqw);--rd:0;border-radius:0 6cqw 0 0;--t:min(4.4cqw,3cqh);transform-origin:0 50%}
#c-topfive .rk,#c-topfive .nm,#c-topfive .ct{position:relative}
#c-topfive .nm{margin-left:calc(var(--gap,0)*1cqw)}
#c-topfive .rk{font-size:min(8cqw,4.4cqh);letter-spacing:0}
#c-topfive .nm{font-size:min(calc(var(--fs)*1cqw),6cqh);line-height:.94}
#c-topfive .ct{font-weight:800;font-variant-numeric:tabular-nums;text-align:right}
#c-topfive li:first-child .nm{font-size:min(calc(var(--fs)*1cqw),calc(var(--mh)*1cqh))}
#c-topfive li:first-child .rk{font-size:min(9.4cqw,5cqh)}
#c-topfive li:first-child>.ct{text-align:left;font-size:clamp(16px,5cqw,28px)}
#c-topfive.is-active .bar{animation:pt-bar .75s calc(.5s + var(--k)*.42s) var(--out) both}
#c-topfive.is-active li:first-child .bar{animation-duration:1.1s;animation-timing-function:var(--sp)}
@keyframes pt-bar{from{transform:scaleX(0)}}
#c-topfive.is-active .ph .av{animation:pt-av .5s calc(.4s + var(--k)*.42s) var(--out) both}
@keyframes pt-av{from{transform:translateX(-101%)}}
#c-topfive.is-active .ph .bar{animation-delay:calc(.62s + var(--k)*.42s)}
#c-topfive.is-active .ph :is(.rk,.nm,.ct){animation-delay:calc(.74s + var(--k)*.42s)}
#c-topfive.is-active :is(.rk,.nm,.ct){animation:pt-in .5s calc(.62s + var(--k)*.42s) var(--out) both}
@keyframes pt-in{from{opacity:0;transform:translateX(-9cqw)}}
#c-topfive.is-active .rows{animation:pt-thud .4s calc(.62s + 4*.42s + .28s) ease-out}
@keyframes pt-thud{0%,100%{transform:none}25%{transform:translateY(.9cqh)}60%{transform:translateY(-.4cqh)}}

/* with pictures: a strip of faces, and the bars grow out of it */
#c-topfive .sub{padding:0 6cqw 1.6cqh;margin-top:-1cqh}
#c-topfive .ph li{display:block;padding:0}
#c-topfive .ph .av{position:absolute;left:0;top:0;height:100%;width:19cqw}
#c-topfive .ph li:first-child .av{width:43cqw}
#c-topfive .ph .av[role]{background:#0E0E10;color:var(--c)}
#c-topfive .ph .bar{left:19cqw;width:calc(var(--w)*1cqw);border-radius:0 5cqw 0 0}
#c-topfive .ph :is(.rk,.nm,.ct){position:absolute;top:50%;translate:0 -50%;margin:0}
#c-topfive .ph .rk{left:calc(var(--rx)*1cqw);font-size:min(7cqw,4cqh)}
#c-topfive .ph .nm{left:calc(var(--nx)*1cqw)}
#c-topfive .ph .ct{right:calc(var(--cr)*1cqw)}
#c-topfive .ph li:first-child{display:flex;padding:1cqh 9.5cqw 1cqh calc(var(--nx)*1cqw)}
#c-topfive .ph li:first-child :is(.rk,.nm,.ct){position:relative;left:auto;right:auto;top:auto;translate:none}
#c-topfive .ph li:first-child>.ct{line-height:1.15;text-wrap:balance}
@container (min-aspect-ratio:1/2){#c-topfive .ph .tt{font-size:13.6cqw;padding-bottom:1.6cqh}#c-topfive .ph .tt span{display:inline-block}#c-topfive .ph .sub{margin-top:0}}

/* months: a column of messages, one block per reign */
#c-months .wr{padding:var(--top) 0 0}
#c-months .tt{padding:0 6cqw;font-size:min(15.4cqw,8cqh)}
/* one line: the blocks start right below it */
#c-months .sub{padding:1cqh 6cqw 0;white-space:nowrap;font-size:min(1em,4.45cqw)}
#c-months .seq{position:absolute;left:0;right:0;bottom:2.2cqh;display:grid;grid-template-columns:17cqw 1fr;
  --rh:calc((100cqh - var(--top) - 2.2cqh - min(27.2cqw,14.1cqh) - max(20px,5.7cqw) - 3cqh)/var(--N));grid-auto-rows:var(--rh)}
#c-months .wide{grid-template-columns:20cqw 1fr}
#c-months .mo{grid-column:1;align-self:center;padding-left:6cqw;font-weight:700;line-height:1}
#c-months .run{grid-column:2;margin:.22cqh 0;min-width:0;display:flex;flex-direction:column;justify-content:center;gap:.3cqh;padding:0 4cqw 0 4.5cqw;
  --rd:min(5cqw,calc(var(--rh)*.42));--t:min(3cqw,calc(var(--rh)*.34));border-top-right-radius:0;border-bottom-right-radius:0;transform-origin:0 100%}
#c-months .run .nm{font-size:min(calc(var(--fs)*1cqw),calc(var(--n)*var(--rh)*.7/var(--l)));line-height:1}
#c-months .lg .nm{font-size:min(calc(var(--fs)*1cqw),calc(var(--n)*var(--rh)*.5/var(--l)));line-height:1.16}
#c-months .fa{overflow:hidden}
/* never much taller than wide: a long reign would show only a slice of the face */
#c-months .run .av{position:absolute;right:0;top:0;height:min(100%,44cqw);width:min(34cqw,calc(var(--n)*var(--rh)*1.3))}
#c-months .lg .av{border-bottom-left-radius:5cqw}
#c-months small{font-size:clamp(14px,4cqw,22px);font-weight:700;line-height:1.1}
#c-months.is-active .run{animation:pm-in .55s calc(.5s + var(--k)*.17s) var(--out) both}
@keyframes pm-in{from{transform:translateX(92cqw)}}
#c-months.is-active .mo{animation:pp-fade .3s calc(.5s + var(--k)*.17s) both}

/* newcomer: two bubbles, areas to scale */
#c-newcomer .wr{padding:var(--top) 6cqw 0}
#c-newcomer .wr{--asp:.78}
#c-newcomer .xt{display:none}
#c-newcomer .kk{font-weight:800;font-size:clamp(17px,5.4cqw,30px);margin-bottom:1.2cqh}
#c-newcomer .kk span{white-space:nowrap}
#c-newcomer .nm{font-size:min(calc(var(--fs)*1cqw),17cqh);margin-left:-.03em}
#c-newcomer .was{position:relative;display:flex;align-items:center;gap:4cqw;margin-top:2.6cqh;padding-left:3cqw}
#c-newcomer .was b{font-size:1.5em;letter-spacing:-.02em}
#c-newcomer .s{flex:none;--c:#0E0E10;width:calc(var(--w)*1cqw);height:calc(var(--w)*var(--asp)*1cqw);--rd:calc(var(--w)*.28cqw);--t:calc(var(--w)*.2cqw)}
#c-newcomer .now{position:absolute;left:9cqw;bottom:-5cqh;width:calc(var(--w)*1cqw);height:calc(var(--w)*var(--asp)*1cqw)}
#c-newcomer .b{position:absolute;inset:0;--c:#0E0E10;--rd:calc(var(--w)*.16cqw);--t:calc(var(--w)*.11cqw);transform-origin:0 0}
#c-newcomer .in{position:absolute;left:6.5cqw;width:82cqw;bottom:9.4cqh;color:#FFF3E0}
#c-newcomer .tall{position:relative;left:3cqw;bottom:auto;flex:1;min-height:0;height:auto;margin:3.2cqh 0 -5cqh}
#c-newcomer .tall .big{font-size:min(calc(var(--fs)*1cqw),22cqh)!important;transform:scaleY(1.4);transform-origin:0 86%}
@container (max-aspect-ratio:1/2){#c-newcomer .tall .big{transform:scaleY(1.6)}}
#c-newcomer .whole{position:relative;left:3cqw;bottom:auto;margin:auto 0;height:auto;flex:none}
#c-newcomer .whole .b{display:block;position:relative;inset:auto;height:calc(var(--w)*var(--asp)*1cqw)}
#c-newcomer .whole .in{position:relative;left:0;bottom:auto;color:#0E0E10;padding-top:1.4cqh}
#c-newcomer .whole .big{position:absolute;left:5.5cqw;bottom:calc(100% + 4cqw);padding:0}
#c-newcomer .in .big{color:#D4FF3A;padding-bottom:.12em;font-size:min(calc(var(--fs)*1cqw),17.5cqh)}
/* with a photo: one big picture message, and the figure is its caption */
#c-newcomer .now.fa{width:auto;margin-right:-6cqw}
#c-newcomer .fa .b{display:flex;flex-direction:column;border-top-right-radius:0}
#c-newcomer .pc{position:relative;flex:1;min-height:0;overflow:hidden;border-radius:var(--rd) 0 0 0}
#c-newcomer .pc .av{position:absolute;inset:0}
#c-newcomer .pc .ty{visibility:hidden;position:absolute;inset:0;color:#FF5A3C;background:#0E0E10}
#c-newcomer .fa .in{position:relative;left:0;bottom:auto;width:auto;flex:none;padding:2.4cqh 5cqw 8.4cqh}
#c-newcomer .ph .was{padding-left:3cqw;margin-top:2.8cqh;font-size:clamp(17px,5.4cqw,30px);font-weight:800}
#c-newcomer .ph .was b{width:auto;height:auto;flex:none;--c:#0E0E10;color:#FFF3E0;font-size:1.25em;line-height:1;padding:.4em .6em .45em;--rd:.7em;--t:.5em}
#c-newcomer .fa.tall .big{transform:none;font-size:min(calc(var(--fs)*1cqw),17cqh)!important}
#c-newcomer .un{font-weight:700}
@container (max-aspect-ratio:1/2){#c-newcomer .wr{--asp:1.12}#c-newcomer .xt{display:block}#c-newcomer .in .big{font-size:min(calc(var(--fs)*1cqw),21cqh)}}
#c-newcomer .nt{margin-top:.6cqh;font-weight:500}
#c-newcomer .b b{position:relative;display:inline-block;width:calc(var(--asp)*14cqw);height:calc(var(--asp)*14cqw);border-radius:50%;background:#FF5A3C;
  margin:calc(var(--asp)*var(--asp)*15cqw) calc(var(--asp)*4.5cqw) 0 0}
#c-newcomer .b b:first-child{margin-left:7.5cqw}
/* also #1: a face, and two dots */
#c-newcomer.is-active .b b{animation:pc-type 1.5s calc(2.4s + var(--j,0s)) ease-in-out infinite}
#c-newcomer .b b:nth-child(2){--j:.18s}
#c-newcomer .b b:nth-child(3){--j:.36s}
@keyframes pc-type{0%,50%,100%{transform:none}22%{transform:translateY(-26%)}}
#c-newcomer.is-active .s{animation:pp-pop .5s .6s var(--sp) both;transform-origin:0 100%}
#c-newcomer.is-active .fa .ty{animation:pc-ty 1.15s .7s both}
@keyframes pc-ty{0%,45%{visibility:visible;opacity:1}70%,100%{visibility:hidden;opacity:0}}
#c-newcomer.is-active .fa .ty b{animation:pc-type .7s calc(.7s + var(--j,0s)) ease-in-out 1}
#c-newcomer.is-active .fa .pc img{animation:pn-zoom 1.6s 1.05s var(--out) both}
#c-newcomer.is-active .fa .b{animation:pc-in 1.15s .7s cubic-bezier(.6,0,.2,1.1) both}
#c-newcomer.is-active .b{animation:pc-in 1.15s 1.15s cubic-bezier(.6,0,.2,1.25) both}
@keyframes pc-in{from{transform:scale(var(--from));opacity:0}1%{opacity:1}30%{transform:scale(var(--from))}}

/* streak: one unbroken line */
#c-streak .wr{padding:var(--top) 6cqw 2.6cqh}
#c-streak .top{display:flex;align-items:flex-end;gap:3cqw}
#c-streak .big{line-height:.78;letter-spacing:-.065em;margin-left:-.03em;padding-top:.02em}
#c-streak .un{font-size:min(11.4cqw,6.4cqh,calc(var(--fs)*.27cqw))} /* three lines, as tall as the number */
#c-streak .wh{font-size:calc(var(--fs)*1cqw);margin-top:1.8cqh;line-height:.95}
#c-streak .sw{container-type:size;position:relative;flex:1;min-height:0;margin:2cqh 0 1.6cqh}
#c-streak .sn{position:absolute;inset:0;width:100%;height:100%;overflow:visible}
#c-streak .ln{fill:none;stroke:#0E0E10;stroke-width:6.6;stroke-linecap:round;stroke-linejoin:round;stroke-dasharray:1 2} /* a gap of 1 would show the next dash's round cap at the far end */
#c-streak .dd circle{fill:#FFC21A}
#c-streak .hd,#c-streak .pu{fill:#FF5A3C}
#c-streak .hc{fill:#0E0E10}
#c-streak .pu{opacity:0}
#c-streak .gh{fill:#0E0E10;opacity:.2}
#c-streak .bo{margin-top:1.2cqh}
#c-streak .fo{font-weight:700}
/* with a photo: the last day of the line is the face, and the words stand beside it */
#c-streak .ph .sw{display:flex;align-items:flex-end}
#c-streak .sx{--a:var(--ar);--x:var(--fx);--y:var(--fy);--z:var(--tw);position:relative;width:min(100cqw,calc(100cqh*var(--a)));aspect-ratio:var(--a)}
#c-streak .s2{display:none}
#c-streak .sx :is(.hp,.pu){position:absolute;left:var(--x);top:var(--y);width:34%;translate:-50% -50%}
#c-streak .sx .hp{box-shadow:0 0 0 .32em #0E0E10}
#c-streak i.pu{aspect-ratio:1;border-radius:50%;background:#FF5A3C;opacity:0}
#c-streak .sx .fo{position:absolute;left:0;bottom:0;width:var(--z);text-wrap:balance}
@container (max-aspect-ratio:7/8){#c-streak .sx{--a:var(--ar2);--x:var(--fx2);--y:var(--fy2);--z:var(--tw2)}#c-streak .s1{display:none}#c-streak .s2{display:block}}
#c-streak.is-active .big{animation:pg-drop .7s .1s var(--sp) both;transform-origin:0 100%}
#c-streak.is-active .ln{animation:ps-draw 2.1s .5s linear both}
@keyframes ps-draw{from{stroke-dashoffset:1}to{stroke-dashoffset:0}}
#c-streak.is-active .dd circle{animation:pp-fade .12s var(--t) both}
#c-streak.is-active .sx .hp{animation:pp-pop .55s 2.58s var(--sp) both}
#c-streak.is-active :is(.hd,.hc){animation:pp-pop .5s 2.55s var(--sp) both}
#c-streak.is-active .pu{animation:ps-pulse 1.5s 3s ease-out infinite}
@keyframes ps-pulse{0%{opacity:.7;transform:none}100%{opacity:0;transform:scale(2.3)}}
#c-streak.is-active .gh{animation:pp-fade .3s calc(2.9s + var(--j)*.2s) both}

/* summary: the year as one thread. .ps is its own container, so the saved image reuses this layout at 9:16 */
#c-summary .wr{padding:58px 0 2.2cqh}
#c-summary .ps{container-type:size;flex:1;min-height:0;position:relative}
#c-summary .ps.exp{position:absolute;left:0;top:0;width:360px;height:640px;flex:none;visibility:hidden;padding:16px 0}
#c-summary .ps{display:flex;flex-direction:column;justify-content:space-evenly;--u:min(1cqw,.555cqh)}
#c-summary .ps>*{margin-left:7.5cqw;margin-right:7.5cqw}
#c-summary .ps :is(span,li){font-size:max(13px,calc(var(--u)*4.4));line-height:1.2;font-weight:700}
#c-summary header{display:flex;justify-content:space-between;align-items:baseline;color:#FFF3E0}
#c-summary header *{white-space:nowrap}
#c-summary header b{font-size:calc(var(--fs)*var(--u))}
#c-summary .bub{--rd:calc(var(--u)*7);--t:calc(var(--u)*4.4);display:flex;flex-direction:column}
#c-summary .p1{--c:#D4FF3A;align-self:flex-end;padding:calc(var(--u)*3.4) calc(var(--u)*5.4) calc(var(--u)*3.6);gap:calc(var(--u)*2)}
#c-summary .p1 .big{font-variant-numeric:normal;font-size:calc(var(--fs)*var(--u))}
#c-summary .p2{--c:#FF5A3C;align-self:stretch;margin-right:12cqw!important;padding:calc(var(--u)*4) calc(var(--u)*5.4) calc(var(--u)*4.4);gap:calc(var(--u)*2.8)}
#c-summary .one{display:grid;grid-template-columns:1fr auto;align-items:baseline;gap:calc(var(--u)*.8) 0}
#c-summary .one b{grid-column:1/3}
#c-summary .ps .one span{font-size:max(15px,calc(var(--u)*5));font-weight:800;font-variant-numeric:tabular-nums}
#c-summary .one i{font-size:calc(var(--u)*6.4);letter-spacing:-.02em}
#c-summary .one b{font-size:calc(var(--fs)*var(--u));line-height:.98}
#c-summary li{display:grid;grid-template-columns:1.2em 1fr auto;gap:0 .5em;padding:calc(var(--u)*.62) 0;align-items:baseline}
#c-summary li b{font-weight:800;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
#c-summary li span{font-size:inherit;font-variant-numeric:tabular-nums}
#c-summary .sp{gap:calc(var(--u)*1.6)}
#c-summary .sp div{display:flex;align-items:baseline;gap:calc(var(--u)*3);white-space:nowrap}
#c-summary .sp{align-self:stretch}
#c-summary .ps .sp span{font-size:max(calc(var(--u)*var(--ss)),min(13px,calc(var(--ss)*1.06cqw)));letter-spacing:-.015em}
#c-summary .sp div b:last-child{font-size:calc(var(--u)*5.6);letter-spacing:-.03em;font-weight:800}
#c-summary .wf{grid-template-columns:minmax(0,1fr) auto;gap:calc(var(--u)*1.2) calc(var(--u)*4)}
#c-summary .ps .wf span:not(.av){font-size:max(13px,calc(var(--u)*4.5));white-space:nowrap}
#c-summary .wf>*{grid-column:1}
#c-summary .ps .wf b{grid-column:1}
#c-summary .wf .av{grid-column:2;grid-row:1/4;align-self:center;width:calc(var(--u)*25);height:calc(var(--u)*25);border-radius:calc(var(--u)*5)}
#c-summary .wp li{grid-template-columns:1em auto 1fr auto;align-items:center;gap:0 .55em}
#c-summary .wp li .av{width:calc(var(--u)*6.4)}
#c-summary .p5{--c:#00C2A8;align-self:stretch;margin-left:14cqw!important;flex-direction:row;align-items:center;gap:calc(var(--u)*2.8);padding:calc(var(--u)*2.6) calc(var(--u)*4.4) calc(var(--u)*3)}
#c-summary .p5 .av{width:calc(var(--u)*12)}
#c-summary .p5 div{flex:1;min-width:0}
#c-summary .p5 p{display:flex;justify-content:space-between;gap:1em;white-space:nowrap;margin-bottom:calc(var(--u)*.7)}
#c-summary .p5 b{display:block;overflow:hidden;white-space:nowrap;font-size:calc(var(--fs)*var(--u));line-height:1.02;padding-bottom:.06em}
@container (max-height:470px){#c-summary .ps .p4 span{display:none}#c-summary .ps li{padding:0}#c-summary .ps .p2{padding-top:calc(var(--u)*3);padding-bottom:calc(var(--u)*3.4);gap:calc(var(--u)*1.8)}}
#c-summary .rw{display:flex;align-items:flex-end;justify-content:space-between;gap:4cqw}
#c-summary .em{display:flex;flex-direction:column;align-items:center;gap:calc(var(--u)*1.4);color:#FFF3E0}
#c-summary .em b{font-size:calc(var(--u)*16);line-height:1;font-weight:400}
#c-summary .p3{--c:#FFC21A;padding:calc(var(--u)*3.6) calc(var(--u)*5) calc(var(--u)*3.8);gap:calc(var(--u)*1);flex:0 1 auto;margin-left:auto}
#c-summary .p3 b{font-size:calc(var(--fs)*var(--u));white-space:nowrap}
#c-summary .em span{white-space:nowrap}
#c-summary .p3 span{text-wrap:balance}
#c-summary .p4{--c:#FF9BD2;align-self:flex-start;padding:calc(var(--u)*3) calc(var(--u)*5.4) calc(var(--u)*3.6);gap:calc(var(--u)*.6)}
#c-summary .p4 b{font-size:calc(var(--fs)*var(--u));white-space:nowrap}
#c-summary .bts{display:flex;gap:2.4cqw;padding:1.4cqh 6cqw 0}
#c-summary .bt{flex:1 1 auto;min-height:46px;display:grid;place-items:center;border:2px solid #FFF3E0;border-radius:99px;background:none;color:#FFF3E0;
  font:800 clamp(14px,4.2cqw,19px)/1 inherit;font-family:inherit;padding:0 3cqw;text-decoration:none;cursor:pointer;white-space:nowrap;-webkit-tap-highlight-color:transparent}
#c-summary .sv{background:#D4FF3A;border-color:#D4FF3A;color:#0E0E10}
#c-summary .bt:active{transform:scale(.96)}
#c-summary .bt:focus-visible{outline:3px solid #FF9BD2;outline-offset:2px}
#c-summary.is-active .ps:not(.exp) header{animation:pp-fade .4s .1s both}
#c-summary.is-active .ps:not(.exp) :is(.bub,.em){animation:pp-pop .6s calc(.25s + var(--k)*.32s) var(--sp) both;transform-origin:0 100%}
#c-summary.is-active .ps:not(.exp) .tr{transform-origin:100% 100%}
#c-summary.is-active .bts{animation:pm-bts .4s 1.3s both} /* no movement: people aim at these */
@keyframes pm-bts{from{opacity:0;visibility:hidden}}
'''.replace('@@', _ALL)

# ── Behaviour ─────────────────────────────────────────────────────────────────────────────
JS = r'''
(function(){
"use strict";
var el=function(id){return document.getElementById('c-'+id)};
var each=function(root,q,f){Array.prototype.forEach.call(root.querySelectorAll(q),f)};

/* names are sized from a width table; with another font, shrink the ones that come out too wide (data-w, in % of the card) */
var CARDS=['guess','topfive','months','newcomer','streak'].map(el).filter(Boolean);
function shrink(card){
  each(card,'[data-w]',function(n){
    n.style.fontSize='';
    var over=n.offsetWidth/(card.clientWidth*n.dataset.w/100);
    if(over>1)n.style.fontSize=(parseFloat(getComputedStyle(n).fontSize)/over*.99)+'px';
  });
}
CARDS.forEach(function(c){shrink(c);c.addEventListener('story:enter',function(){shrink(c)})});
addEventListener('resize',function(){CARDS.forEach(shrink)});

/* numberone: shrink lines that overflow in another font, then stretch the name to the space it has */
var one=el('numberone'),pick=null;
function fitName(){
  if(!one)return;
  var box=one.querySelector('.nw,.ph .st'),nm=one.querySelector('.nm');
  if(!box||!box.clientWidth)return;
  var ls=nm.querySelectorAll('[data-fit]'),H=box.clientHeight,ec=one.querySelector('.ec');
  Array.prototype.forEach.call(ls,function(l){
    l.style.fontSize='';
    var over=l.offsetWidth/box.clientWidth;
    if(over>1)l.style.fontSize=(parseFloat(getComputedStyle(l).fontSize)/over*.99)+'px';
  });
  if(!ec)return; /* under a photo the name keeps its own proportions */
  /* where the ink of a line starts and ends inside its line box */
  var ink=function(l){
    var cs=getComputedStyle(l),x=ink.x||(ink.x=document.createElement('canvas').getContext('2d'));
    x.font=cs.fontWeight+' '+cs.fontSize+' '+cs.fontFamily;
    var m=x.measureText(l.textContent),base=(l.offsetHeight+m.fontBoundingBoxAscent-m.fontBoundingBoxDescent)/2;
    return{top:base-m.actualBoundingBoxAscent,end:base+m.actualBoundingBoxDescent};
  };
  var last=ls[ls.length-1],k=ink(last),top=ink(ls[0]).top,h=last.offsetTop-ls[0].offsetTop+k.end-top;
  if(!(h>0))return;
  var most=ls.length>1?1.9:2.7,sy=Math.max(.6,Math.min(most,H/h)),free=H-h*sy,gap=Math.max(6,H*.028),kh=k.end-k.top;
  if(free<kh*.85+gap*3)sy=Math.min(3.6,H/h),free=0;
  nm.style.transform='translateY('+(-top*sy).toFixed(1)+'px) scaleY('+sy.toFixed(3)+')';
  ec.classList.toggle('on',free>0);
  var y=h*sy+gap,room=free-gap*3;
  each(ec,'span',function(e,i){
    var eh=room*[.55,.3,.15][i],es=eh/kh;
    e.style.fontSize=getComputedStyle(last).fontSize;
    e.style.transform='translateY('+(y-k.top*es).toFixed(1)+'px) scaleY('+es.toFixed(3)+')';
    y+=eh+gap;
  });
}
if(one){
  one.addEventListener('story:enter',function(){
    one.querySelector('.kk').textContent=!pick?'Your #1 is':pick.ok?'You called it. It\u2019s':pick.name.length>11?'Not quite. It\u2019s':'Not '+pick.name.replace(/\.$/,'')+'. It\u2019s';
    one.classList.toggle('told',!!pick);
    fitName();
  });
  addEventListener('resize',fitName);
  fitName();
}

/* guess: pick once, get told off or praised, then on to the reveal */
var g=el('guess');
if(g){
  var sub=g.querySelector('.sub'),ops=g.querySelectorAll('.op'),ask=sub.innerHTML;
  var reset=function(){
    g.classList.remove('done','right','wrong');
    each(g,'.me',function(b){b.classList.remove('me')});
    each(g,'.op',function(b){b.removeAttribute('aria-disabled');b.removeAttribute('aria-pressed')});
    sub.innerHTML=ask;
  };
  Array.prototype.forEach.call(ops,function(b){
    b.addEventListener('click',function(){
      if(g.classList.contains('done'))return;
      var ok=b.dataset.k==='1';
      pick={ok:ok,name:b.dataset.n};
      b.classList.add('me');b.setAttribute('aria-pressed','true');
      Array.prototype.forEach.call(ops,function(o){o.setAttribute('aria-disabled','true')});
      g.classList.add('done',ok?'right':'wrong');
      sub.textContent=ok?sub.dataset.yes:sub.dataset.no;
      /* the player waits for a pick and then moves on; it would wait for the keyboard focus too, so let go of the button */
      if(g!==document.activeElement&&g.contains(document.activeElement))g.focus({preventScroll:true});
    });
  });
  g.addEventListener('story:enter',function(){pick=null;reset()});
}

/* summary: replay, and a 1080x1920 PNG painted from the same markup laid out at 9:16 */
var s=el('summary');
if(s){
  var say=s.querySelector('[role=status]'),save=s.querySelector('.sv');
  s.querySelector('.rp').addEventListener('click',function(){pick=null;if(window.Story)Story.restart()});
  var paint=function(){
    var W=1080,H=1920,Z=3,src=s.querySelector('.ps'),p=src.cloneNode(true);
    p.classList.add('exp');p.setAttribute('aria-hidden','true');s.appendChild(p);
    var c=document.createElement('canvas');c.width=W;c.height=H;
    var x=c.getContext('2d'),o=p.getBoundingClientRect();
    /* the stage may be scaled, so measure in the clone's own pixels */
    var q=o.width/360||1,X=function(v){return(v-o.left)/q},Y=function(v){return(v-o.top)/q};
    x.fillStyle='#0E0E10';x.fillRect(0,0,W,H);x.scale(Z,Z);x.textBaseline='alphabetic';
    var pics=src.querySelectorAll('.av img'),at=0; /* the ones on the page are decoded, the clone's may not be */
    each(p,'.bub,.av',function(b){
      if(b.classList.contains('av')){
        var f=b.querySelector('img'),im=f&&pics[at++],av=b.getBoundingClientRect(),as=getComputedStyle(b);
        var ax=X(av.left),ay=Y(av.top),aw=av.width/q,ah=av.height/q,m=Math.min(aw,ah)/2,ar=as.borderTopLeftRadius;
        m=Math.min(m,/%/.test(ar)?m*parseFloat(ar)/50:parseFloat(ar)||0);
        x.save();x.beginPath();x.moveTo(ax+m,ay);x.arcTo(ax+aw,ay,ax+aw,ay+ah,m);x.arcTo(ax+aw,ay+ah,ax,ay+ah,m);x.arcTo(ax,ay+ah,ax,ay,m);x.arcTo(ax,ay,ax+aw,ay,m);x.closePath();
        if(im&&im.naturalWidth){
          /* object-fit: cover */
          var iw=im.naturalWidth,ih=im.naturalHeight,z=Math.max(aw/iw,ah/ih),pos=getComputedStyle(im).objectPosition.split(' ').map(parseFloat);
          x.clip();x.imageSmoothingQuality='high';
          x.drawImage(im,ax+(aw-iw*z)*pos[0]/100,ay+(ah-ih*z)*pos[1]/100,iw*z,ih*z);
        }else{x.fillStyle=as.backgroundColor;x.fill()}
        x.restore();
        return;
      }
      var r=b.getBoundingClientRect(),cs=getComputedStyle(b),l=X(r.left),t=Y(r.top),w=r.width/q,h=r.height/q;
      var rd=Math.min(parseFloat(cs.borderTopLeftRadius)||0,w/2,h/2),left=b.classList.contains('tl');
      var k=parseFloat(getComputedStyle(b,'::after').width)||0,R=l+w,B=t+h;
      x.fillStyle=cs.backgroundColor;x.beginPath();x.moveTo(l+rd,t);
      x.arcTo(R,t,R,B,rd);
      if(left){x.arcTo(R,B,l,B,rd);x.lineTo(l-k,B);x.arc(l-k,B-k,k,Math.PI/2,0,true)}
      else{x.lineTo(R,B-k);x.arc(R+k,B-k,k,Math.PI,Math.PI/2,true);x.lineTo(l+rd,B);x.arcTo(l,B,l,t,rd)}
      x.arcTo(l,t,R,t,rd);x.closePath();x.fill();
    });
    var walk=document.createTreeWalker(p,NodeFilter.SHOW_TEXT),n,rg=document.createRange();
    while((n=walk.nextNode())){
      if(!n.data.trim())continue;
      var e=n.parentElement,cs=getComputedStyle(e),lines=[],i=0,chars=Array.from(n.data);
      chars.forEach(function(ch){
        rg.setStart(n,i);rg.setEnd(n,i+=ch.length);
        var r=rg.getBoundingClientRect(),last=lines[lines.length-1];
        if(!r.width&&last){last.t+=ch;return}
        if(!last||Math.abs(last.y-r.top)>2)lines.push(last={y:r.top,x:r.left,r:r.right,t:'',c:[]});
        last.t+=ch;last.r=Math.max(last.r,r.right);last.c.push([ch,r.left,r.width/q]);
      });
      x.font=cs.fontStyle+' '+cs.fontWeight+' '+cs.fontSize+' '+cs.fontFamily;x.fillStyle=cs.color;
      var spaced='letterSpacing' in x,edge=e.scrollWidth>e.clientWidth+1&&cs.textOverflow==='ellipsis'?X(e.getBoundingClientRect().right):0;
      if(spaced)x.letterSpacing=cs.letterSpacing==='normal'?'0px':cs.letterSpacing;
      if('fontVariantNumeric' in x)x.fontVariantNumeric=cs.fontVariantNumeric;
      var up=x.measureText('Hg').fontBoundingBoxAscent||parseFloat(cs.fontSize)*.95;
      lines.forEach(function(L){
        var y=Y(L.y)+up,t=L.t.replace(/\s+$/,'');
        if(edge){while(t.length>1&&X(L.x)+x.measureText(t+'\u2026').width>edge)t=t.slice(0,-1);x.fillText(t.trim()+'\u2026',X(L.x),y);return}
        /* tabular digits: centre each one in the slot it was given */
        var tab=cs.fontVariantNumeric.indexOf('tabular')>=0;
        if(!spaced||tab)L.c.forEach(function(k){x.fillText(k[0],X(k[1])+(tab?(k[2]-x.measureText(k[0]).width)/2:0),y)});
        else x.fillText(t,X(L.x),y);
      });
    }
    p.remove();
    return c;
  };
  save.addEventListener('click',function(){
    if(save.disabled)return;
    save.disabled=true;
    var done=function(ok){
      save.textContent=ok?'Saved':'Couldn\u2019t save';say.textContent=ok?'Image saved to your downloads':'The image could not be saved';
      setTimeout(function(){save.textContent='Save image';save.disabled=false},1800);
    };
    try{
      paint().toBlob(function(b){
        if(!b)return done(false);
        var u=URL.createObjectURL(b),a=document.createElement('a');
        a.href=u;a.download=save.dataset.file;a.setAttribute('data-stop','');a.style.display='none';
        s.appendChild(a);a.click();a.remove();
        setTimeout(function(){URL.revokeObjectURL(u)},20000);
        done(true);
      },'image/png');
    }catch(err){done(false)}
  });
}
})();
'''
