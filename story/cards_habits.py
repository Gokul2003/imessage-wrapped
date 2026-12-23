"""Story cards about habits: total, split, groups, busiest, clock, reply, emoji, phrases, persona.

Each card is fn(S) -> dict | None. The markup is the finished picture; the CSS only adds the way in,
so a card still reads with animation off. Sizes use --u, which is 1% of the card's width.

Most numbers here cover every chat. The balance and the reply times are one-on-one only, the groups
card is groups only, and each card says which.
"""
import datetime as dt
import math
import random
import re

from report import esc, fmt_compact, fmt_date, fmt_hour, fmt_int, fmt_md, fmt_month

from .words import avatar, count, nb, plural

COBALT, CORAL, LIME, PINK, VIOLET = '#2B4BFF', '#FF5A3C', '#D4FF3A', '#FF9BD2', '#6B2BFF'
TEAL, SUN, INK, CREAM = '#00C2A8', '#FFC21A', '#0E0E10', '#FFF3E0'

WORDS_PER_NOVEL = 80_000


# ---------------------------------------------------------------- small helpers

def _num(v):
    """A finite number, or None."""
    if v is None or isinstance(v, bool):
        return None
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _pos(v):
    v = _num(v)
    return v if v and v > 0 else None


def _date(v):
    try:
        return dt.date.fromisoformat(str(v)[:10])
    except ValueError:
        return None


def _em(text):
    """Rough width of heavy display text in em. Errs on the wide side."""
    w = 0.0
    for ch in str(text):
        if ch in " .,:;'’!|ijl":
            w += .30
        elif ch in 'frtI-()/':
            w += .42
        elif ch in 'mwMW%@':
            w += .92
        elif ch.isupper():
            w += .70
        elif ch.isdigit():
            w += .64
        elif ord(ch) >= 0x1F000:
            w += 1.3
        elif ord(ch) > 0x2E80:
            w += 1.05
        else:
            w += .585
    return w


def _fit(text, width, biggest, smallest=4.0):
    """Font size in u that keeps every word of text inside width (u). Wrapping handles the rest."""
    longest = max((_em(w) for w in str(text).split()), default=1) or 1
    return round(max(smallest, min(biggest, width / longest)), 2)


def _fit_line(text, width, biggest, smallest=4.0):
    """Font size in u that keeps the whole text on one line."""
    return round(max(smallest, min(biggest, width / (_em(text) or 1))), 2)


def _fit_name(name, width, biggest, smallest=4.0):
    """Font size in u for a name: on one line while that stays big, otherwise on two."""
    one = _fit_line(name, width, biggest, 0)
    two = min(_fit(name, width, biggest, 0), 1.7 * width / (_em(name) or 1))
    return round(max(smallest, one if one >= biggest * .74 else two), 2)


def _when(S):
    """'in 2026, through Dec 22' / 'in 2026' / 'Mar 2018 to Dec 22, 2026'."""
    label = str(S.get('period_label') or '').strip()
    if S.get('mode') == 'all':
        a, b = _date(S.get('first_date')), _date(S.get('last_date'))
        if a and b and a.year != b.year:
            return f'{fmt_month(a)} to {fmt_date(b)}'
        return 'of all time'
    if not label:
        return ''
    a, b = _date(S.get('first_date')), _date(S.get('last_date'))
    if S.get('starts_late') and a and b:
        if a == b:
            return f'on {fmt_date(a)}'
        return f'from {fmt_md(a)} to {fmt_date(b)}'
    if S.get('partial') and S.get('through'):
        return f"in {label}, through {S['through']}"
    return f'in {label}'


def _span(sec):
    """A duration as (number, unit): 22 -> ('22', 'sec'), 150 -> ('2.5', 'min'), 5400 -> ('1.5', 'hours').

    Fine enough that the gap between two of them still adds up on the card."""
    if sec < 120:
        n = max(1, int(round(sec)))
        return str(n), 'sec'
    if sec < 600:
        return f'{sec / 60:.1f}'.removesuffix('.0'), 'min'
    if sec < 5400:
        return str(int(round(sec / 60))), 'min'
    if sec < 172800:
        h = f'{sec / 3600:.1f}'.removesuffix('.0')
        return h, 'hours'
    return f'{sec / 86400:.0f}', 'days'


def _span_words(sec):
    n, unit = _span(sec)
    word = {'sec': 'second', 'min': 'minute'}.get(unit, unit.rstrip('s'))
    return f'{n} {word}' + ('' if n == '1' else 's')


def _card(html, bg, ink, accent, duration, label):
    return {'html': html, 'bg': bg, 'ink': ink, 'accent': accent, 'duration': duration, 'label': label}


def _scope(S, key):
    """S['direct'] or S['groups'], with only the numbers that are really there."""
    return {k: v for k, v in (S.get(key) or {}).items() if v is not None}


def _pct(part):
    """A share in words: never 0% for something, never 100% for less than everything."""
    if 0 < part < .01:
        return 'under 1%'
    if .99 < part < 1:
        return 'over 99%'
    return f'{part * 100:.0f}%'


def _with_groups(S):
    """', groups included' for a number about every chat, when there are groups to include."""
    return ', groups included' if _pos(_scope(S, 'groups').get('total')) else ''


def _tail():
    """clip-path for the little tail on a sent bubble, as a polygon so it scales with the text."""
    def curve(p0, c, p1, n=9):
        for i in range(1, n + 1):
            t = i / n
            yield tuple((1 - t) ** 2 * a + 2 * (1 - t) * t * b + t * t * d for a, b, d in zip(p0, c, p1))
    # The bubble's edge is at x = .58; the notch underneath is what makes it read as a message
    pts = [(0, .3), (.58, 0), *curve((.58, 0), (.58, .74), (1, 1)), *curve((1, 1), (.62, 1), (.45, .87)),
           *curve((.45, .87), (.34, 1), (.1, 1)), (0, 1)]
    return 'polygon(' + ','.join(f'{x * 100:.1f}% {y * 100:.1f}%' for x, y in pts) + ')'


# ---------------------------------------------------------------- total

COMMA = ('<svg class="com" viewBox="0 0 30 44" aria-hidden="true"><path d="M15 0a15 15 0 0 1 15 15c0 14-9 25-24 29'
         ' 5-5 8-9 9-14A15 15 0 0 1 15 0Z"/></svg>')


def _digit(d, col):
    """One odometer column: a strip of digits that rolls down to d."""
    turns = 7 + col * 2
    strip = ''.join(f'<i>{(d - k) % 10}</i>' for k in range(turns - 1, -1, -1))
    return f'<span class="dg" style="--k:{turns - 1};--c:{col}"><span class="st">{strip}</span></span>'


def total(S):
    n = _pos(S.get('total'))
    if n is None:
        return None
    groups = fmt_int(n).split(',')
    if len(groups) > 1 and len(groups[0]) == 1:     # '2,083' on one line: a single digit is not a line of its own
        groups[:2] = [','.join(groups[:2])]
    col, rows = 0, []
    for gi, g in enumerate(groups):
        cells = ''
        for ch in g:
            cells += COMMA if ch == ',' else _digit(int(ch), col)
            col += ch != ','
        rows.append(f'<div class="row{" w4" if "," in g else ""}">{cells}{COMMA if gi < len(groups) - 1 else ""}</div>')
    avg = _pos(S.get('avg_per_day'))
    if avg is None and _pos(S.get('days_in_range')):
        avg = n / S['days_in_range']
    pace = f'<p class="pace r" style="--d:14">That’s {fmt_int(avg)} a day.</p>' if avg and avg >= 1.5 else ''
    direct, grouped = _scope(S, 'direct').get('total') or 0, _scope(S, 'groups').get('total') or 0
    mix, both = '', ''
    if direct and grouped:
        part = direct / (direct + grouped)
        both = f'. {fmt_int(direct)} one-on-one and {fmt_int(grouped)} in group chats'
        sides = _block('one', direct, part, 'one-on-one', 'one-on-one') + _block('grp', grouped, 1 - part, 'in groups', 'groups')
        mix = f'<div class="mix{" slim" if " out" in sides else ""}">{sides}</div>'
    elif (direct or grouped) and n > 1:
        where = 'one-on-one' if direct else 'in groups'
        both = f'. All of them {where}'
        mix = f'<div class="mix slim"><div class="mx all"><p><b style="--f:14">All of them</b><span>{where}</span></p></div></div>'
    when = _when(S)
    when = 'in all' if when in ('', 'of all time') else when
    html = (f'<div class="top"><p class="kick r">{esc(when[:1].upper() + when[1:])},<br>you sent and received</p>'
            f'<h2 class="g{min(len(groups), 4)}{" w" if "," in groups[0] else ""}"><span class="sr">{count(n, "message")}</span>'
            f'<span aria-hidden="true">{"".join(rows)}<span class="msgs">{plural(n, "message")}</span></span></h2>{pace}</div>{mix}')
    return _card(html, LIME, INK, COBALT, 8000, f'{count(n, "message")}, sent and received, {when}{both}')


def _block(kind, n, part, label, short):
    """One side of the bar along the bottom. Its width is its share; a side without room for its words has them above it."""
    num, slim = fmt_int(n), part < .32
    size = _fit_line(num, part * 100 - (6 if slim else 9), 15, 0)
    out = slim and (part * 100 - 5 < _em(short) * 4.7 or size < 4.2)    # 4.7: the smallest phone
    size, label = _fit_line(num, 34, 10) if out else size, short if slim and not out else label
    return (f'<div class="mx {kind}{" out" if out else " sl" if slim else ""}" style="--w:{part * 100:.2f}"><p><b style="--f:{size}">{num}</b>'
            f'<span>{label}</span></p></div>')


# ---------------------------------------------------------------- split

