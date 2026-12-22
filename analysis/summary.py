"""Headline stats dict for the report (the `stats` kwarg of report.generate_report).

Every value is a plain Python type (int / float / str / None / dict / list) so it pickles and JSON-dumps.

What a number covers: totals, days, hours, words and emoji are about every message, direct and group.
People, streaks and reply times are about direct chats only. `direct` and `group` hold the split.
"""
from collections import Counter

import pandas as pd

from analysis.content import text_series, extract_emojis, count_words
from analysis.temporal import get_longest_streaks

DAY_NAMES = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
TOP_GROUPS = 10
TOP_GROUP_FIELDS = ['name', 'named', 'total', 'sent', 'received', 'members', 'first_date', 'last_date']

# reason in the drop log -> key in stats['excluded']
EXCLUDED_KEYS = {
    'reaction': 'reactions',
    'unnamed_contact': 'unnamed_contact_msgs',
    'one_sided': 'one_sided_msgs',
    'self_chat': 'self_chat_msgs',
    'duplicate': 'duplicates',
    'sticker_or_app_update': 'stickers_app_updates',
    'excluded_contact': 'excluded_contact_msgs',
    'unknown_group': 'unknown_group_msgs',
    'system_event': 'system_events',
    'unsent': 'unsent_msgs',
    'not_sent': 'not_sent_msgs',
    'empty': 'empty_msgs',
    'scheduled': 'scheduled_msgs',
    'future': 'future_msgs',
    'no_chat': 'no_chat_msgs',
    'no_date': 'no_date_msgs',
    'before_min_year': 'before_min_year_msgs',
}


def count_excluded(drop_log):
    """{key: rows left out} from a drop log [message_id, year, reason, is_group]."""
    counts = drop_log['reason'].value_counts()
    return {key: int(counts.get(reason, 0)) for reason, key in EXCLUDED_KEYS.items()}


def split_direct_group(df):
    """(direct rows, group rows). A frame without an is_group column is all direct."""
    if 'is_group' not in df.columns:
        return df, df.head(0)
    is_group = df['is_group'].astype(bool)
    return df[~is_group], df[is_group]


def _iso(d):
    return None if d is None or pd.isna(d) else pd.Timestamp(d).date().isoformat()


def _totals(df):
    sent = int((df['is_from_me'] == 1).sum())
    return {'total': int(len(df)), 'sent': sent, 'received': int(len(df)) - sent}


def _response_events(df):
    """Replies: a message whose previous message (same contact) came from the other side,
    0 < gap < 24h. Same definition as analysis.people.calculate_response_times."""
    s = df[['contact_name', 'datetime', 'is_from_me']].sort_values(['contact_name', 'datetime'])
    prev_t = s.groupby('contact_name')['datetime'].shift(1)
    prev_me = s.groupby('contact_name')['is_from_me'].shift(1)
    gap = (s['datetime'] - prev_t).dt.total_seconds()
    resp = s[(s['is_from_me'] != prev_me) & prev_me.notna() & (gap > 0) & (gap < 86400)].copy()
    resp['minutes'] = gap[resp.index] / 60
    return resp


def _group_stats(group):
    """The `group` block: totals, your share, the biggest groups and who writes most across them."""
    out = _totals(group)
    out.update(chats=int(group['chat_key'].nunique()) if len(group) else 0,
               your_share=round(out['sent'] / out['total'], 4) if out['total'] else None,
               top=[], top_talker=None)
    if group.empty:
        return out

    by_chat = group.groupby('chat_key')
    sizes = by_chat.agg(name=('group_name', 'first'), named=('group_named', 'first'), total=('is_from_me', 'size'),
                        sent=('is_from_me', 'sum'), members=('group_members', 'max'),
                        first=('datetime', 'min'), last=('datetime', 'max')).reset_index()
    sizes = sizes.sort_values(['total', 'name', 'chat_key'], ascending=[False, True, True])
    out['top'] = [{'name': str(g.name), 'named': bool(g.named), 'total': int(g.total), 'sent': int(g.sent),
                   'received': int(g.total - g.sent), 'members': int(g.members),
                   'first_date': _iso(g.first), 'last_date': _iso(g.last)}
                  for g in sizes.head(TOP_GROUPS).itertuples(index=False)]

    talk = group[(group['is_from_me'] == 0) & group['contact_name'].notna()]
    if len(talk):
        people = talk.groupby('contact_name').agg(count=('is_from_me', 'size'), chats=('chat_key', 'nunique'))
        best = people.reset_index().sort_values(['count', 'contact_name'], ascending=[False, True]).iloc[0]
        out['top_talker'] = {'name': str(best['contact_name']), 'count': int(best['count']), 'chats': int(best['chats'])}
    return out


def _busiest_day(df, direct, group):
    """The day with the most messages, and the biggest single conversation on it."""
    per_day = df.groupby('date').size()
    day = per_day.idxmax()
    people = direct.loc[direct['date'] == day, 'contact_name'].value_counts()
    groups = group[group['date'] == day]
    chats = groups['chat_key'].value_counts() if len(groups) else people.head(0)
    top_person, top_chat = (int(c.max()) if len(c) else 0 for c in (people, chats))
    if top_person >= top_chat:
        kind, name = 'person', min(people.index[people == top_person])
    else:
        names = groups.loc[groups['chat_key'].isin(chats.index[chats == top_chat]), 'group_name']
        kind, name = 'group', min(names)
    return {'date': _iso(day), 'count': int(per_day.max()), 'direct_count': int(people.sum()),
            'group_count': int(len(groups)), 'top_kind': kind, 'top_contact': str(name),
            'top_contact_count': max(top_person, top_chat)}


