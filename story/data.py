"""Data for the click-through story: turns the report's inputs into one plain, JSON-ready dict.

build_story_data(report_kwargs, df=None, df_all=None) -> S

- report_kwargs: the keyword arguments of report.generate_report. Headline numbers come from its
  `stats` dict whenever they are there, so the story and the long report always agree.
- df:     message rows in the report's scope (one year, or everything).
- df_all: message rows of every year (only the newcomer card needs it in year mode).

Each key is built on its own: if one fails it becomes None (the card is skipped) and a warning is
printed. Names in S are display-ready but NOT html-escaped.
"""
import datetime as _dt
import hashlib
import json
import math
import re

import numpy as np
import pandas as pd

from config import MIN_RESPONSES_FOR_RESPONSE_STATS
from report import mask_name
from .words import count

WORDS_PER_NOVEL = 80_000
WAKING_MINUTES = 16 * 60
MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
WEEKDAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']

# Newcomer: at most this many messages in the comparable part of last year (and at most 2% of this
# year's count), at least this many now, and still texting recently.
NEWCOMER_MAX_BEFORE = 20
NEWCOMER_MIN_NOW = 300
NEWCOMER_RECENT_DAYS = 45


# ---------------------------------------------------------------- small helpers

def _round(x):
    """Round half up, so 'within N seconds' stays true at .5"""
    return int(math.floor(float(x) + 0.5))


def _date(v):
    if v is None:
        return None
    try:
        ts = pd.Timestamp(v)
    except (TypeError, ValueError):
        return None
    return None if pd.isna(ts) else ts.date()


def _iso(v):
    d = _date(v)
    return d.isoformat() if d else None


def _md(d):
    return f"{MONTHS[d.month - 1]} {d.day}" if d else None