def split(S):
    d = _scope(S, 'direct')
    s, r = _num(d.get('sent')), _num(d.get('received'))
    where = 'One-on-one'
    if not (s or r):        # nothing one-on-one: the balance of everything there is
        s, r, where = _num(S.get('sent')), _num(S.get('received')), 'Across your chats'
    if s is None or r is None or s < 0 or r < 0 or s + r <= 0:
        return None
    share = s / (s + r)
    diff = fmt_int(abs(s - r))
    sub = f'{where}, {"you" if s > r else "they"} sent {diff} more.'
    if s == r:
        head, sub = 'Perfectly even.', f'{where}, there’s not one message in it.'
    elif abs(share - .5) <= .005:       # 49.5 to 50.5
        head = 'Almost exactly even.'
    elif abs(share - .5) <= .03:
        head = 'Pretty close to even.'
    else:
        head = f'{"You" if s > r else "They"} did more of the talking.'

    def ball(kind, who, v, part):
        # Area is proportional to the count: diameter goes with the square root of the share
        d = math.sqrt(part)
        num = fmt_int(v)
        small = ' tiny' if d < .42 else ''
        tail = ('<path d="M74 84C80 96 90 102 104 103 96 96 92 86 92 72Z"/>' if kind == 'you'
                else '<path d="M26 84C20 96 10 102-4 103 4 96 8 86 8 72Z"/>')
        return (f'<div class="ball {kind}{small}" style="--d:{d:.4f}"><svg viewBox="0 0 100 100" aria-hidden="true">'
                f'<circle cx="50" cy="50" r="50"/>{tail}</svg><p><span>{who}</span>'
                f'<b style="--f:{1 / max(_em(num), 2.4):.3f}">{num}</b><span>{_pct(part)}</span></p></div>')

    words = _pos(S.get('words_sent'))
    shelf = ''
    if words:
        novels = words / WORDS_PER_NOVEL
        line = books = ''
        every = _with_groups(S)
        if novels >= .5:
            n = f'{novels:.0f}' if novels >= 10 else f'{novels:.1f}'.removesuffix('.0')
            line = f'<p class="nov">About <b>{n}&nbsp;novel{"" if n == "1" else "s"}</b>{every}.<br>One novel = 80,000 words.</p>'
            shown = max(1, min(math.ceil(novels - .05), 36))
            rnd = random.Random(7)
            fills = [CORAL, SUN, PINK, TEAL, CREAM, VIOLET]
            for i in range(shown):
                # The last book is only as full as the part of a novel it stands for
                part = min(1, max(.08, novels - i)) if i == shown - 1 else 1
                books += (f'<i style="--b:{fills[i % 6]};--h:{rnd.randint(66, 100)}%;--p:{part * 100:.0f}%;'
                          f'--i:{i if shown < 15 else i * 14 / shown:.1f}"><u></u></i>')
            books = f'<div class="books" aria-hidden="true" style="--n:{max(shown, 6)}">{books}</div>'
        elif novels >= .01:
            line = f'<p class="nov">About <b>{novels * 100:.0f}%&nbsp;of&nbsp;a&nbsp;novel</b>{every}.<br>One novel = 80,000 words.</p>'
        else:
            line = f'<p class="nov">{every[2:].capitalize()}</p>'
        shelf = (f'<div class="shelf"><p class="wd r" style="--d:11"><b>{fmt_int(words)}</b> {plural(words, "word")} from you</p>'
                 f'<div class="r" style="--d:13">{line}</div>{books}</div>')
    html = (f'<div class="hd r"><h2>{head}</h2><p>{sub}</p></div>'
            f'<div class="balls">{ball("them", "They sent", r, 1 - share)}{ball("you", "You sent", s, share)}</div>{shelf}')
    return _card(html, INK, CREAM, CORAL, 8500, f'{where}, you sent {count(s, "message")} and received {fmt_int(r)}')


# ---------------------------------------------------------------- groups

def _group_label(g):
    """An unnamed group is called after its people. '+ 4 more' can go: the size stands right below."""
    name = str(g.get('name') or '').strip()
    return name if g.get('named', True) else re.sub(r' \+ \d+ more$', '', name)


def groups(S):
    g = _scope(S, 'groups')
    n, many = _pos(g.get('total')), _pos(g.get('count'))
    if not n or not many:
        return None
    top = [t for t in (g.get('top') or []) if str(t.get('name') or '').strip() and _pos(t.get('total'))]
    top = sorted(top, key=lambda t: -t['total'])[:5]
    most = top[0]['total'] if top else 1
    # The area of a picture is its group's share of messages. One too small to see is left out, not blown up.
    top = [t for t in top if t['total'] >= most * .06]
    rows, room, wide = '', [], {1: 88, 2: 44, 3: 44}.get(len(top), 50)
    for i, t in enumerate(top):
        d = math.sqrt(t['total'] / most)
        room.append(max(d, .46))        # a row is never lower than its words
        name, size = _group_label(t), _pos(t.get('members'))
        who = f'<span>you + {fmt_int(size)}</span>' if size else ''
        big = _fit_name(name, wide, 15 if len(top) == 1 else 10)
        rows += (f'<li style="--r:{d:.4f};--i:{i}"><span class="pic">{avatar(S, t["name"], photo=t.get("photo"))}</span>'
                 f'<div class="tx"><b class="nm" style="--f:{big}">{esc(name)}</b>'
                 f'<p><span><b>{fmt_int(t["total"])}</b>{" " + plural(t["total"], "message") if i == 0 else ""}</span>{who}</p></div></li>')
    sent = _num(g.get('sent'))
    yours = '' if sent is None else f' You sent {_pct(sent / n)}.' if sent else ' You just read along.'
    loud = ''
    t = g.get('top_talker') or {}
    if t.get('name') and _pos(t.get('count')):
        told = count(t['count'], 'message')
        if (_pos(t.get('chats')) or 0) > 1:
            chats = f'{fmt_int(t["chats"])} groups'
            told += ', ' + chats if _em(f'{told}, {chats}') < 14.2 else f'<br>in {chats}'
        size = _fit(t['name'], 56, 9.5, 5)
        loud = (f'<div class="loud">{avatar(S, t["name"])}<div class="say"><p>You heard most from</p><b style="font-size:calc(var(--u)*{size})">'
                f'{esc(t["name"])}</b><p>{told}</p></div></div>')
    html = (f'<div class="col"><div class="hd"><h2 class="r">Your <span class="n cu" data-to="{int(many)}">{fmt_int(many)}</span><br>'
            f'{plural(many, "group chat")}</h2><p class="r" style="--d:2">{count(n, "message")}.{yours}</p></div>'
            f'<div class="list"><ol class="n{len(top)}" style="--all:{sum(room):.3f};--four:{sum(room[:4]):.3f};--n:{len(top)}">{rows}</ol></div>{loud}</div>')
    return _card(html, COBALT, CREAM, LIME, 9000, f'{count(many, "group chat")} with {count(n, "message")}'
                 + (f'. The biggest is {_group_label(top[0])}' if top else ''))


# ---------------------------------------------------------------- busiest

def _torn(seed=3, n=26):
    """Ragged top edge of a page torn off its pad."""
    rnd = random.Random(seed)
    pts = [f'{i * 100 / n:.1f}% {rnd.uniform(0, 1.1) if i % 2 else rnd.uniform(1.5, 3.2):.2f}%' for i in range(n + 1)]
    return 'polygon(' + ','.join(pts) + ',100% 100%,0 100%)'


def busiest(S):
    b = S.get('busiest_day') or {}
    d, n = _date(b.get('date')), _pos(b.get('count'))
    if not d or not n:
        return None
    c = fmt_int(n)
    times = _num(b.get('times_average'))
    facts = []
    if times and times >= 1.5:
        t = f'{times:.0f}' if times >= 20 else f'{times:.1f}'.removesuffix('.0')
        facts.append(f'<p class="x r" style="--d:12"><b>{t}×</b> <span>your average day</span></p>')
    name, k = b.get('top_name'), _pos(b.get('top_count'))
    if name and k:
        in_group = b.get('top_kind') == 'group'
        size = _fit_name(name, 48, 8.4)
        facts.append(f'<div class="w r" style="--d:14">{avatar(S, name, photo=b.get("top_photo")) if in_group else avatar(S, name)}'
                     f'<p>{"All" if k >= n else fmt_int(k)} {"in" if in_group else "with"} '
                     f'<b style="font-size:max(1em,calc(var(--u)*{size}))">{esc(name)}</b></p></div>')
    one, many = _pos(b.get('direct_count')), _pos(b.get('group_count'))
    if one and many:
        facts.append(nb(f'<p class="p r" style="--d:16">{fmt_int(one)} one-on-one, {fmt_int(many)} in groups.</p>'))

    size = _fit_line(c, 40, 17)
    # The weekday shares the bottom of the page with the count sticker, so it shrinks to what is left
    room = 78 + 9 - (_em(c) * size + 12) - 6

    def page(day, cls):
        return (f'<div class="page {cls}"><div class="mon"><span>{day:%B}</span><span>{day.year}</span></div>'
                f'<div class="day"><b>{day.day}</b></div><div class="wk" style="font-size:calc(var(--u)*{_fit_line(f"{day:%A}", room, 7, 4.8)})">{day:%A}</div></div>')
    html = (f'<h2 class="r">Your biggest day</h2>'
            f'<div class="cal"><div class="page back" aria-hidden="true"></div>{page(d, "now")}'
            f'<div aria-hidden="true">{page(d - dt.timedelta(days=1), "old")}</div>'
            f'<div class="stick tl"><b style="font-size:calc(var(--u)*{size})"><span class="cu" data-to="{int(n)}">{c}</span></b>'
            f'<span>{plural(n, "message")}</span></div></div><div class="facts">{"".join(facts)}</div>')
    return _card(html, INK, CREAM, CORAL, 8000, f'Your biggest day was {d:%B} {d.day}, {d.year}, with {count(n, "message")}')