def build_stats(df, mode, focus_year=None, excluded=None, streaks=None):
    """Compute the headline stats for the report scope `df` (already filtered to the focus year
    in year mode).

    df: direct and group rows, as made by contacts.name_conversations.
    excluded: counts of messages dropped by filters within the same scope.
    streaks: optional precomputed get_longest_streaks result for the direct rows.
    """
    stats = {
        'mode': mode,
        'focus_year': int(focus_year) if (mode == 'year' and focus_year is not None) else None,
        'excluded': {**dict.fromkeys(EXCLUDED_KEYS.values(), 0), **{k: int(v) for k, v in (excluded or {}).items()}},
    }
    if df is None or df.empty:
        nothing = {'total': 0, 'sent': 0, 'received': 0}
        stats.update(total_messages=0, total_sent=0, total_received=0, total_contacts=0,
                     direct={**nothing, 'people': 0},
                     group={**nothing, 'chats': 0, 'your_share': None, 'top': [], 'top_talker': None})
        return stats

    direct, group = split_direct_group(df)
    first_date, last_date = df['datetime'].min().date(), df['datetime'].max().date()
    days = (last_date - first_date).days + 1
    totals = _totals(df)
    sent_mask = df['is_from_me'] == 1
    people = int(direct['contact_name'].nunique())

    stats.update(
        first_date=first_date.isoformat(),
        last_date=last_date.isoformat(),
        first_year=int(first_date.year),
        last_year=int(last_date.year),
        years_covered=int(df['year'].nunique()),
        days_in_range=int(days),
        active_days=int(df['date'].nunique()),
        total_messages=totals['total'],
        total_sent=totals['sent'],
        total_received=totals['received'],
        total_contacts=people,
        avg_per_day=round(totals['total'] / days, 1),
        direct={**_totals(direct), 'people': people},
        group=_group_stats(group),
        busiest_day=_busiest_day(df, direct, group),
    )

    # Longest streak of consecutive days where both of you texted
    if streaks is None:
        streaks = get_longest_streaks(direct, top_n=1)
    if not streaks.empty:
        top = streaks.sort_values(['streak_length', 'contact_name'], ascending=[False, True]).iloc[0]
        stats['longest_streak'] = {
            'contact': str(top['contact_name']),
            'days': int(top['streak_length']),
            'start': _iso(top['start_date']),
            'end': _iso(top['end_date']),
        }

    # Text-derived stats on your sent messages (attachment placeholders removed)
    sent_text = [t for t in text_series(df[sent_mask]) if t]
    # Ranked by the texts it is in: one text with 200 of the same emoji is a joke, not a habit
    found = [extract_emojis(t) for t in sent_text]
    uses, texts = Counter(e for f in found for e in f), Counter(e for f in found for e in set(f))
    if texts:
        e = min(texts, key=lambda k: (-texts[k], -uses[k], k))
        stats['top_emoji'] = {'emoji': e, 'count': uses[e], 'texts': texts[e], 'scope': 'sent'}
    stats['words_sent'] = int(sum(count_words(t) for t in sent_text))

    # Time of day (local timezone). Shares are fractions in [0, 1] (0.128 = 12.8%).
    late = df['hour'] < 4
    stats['late_night_pct'] = round(float(late.mean()), 4)
    stats['late_night_pct_sent'] = round(float(late[sent_mask].mean()), 4) if totals['sent'] else None
    stats['most_active_hour'] = int(df.groupby('hour').size().idxmax())
    stats['most_active_weekday'] = DAY_NAMES[int(df.groupby('day_of_week').size().idxmax())]

    # Pooled reply-time medians. Three decimals of a minute, so sub-minute medians display to the second.
    resp = _response_events(direct)
    you = resp.loc[resp['is_from_me'] == 1, 'minutes']
    them = resp.loc[resp['is_from_me'] == 0, 'minutes']
    stats['median_reply_min_you'] = round(float(you.median()), 3) if len(you) else None
    stats['median_reply_min_them'] = round(float(them.median()), 3) if len(them) else None
    stats['reply_counts'] = {'you': int(len(you)), 'them': int(len(them))}
    return stats


def find_mismatches(stats, df):
    """Totals that do not add up, as sentences. Always empty unless there is a bug."""
    direct, group = split_direct_group(df)
    d, g = stats['direct'], stats['group']
    total = stats['total_messages']
    checks = [
        ('direct + group', d['total'] + g['total'], total),
        ('sent + received', stats['total_sent'] + stats['total_received'], total),
        ('direct sent + received', d['sent'] + d['received'], d['total']),
        ('group sent + received', g['sent'] + g['received'], g['total']),
        ('sent in direct + group', d['sent'] + g['sent'], stats['total_sent']),
        ('sum over hours', int(df.groupby('hour').size().sum()), total),
        ('sum over years', int(df.groupby('year').size().sum()), total),
        ('sum over people', int(direct.groupby('contact_name').size().sum()), d['total']),
        ('sum over groups', int(group.groupby('chat_key').size().sum()) if len(group) else 0, g['total']),
        ('messages counted twice', int(df['message_id'].duplicated().sum()), 0),
    ]
    return [f"{what} is {got:,}, expected {want:,}" for what, got, want in checks if got != want]