def _plain(v):
    """numpy / pandas scalars, NaN and dates -> plain JSON values."""
    if isinstance(v, dict):
        return {str(k): _plain(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_plain(x) for x in v]
    if isinstance(v, np.generic):
        v = v.item()
    if v is None or isinstance(v, (bool, int, str)):
        return v
    if isinstance(v, float):
        return v if math.isfinite(v) else None
    if isinstance(v, (pd.Timestamp, _dt.date, _dt.datetime)):
        return _iso(v)
    return None if v is pd.NaT or v is pd.NA else str(v)


def _hash(*parts):
    return hashlib.md5('|'.join(map(str, parts)).encode('utf-8')).hexdigest()


def _usable(d):
    return isinstance(d, pd.DataFrame) and not d.empty


def _prep(d):
    """Slim working copy with the columns used here; date parts are filled in if missing."""
    if not _usable(d) or not {'contact_name', 'datetime', 'is_from_me'} <= set(d.columns):
        return None
    d = d[d['contact_name'].notna() & d['datetime'].notna()]
    if d.empty:
        return None
    when = d['datetime']
    if not pd.api.types.is_datetime64_any_dtype(when):
        when = pd.to_datetime(when)
    local = when.dt.tz_localize(None) if when.dt.tz is not None else when
    out = pd.DataFrame({
        'contact_name': d['contact_name'].astype(str),
        'is_from_me': d['is_from_me'].astype(int),
        'datetime': when,
        'day': local.dt.normalize(),
        'year': local.dt.year,
        'month': local.dt.month,
        'hour': local.dt.hour,
    }, index=d.index)
    col = 'text_clean' if 'text_clean' in d.columns else 'text' if 'text' in d.columns else None
    if col:
        out['text'] = d[col].fillna('').astype(str).str.replace('\ufffc', '', regex=False).str.strip()
    else:
        out['text'] = ''
    return out.reset_index(drop=True)


class _Ctx:
    """Everything the builders share."""

    def __init__(self, kw, df, df_all):
        kw = kw if isinstance(kw, dict) else {}
        self.kw = kw
        self.stats = dict(kw['stats']) if isinstance(kw.get('stats'), dict) else {}
        mode = self.stats.get('mode')
        self.year_mode = (mode == 'year') if mode in ('year', 'all') else bool(kw.get('year_mode'))
        self.fy = self.stats.get('focus_year') or (kw.get('focus_year') if self.year_mode else None)

        every = _prep(df_all)
        scope = every if df is df_all else _prep(df)
        if scope is None and self.year_mode:
            scope = _prep(kw.get('df_2025'))        # the focus year's rows, whatever the year
            if scope is None and every is not None and self.fy:
                scope = every[every['year'] == int(self.fy)].reset_index(drop=True)
        if self.year_mode:
            if self.fy is None and scope is not None:
                self.fy = int(scope['year'].max())
            if scope is not None and self.fy:
                scope = scope[scope['year'] == int(self.fy)].reset_index(drop=True)
        else:
            scope = scope if scope is not None else every
            every = every if every is not None else scope
        self.df = scope if _usable(scope) else None
        self.df_all = every if _usable(every) else None

        if self.df is not None and not self.stats.get('total_messages'):
            self.stats = {**self._own_stats(), **{k: v for k, v in self.stats.items() if v}}
        st = self.stats
        self.first = _date(st.get('first_date'))
        self.last = _date(st.get('last_date'))
        self.total = st.get('total_messages') or kw.get('total_messages') or None
        # The newest message anywhere: tells a year that is still running from a finished one
        self.latest = self.last
        if self.df_all is not None:
            newest = self.df_all['day'].max().date()
            self.latest = max(self.last, newest) if self.last else newest
        self.people = self._people()
        self._resp = None

    def _own_stats(self):
        """Only used when the caller gave no stats: same function the report uses."""
        from analysis.summary import build_stats
        d = self.df.assign(date=self.df['day'].dt.date, day_of_week=self.df['day'].dt.dayofweek,
                           text_clean=self.df['text'], message_id=np.arange(len(self.df)))
        return build_stats(d, 'year' if self.year_mode else 'all', self.fy)

    def _people(self):
        """Ranked people: [{raw, name, total, sent, received, first}]."""
        tc = self.kw.get('top_contacts')
        if _usable(tc) and {'contact_name', 'total_messages', 'sent'} <= set(tc.columns):
            rows = [(r['contact_name'], int(r['total_messages']), int(r['sent']), r.get('first_message'))
                    for r in tc.to_dict('records')]
        elif self.df is not None:
            g = self.df.groupby('contact_name').agg(
                n=('is_from_me', 'size'), s=('is_from_me', 'sum'), f=('datetime', 'min'))
            rows = [(k, int(r.n), int(r.s), r.f) for k, r in g.iterrows()]
        else:
            return []
        rows.sort(key=lambda r: (-r[1], str(r[0])))
        return [{'raw': str(k), 'name': mask_name(k), 'total': n, 'sent': s, 'received': n - s,
                 'first': f} for k, n, s, f in rows if mask_name(k)]

    @property
    def replies(self):
        """Reply events of the scope, by the report's own definition."""
        if self._resp is None:
            from analysis.summary import _response_events
            self._resp = _response_events(self.df)
        return self._resp


# ---------------------------------------------------------------- headline

def _headline(c, S):
    st = c.stats
    first, last = c.first, c.last
    if c.year_mode:
        label = str(int(c.fy)) if c.fy else None
        running = bool(last and (last.month, last.day) != (12, 31) and c.latest <= last)
    else:
        a, b = st.get('first_year'), st.get('last_year')
        label = None if not (a and b) else str(int(a)) if a == b else f"{int(a)}–{int(b)}"
        running = bool(last and (last.month, last.day) != (12, 31))
    S.update(mode='year' if c.year_mode else 'all', year=int(c.fy) if (c.year_mode and c.fy) else None,
             period_label=label, through=_md(last), partial=running,
             first_date=_iso(first), last_date=_iso(last), days_in_range=st.get('days_in_range'),
             total=c.total,
             sent=st.get('total_sent', c.kw.get('total_sent')),
             received=st.get('total_received', c.kw.get('total_received')),
             people_count=st.get('total_contacts', c.kw.get('total_contacts')),
             avg_per_day=st.get('avg_per_day'), active_days=st.get('active_days'),
             # Everything in S covers one-on-one chats with saved contacts. This many more were in group chats.
             group_msgs=(st.get('excluded') or {}).get('group_chat_msgs'))


def _words(c):
    return c.stats.get('words_sent')


def _novels(c):
    w = c.stats.get('words_sent')
    return round(w / WORDS_PER_NOVEL, 1) if w else None


def _top_people(c):
    if not c.people or not c.total:
        return None
    return [{'name': p['name'], 'total': p['total'], 'sent': p['sent'], 'received': p['received'],
             'share': round(p['total'] / c.total, 3)} for p in c.people[:5]]


def _guess(c):
    """The top person plus three others from the top six, in an order fixed by a hash of the names."""
    if len(c.people) < 2:
        return None
    answer = c.people[0]['name']
    others = []
    for p in c.people[1:6]:
        if p['name'] != answer and p['name'] not in others:
            others.append(p['name'])
    if not others:
        return None
    seed = c.fy if c.year_mode else 'all'
    others = sorted(others, key=lambda n: _hash('pick', seed, n))[:3]
    options = sorted([answer] + others, key=lambda n: _hash('order', seed, answer, n))
    return {'options': options, 'answer': answer}


# ---------------------------------------------------------------- months / years

def _leaders(c):
    """[(label, raw leader, leader count, total or None)] per month or per year."""
    unit = 'month' if c.year_mode else 'year'
    if c.df is not None:
        n = c.df.groupby([unit, 'contact_name']).size().reset_index(name='n')
        n = n.sort_values([unit, 'n', 'contact_name'], ascending=[True, False, True])
        totals = n.groupby(unit)['n'].sum()
        rows = [(int(r[unit]), str(r['contact_name']), int(r['n']), int(totals[r[unit]]))
                for r in n.drop_duplicates(unit).to_dict('records')]
    elif c.year_mode:
        m = c.kw.get('monthly_top_2025')
        rows = [] if not _usable(m) else [
            (int(r['month']), str(r['contact_name']), int(r['count']), None)
            for r in m.sort_values('month').to_dict('records')]
    else:
        t = c.kw.get('top_by_year')
        rows = [] if not _usable(t) else [
            (int(r['year']), str(r['contact_name']), int(r['total_messages']), None)
            for r in t.sort_values(['year', 'total_messages'], ascending=[True, False])
                      .drop_duplicates('year').to_dict('records')]
    return [(MONTHS[k - 1] if c.year_mode else str(k), raw, n, tot) for k, raw, n, tot in rows]


def _periods(c):
    rows = _leaders(c)
    if not rows:
        return None
    known = [r for r in rows if r[3] is not None]
    return {'unit': 'month' if c.year_mode else 'year',
            'items': [{'label': l, 'name': mask_name(raw), 'count': n, 'total': t} for l, raw, n, t in rows],
            'busiest_label': max(known, key=lambda r: r[3])[0] if known else None,
            'distinct_leaders': len({raw for _, raw, _, _ in rows})}


def _number_one(c):
    if not c.people or not c.total:
        return None
    p, rows, days = c.people[0], _leaders(c), c.stats.get('days_in_range')
    return {'name': p['name'], 'total': p['total'], 'share': round(p['total'] / c.total, 3),
            'per_day': round(p['total'] / days, 1) if days else None,
            'periods_at_top': sum(r[1] == p['raw'] for r in rows) if rows else None,
            'periods_total': len(rows) or None,
            'period_word': 'months' if c.year_mode else 'years',
            'first_date': _iso(p['first'])}


# ---------------------------------------------------------------- newcomer, streak, busiest day

def _newcomer(c):
    """Someone with (almost) no messages before this year and many now.

    Compares Jan 1 to the last covered day in both years. To be called new, a person must also have
    almost nothing in any earlier year (an old friend coming back is not new), and must still have
    been in touch recently. None if nobody clearly fits.
    """
    d, last = c.df_all, c.last
    if d is None or last is None:
        return None
    now_y = int(c.fy) if c.year_mode else last.year
    prev_y = now_y - 1
    start_prev = pd.Timestamp(prev_y, 1, 1)
    if d['day'].min() > start_prev + pd.Timedelta(days=31):
        return None                     # history starts too late to say who is new
    md = d['month'] * 100 + d['day'].dt.day
    upto = last.month * 100 + last.day
    this_year = c.df if c.year_mode and c.df is not None else d[d['year'] == now_y]
    now = this_year.groupby('contact_name').agg(
        n=('is_from_me', 'size'), first=('day', 'min'), last=('day', 'max'))
    before = d[(d['year'] == prev_y) & (md <= upto)].groupby('contact_name').size()
    ever = d[d['year'] < now_y].groupby('contact_name').size()
    whole = d[d['year'] == prev_y].groupby('contact_name').size()
    now['before'] = before.reindex(now.index).fillna(0).astype(int)
    now['ever'] = ever.reindex(now.index).fillna(0).astype(int)
    limit = np.minimum(NEWCOMER_MAX_BEFORE, now['n'] * 0.02)
    ok = now[(now['n'] >= NEWCOMER_MIN_NOW) & (now['before'] <= limit)
             & (now['ever'] <= NEWCOMER_MAX_BEFORE)
             & (now['last'] >= pd.Timestamp(last) - pd.Timedelta(days=NEWCOMER_RECENT_DAYS))
             & ~now.index.str.contains('@', regex=False)]
    if ok.empty:
        return None
    top = ok.sort_values('n', ascending=False).iloc[0]
    n, ever = int(top['n']), int(top['ever'])
    # Nothing in the comparable part, but something late last year: then that is what counts, not a zero
    before, late = int(top['before']), int(whole.get(top.name, 0))
    late = late if before == 0 else 0
    # The pace since the first message, only when this year really holds the first one
    days = (last - top['first'].date()).days + 1 if ever == 0 else None
    return {'name': mask_name(top.name), 'before': before or late, 'now': n, 'ever_before': ever,
            'first_date': _iso(top['first']) if days else None, 'per_day': round(n / days, 1) if days else None,
            'before_label': str(prev_y), 'now_label': str(now_y),
            'comparable_note': None if late else f"Jan 1–{_md(last)} of each year"}


def _streak(c):
    s = c.stats.get('longest_streak')
    if not s or not mask_name(s.get('contact')) or not s.get('days'):
        return None
    end = _date(s.get('end'))
    # Still going if it reaches the newest day in the data (or the day before: today isn't over)
    going = bool(end and c.latest and (c.latest - end).days <= 1)
    return {'name': mask_name(s['contact']), 'days': int(s['days']), 'start': _iso(s.get('start')),
            'end': _iso(end), 'ongoing': going}


def _busiest_day(c):
    b = c.stats.get('busiest_day')
    d = _date(b.get('date')) if b else None
    if not d or not b.get('count'):
        return None
    avg = c.stats.get('avg_per_day')
    return {'date': d.isoformat(), 'weekday': WEEKDAYS[d.weekday()], 'count': int(b['count']),
            'top_name': mask_name(b.get('top_contact')), 'top_count': b.get('top_contact_count'),
            'times_average': round(b['count'] / avg, 1) if avg else None,
            'per_waking_minute': round(b['count'] / WAKING_MINUTES, 1)}


# ---------------------------------------------------------------- clock, replies, emoji

def _clock(c):
    st = c.stats
    hours = late = None
    if c.df is not None:
        hours = np.bincount(c.df['hour'], minlength=24).tolist()
        late = sum(hours[:4])
    peak = st.get('most_active_hour')
    if peak is None and hours is None:
        return None
    return {'hours': hours, 'peak_hour': peak if peak is not None else int(np.argmax(hours)),
            'late_night_share': round(st['late_night_pct'], 3) if st.get('late_night_pct') is not None else None,
            'late_night_count': late, 'peak_weekday': st.get('most_active_weekday')}


def _reply(c):
    """Medians in seconds. `fastest` is the person YOU answer quickest."""
    st = c.stats
    you, them = st.get('median_reply_min_you'), st.get('median_reply_min_them')
    if you is None and them is None:
        return None
    counts = st.get('reply_counts') or {}
    sec = {1: None if you is None else you * 60, 0: None if them is None else them * 60}
    out = {'you_sec': None, 'them_sec': None, 'you_n': counts.get('you'), 'them_n': counts.get('them'),
           'fastest': None}
    if c.df is not None:
        r = c.replies
        # The report's stats hold rounded minutes. Same median from the rows, to the second,
        # as long as the two agree.
        for side, median in (r.groupby('is_from_me')['minutes'].median() * 60).items():
            if sec[side] is None or abs(sec[side] - median) <= 3.5:
                sec[side] = median
        mine = r[r['is_from_me'] == 1].groupby('contact_name')['minutes'].agg(['median', 'size'])
        # Enough replies to mean something: the report's minimum, or 0.5% of all your replies
        mine = mine[mine['size'] >= max(MIN_RESPONSES_FOR_RESPONSE_STATS, 0.005 * mine['size'].sum())]
        if not mine.empty:
            mine = mine.sort_values(['median', 'size'], ascending=[True, False])
            out['fastest'] = {'name': mask_name(mine.index[0]), 'sec': _round(mine['median'].iloc[0] * 60),
                              'n': int(mine['size'].iloc[0])}
    out['you_sec'], out['them_sec'] = (None if sec[k] is None else _round(sec[k]) for k in (1, 0))
    return out


# Characters that can be part of an emoji. Skips the slow emoji parser for plain text and quotes.
_EMOJI_HINT = '[\u00a9\u00ae\u203c\u2049\u20e3\u2100-\u2bff\u3030\u303d\u3297\u3299\U0001F000-\U0001FAFF]'


def _emoji(c):
    """Your emoji, ranked by the number of sent texts they are in: one text with 200 of the same
    emoji is a joke, not a habit. `total` counts every single emoji."""
    if c.df is None:
        return None
    from collections import Counter
    from analysis.content import extract_emojis
    text = c.df.loc[c.df['is_from_me'] == 1, 'text']
    uses, texts = Counter(), Counter()
    for t in text[text.str.contains(_EMOJI_HINT, regex=True)]:
        found = extract_emojis(t)
        uses.update(found)
        texts.update(set(found))
    if not uses:
        return None
    top = sorted(texts.items(), key=lambda kv: (-kv[1], -uses[kv[0]], kv[0]))[:5]
    return {'top': [{'e': e, 'n': k} for e, k in top], 'unit': 'texts', 'total': sum(uses.values()),
            'distinct': len(uses), 'scope': 'sent'}


# ---------------------------------------------------------------- phrases
#
# Phrases are picked by rule, never by a hand-made list of this user's sayings. A phrase must be
# yours (you use it more than the people who text you), set (its rarest word mostly appears in it),
# spread over several people and days, and made of plain English or common text-speak. Any word that
# is in a contact's name, is written with a capital mid-sentence, or is not in the dictionary is
# treated as a possible name or place and rules the phrase out. So do the private topics below.

_PHRASES_SHOWN = 5
_PHRASES_NEEDED = 3
_PHRASE_MIN_SCORE = 1.5
_BREAK = '\x1e'         # stands between messages in the joined text
_LINKISH = re.compile(r'(?<!\S)\S*?(?:https?://|www\.|@|\.(?:com|org|net|edu|gov|io|gg|ly|me|co|app)\b)\S*', re.I)
_TOKEN = re.compile(r"[^\W\d_]+(?:'[^\W\d_]+)*|\x1e|[^\s\w']+|\w+")
_DICTIONARY = '/usr/share/dict/words'       # ships with macOS
# Contractions that turn into another word without the apostrophe. All others are folded together,
# so "don't", "don’t" and "dont" count as one.
_KEEP_APOSTROPHE = frozenset("i'll we'll she'll he'll we're we'd i'd she'd he'd".split())


def _set(*texts):
    return frozenset(' '.join(texts).split())


_FOLDED = """im ive ill id its thats whats hows wheres whos heres theres lets dont didnt doesnt cant couldnt wont
wouldnt shouldnt isnt arent wasnt werent hasnt havent hadnt youre youve youll youd theyre theyve theyll theyd hes shes
were weve wed itll itd aint"""
_SHORTHAND = _set(_FOLDED, """
u r ur j w n k ya yea yeah yep yup nah nope ok okay kk ofc obv def prob prolly rlly rly abt tho thru tmr tmrw tn rn idk
idc idt ik ig iirc imo ngl tbh lol lmao lmk omg omw bc bcs cuz cus cause pls plz thx ty yw np sry wbu hbu wdym wym wyd
ppl smth sm fr btw fyi jk nvm asap sec secs min mins hr hrs pm am gonna wanna gotta tryna finna boutta kinda sorta lemme
gimme dunno whatcha gotcha yall bruh bro lowkey highkey yikes oof ugh aww hmm hm mhm haha hahaha hehe wya hmu dw oops
blah lil fs vibes vibe vibing chill sus goated someway texted texting""")
# Words that say little on their own: a phrase needs something beyond these, or a repeated word
_PLAIN = _set(_FOLDED, """
the a an is are was were be been being am than as has have had having do does did done will would could should may might
must can to of in for on with at by from into before after then here there when where why how all each more most other
some such no not only own same so too very just i me my we us our you your he him his she her it they them their what
which who this that these those but if or because and up down out off over now get got getting gets like go goes going
went gone come comes coming came back want wants wanted know knows knew think thinks thinking thought see saw seen seeing
look looks looking make makes made take takes took give gave well also way even new any say says said saying one two three
first last little right still find found tell told ask asked work works feel feels felt try trying tried leave call called
keep let show showed hear heard need needs needed use used put send sent set wake woke waking awake end ends ended
really actually basically literally probably maybe always never already definitely usually yes today tomorrow yesterday
tonight morning night day days week weekend weeks month months year years time times thing things stuff lot lots much
many people person
good bad nice cool great fine sure real better best something anything nothing everything someone anyone everyone around
about able supposed likely general terms total fact theory sense case amount bit reason point four five six seven eight nine
ten fifteen twenty thirty hour hours minute minutes birthday bday happy dinner lunch breakfast food start sorry thanks
thank please hello hey hi bye soon later early late long big different whole
every next again ago else both few enough eat ate meet met talk talking talked home house place room once since unless
whenever until till while monday tuesday wednesday thursday friday saturday sunday
u r ur j w n k ya yea yeah yep yup nah ok okay abt rlly rly rn tn tmr tmrw idk idt ik ig tho bc bcs cuz cus cause ofc
prob prolly def lmk pls plz thx ty gonna wanna gotta lol haha hahaha omg pm am hr hrs min mins ppl dw
""") | _KEEP_APOSTROPHE
# Phrases that begin or end on one of these read as cut off, or as an answer to something
_BAD_START = _set("""
and or of to is are was were be been am than as by with w on at from into for that it its u r an which will would have has
had did do does can could should cause because but like so then who my your ur our their his her him them us if when i'll
i im ive ill he she we they hes shes theres the this these those some yall
yea yeah ya yes oh ok okay wait bro dude bruh nah hey hi lol haha omg ofc sounds""")
_BAD_END = _set("""
the a an and or of to in on at for from with w by as is are was were be been am i im ive ill i'll we they he she my your
ur our their his her if but so that thats its it's it this them u me j just abt about cause because when what how who where
why which than not r do does did have has had will would can could should get got go gonna wanna gotta tryna any some no
these those really rlly very too theres into more we're we'll he'll she'll i'd we'd dont didnt cant wont every other put
make like up yea bro""")
# Not for a shared screen, or about somebody else: body, health, money, substances, romance, family,
# belief, conflict, work and school results, and where people are
_PRIVATE = _set("""
sex sexy sexual nude nudes naked horny porn dick cock penis vagina boob boobs tits tit ass butt anal orgasm condom condoms
virgin hookup makeout fuck fucked fucking fucker shit shitty bullshit bitch bitches cunt slut whore hoe hoes bastard damn
piss pissed crap wtf stfu lmfao hell retard retarded fag gay lesbian queer trans bi straight
racist race white black brown asian indian jewish muslim hindu christian church temple god jesus pray prayer religion
republican democrat liberal conservative vote abortion immigration visa
love loved loves loving kiss kissing cuddle cuddling babe baby honey crush date dates dating dated girlfriend boyfriend
gf bf ex wife husband marry married marriage wedding divorce engaged breakup broke cheat cheated cheating affair single
relationship miss missed missing romantic valentine
mom mommy mother dad daddy father parent parents brother brothers sister sisters bros sis son daughter kid kids aunt uncle
cousin cousins grandma grandpa family friend friends roommate roommates girl girls guy guys boy boys woman women man men
doctor doctors hospital clinic nurse surgery surgical op medicine medication meds med pill pills drug drugs dose therapy
prescription pharmacy therapist counselor diagnosis disease cancer tumor flu fever sick illness infection infected pain
hurt hurts hurting bleed bleeding blood pregnant pregnancy period birth abuse assault rape suicide suicidal kill killed
killing die died dying dead death funeral grave depressed depressing depression anxiety anxious panic bipolar mental insane
disorder injury injured vomit puke puking throw threw poop pooping pee weight fat obese diet calories sleep slept nap
insomnia test tested tests symptoms allergy allergic vaccine dental dentist cry crying cried tears lonely alone upset mad
money cash pay paid paying payment bank banks account accounts credit debit card cards loan loans debt salary wage income
rent mortgage tax taxes invest investing invested stock stocks crypto dollars dollar bucks price cost costs refund deposit
transfer owe owes owed bill bills insurance lease password code codes login verification
weed smoke smoking smoked vape vaping joint blunt high stoned edible edibles acid coke drunk drink drinks drinking drank
alcohol beer beers wine shot shots hungover hangover hair tipsy bar bars club clubs strip gun guns shoot shooting knife
fight fighting fought police cop cops arrest arrested jail prison lawyer court lawsuit sue illegal crime steal stolen
hate hated ugly stupid idiot dumb moron loser fired quit interview interviews offer job jobs boss manager coworker career
recruiter resume round grade grades failed fail failing exam midterm final finals class school college freshman sophomore
junior senior apartment apt address street road lane building floor airport station campus library office restaurant hotel
gym city town downtown uptown midtown north south east west state country square kitchen park beach mall store living
bed unit web capital semester abroad intern
interns referral engagement speeder speeding ticket tickets fob
""")


def _english():
    """(ordinary words, proper nouns) from the system word list; both empty if there is none."""
    try:
        with open(_DICTIONARY, encoding='utf-8') as f:
            lines = f.read().split()
    except OSError:
        return frozenset(), frozenset()
    lower = {w for w in lines if w.islower()}
    proper = {w.lower() for w in lines if not w.islower()} - lower - _PLAIN - _SHORTHAND
    return frozenset(w for w in lower if len(w) > 2), frozenset(proper)


def _known(word, plain):
    """Ordinary vocabulary, allowing common endings."""
    if word in _SHORTHAND or word in _PLAIN or word in plain:
        return True
    for end, repl in (('s', ''), ('es', ''), ('ies', 'y'), ('d', ''), ('ed', ''), ('ied', 'y'), ('ing', ''),
                      ('ing', 'e'), ('er', ''), ('er', 'e'), ('est', ''), ('est', 'e'), ('iest', 'y'), ('ly', '')):
        if word.endswith(end):
            stem = word[:-len(end)] + repl
            if stem in plain or (len(stem) > 3 and stem[-1] == stem[-2] and stem[:-1] in plain):
                return True
    return False


def _tokens(texts):
    joined = _BREAK.join(t.replace(_BREAK, ' ') for t in texts)
    joined = joined.replace('\u2019', "'").replace('\u2018', "'")
    return _TOKEN.findall(_LINKISH.sub(' | ', joined))


def _phrase_table(d, min_n):
    """Every 2-4 word phrase found in at least `min_n` sent texts.

    Rows: words, surface (as usually typed), mine / theirs (texts containing it, sent / received),
    rare (sent texts containing its rarest word), texts (which sent texts), proper (a capitalised word).
    """
    me = (d['is_from_me'] == 1).to_numpy()
    own, other = _tokens(d.loc[me, 'text'].tolist()), _tokens(d.loc[~me, 'text'].tolist())
    n_own = len(own)
    raw, forms = pd.factorize(np.array(own + [_BREAK] + other, dtype=object))
    forms = [str(f) for f in forms]
    lower = [f.lower() for f in forms]
    keys = [f if f in _KEEP_APOSTROPHE else f.replace("'", '') for f in lower]
    word_of_form, vocab = pd.factorize(np.array(keys, dtype=object))
    word = word_of_form[raw]
    ok = np.array([f[0].isalpha() for f in forms])[raw]
    text = np.cumsum(raw == forms.index(_BREAK))
    n_texts = int(text[-1]) + 1
    size = len(vocab)

    # Proper nouns: written with a capital in the middle of a sentence. "I'll" and shouting don't count.
    cap = np.array([f[0].isupper() and not f.isupper() and not f.startswith("I'") for f in forms])[raw]
    mid = ok & np.r_[False, ok[:-1]]
    n_mid = np.bincount(word[mid], minlength=size)
    n_cap = np.bincount(word[mid & cap], minlength=size)
    proper = (n_mid >= 3) & (n_cap >= 0.4 * n_mid)

    code = word.astype(np.int64)            # code of the n-gram starting at each position
    alive = ok.copy()                       # positions whose n-gram so far is frequent in your texts
    rare_words, rows = None, []
    for n in (1, 2, 3, 4):
        if n > 1:                           # grow: the shorter phrase and the next word must be frequent
            nxt = np.r_[small[n - 1:], np.full(n - 1, -1)]
            alive = alive & (nxt >= 0)
            code = np.where(alive, code * k1 + nxt, 0)
        at = np.flatnonzero(alive)
        at_me, at_them = at[at < n_own], at[at > n_own]
        if not len(at_me):
            break
        found, inv = np.unique(code[at_me], return_inverse=True)
        pairs = np.unique(inv.astype(np.int64) * n_texts + text[at_me])
        mine = np.bincount(pairs // n_texts, minlength=len(found))
        often = np.flatnonzero(mine >= min_n)
        if not len(often):
            break
        keep = found[often]
        rank = np.minimum(np.searchsorted(keep, code), len(keep) - 1)
        alive = alive & (keep[rank] == code)
        if n == 1:
            small = np.where(alive, rank, -1)       # dense ids of the frequent words
            code, k1, rare_words, ids = small.astype(np.int64), len(keep), mine[often], keep
            continue
        hit = at_them[alive[at_them]]
        theirs = np.bincount(np.unique(rank[hit].astype(np.int64) * n_texts + text[hit]) // n_texts,
                             minlength=len(keep))
        starts = np.searchsorted(pairs, often.astype(np.int64) * n_texts)
        spots = np.flatnonzero(alive[:n_own])
        spots = spots[np.argsort(rank[spots], kind='stable')]
        first = np.searchsorted(rank[spots], np.arange(len(keep)))
        last = np.r_[first[1:], len(spots)]
        for i, c in enumerate(keep):
            parts = [int(c // k1 ** (n - 1 - j) % k1) for j in range(n)]
            place = spots[first[i]:last[i]]
            rows.append({'words': [str(vocab[ids[p]]) for p in parts], 'mine': int(mine[often[i]]),
                         'theirs': int(theirs[i]), 'rare': int(min(rare_words[p] for p in parts)),
                         'proper': bool(any(proper[ids[p]] for p in parts)
                                        or sum(cap[place + j].mean() for j in range(1, n)) >= 0.25),
                         'texts': pairs[starts[i]:starts[i] + mine[often[i]]] % n_texts,
                         'place': place, 'n': n})
        code = np.where(alive, code, 0)
    for r in rows:
        r['surface'] = lambda r=r: pd.Series(
            [' '.join(lower[raw[p + j]] for j in range(r['n'])) for p in r['place']]).mode().iloc[0]
    return rows


def _phrase_ok(words, names, plain, proper_nouns):
    if any(w in _PRIVATE or w in names or w in proper_nouns or not _known(w, plain) for w in words):
        return False
    if len(words) == 2 and words[0] in ('a', 'an'):
        return False
    if words[0] in _BAD_START and len(set(words)) > 1:
        return False
    if words[-1] in _BAD_END and len(set(words)) > 1:
        return False
    if len(set(words)) == 1:
        return words[0] not in _set('no ha haha hi hey bye u i a the so very')
    return any(w not in _PLAIN for w in words)


def _phrase_candidates(c):
    """Scored phrases, best first."""
    d = c.df
    mine = d[d['is_from_me'] == 1]
    n_me, n_them = len(mine), len(d) - len(mine)
    if n_me < 200:
        return []
    names = set()
    everyone = c.df if c.df_all is None else c.df_all
    for source in (everyone['contact_name'].unique(), [p['raw'] for p in c.people]):
        for n in source:
            names.update(re.findall(r'[^\W\d_]{2,}', str(n).lower()))
    names -= _PLAIN
    plain, proper_nouns = _english()
    people, days, years = (mine[k].to_numpy() for k in ('contact_name', 'day', 'year'))
    month = years * 12 + mine['month'].to_numpy()
    n_months = len(np.unique(month))
    many_years = len(np.unique(years)) >= 4

    out = []
    for r in _phrase_table(d, max(8, n_me // 8000)):
        if r['proper'] or not _phrase_ok(r['words'], names, plain, proper_nouns):
            continue
        a, b = r['mine'], r['theirs']
        # How much more often you say it than the people texting you do (log odds over its error)
        z = ((math.log((a + .5) / n_me) - math.log((b + .5) / max(n_them, 1)))
             / math.sqrt(1 / (a + .5) + 1 / (b + .5)))
        who = pd.Series(people[r['texts']]).value_counts()
        if (z < 1.5 or len(who) < 5 or who.iloc[0] > 0.7 * a or len(np.unique(days[r['texts']])) < 6
                or (many_years and len(np.unique(years[r['texts']])) < 3)):
            continue
        # A saying shows up all through; a topic (a trip, a project) bunches up in one month
        per_month = np.unique(month[r['texts']], return_counts=True)[1]
        if len(per_month) < min(4, n_months) or (n_months >= 4 and per_month.max() > 0.5 * a):
            continue
        echo = len(set(r['words'])) == 1
        score = z * math.sqrt(min(1, a / r['rare'])) * (1.5 if echo else 1)
        if score < _PHRASE_MIN_SCORE:
            continue
        out.append({**r, 'score': score, 'echo': echo, 'key': ' '.join(r['words'])})
    # When a longer version is nearly as common, the longer one is the real phrase
    out = [p for p in out if not any(
        q['n'] > p['n'] and f" {p['key']} " in f" {q['key']} " and q['mine'] >= 0.7 * p['mine'] for q in out)]
    return sorted(out, key=lambda p: (-p['score'], p['key']))


def _stem(w):
    if w in ('yes', 'yea', 'yeah', 'ya', 'yep', 'yup'):
        return 'yes'                    # all ways of saying yes are one habit
    return w[:-1] if len(w) > 3 and w.endswith('s') else w


def _phrases(c):
    """Up to five of your sayings, most used first. n = number of sent texts containing it."""
    if c.df is None:
        return None
    picked, used, echoes = [], set(), 0
    for p in _phrase_candidates(c):
        telling = {_stem(w) for w in p['words'] if w not in _PLAIN} or {_stem(w) for w in p['words']}
        if telling & used or (p['echo'] and echoes >= 3):
            continue
        picked.append(p)
        used |= telling
        echoes += p['echo']
        if len(picked) == _PHRASES_SHOWN:
            break
    if len(picked) < _PHRASES_NEEDED:
        return None
    picked.sort(key=lambda p: (-p['mine'], p['key']))
    return [{'text': p['surface'](), 'n': p['mine']} for p in picked]


# ---------------------------------------------------------------- persona
#
# Eight habits, each scored 0 to 1 by how far it runs from a fixed yardstick (score 0) towards an
# "all in" value (score 1); `log` spaces the steps by ratio. The highest score names the persona,
# ties go to the earlier row. Two habits are common in any two-way chat history, so they count half.
# The yardsticks are our own round numbers, not averages of other people. Reply speed is the one
# exception: gaps inside a live chat are short for everybody, so it is measured against the people
# in the same chats, and only counts when you are the quicker side.

_YARDSTICKS = [
    # id, what the rule calls it, yardstick, all in, log scale, weight
    ('rapid', 'reply speed', 1, 3, True, 1.0),                      # times quicker than the replies you get
    ('nightowl', 'late-night share', 0.10, 0.40, False, 1.0),       # share sent from 12 to 4 AM
    ('butterfly', 'people per day', 4, 12, True, 1.0),              # two-way chats on an average day
    ('onechat', 'share with one person', 0.25, 0.75, False, 1.0),
    ('novelist', 'text length', 10, 30, True, 1.0),                 # words per text
    ('brief', 'short texts', 5, 2, True, 1.0),                   # words per text, fewer is stronger
    ('emoji', 'emoji use', 10, 100, True, 1.0),                     # emoji per 100 texts
    ('regular', 'days with a text', 0.90, 1.0, False, 0.5),
    ('even', 'balance', 0.05, 0.0, False, 0.5),                     # distance from a 50/50 split
]
_ALL_ROUNDER_BELOW = 0.15


def _secs(s):
    if s < 60:
        return f"{s} sec"
    if s < 3600:
        return f"{s // 60} min" + (f" {s % 60} sec" if s % 60 else '')
    return f"{s // 3600} h {s % 3600 // 60} min"


def _pct(x):
    p = 100 * x
    return f"{p:.0f}%" if p >= 10 else f"{p:.1f}%"


def _longest_run(days):
    """Most days in a row, from an array of midnights."""
    d = np.unique(np.asarray(days, dtype='datetime64[D]'))
    if not len(d):
        return 0
    starts = np.flatnonzero(np.r_[True, np.diff(d).astype(int) != 1, True])
    return int(np.diff(starts).max())


def _persona_scores(v):
    scores = {}
    for key, _, start, full, log, weight in _YARDSTICKS:
        x = v.get(key)
        if x is None:
            continue
        if log:
            x, start, full = math.log(max(x, 1e-9)), math.log(start), math.log(full)
        scores[key] = weight * min(1.0, max(0.0, (x - start) / (full - start)))
    return scores


def _persona(c, S):
    """One of nine texting types, with evidence that only restates numbers from the data."""
    top, clock, reply, emoji = S.get('number_one'), S.get('clock') or {}, S.get('reply') or {}, S.get('emoji')
    total, sent, days, active = S.get('total'), S.get('sent'), S.get('days_in_range'), S.get('active_days')
    if not total or not sent or total < 200:
        return None
    v = {'even': abs(sent / total - 0.5), 'nightowl': clock.get('late_night_share')}
    you_sec, them_sec = reply.get('you_sec'), reply.get('them_sec')
    if you_sec and them_sec and you_sec <= 120:
        v['rapid'] = them_sec / you_sec
    if top:
        v['onechat'] = top['total'] / total
    if days and active and days >= 14:
        v['regular'] = active / days
    texts = record = run = None
    if c.df is not None:
        run = _longest_run(c.df['day'].to_numpy())
        if days:
            sides = c.df.groupby(['day', 'contact_name'])['is_from_me'].agg(['min', 'max'])
            two_way = sides['min'] != sides['max']
            v['butterfly'] = float(two_way.sum() / days)
            record = int(two_way.groupby(level='day').sum().max())
        texts = int(((c.df['is_from_me'] == 1) & (c.df['text'] != '')).sum())
    if texts:
        if S.get('words_sent'):
            v['novelist'] = v['brief'] = S['words_sent'] / texts
        v['emoji'] = 100 * (emoji['total'] if emoji else 0) / texts

    scores = _persona_scores(v)
    if not scores:
        return None
    pick = max(scores, key=scores.get)
    if scores[pick] < _ALL_ROUNDER_BELOW:
        pick = 'allrounder'

    per_day = f"{S['avg_per_day']:,.0f} messages a day" if S.get('avg_per_day') else None
    counted = f"Messages on {active:,} of {count(days, 'day')}" if active and days else None
    people = count(S['people_count'], 'person', 'people') if S.get('people_count') else None
    words = count(S['words_sent'], 'word') + ' sent' if S.get('words_sent') else None

    if pick == 'rapid':
        s, quick = you_sec, None
        half = 'Your typical reply takes'
        if c.df is not None:
            gap = c.replies.loc[c.replies['is_from_me'] == 1, 'minutes'] * 60
            half = 'Half your replies land within' if (gap <= s + 1e-6).mean() >= 0.5 else half
            quick = f"{_pct((gap <= 60 + 1e-6).mean())} of replies within a minute"
        out = ('The Rapid Replier', f"{half} {f'{s} seconds' if 1 < s < 60 else _secs(s)}.",
               [f"{_secs(s)} typical reply", quick, count(reply['you_n'], 'reply', 'replies') + ' counted' if reply.get('you_n') else None,
                per_day], None, None)
    elif pick == 'nightowl':
        n = clock.get('late_night_count')
        out = ('The Night Owl', 'Midnight to 4 AM is prime time in your chats.',
               [count(n, 'message') + ' from midnight to 4 AM' if n else None,
                f"{_pct(v['nightowl'])} of your one-on-one messages", per_day, counted], _pct(v['nightowl']), '10%')
    elif pick == 'butterfly':
        out = ('The Social Butterfly',
               f"On an average day you go back and forth with about {_round(v['butterfly'])} different people.",
               [f"{v['butterfly']:.1f}, to be exact", f"Your record: {record:,} in one day" if record else None,
                people and people + ' in total', counted],
               f"{v['butterfly']:.1f}", '4')
    elif pick == 'onechat':
        out = ('The One-Chat Wonder', f"{_pct(v['onechat'])} of your one-on-one messages are in a single chat.",
               [count(top['total'], 'message') + ' in your top chat',
                f"Top chat in {top['periods_at_top']} of {top['periods_total']} {top['period_word']}"
                if top.get('periods_at_top') else None, people], _pct(v['onechat']), '25%')
    elif pick in ('novelist', 'brief'):
        w = f"{v['novelist']:.1f} words"
        out = (('The Novelist', 'You text in paragraphs.') if pick == 'novelist'
               else ('The Short and Sweet', 'Few words. Message delivered.')) + (
               [f"{w} per text", words, count(texts, 'text') + ' with words', per_day], w,
               '10 words' if pick == 'novelist' else '5 words')
    elif pick == 'emoji':
        r = f"{v['emoji']:.0f} per 100 texts"
        out = ('The Emoji Artist', 'Why type it when there is a tiny picture?',
               [f"{v['emoji']:.0f} emoji per 100 texts", f"{emoji['total']:,} emoji sent",
                f"{emoji['distinct']:,} different ones" if emoji['distinct'] > 1 else None, per_day], r, '10 per 100 texts')
    elif pick == 'regular':
        out = ('The Daily Regular', 'A quiet day is hard to find in your chats.' if active < days
               else 'Not one quiet day in your chats.',
               [counted, f"Longest run: {run:,} days straight" if run and run >= 7 and active < days else None,
                people and people + ' in total', words], _pct(v['regular']), '90%')
    elif pick == 'even':
        out = ('The Even Exchange', 'You give about as many texts as you get.',
               [f"{sent:,} sent", f"{S['received']:,} received", f"{_pct(sent / total)} of messages are yours", per_day],
               f"{_pct(sent / total)} sent", '50%, give or take 5 points')
    else:
        out = ('The All-Rounder', 'A bit of everything, and no single habit takes over.',
               [people, words, counted, per_day], None, None)

    title, line, evidence, yours, yardstick = out
    if pick == 'rapid':
        rule = ('We measured your habits against fixed yardsticks. Reply speed went furthest: '
                f"{_secs(you_sec)}, against {_secs(them_sec)} for the replies you get.")
    elif yours is None:
        rule = 'We measured your habits against fixed yardsticks and none stood far out.'
    else:
        name = next(y[1] for y in _YARDSTICKS if y[0] == pick)
        rule = (f"We measured your habits against fixed yardsticks. Yours went furthest on {name}: "
                f"{yours}, where our yardstick is {yardstick}.")
    return {'id': pick, 'title': title, 'line': line, 'evidence': [e for e in evidence if e][:3],
            'rule': rule + " It's a playful label, not a test."}


# ---------------------------------------------------------------- entry point

_BUILDERS = [
    ('words_sent', _words), ('novels', _novels), ('top_people', _top_people), ('guess', _guess),
    ('number_one', _number_one), ('periods', _periods), ('newcomer', _newcomer), ('streak', _streak),
    ('busiest_day', _busiest_day), ('clock', _clock), ('reply', _reply), ('emoji', _emoji),
    ('phrases', _phrases),
]
_HEAD_KEYS = ('mode', 'year', 'period_label', 'through', 'partial', 'first_date', 'last_date', 'days_in_range',
              'total', 'sent', 'received', 'people_count', 'avg_per_day', 'active_days', 'group_msgs')


def _warn(key, err):
    print(f"  Story: skipped '{key}' ({type(err).__name__}: {err})")


def build_story_data(report_kwargs, df=None, df_all=None):
    """The S dict for the story cards. Never raises; anything unavailable is None."""
    S = dict.fromkeys(_HEAD_KEYS)
    S.update(dict.fromkeys(k for k, _ in _BUILDERS))
    S['persona'] = None
    try:
        c = _Ctx(report_kwargs, df, df_all)
    except Exception as e:
        _warn('everything', e)
        return S
    try:
        _headline(c, S)
    except Exception as e:
        _warn('headline', e)
    for key, fn in _BUILDERS:
        try:
            S[key] = fn(c)
        except Exception as e:
            _warn(key, e)
    try:
        S['persona'] = _persona(c, S)
    except Exception as e:
        _warn('persona', e)
    S = _plain(S)
    json.dumps(S, allow_nan=False)
    return S