# ---------------------------------------------------------------- clock

def _wedge(h, r0, r1, gap=1.7):
    """Ring segment for hour h: it covers h:00 to h:59, with midnight at the top."""
    a, b = math.radians(h * 15 + gap / 2), math.radians((h + 1) * 15 - gap / 2)

    def pt(r, t):
        return f'{100 + r * math.sin(t):.2f} {100 - r * math.cos(t):.2f}'
    return f'M{pt(r0, a)}L{pt(r1, a)}A{r1:.2f} {r1:.2f} 0 0 1 {pt(r1, b)}L{pt(r0, b)}A{r0} {r0} 0 0 0 {pt(r0, a)}Z'


def clock(S):
    c = S.get('clock') or {}
    hours = [_num(v) or 0 for v in (c.get('hours') or [])]
    if len(hours) != 24 or max(hours) <= 0:
        return None
    top = max(hours)
    peak = hours.index(top)
    stated = c.get('peak_hour')
    if isinstance(stated, int) and 0 <= stated < 24 and hours[stated] == top:
        peak = stated
    r0, r1 = 36, 99
    marks = ''
    for h, v in enumerate(hours):
        cls = 'pk' if h == peak else 'nt' if h < 4 else 'dy'
        marks += f'<path class="tr" d="{_wedge(h, r0, r1)}"/>'
        if v > 0:
            # Length from the inner ring is proportional to the count
            marks += f'<path class="{cls} hr" style="--i:{h}" d="{_wedge(h, r0, r0 + (r1 - r0) * v / top)}"/>'
    share = _num(c.get('late_night_share'))
    if share is None:
        share = sum(hours[:4]) / sum(hours)
    night = ''
    if share >= .005:
        night = (f'<div class="late r" style="--d:13"><svg viewBox="0 0 40 40" aria-hidden="true">'
                 f'<path d="M26 3A18 18 0 1 0 37 27 15 15 0 0 1 26 3Z"/></svg>'
                 f'<p><b>{share * 100:.0f}%</b> landed between midnight and 4 AM.</p></div>')
    num, ap = fmt_hour(peak).split()
    html = (f'<div class="hd"><h2 class="r">Hour by hour</h2><p class="r" style="--d:1">Every message{_with_groups(S)}</p></div><div class="dial"><svg viewBox="0 0 200 200" role="img" '
            f'aria-label="Messages by hour of the day; the peak is {fmt_hour(peak)}">'
            f'{marks}<circle class="face" cx="100" cy="100" r="{r0 - 2}"/>'
            f'<path class="hand" style="--a:{peak * 15 + 7.5}deg" d="M96 100 98.6 70A1.6 1.6 0 0 1 101.4 70L104 100A4 4 0 0 1 96 100Z"/>'
            f'<circle class="pin" cx="100" cy="100" r="6"/></svg>'
            f'<span class="t0">12 AM</span><span class="t6">6 AM</span><span class="t12">Noon</span><span class="t18">6 PM</span></div>'
            f'<div class="peak{"" if night else " solo"}"><p class="at r" style="--d:8"><b>{num}</b><i>{ap}</i></p>'
            f'<p class="why r" style="--d:10">is your peak hour.<br>{count(top, "message")}<span>, {fmt_hour(peak)} to {fmt_hour(peak + 1)}</span>.</p></div>{night}')
    return _card(html, VIOLET, CREAM, LIME, 8000, f'You are busiest at {fmt_hour(peak)}')


# ---------------------------------------------------------------- reply

def reply(S):
    r = S.get('reply') or {}
    you, them = _pos(r.get('you_sec')), _pos(r.get('them_sec'))
    if you is None or them is None:
        return None
    slow = max(you, them)
    if _span(you) == _span(them):
        head, win = 'A dead heat.', None
    else:
        win = 'you' if you < them else 'them'
        head = f'{"You" if win == "you" else "They"} win by {_span_words(abs(you - them))}.'

    def lane(kind, who, sec):
        part = sec / slow
        n, unit = _span(sec)
        length = 88 * part
        out = ' out' if length < 38 else ''
        flag = '<em class="flag">First!</em>' if kind == win else ''
        size = _fit_line(n, 34 if out else min(34, length - 21), 26)
        return (f'<div class="lane {kind}{out}" style="--w:{part:.4f}"><div class="bar tl"></div><div class="tx">'
                f'<span class="who">{who}{flag if out else ""}</span><p class="t"><b style="--f:{size}">{n}</b><i>{unit}</i></p></div>{"" if out else flag}</div>')

    notes = ''
    f = r.get('fastest') or {}
    if f.get('name') and _pos(f.get('sec')):
        size = _fit(f['name'] + ':', 68, 9)
        # Only people with a fair share of your replies are in the running, so say so
        long = ' lg' if _em(f['name']) > 7.5 else ''
        after = _span_words(f['sec']).replace(' ', '\u00a0')
        notes += (f'<div class="quick{long} r" style="--d:14">{avatar(S, f["name"])}<p>Of the people you text a lot, you’re quickest with '
                  f'<b style="font-size:min(1em,calc(var(--u)*{size}))">{esc(f["name"])}:</b> {after}.</p></div>')
    counts = ''
    if _pos(r.get('you_n')) and _pos(r.get('them_n')):
        counts = f' of {count(r["you_n"], "reply", "replies")} from you and {fmt_int(r["them_n"])} from them'
    notes += f'<p class="fine r" style="--d:16">Typical = the median{counts}.</p>'
    html = (f'<div class="col"><div class="hd"><p class="kick r">{nb("Typical reply time, one-on-one")}</p><h2><span class="ans">{head}</span><span class="ask" aria-hidden="true">Who’s faster to reply?</span></h2></div>'
            f'<div class="lanes">{lane("you", "You", you)}{lane("them", "Them", them)}</div><div class="notes">{notes}</div></div>')
    return _card(html, TEAL, INK, CREAM, 8500,
                 f'Your typical reply takes {_span_words(you)}; theirs takes {_span_words(them)}')


# ---------------------------------------------------------------- emoji

# Round faces. Anything else can reach into the corners of its square, so it is drawn a little smaller.
_FACE = re.compile('[\u2639\u263a\U0001F600-\U0001F644\U0001F910-\U0001F917\U0001F920-\U0001F92F\U0001F970-\U0001F97A\U0001F9D0]')


def emoji(S):
    e = S.get('emoji') or {}
    top = [(str(t.get('e')), _pos(t.get('n'))) for t in (e.get('top') or []) if t.get('e') and _pos(t.get('n'))]
    if not top:
        return None
    top.sort(key=lambda t: -t[1])
    first, n = top[0]
    rest = top[1:5]
    # Small copies that fall and land clear of everything else: size, then x and y in % on a wide and on a tall card
    face = len(first.rstrip('\ufe0f')) == 1 and bool(_FACE.match(first))
    spots = [(11, 6, 56, 6, 37), (8, 17, 84, 4, 89), (13, 76, 3, 75, 3), (7, 59, 15, 55, 12), (8, 88, 87, 87, 90)]
    drops = ''.join(f'<i style="--z:{z};--x:{x}%;--y:{y}%;--tx:{tx}%;--ty:{ty}%;--i:{i};rotate:{(i * 47) % 60 - 30}deg">{esc(first)}</i>'
                    for i, (z, x, y, tx, ty) in enumerate(spots if face else spots[:4]))
    sent, texts = e.get('scope') == 'sent', e.get('unit') == 'texts'
    big = fmt_int(n)
    if texts:
        line = plural(n, 'text') + (' you sent' if sent else '') + ' had it' + _with_groups(S) + '.'
    else:
        line = plural(n, 'time') + (' you sent it' if sent else ' in your chats') + _with_groups(S) + '.'
    if rest and n >= 2 * rest[0][1]:
        line += '<span> Nothing else came close.</span>'
    ranks = ''.join(f'<li class="r" style="--d:{9 + i}"><span class="em">{esc(x)}</span><b style="font-size:calc(var(--u)*{_fit_line(fmt_compact(k), 10.6, 6)})">{fmt_compact(k)}</b></li>'
                    for i, (x, k) in enumerate(rest))
    if ranks:
        ranks = f'<ol class="r" style="--d:7" start="2">{ranks}</ol>'
    tot, kinds = _pos(e.get('total')), _pos(e.get('distinct'))
    foot = ''
    if tot and kinds and kinds > 1:
        foot = f'<p class="foot r" style="--d:14">{fmt_int(tot)} emoji{" sent" if sent else ""}, {fmt_int(kinds)} different ones.</p>'
    html = (f'<div class="col"><div class="up"><div aria-hidden="true">{drops}</div><h2 class="r">Your go-to emoji</h2>'
            f'<div class="hero{"" if face else " sq"}" role="img" aria-label="{esc(first)}"><span aria-hidden="true">{esc(first)}</span></div></div>'
            f'<div class="low"><p class="cnt{" cm" if "," in big else ""} r" style="--d:4"><b style="--f:{_fit_line(big, 84, 40)}">'
            f'<span class="cu" data-to="{int(n)}">{big}</span></b></p><p class="ln r" style="--d:6">{line}</p>'
            f'{ranks}{foot}</div></div>')
    return _card(html, PINK, INK, COBALT, 8000,
                 f'Your go-to emoji is {first}, ' + (f'in {count(n, "text")}' if texts else count(n, 'time')))


# ---------------------------------------------------------------- phrases

def _lines(text, n):
    """Split text into at most n lines so that the longest line is as short as possible."""
    words = text.split()
    if n <= 1 or len(words) < 2:
        return [' '.join(words)]
    options = [[' '.join(words[:i]), *_lines(' '.join(words[i:]), n - 1)] for i in range(1, len(words))]
    return min(options, key=lambda ls: max(map(_em, ls)))


def _bubble_size(lines, width, biggest):
    """Font size in u for a bubble of these lines, padding included, no wider than width."""
    return round(min(biggest, width / (max(map(_em, lines)) + 1.2)), 2)


