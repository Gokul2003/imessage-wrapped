"""Headline stats dict for the report (the `stats` kwarg of report.generate_report).

Every value is a plain Python type (int / float / str / None / dict) so it pickles and JSON-dumps.
"""
from collections import Counter

import pandas as pd

from analysis.content import text_series, extract_emojis, count_words
from analysis.temporal import get_longest_streaks

DAY_NAMES = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
EXCLUDED_KEYS = ('group_chat_msgs', 'reactions', 'unnamed_contact_msgs', 'one_sided_msgs')


def _iso(d):
    if d is None or (isinstance(d, float) and pd.isna(d)):
        return None
    return pd.Timestamp(d).date().isoformat()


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


def build_stats(df, mode, focus_year=None, excluded=None, streaks=None):
    """Compute the headline stats for the report scope `df` (already filtered to the focus year
    in year mode).

    excluded: counts of messages dropped by filters within the same scope.
    streaks: optional precomputed get_longest_streaks(df) result.
    """
    stats = {
        'mode': mode,
        'focus_year': int(focus_year) if (mode == 'year' and focus_year is not None) else None,
    }
    if df is None or df.empty:
        stats.update(total_messages=0, total_sent=0, total_received=0, total_contacts=0,
                     excluded={k: int((excluded or {}).get(k, 0)) for k in EXCLUDED_KEYS})
        return stats

    first_dt, last_dt = df['datetime'].min(), df['datetime'].max()
    first_date, last_date = first_dt.date(), last_dt.date()
    days = (last_date - first_date).days + 1
    total = int(len(df))
    sent_mask = df['is_from_me'] == 1
    sent = int(sent_mask.sum())

    stats.update(
        first_date=first_date.isoformat(),
        last_date=last_date.isoformat(),
        first_year=int(first_date.year),
        last_year=int(last_date.year),
        years_covered=int(df['year'].nunique()),
        days_in_range=int(days),
        active_days=int(df['date'].nunique()),
        total_messages=total,
        total_sent=sent,
        total_received=total - sent,
        total_contacts=int(df['contact_name'].nunique()),
        avg_per_day=round(total / days, 1) if days > 0 else None,
    )

    # Busiest day and who it was with
    per_day = df.groupby('date').size()
    busiest = per_day.idxmax()
    day_rows = df[df['date'] == busiest]
    day_top = day_rows['contact_name'].value_counts()
    stats['busiest_day'] = {
        'date': _iso(busiest),
        'count': int(per_day.max()),
        'top_contact': str(day_top.index[0]),
        'top_contact_count': int(day_top.iloc[0]),
    }

    # Longest streak of consecutive days where both of you texted
    if streaks is None:
        streaks = get_longest_streaks(df, top_n=1)
    if streaks is not None and not streaks.empty:
        top = streaks.sort_values('streak_length', ascending=False).iloc[0]
        stats['longest_streak'] = {
            'contact': str(top['contact_name']),
            'days': int(top['streak_length']),
            'start': _iso(top['start_date']),
            'end': _iso(top['end_date']),
        }

    # Text-derived stats on your sent messages (attachment placeholders removed)
    sent_text = text_series(df[sent_mask])
    emoji_counts = Counter()
    for t in sent_text:
        if t:
            emoji_counts.update(extract_emojis(t))
    if emoji_counts:
        e, c = emoji_counts.most_common(1)[0]
        stats['top_emoji'] = {'emoji': e, 'count': int(c), 'scope': 'sent'}
    stats['words_sent'] = int(sum(count_words(t) for t in sent_text if t))

    # Time of day (local timezone). Shares are fractions in [0, 1] (0.128 = 12.8%).
    late = df['hour'] < 4
    stats['late_night_pct'] = round(float(late.mean()), 4)
    stats['late_night_pct_sent'] = round(float(late[sent_mask].mean()), 4) if sent else None
    stats['most_active_hour'] = int(df['hour'].value_counts().idxmax())
    stats['most_active_weekday'] = DAY_NAMES[int(df['day_of_week'].value_counts().idxmax())]

    # Pooled reply-time medians
    resp = _response_events(df)
    you = resp.loc[resp['is_from_me'] == 1, 'minutes']
    them = resp.loc[resp['is_from_me'] == 0, 'minutes']
    # Three decimals of a minute so sub-minute medians display to the second
    stats['median_reply_min_you'] = round(float(you.median()), 3) if len(you) else None
    stats['median_reply_min_them'] = round(float(them.median()), 3) if len(them) else None
    stats['reply_counts'] = {'you': int(len(you)), 'them': int(len(them))}

    exc = {k: int(v) for k, v in (excluded or {}).items()}
    for k in EXCLUDED_KEYS:
        exc.setdefault(k, 0)
    stats['excluded'] = exc
    return stats