def phrases(S):
    items = [(str(p.get('text') or '').strip(), _pos(p.get('n'))) for p in (S.get('phrases') or [])]
    items = sorted((p for p in items if p[0] and p[1]), key=lambda p: -p[1])[:5]
    if not items:
        return None
    skins = [(COBALT, CREAM, CORAL), (INK, LIME, CORAL), (CORAL, INK, INK), (VIOLET, CREAM, SUN), (TEAL, INK, INK)]
    out = ''
    for i, (text, n) in enumerate(items):
        shown = text if len(text) <= 42 else text[:40].rstrip() + '…'
        bg, fg, chip = skins[i]
        # The words are broken into lines here, so the bubble hugs them
        lines = _lines(shown, (2 if len(shown) <= 24 else 3) if i == 0 and len(shown) > 5 else 1 if len(shown) <= 24 else 2)
        size = _bubble_size(lines, 80 if i == 0 else 60, 24 if i == 0 else 10.4 - i * .5)
        chip_ink = INK if chip in (CORAL, SUN) else CREAM
        out += (f'<li class="b{i}" style="--i:{i};--f:{size};--bb:{bg};--bf:{fg};--cb:{chip};--cf:{chip_ink}">'
                f'<span class="hb tl">{"<br>".join(esc(x) for x in lines)}</span><em>×{fmt_int(n)}</em></li>')
    head = 'You kept saying' if len(items) > 1 else 'You kept saying this'
    html = (f'<h2 class="r">{head}</h2><ol>{out}</ol>'
            f'<p class="key r" style="--d:20">×{fmt_int(items[0][1])} = in {count(items[0][1], "text")} you sent{_with_groups(S)}</p>'
            f'<div class="typing" aria-hidden="true"><i></i><i></i><i></i></div>')
    return _card(html, CREAM, INK, COBALT, 9000, f'{head}: {items[0][0]}, in {count(items[0][1], "text")}')


# ---------------------------------------------------------------- persona

def _star(cx, cy, r1, r0, n):
    pts = []
    for i in range(n * 2):
        r = r1 if i % 2 == 0 else r0
        t = math.pi * i / n
        pts.append(f'{cx + r * math.sin(t):.1f},{cy - r * math.cos(t):.1f}')
    return ' '.join(pts)


# Parts of the bubble character. The body is about 184 x 140 at (70, 66).
_EYES = {
    'open': '<g class="blink"><circle cx="134" cy="124" r="19" fill="#FFF3E0"/><circle cx="190" cy="124" r="19" fill="#FFF3E0"/>'
            '<circle cx="138" cy="126" r="9.5"/><circle cx="194" cy="126" r="9.5"/></g>',
    'ahead': '<circle cx="146" cy="126" r="19" fill="#FFF3E0"/><circle cx="202" cy="126" r="19" fill="#FFF3E0"/>'
             '<circle cx="154" cy="127" r="9.5"/><circle cx="210" cy="127" r="9.5"/>',
    'up': '<circle cx="134" cy="124" r="19" fill="#FFF3E0"/><circle cx="190" cy="124" r="19" fill="#FFF3E0"/>'
          '<circle cx="137" cy="115" r="9.5"/><circle cx="193" cy="115" r="9.5"/>',
    'sleepy': '<circle cx="134" cy="126" r="19" fill="#FFF3E0"/><circle cx="190" cy="126" r="19" fill="#FFF3E0"/>'
              '<circle cx="134" cy="132" r="9.5"/><circle cx="190" cy="132" r="9.5"/>'
              '<path d="M113 127a21 21 0 0 1 42 0ZM169 127a21 21 0 0 1 42 0Z" fill="#1B34C9"/>',
    'heart': '<path d="M134 146c-34-22-22-44-8-42 5 1 8 7 8 7s3-6 8-7c14-2 26 20-8 42ZM190 146c-34-22-22-44-8-42 5 1 8 7 8 7s3-6 8-7'
             'c14-2 26 20-8 42Z" fill="#FF9BD2"/>',
    'glasses': '<g class="blink"><circle cx="134" cy="124" r="8.5" fill="#FFF3E0"/><circle cx="190" cy="124" r="8.5" fill="#FFF3E0"/></g>'
               '<g fill="none" stroke="#FFF3E0" stroke-width="7"><circle cx="134" cy="124" r="22"/><circle cx="190" cy="124" r="22"/>'
               '<path d="M156 122q6-6 12 0M112 120 88 114M212 120l24-6"/></g>',
    'happy': '<path class="ln" d="M116 130q18-24 36 0M172 130q18-24 36 0" style="stroke:#FFF3E0"/>',
}
_MOUTH = {
    'smile': '<path class="ln" d="M138 160q24 22 48 0"/>',
    'open': '<path d="M134 156h56q-2 32-28 32t-28-32Z"/><path d="M147 180q15-12 30 0-6 8-15 8t-15-8Z" fill="#FF5A3C"/>',
    'small': '<ellipse cx="162" cy="168" rx="8" ry="9"/>',
}
_LEGS = {
    'stand': '<path class="lb" d="M136 200v52h-18M188 200v52h18"/>',
    'run': '<path class="lb" d="M128 198 98 222 70 206M70 206l-12 14M192 198l30 26-14 30h20"/>',
}
_ARMS = {
    'wave': '<path class="lb" d="M76 150q-28 10-26 44M246 146q34-10 36-54"/>',
    'run': '<path class="lb" d="M78 146q-34 0-42 30M244 158q22 14 40-8"/>',
    'down': '<path class="lb" d="M76 150q-28 10-26 44M246 150q28 10 26 44"/>',
    'hold': '<path class="lb" d="M76 150q-28 10-26 44M244 160q26 14 36-14"/>',
    'up': '<path class="lb" d="M76 144q-38-10-40-66M248 144q38-10 40-66"/>',
}
_BODY = ('<path d="M132 66h60a62 62 0 0 1 62 62v14q0 34-22 50 8 18 30 24-34 6-58-12-6 2-12 2h-60a62 62 0 0 1-62-62v-16'
         'a62 62 0 0 1 62-62Z" fill="#2B4BFF"/>')
_BEHIND = {
    'speed': '<g class="zip" stroke="#0E0E10" stroke-width="9" stroke-linecap="round"><path d="M4 92h44M-14 124h52M8 238h34"/></g>',
    'moon': '<path d="M300 4A42 42 0 1 0 330 62 36 36 0 0 1 300 4Z" fill="#FFF3E0"/>'
            f'<g fill="#FFF3E0"><polygon points="{_star(24, 60, 17, 6, 4)}"/><polygon points="{_star(72, 18, 11, 4, 4)}"/>'
            f'<polygon points="{_star(4, 206, 10, 3.5, 4)}"/></g>',
    'wings': '<g class="flap" stroke="#0E0E10" stroke-width="6" stroke-linejoin="round">'
             '<path d="M96 128C70 10-28 4-18 78c4 28 40 48 114 50Z" fill="#FF5A3C"/><path d="M96 134C20 130-14 160 4 194c18 32 78 20 92-60Z" fill="#FFC21A"/>'
             '<path d="M228 128C254 10 352 4 342 78c-4 28-40 48-114 50Z" fill="#FF5A3C"/><path d="M228 134c76-4 110 26 92 60-18 32-78 20-92-60Z" fill="#FFC21A"/></g>'
             '<path class="ln" d="M140 70Q132 34 108 28M184 70q8-36 32-42"/><circle cx="106" cy="27" r="8"/><circle cx="218" cy="27" r="8"/>',
}
_BEHIND['crowd'] = (
    '<g class="hop"><path d="M20 24h52a34 34 0 0 1 34 34v22a34 34 0 0 1-34 34H34q-12 12-34 14 12-10 10-24-24-8-24-30V58a34 34 0 0 1 34-34Z" fill="#FF5A3C"/>'
    '<circle cx="30" cy="66" r="10" fill="#FFF3E0"/><circle cx="62" cy="66" r="10" fill="#FFF3E0"/><circle cx="33" cy="67" r="5"/><circle cx="65" cy="67" r="5"/></g>'
    '<path d="M258 6h50a34 34 0 0 1 34 34v22q0 22-22 30-2 14 10 24-22-2-34-14h-38a34 34 0 0 1-34-34V40a34 34 0 0 1 34-34Z" fill="#FFC21A"/>'
    '<circle cx="268" cy="46" r="10" fill="#FFF3E0"/><circle cx="300" cy="46" r="10" fill="#FFF3E0"/><circle cx="265" cy="48" r="5"/><circle cx="297" cy="48" r="5"/>')
_FRONT = {
    'bolt': '<path d="M296 84 268 130h17l-9 38 34-50h-18l12-34Z" fill="#FFC21A" stroke="#0E0E10" stroke-width="6" stroke-linejoin="round"/>'
            '<path d="M84 92q78-34 156 0" fill="none" stroke="#FF5A3C" stroke-width="15"/>',
    'cap': '<path d="M92 90Q120 14 196 24q46 8 66 50-38-18-60 8l6 14Q150 70 92 90Z" fill="#FF5A3C"/><circle cx="264" cy="82" r="14" fill="#FFF3E0"/>'
           '<path d="M86 98q70-36 144 2" fill="none" stroke="#FFF3E0" stroke-width="16" stroke-linecap="round"/>',
    'pencil': '<g stroke="#0E0E10" stroke-width="6" stroke-linejoin="round" transform="rotate(14 281 140)"><path d="M266 40h30v112l-15 30-15-30Z" fill="#FFC21A"/>'
              '<path d="M266 40h30v-8a15 15 0 0 0-30 0Z" fill="#FF5A3C"/><path d="M266 152h30"/></g>',
    'one': '<g stroke="#0E0E10" stroke-width="6" stroke-linejoin="round" transform="translate(0 24) rotate(10 284 100)"><path d="M268 60V8a15 15 0 0 1 30 0v44h12a14 14 0 0 1 14 14v40'
           'a16 16 0 0 1-16 16h-38a16 16 0 0 1-16-16V84q-14-6-10-18t24-6Z" fill="#FF5A3C"/><path d="M282 76l8-5v32" fill="none" stroke="#FFF3E0" stroke-width="8" stroke-linecap="round"/></g>',
    'lolly': '<path class="ln" d="M281 150V92"/><circle cx="281" cy="62" r="33" fill="#FFC21A" stroke="#0E0E10" stroke-width="6"/>'
             '<path d="M281 62q8-10 14 0t-12 14-24-14 26-22" fill="none" stroke="#FF5A3C" stroke-width="7" stroke-linecap="round"/>',
    'beret': '<path d="M84 92Q64 44 146 34q98-8 104 40-8 20-54 10-58-10-112 8Z" fill="#FF5A3C"/><path class="ln" d="M160 36l6-16" style="stroke:#FF5A3C"/>'
             '<g transform="rotate(16 280 130)"><path class="ln" d="M280 168V84"/><path d="M270 84h20l2-20q-2-18-12-26-10 8-12 26Z" fill="#FFC21A" stroke="#0E0E10" stroke-width="6" stroke-linejoin="round"/></g>',
    'cal': '<rect x="252" y="112" width="66" height="64" rx="9" fill="#FFF3E0" stroke="#0E0E10" stroke-width="6"/><path d="M252 131h66" stroke="#FF5A3C" stroke-width="15"/>'
           '<path class="ln" d="M269 154l11 11 21-21"/>',
    'barbell': '<path class="ln" d="M-8 64h340"/><g fill="#FFC21A" stroke="#0E0E10" stroke-width="6"><rect x="-6" y="28" width="20" height="72" rx="8"/><rect x="310" y="28" width="20" height="72" rx="8"/></g>'
               '<g fill="#FF5A3C" stroke="#0E0E10" stroke-width="6"><rect x="-22" y="40" width="16" height="48" rx="7"/><rect x="330" y="40" width="16" height="48" rx="7"/></g>',
    'juggle': '<g class="hop" stroke="#0E0E10" stroke-width="6" stroke-linejoin="round"><circle cx="50" cy="26" r="20" fill="#FF5A3C"/>'
              '<rect x="144" y="-8" width="36" height="36" rx="5" fill="#FFC21A" transform="rotate(14 162 10)"/><path d="M276 4l24 40h-48Z" fill="#FFF3E0"/></g>',
    'hand': '<circle cx="283" cy="86" r="13"/>',
}

# persona id: (eyes, mouth, legs, arms, behind, in front)
_LOOKS = {
    'rapid': ('ahead', 'open', 'run', 'run', 'speed', 'bolt'),
    'nightowl': ('sleepy', 'small', 'stand', 'down', 'moon', 'cap'),
    'butterfly': ('open', 'open', 'stand', 'down', 'wings', ''),
    'group': ('happy', 'open', 'stand', 'down', 'crowd', ''),
    'onechat': ('happy', 'open', 'stand', 'hold', '', 'one'),
    'novelist': ('glasses', 'smile', 'stand', 'hold', '', 'pencil'),
    'brief': ('happy', 'smile', 'stand', 'hold', '', 'lolly'),
    'emoji': ('heart', 'open', 'stand', 'hold', '', 'beret'),
    'regular': ('open', 'smile', 'stand', 'hold', '', 'cal'),
    'even': ('open', 'smile', 'stand', 'up', '', 'barbell'),
    'allrounder': ('up', 'open', 'stand', 'up', '', 'juggle'),
}
_DEFAULT_LOOK = ('open', 'smile', 'stand', 'wave', '', 'hand')


def _character(pid):
    eyes, mouth, legs, arms, behind, front = _LOOKS.get(str(pid), _DEFAULT_LOOK)
    return (f'<svg class="who" viewBox="-20 -10 370 290" aria-hidden="true"><g class="bob">{_BEHIND.get(behind, "")}'
            f'{_LEGS[legs]}{_ARMS[arms]}{_BODY}{_EYES[eyes]}{_MOUTH[mouth]}{_FRONT.get(front, "")}</g></svg>')


def persona(S):
    p = S.get('persona') or {}
    title = str(p.get('title') or '').strip()
    if not title:
        return None
    lead, main = ('You’re the', title[4:]) if title.lower().startswith('the ') and len(title) > 4 else ('You’re', title)
    size = _fit(main, 86, 19 if len(main) <= 16 else 15)
    line = f'<p class="line r" style="--d:7">{nb(esc(p["line"]))}</p>' if p.get('line') else ''
    ev = [str(x) for x in (p.get('evidence') or []) if x][:3]
    proof = ''.join(f'<li class="r" style="--d:{9 + 2 * i}">{nb(esc(x))}</li>' for i, x in enumerate(ev))
    proof = f'<ul>{proof}</ul>' if proof else ''
    if p.get('scope'):
        proof += nb(f'<p class="fine r" style="--d:15">Based on {esc(p["scope"])}.</p>')
    html = (f'<div class="col"><div class="art"><svg class="burst" viewBox="0 0 200 200" aria-hidden="true"><polygon points="{_star(100, 100, 100, 82, 22)}"/></svg>'
            f'<div class="fig">{_character(p.get("id"))}</div></div>'
            f'<div class="low"><h2 class="r" style="--d:4" aria-label="{esc(title)}"><i>{lead}</i>'
            f'<b style="font-size:calc(var(--u)*{size})">{esc(main)}</b></h2>{line}{proof}</div></div>')
    # bare: the starburst reaches up behind the header, where a fade would smudge it
    return {**_card(html, LIME, INK, PINK, 8500, f'Your texting type: {title}'), 'bare': True}


CARDS = {'total': total, 'split': split, 'groups': groups, 'busiest': busiest, 'clock': clock,
         'reply': reply, 'emoji': emoji, 'phrases': phrases, 'persona': persona}


# ---------------------------------------------------------------- style
# ALL, TORN and TAIL are filled in below. Entrance keyframes only have a start, so the end is the plain style.

_ALL = ':is(' + ','.join(f'#c-{k}' for k in CARDS) + ')'

CSS = r"""
/* --u is worked out again inside every container; --hu keeps the size it has on the card, for boxes that are containers themselves */
@property --hu{syntax:"<length>";inherits:true;initial-value:0px}
ALL{container-name:habit;--u:min(1cqw,.6cqh);--hu:var(--u);--body:clamp(15px,4.3cqw,25px);--top:64px;--px:6cqw;line-height:1.3}
ALL>*{font-size:var(--body);font-weight:500}
ALL .hd p{font-weight:600}
ALL :is(h2,b){font-family:var(--display,-apple-system,BlinkMacSystemFont,"Helvetica Neue",Arial,sans-serif);font-weight:900;letter-spacing:-.045em}
ALL p b{letter-spacing:-.03em}
ALL h2{line-height:.92;text-wrap:balance}
ALL :is(p,li,h2,b){overflow-wrap:anywhere}
ALL p{text-wrap:balance}
ALL :is(ol,ul){list-style:none;padding:0}
ALL .tl{border-bottom-right-radius:calc(var(--t)*.3)!important}
ALL .tl::after{content:"";position:absolute;right:calc(var(--t)*-.42);bottom:0;width:var(--t);height:var(--t);background:inherit;clip-path:TAIL}
ALL .sr{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%);white-space:nowrap}
@keyframes h-pop{from{opacity:0;scale:.2}60%{opacity:1;scale:1.07}}
@keyframes h-up{from{translate:0 110%}}
@keyframes h-fade{from{opacity:0}}
@keyframes h-bob{50%{translate:0 -2.5%}}
@keyframes h-turn{to{rotate:360deg}}

/* total */
#c-total .top{position:absolute;left:4cqw;right:0;top:var(--top)}
#c-total .kick{font-weight:700;padding-left:1cqw;line-height:1.2}
#c-total h2{--s:.9;--fs:calc(var(--u)*44.5);margin-top:calc(var(--u)*4)}
#c-total h2.g1{--fs:calc(var(--u)*48)}
#c-total h2.g3{--s:.6}
#c-total h2.g4{--s:.48}
#c-total h2.g1.w{--s:1.25}
@container (max-aspect-ratio:52/100){#c-total h2{--s:1.5}#c-total h2.g1{--s:1.6}#c-total h2.g3{--s:1.04}#c-total h2.g4{--s:.8}#c-total h2.g1.w{--s:2.1}}
#c-total .row{display:flex;height:calc(var(--fs)*.775*var(--s));font-size:var(--fs);transform:scaleY(var(--s));transform-origin:0 0;letter-spacing:0;line-height:.8}
#c-total .w4{--s4:calc(var(--s)*1.435);--f4:calc(var(--u)*31);height:calc(var(--f4)*.775*var(--s4));font-size:var(--f4);transform:scaleY(var(--s4))} /* four digits, as tall as a line of three */
#c-total .w4 .com{height:.2em}
#c-total .dg{position:relative;width:.632em;height:.8em;clip-path:inset(-.03em -.05em);flex:none}
#c-total .st{position:absolute;left:0;right:0;bottom:-.1em}
#c-total .st i{display:block;height:1em;padding:.1em 0;font-style:normal;text-align:center;font-variant-numeric:tabular-nums}
#c-total.is-active .st{animation:h-roll calc(1.1s + var(--c)*.17s) cubic-bezier(.12,.75,.2,1) .15s both}
@keyframes h-roll{from{translate:0 calc(var(--k)*1em)}}
#c-total .com{width:.185em;height:.27em;margin:.575em 0 0 .02em;fill:var(--accent);overflow:visible}
#c-total.is-active .com{animation:h-pop .5s 1.9s both;transform-origin:50% 0}
#c-total .pace{padding-left:1cqw;margin-top:calc(var(--u)*1.6);font-weight:700;font-size:calc(var(--body)*1.12);line-height:1.2}
#c-total .msgs{display:block;font-size:calc(var(--u)*20.2);line-height:1;letter-spacing:-.05em;margin-top:calc(var(--u)*1)}
/* one bar along the bottom edge: one-on-one and groups, side by side and to scale */
#c-total .mix{position:absolute;left:0;right:0;bottom:0;height:calc(var(--u)*34);display:flex}
@container (max-aspect-ratio:52/100){#c-total .mix{height:calc(var(--u)*41)}}
#c-total .mix.slim{height:calc(var(--u)*27)}
#c-total .mx{position:relative;flex:0 1 calc(1%*var(--w,100));display:flex;align-items:center;padding:0 calc(var(--u)*4) 0 calc(var(--u)*5)}
#c-total .sl{padding:0 calc(var(--u)*1.4) 0 calc(var(--u)*3.6)}
#c-total .one{background:var(--ink);color:var(--bg)}
#c-total .grp{background:var(--accent);color:#FFF3E0}
#c-total .all{flex-basis:100%;background:var(--ink);color:var(--bg)}
#c-total .mx b{display:block;font-size:calc(var(--u)*var(--f));line-height:.9;white-space:nowrap}
#c-total .mx span{display:block;font-weight:700;margin-top:.35em;line-height:1.05;white-space:nowrap}
#c-total .out{padding:0;flex-shrink:0;min-width:3px}
#c-total .out p{position:absolute;bottom:calc(100% + var(--u)*3);color:var(--ink)}
#c-total .grp.out p{right:calc(var(--u)*5);text-align:right}
#c-total .one.out p{left:calc(var(--u)*5)}
#c-total.is-active .mx{animation:h-up .7s cubic-bezier(.2,1.1,.3,1) 2.2s both}
#c-total.is-active .grp{animation-delay:2.45s}

/* split */
#c-split .hd{position:absolute;left:var(--px);right:var(--px);top:var(--top)}
#c-split h2{font-size:calc(var(--u)*10)}
#c-split .hd p{margin-top:.35em}
#c-split .balls{--D:calc(var(--u)*71);position:absolute;left:0;right:0;top:calc(var(--top) + var(--u)*28.5);height:calc(var(--u)*83)}
@container (max-aspect-ratio:52/100){#c-split .balls{--D:calc(var(--u)*90);height:calc(var(--u)*123);top:calc(var(--top) + var(--u)*28)}}
#c-split .ball{position:absolute;width:calc(var(--D)*var(--d));height:calc(var(--D)*var(--d));display:grid;place-items:center;text-align:center}
#c-split .ball svg{position:absolute;inset:0;overflow:visible}
#c-split .ball p{position:relative;line-height:1.1;font-weight:700}
#c-split .ball b{display:block;font-size:calc(var(--D)*var(--d)*.84*var(--f));line-height:1.02;margin-bottom:.09em}
#c-split .them{left:4cqw;top:0;color:#0E0E10}
#c-split .them svg{fill:#FFF3E0}
#c-split .you{right:4cqw;bottom:0;color:#0E0E10}
#c-split .you svg{fill:var(--accent)}
#c-split .tiny p{position:absolute;color:#FFF3E0;white-space:nowrap}
#c-split .tiny b{font-size:calc(var(--u)*8)}
#c-split .tiny.them{top:calc(var(--u)*4)}
#c-split .tiny.them p{left:calc(100% + var(--u)*3)}
#c-split .tiny.you p{right:calc(100% + var(--u)*3)}
#c-split.is-active .them{animation:h-pop .7s cubic-bezier(.3,1.3,.5,1) .25s both;transform-origin:10% 0} /* grows downward, so the overshoot stays off the words above */
#c-split.is-active .you{animation:h-pop .7s cubic-bezier(.3,1.3,.5,1) .6s both;transform-origin:90% 95%}
#c-split.is-active .ball svg{animation:h-bob 5s ease-in-out 1.4s infinite}
#c-split .shelf{position:absolute;left:0;right:0;bottom:0;padding:0 var(--px)}
#c-split .shelf>:last-child:not(.books){padding-bottom:calc(var(--u)*7)}
#c-split .wd b{font-size:calc(var(--u)*9)}
#c-split .wd{font-weight:700;line-height:1}
#c-split .nov{margin-top:.3em}
#c-split .books{display:flex;align-items:flex-end;gap:1px;height:calc(var(--u)*15);margin:calc(var(--u)*2.5) calc(var(--px)*-1) 0;padding:0 var(--px)}
@container (max-aspect-ratio:52/100){#c-split .books{height:calc(var(--u)*21)}}
#c-split .books i{position:relative;flex:0 0 calc(88cqw/var(--n) - 1px);height:var(--h);border-radius:2px 2px 0 0;overflow:hidden;box-shadow:inset 0 0 0 2px var(--b)}
#c-split .books i::after{content:"";position:absolute;left:18%;right:18%;top:22%;height:max(2px,calc(var(--u)*.9));background:#0E0E10}
#c-split .books i:nth-child(3n)::after{top:auto;bottom:18%}
#c-split .books u{position:absolute;left:0;right:0;bottom:0;height:var(--p);background:var(--b)}
#c-split.is-active .books i{animation:h-up .5s cubic-bezier(.2,1.3,.4,1) calc(1.9s + var(--i)*.09s) both}

/* groups */
#c-groups .col{position:absolute;left:0;right:0;top:var(--top);bottom:calc(var(--u)*6);display:flex;flex-direction:column}
#c-groups .hd{padding:0 var(--px)}
#c-groups h2{font-size:calc(var(--u)*15.4);letter-spacing:-.055em;line-height:.9;white-space:nowrap}
#c-groups h2 .n{color:var(--accent)}
#c-groups .hd p{margin-top:.6em;font-weight:600;line-height:1.2}
#c-groups .list{flex:1;min-height:0;container-type:size;margin:calc(var(--u)*5) 0}
#c-groups ol{--sum:var(--all);--gap:calc(var(--hu)*2.4);--D:min(var(--most,34cqw),calc((100cqh - var(--gap)*(var(--n) - 1))/var(--sum)));height:100%;display:flex;flex-direction:column;justify-content:center;gap:var(--gap);padding:0 var(--px)}
@container (max-height:270px){#c-groups ol.n5{--sum:var(--four);--n:4!important}#c-groups .n5 li:nth-child(5){display:none}} /* four that can be read beat five that cannot */
#c-groups li{display:flex;align-items:center;gap:calc(var(--hu)*3.6);min-height:0}
#c-groups .pic{flex:0 0 var(--D);display:grid;place-items:center}
#c-groups .pic .av{width:calc(var(--D)*var(--r))}
#c-groups .tx{min-width:0;flex:1}
#c-groups .nm{text-wrap:balance;display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:2;overflow:hidden;font-size:clamp(max(16px,var(--body)),calc(var(--D)*var(--r)*.29),calc(var(--hu)*var(--f)));line-height:1.02;letter-spacing:-.035em;padding-bottom:.08em}
#c-groups .tx p{display:flex;flex-wrap:wrap;column-gap:.7em;line-height:1.15;margin-top:.15em}
#c-groups .tx p span{white-space:nowrap}
#c-groups .tx p span+span{font-weight:500}
#c-groups :is(.n2,.n3){--most:40cqw}
#c-groups ol.n1{--D:min(74cqw,calc(100cqh - var(--hu)*26))}
#c-groups .n1 li{flex-direction:column;align-items:flex-start}
#c-groups .n1 :is(.pic,.tx){flex:none}
#c-groups .n1 .nm{font-size:calc(var(--hu)*var(--f))}
#c-groups .loud{--av:calc(var(--u)*16);display:flex;align-items:flex-end;gap:calc(var(--u)*4.2);padding:0 var(--px)}
#c-groups .say{--t:calc(var(--u)*7);position:relative;background:#FF9BD2;color:#0E0E10;border-radius:calc(var(--u)*6) calc(var(--u)*6) calc(var(--u)*6) calc(var(--t)*.3);padding:calc(var(--u)*2.8) calc(var(--u)*4.6) calc(var(--u)*3.2);line-height:1.15;font-weight:600}
#c-groups .say b{display:block;line-height:1}
#c-groups .say::after{content:"";position:absolute;left:calc(var(--t)*-.42);bottom:0;width:var(--t);height:var(--t);background:inherit;clip-path:TAIL;scale:-1 1}
#c-groups.is-active .pic .av{animation:h-pop .6s cubic-bezier(.3,1.3,.5,1) calc(.5s + var(--i)*.16s) both}
#c-groups.is-active .tx{animation:h-fade .4s calc(.75s + var(--i)*.16s) both}
#c-groups.is-active .loud{animation:h-pop .6s cubic-bezier(.3,1.3,.5,1) 1.9s both;transform-origin:0 100%}

/* busiest */
#c-busiest h2{position:absolute;left:var(--px);right:var(--px);top:var(--top);font-size:calc(var(--u)*11)}
#c-busiest .cal{--ph:calc(var(--u)*82);position:absolute;left:calc(50cqw - var(--u)*42);top:calc(var(--top) + var(--u)*18);width:calc(var(--u)*78);height:var(--ph)}
@container (max-aspect-ratio:52/100){#c-busiest .cal{--ph:calc(var(--u)*128)}}
#c-busiest .page{position:absolute;inset:0;background:#FFF3E0;color:#0E0E10;rotate:-4deg;display:flex;flex-direction:column;overflow:hidden;clip-path:TORN}
#c-busiest .back{background:#FF9BD2;rotate:3deg}
#c-busiest .mon{display:flex;justify-content:space-between;background:var(--accent);padding:calc(var(--u)*5.4) calc(var(--u)*5) calc(var(--u)*2.4);font-weight:800;font-size:calc(var(--u)*7);line-height:1;letter-spacing:-.02em}
#c-busiest .day{flex:1;display:grid;place-items:center;min-height:0;padding-bottom:calc(var(--u)*8)} /* the count sticker sits at the bottom */
#c-busiest .day b{font-size:calc(var(--u)*56);line-height:.74;letter-spacing:-.06em;transform:scaleY(1.22)}
@container (max-aspect-ratio:52/100){#c-busiest .day b{transform:scaleY(1.95)}}
@container (min-aspect-ratio:52/100){#c-busiest .day b{transform:scaleY(1.05)}}
#c-busiest .wk{padding:0 calc(var(--u)*5) calc(var(--u)*4);font-weight:800;line-height:1;letter-spacing:-.02em}
#c-busiest .old{opacity:0}
#c-busiest.is-active .old{animation:h-tear 1.15s cubic-bezier(.5,0,.8,.5) .55s both}
@keyframes h-tear{0%{opacity:1;translate:0 0;rotate:-4deg}25%{opacity:1;translate:-2% 3%;rotate:-9deg}99%{opacity:1}100%{opacity:0;translate:-60% 190%;rotate:-58deg}}
#c-busiest .stick{--t:calc(var(--u)*9);position:absolute;right:calc(var(--u)*-9);bottom:calc(var(--u)*-6);background:#FFC21A;color:#0E0E10;border-radius:calc(var(--u)*8);padding:calc(var(--u)*3.6) calc(var(--u)*6);rotate:5deg;font-weight:800;line-height:1.05}
#c-busiest .stick b{display:block;line-height:.9;margin-bottom:calc(var(--u)*1.6)}
#c-busiest.is-active .stick{animation:h-pop .6s cubic-bezier(.3,1.4,.5,1) 1.5s both;transform-origin:100% 100%}
#c-busiest .facts{position:absolute;left:var(--px);right:var(--px);bottom:calc(var(--u)*6)}
#c-busiest .x b{font-size:calc(var(--u)*15);color:var(--accent);line-height:.9}
#c-busiest .x{font-weight:700}
#c-busiest .w{--av:calc(var(--u)*14);display:flex;align-items:center;gap:calc(var(--u)*3);margin-top:.5em;line-height:1.05;font-weight:600}
#c-busiest .w p{display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:2;overflow:hidden;padding-bottom:.1em}
#c-busiest .p{margin-top:.6em}

/* clock */
#c-clock .hd{position:absolute;left:var(--px);right:var(--px);top:var(--top)}
#c-clock h2{font-size:calc(var(--u)*10.6)}
#c-clock .hd p{margin-top:.35em}
#c-clock .dial{--w:min(calc(var(--u)*82),calc(100cqh - var(--top) - var(--u)*83));position:absolute;left:50%;top:calc(var(--top) + var(--u)*25.5);width:var(--w);height:var(--w);margin-left:calc(var(--w)/-2)}
@container (max-aspect-ratio:52/100){#c-clock h2{font-size:calc(var(--u)*13.6)}#c-clock .dial{--w:calc(var(--u)*82);top:calc(var(--top) + var(--u)*30)}}
#c-clock .dial svg{width:100%;height:100%;overflow:visible}
#c-clock .dial span{position:absolute;font-weight:700;line-height:1;white-space:nowrap}
#c-clock .t0{left:50%;bottom:calc(100% + var(--u)*1.6);translate:-50% 0}
#c-clock .t12{left:50%;top:calc(100% + var(--u)*1.6);translate:-50% 0}
#c-clock .t6{top:50%;left:calc(100% + var(--u)*1.4);writing-mode:vertical-rl;translate:0 -50%}
#c-clock .t18{top:50%;right:calc(100% + var(--u)*1.4);writing-mode:vertical-rl;rotate:180deg;translate:0 -50%}
#c-clock .tr{fill:#5A1CE6}
#c-clock .dy{fill:#FFF3E0}
#c-clock .nt{fill:#FF9BD2}
#c-clock .pk{fill:var(--accent)}
#c-clock .face{fill:#0E0E10}
#c-clock .hand{fill:var(--accent);transform-origin:100px 100px;rotate:var(--a)}
#c-clock .pin{fill:var(--accent)}
#c-clock .hr{transform-origin:100px 100px}
#c-clock.is-active .hr{animation:h-grow .5s cubic-bezier(.2,1.2,.4,1) calc(.3s + var(--i)*.055s) both}
@keyframes h-grow{from{scale:.3}}
#c-clock.is-active .hand{animation:h-sweep 1.9s cubic-bezier(.4,.1,.2,1) .3s both}
@keyframes h-sweep{from{rotate:0deg}to{rotate:calc(360deg + var(--a))}}
#c-clock .peak{position:absolute;left:var(--px);right:var(--px);bottom:calc(var(--u)*25);display:flex;align-items:flex-end;gap:calc(var(--u)*4)}
#c-clock .at{color:var(--accent);display:flex;align-items:flex-end;line-height:.74;flex:none}
#c-clock .at b{font-size:calc(var(--u)*26)}
#c-clock .at i{font-style:normal;font-weight:900;font-size:calc(var(--u)*8);line-height:.76;margin-left:.12em}
#c-clock .why{line-height:1.2;font-weight:600}
#c-clock .why span{display:none}
@container (max-aspect-ratio:52/100){#c-clock .peak{display:block;bottom:calc(var(--u)*27)}#c-clock .at b{font-size:calc(var(--u)*41)}#c-clock .at i{font-size:calc(var(--u)*14)}#c-clock .why{margin-top:calc(var(--u)*4.5)}#c-clock .why span{display:inline}}
#c-clock .peak.solo{bottom:calc(var(--u)*8)}
#c-clock .late{position:absolute;left:0;right:0;bottom:0;background:#FF9BD2;color:#0E0E10;display:flex;align-items:center;gap:calc(var(--u)*3.4);padding:calc(var(--u)*3) var(--px) calc(var(--u)*4)}
#c-clock .late svg{width:calc(var(--u)*11);flex:none}
#c-clock .late b{font-size:calc(var(--u)*9);line-height:.9}
#c-clock .late p{line-height:1.15;font-weight:600}

/* reply */
#c-reply .col{position:absolute;left:0;right:0;top:var(--top);bottom:calc(var(--u)*6);display:flex;flex-direction:column}
#c-reply :is(.hd,.notes){padding:0 var(--px)}
#c-reply .kick{font-weight:700}
#c-reply h2{font-size:calc(var(--u)*16);margin-top:.18em;letter-spacing:-.055em}
#c-reply h2{position:relative}
#c-reply h2 span{display:block}
#c-reply .ask{position:absolute;left:0;right:0;top:0;opacity:0}
#c-reply.is-active .ask{animation:h-ask 2.5s ease-in .1s both}
@keyframes h-ask{0%{opacity:0;translate:0 26px}18%,90%{opacity:1;translate:0 0}100%{opacity:0;translate:0 -20px}}
#c-reply.is-active .ans{animation:h-pop .5s cubic-bezier(.3,1.4,.5,1) 2.6s both;transform-origin:0 50%}
/* the bars take whatever height the words leave */
#c-reply .lanes{flex:1;min-height:0;max-height:calc(var(--u)*124);margin:calc(var(--u)*6) 0 calc(var(--u)*6.5);display:grid;grid-template-rows:1fr 1fr;gap:calc(var(--u)*3.4)}
@container (max-aspect-ratio:52/100){#c-reply .lanes{gap:calc(var(--u)*5)}}
#c-reply .lane{--len:calc(88cqw*var(--w));position:relative;min-height:0;color:#0E0E10}
@container (max-aspect-ratio:52/100){#c-reply .bar{--t:calc(var(--u)*18);border-radius:0 calc(var(--u)*17) calc(var(--u)*17) 0}}
#c-reply .bar{--t:calc(var(--u)*15);position:absolute;left:0;top:0;bottom:0;width:var(--len);background:var(--b);border-radius:0 calc(var(--u)*13) calc(var(--u)*13) 0}
#c-reply .you{--b:#0E0E10;color:#FFF3E0}
#c-reply .them{--b:#FFF3E0}
#c-reply .tx{position:absolute;inset:0 auto 0 var(--px);display:flex;flex-direction:column;justify-content:center}
#c-reply .out .tx{left:calc(var(--len) + var(--u)*9);color:#0E0E10}
#c-reply .who{font-weight:800;line-height:1;font-size:calc(var(--body)*1.15)}
#c-reply .t{display:flex;align-items:baseline;gap:.25em;line-height:.86;margin-top:calc(var(--u)*1)}
#c-reply .t b{font-size:calc(var(--u)*var(--f)*.9)}
@container (max-aspect-ratio:52/100){#c-reply .t b{font-size:calc(var(--u)*var(--f))}}
#c-reply .t i{font-style:normal;font-weight:800;font-size:calc(var(--u)*6.4);letter-spacing:-.03em}
#c-reply .flag{position:absolute;left:calc(var(--len) - var(--u)*7);top:calc(var(--u)*-3);background:#FFC21A;color:#0E0E10;font-style:normal;font-weight:900;font-size:calc(var(--u)*6.4);letter-spacing:-.03em;line-height:1;padding:.42em .6em;border-radius:1em;rotate:7deg;white-space:nowrap}
#c-reply.is-active .bar{animation:h-run calc(var(--w)*2s) linear .7s both}
@keyframes h-run{from{translate:calc(-100% - var(--t)*.6) 0}} /* the tail hides as well */
#c-reply.is-active .tx{animation:h-fade .3s calc(.7s + var(--w)*1.8s) both}
#c-reply.is-active .flag{animation:h-pop .5s cubic-bezier(.3,1.5,.5,1) calc(.8s + var(--w)*2s) both}
#c-reply .who .flag{position:static;display:inline-block;margin-left:.6em;vertical-align:middle}
#c-reply .notes{margin-top:auto}
#c-reply .quick{--av:calc(var(--u)*16);display:flex;align-items:center;gap:calc(var(--u)*3.4);font-size:calc(var(--body)*1.18);line-height:1.15;font-weight:600}
#c-reply .lg{font-size:var(--body)}
#c-reply .lg p{text-wrap:wrap}
#c-reply .fine{margin-top:.7em;line-height:1.25}

/* emoji */
#c-emoji .col{position:absolute;left:0;right:0;top:var(--top);bottom:calc(var(--u)*6);display:flex;flex-direction:column;gap:calc(var(--u)*3)}
#c-emoji .up{flex:1;min-height:0;position:relative;container-type:size}
#c-emoji .up i{position:absolute;left:var(--x);top:var(--y);font-style:normal;line-height:1;font-size:calc(var(--hu)*var(--z))}
@container habit (max-aspect-ratio:52/100){#c-emoji .low b{--big:40}#c-emoji .up{--hang:32}#c-emoji .up i{left:var(--tx);top:var(--ty)}}
#c-emoji.is-active .up i{animation:h-rain .8s cubic-bezier(.3,1.25,.5,1) calc(.9s + var(--i)*.17s) both,h-float 3.6s ease-in-out calc(2s + var(--i)*.3s) infinite}
@keyframes h-rain{from{translate:0 calc(-110cqh - 110px)}}
@keyframes h-float{50%{translate:0 14%}}
#c-emoji h2{position:absolute;z-index:1;left:var(--px);top:0;width:calc(var(--hu)*36);font-size:calc(var(--hu)*12.6)}
/* as big as the space under the heading allows */
#c-emoji .hero{position:absolute;right:2cqw;bottom:0;font-size:min(calc(100cqh - var(--hu)*var(--hang,22)),90cqw);line-height:1}
#c-emoji .sq span{font-size:.82em;translate:-6% -4%}
#c-emoji .hero span{display:block;rotate:12deg;filter:blur(calc(var(--hu)*.2)); /* emoji are small bitmaps: this hides the stair steps */
  clip-path:polygon(-30% -30%,130% -30%,130% 130%,5% 130%,5% 104%,-5% 90%,-30% 90%)} /* and this a stray dot in the corner of Apple's */
#c-emoji.is-active .hero{animation:h-drop .9s cubic-bezier(.25,1.3,.4,1) .15s both}
@keyframes h-drop{from{translate:20% -130%;rotate:60deg}}
#c-emoji.is-active .hero span{animation:h-nod 3.4s ease-in-out 1.1s infinite}
@keyframes h-nod{50%{rotate:2deg;translate:-2% 2%}}
#c-emoji .low{padding:0 var(--px)}
#c-emoji .cnt b{font-size:calc(var(--u)*min(var(--f),var(--big,31)));line-height:.76;letter-spacing:-.07em;display:block}
#c-emoji .cm{padding-bottom:calc(var(--u)*3)} /* room for the comma */
#c-emoji .ln{font-weight:700;margin-top:.75em;line-height:1.15}
#c-emoji .ln span{display:none}
@container (max-aspect-ratio:52/100){#c-emoji .ln span{display:block}}
#c-emoji ol{display:flex;margin-top:calc(var(--u)*4);background:var(--ink);color:var(--bg);border-radius:calc(var(--u)*7);padding:calc(var(--u)*3) calc(var(--u)*2)}
#c-emoji li{flex:1;min-width:0;display:flex;align-items:center;justify-content:center;gap:calc(var(--u)*1.4)}
#c-emoji .em{font-size:calc(var(--u)*7.8);line-height:1}
#c-emoji li b{letter-spacing:-.03em;white-space:nowrap}
#c-emoji .foot{margin-top:calc(var(--u)*3)}

/* phrases */
#c-phrases ol{--k:.95;position:absolute;right:calc(var(--px) + var(--u)*1.5);left:4cqw;top:calc(var(--top) + var(--u)*16);bottom:calc(var(--u)*17);display:flex;flex-direction:column;align-items:flex-end;justify-content:space-evenly}
@container (max-aspect-ratio:52/100){#c-phrases ol{--k:1.28}}
#c-phrases h2{position:absolute;left:var(--px);top:var(--top);font-size:calc(var(--u)*11)}
#c-phrases li{position:relative}
#c-phrases .hb{--t:.82em;display:block;position:relative;background:var(--bb);color:var(--bf);font-weight:800;letter-spacing:-.035em;font-size:calc(var(--u)*var(--f)*var(--k));line-height:.98;border-radius:min(.92em,calc(var(--u)*9));padding:.36em .58em .46em;white-space:nowrap}
#c-phrases .b0{--ff:min(var(--f),17.5)}
@container (max-aspect-ratio:52/100){#c-phrases .b0{--ff:min(var(--f),21.5)}}
#c-phrases .b0 .hb{--t:.62em;font-size:calc(var(--u)*var(--ff))}
#c-phrases li em{position:absolute;right:calc(100% - var(--u)*min(3.4,var(--f)*.36));white-space:nowrap;top:calc(var(--u)*-2.4);background:var(--cb);color:var(--cf);font-style:normal;font-weight:900;font-size:max(15px,calc(var(--u)*5));line-height:1;letter-spacing:-.02em;padding:.42em .55em;border-radius:1em;box-shadow:0 0 0 calc(var(--u)*.8) var(--bg)}
#c-phrases .b0 em{right:auto;top:auto;left:calc(var(--u)*-6);bottom:calc(100% - var(--u)*(var(--ff)*.36 - .5));font-size:calc(var(--u)*7.4)}
#c-phrases.is-active li{animation:h-pop .5s cubic-bezier(.3,1.4,.5,1) calc(.5s + var(--i)*.62s) both;transform-origin:100% 100%}
#c-phrases.is-active .b0{transform-origin:100% 0} /* grows downward, away from the heading */
#c-phrases .key{position:absolute;left:var(--px);bottom:calc(var(--u)*6);width:58cqw;line-height:1.2}
#c-phrases .typing{position:absolute;right:calc(var(--px) + var(--u)*1.5);bottom:calc(var(--u)*6);background:#0E0E1022;border-radius:calc(var(--u)*6);padding:calc(var(--u)*3.4) calc(var(--u)*4.4);display:flex;gap:calc(var(--u)*1.7)}
#c-phrases .typing i{width:calc(var(--u)*2.6);height:calc(var(--u)*2.6);border-radius:50%;background:var(--ink)}
#c-phrases.is-active .typing{animation:h-fade .4s 3.8s both}
#c-phrases.is-active .typing i{animation:h-dot 1.1s ease-in-out infinite}
#c-phrases.is-active .typing i:nth-child(2){animation-delay:.16s}
#c-phrases.is-active .typing i:nth-child(3){animation-delay:.32s}
@keyframes h-dot{40%{translate:0 -60%}70%{translate:0 0}}

/* persona */
#c-persona .col{position:absolute;left:0;right:0;top:48px;bottom:calc(var(--u)*6);display:flex;flex-direction:column;gap:calc(var(--u)*2)}
#c-persona .art{flex:1;min-height:0;container-type:size;display:grid;place-items:center}
#c-persona .burst{grid-area:1/1;width:min(100cqh,98cqw);fill:var(--accent)}
#c-persona.is-active .burst{animation:h-turn 60s linear infinite}
#c-persona .fig{grid-area:1/1}
#c-persona .who{display:block;width:min(80cqh,78cqw);overflow:visible;fill:#0E0E10}
#c-persona :is(.lb,.ln){fill:none;stroke:#0E0E10;stroke-width:12;stroke-linecap:round;stroke-linejoin:round}
#c-persona .ln{stroke-width:8}
#c-persona.is-active .fig{animation:h-pop .8s cubic-bezier(.3,1.4,.5,1) .15s both;transform-origin:50% 90%}
#c-persona.is-active .bob{animation:h-hop 1.5s ease-in-out .9s infinite;transform-origin:162px 256px}
@keyframes h-hop{50%{translate:0 -7px;rotate:1.5deg}}
#c-persona .blink{transform-origin:162px 124px}
#c-persona.is-active .blink{animation:h-blink 4s linear 1.4s infinite}
@keyframes h-blink{0%,94%,100%{scale:1 1}97%{scale:1 .08}}
#c-persona.is-active .hop{animation:h-hop 2.2s ease-in-out infinite reverse}
#c-persona.is-active .zip{animation:h-zip .7s linear infinite}
@keyframes h-zip{from{translate:16px 0;opacity:0}50%{opacity:1}to{translate:-26px 0;opacity:0}}
#c-persona .flap{transform-origin:162px 130px}
#c-persona.is-active .flap{animation:h-flap .9s ease-in-out infinite}
@keyframes h-flap{50%{scale:.72 1}}
#c-persona .low{padding:0 var(--px)}
#c-persona h2{letter-spacing:-.055em}
#c-persona h2 i{display:block;font-style:normal;font-weight:900;font-size:calc(var(--u)*8);line-height:1.1;letter-spacing:-.04em}
#c-persona h2 b{display:block;line-height:.84;letter-spacing:-.06em}
#c-persona .line{margin-top:.7em;font-weight:700;font-size:calc(var(--body)*1.1);line-height:1.2}
#c-persona .fine{margin-top:.8em;line-height:1.2}
#c-persona ul{display:flex;flex-wrap:wrap;gap:calc(var(--u)*1.6);margin-top:.7em}
@container (min-aspect-ratio:52/100){#c-persona li:nth-child(3){display:none}}
#c-persona li{background:var(--ink);color:var(--bg);font-weight:700;font-size:max(15px,.93em);line-height:1.1;padding:.45em .75em;border-radius:1.1em 1.1em 1.1em .25em}
""".replace('ALL', _ALL).replace('TORN', _torn()).replace('TAIL', _tail())

JS = ''
