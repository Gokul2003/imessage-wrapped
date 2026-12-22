"""Written insights about your relationships (the `insights` kwarg of report.generate_report).

They are about people, so they use direct chats only. The one exception is how much you text overall.
"""
import numpy as np
import pandas as pd

from analysis.content import is_question, text_series
from analysis.people import calculate_response_times
from config import MIN_RESPONSES_FOR_RESPONSE_STATS

# Burst relationships only count as "faded" after this much silence
BURST_FADED_DAYS = 180


def _fmt_minutes(m):
    """Human-friendly duration from minutes."""
    if m is None or not np.isfinite(m):
        return "?"
    if m < 1:
        return f"{m * 60:.0f} sec"
    if m < 90:
        return f"{m:.0f} min"
    return f"{m / 60:.1f} hr"


def _pct(x):
    return f"{x * 100:.1f}%" if x < 0.01 else f"{x * 100:.0f}%"


def _calendar_position(dt):
    """Month, day and time as one number (612150000 = Jun 12, 15:00:00), for year-to-date clipping.
    Not the day of the year: after February that is one day off in leap years."""
    return ((dt.dt.month * 100 + dt.dt.day) * 10**6
            + dt.dt.hour * 10**4 + dt.dt.minute * 100 + dt.dt.second)


def build_insights(direct, everything, focus_year, year_mode):
    """Returns ({'ai_insights': [(title, text), ...]}, window).

    direct: direct rows of every year. everything: direct and group rows of every year.
    window: the years the insights look at, for stats['insight_window'].
    """
    y0, y1, y2 = years = [focus_year - 2, focus_year - 1, focus_year]
    last = everything['datetime'].max()

    # Year-over-year comparisons: when the focus year is the latest (partial) year in the data,
    # every year is clipped to the same point in the calendar (year-to-date)
    ytd = focus_year == last.year and (last.month, last.day) != (12, 31)
    cutoff = _calendar_position(pd.Series([last])).iloc[0]
    through = f"Jan 1–{last.strftime('%b')} {last.day}" if ytd else None

    def comparable(df):
        df = df[df['year'].isin(years)]
        return df[_calendar_position(df['datetime']) <= cutoff] if ytd else df

    so_far = " so far" if ytd else ""
    note = f" (comparing {through} of each year)" if ytd else ""

    out = []
    if len(direct):
        counts = (comparable(direct).groupby(['contact_name', 'year']).size()
                  .unstack(fill_value=0).reindex(columns=years, fill_value=0))
        out += _changes(counts, years, so_far, note)
        # Patterns cover the report scope: the focus year in year mode, the last three years otherwise
        recent = direct[direct['year'].isin([y2] if year_mode else years)]
        label = f"{y2}" if year_mode else f"{y0}–{y2}"
        out += _timing(recent, label, counts.index[counts[y2] > 500])
        out += _reply_gaps(recent, label)
    out += _own_volume(comparable(everything), y0, y2, so_far, note)
    if len(direct):
        if not year_mode:
            out += _steady_or_brief(direct, last)
        out += _wording(recent)

    window = {'start_year': y2 if year_mode else y0, 'end_year': y2, 'yoy_years': years,
              'ytd': bool(ytd), 'through': through}
    return {'ai_insights': out}, window


def _changes(counts, years, so_far, note):
    """Who grew, came back or faded over the three years. counts: people x years."""
    y0, y1, y2 = years
    out = []
    growth = counts[y2] - counts[y1]
    for name in growth[growth > 1000].sort_values(ascending=False).head(3).index:
        old, new = int(counts.loc[name, y1]), int(counts.loc[name, y2])
        if old < 100:  # Truly new relationship
            out.append((
                f"New Major Relationship: {name}",
                f"From {old} messages in {y1} to {new:,} in {y2}{so_far}{note}. This person went from barely on your radar to one of your most frequent contacts."
            ))
        else:
            out.append((
                f"Relationship Intensified: {name}",
                f"Jumped from {old:,} messages in {y1} to {new:,} in {y2}{so_far} (+{new-old:,}){note}. Something changed significantly in this relationship."
            ))

    comebacks = counts[(counts[y0] > 1000) & (counts[y1] < counts[y0] * 0.3) & (counts[y2] > counts[y0] * 0.8)]
    for name in comebacks.index:
        a, b, c = (int(counts.loc[name, y]) for y in years)
        out.append((
            f"The Comeback: {name}",
            f"A friendship that nearly went silent. {a:,} msgs in {y0}, dropped to just {b} in {y1}, then roared back to {c:,} in {y2}{so_far}{note}."
        ))

    top = counts.loc[counts[y0].sort_values(ascending=False).head(15).index]
    for name in top[(top[y0] > 500) & (top[y2] < 50)].index[:2]:
        out.append((
            f"Faded Connection: {name}",
            f"Once a top contact with {int(counts.loc[name, y0]):,} messages in {y0}, now down to just {int(counts.loc[name, y2])} in {y2}{so_far}{note}. This relationship has gone quiet."
        ))
    return out


def _timing(df, label, big_now):
    """Late-night and work-hours relationships."""
    out = []
    total = df.groupby('contact_name').size()

    late_counts = df[df['hour'] < 4].groupby('contact_name').size()
    late_pct = (late_counts / total).dropna()
    late_heavy = late_pct[(late_pct > 0.15) & (total.reindex(late_pct.index) > 200)]
    if not late_heavy.empty:
        name = late_heavy.sort_values(ascending=False).index[0]
        out.append((
            f"Late Night Confidant: {name}",
            f"{late_heavy[name] * 100:.0f}% of your conversation with them ({int(late_counts[name]):,} of {int(total[name]):,} messages, {label}) happens between midnight and 4am. This is your go-to person for those sleepless nights."
        ))
    else:
        sent = df[df['is_from_me'] == 1]
        late_sent = sent[sent['hour'] < 4].groupby('contact_name').size()
        late_sent_pct = (late_sent / sent.groupby('contact_name').size()).dropna()
        high_late = late_sent_pct[(late_sent_pct > 0.1) & (late_sent.reindex(late_sent_pct.index) > 50)]
        if not high_late.empty:
            name = high_late.sort_values(ascending=False).index[0]
            out.append((
                f"3am Thoughts: {name}",
                f"{high_late[name] * 100:.0f}% of the messages you send them ({int(late_sent[name]):,}, {label}) go out between midnight and 4am. When you can't sleep, this is who you reach for."
            ))

    # Big this year and mostly 9-6 on weekdays
    is_work = (df['hour'] >= 9) & (df['hour'] < 18) & (df['day_of_week'] < 5)
    work_ratio = (df[is_work].groupby('contact_name').size() / total).dropna()
    work_heavy = work_ratio[(work_ratio > 0.75) & work_ratio.index.isin(big_now)]
    for name in work_heavy.sort_values(ascending=False).head(2).index:
        out.append((
            f"Professional Relationship: {name}",
            f"{work_ratio[name] * 100:.0f}% of your {int(total[name]):,} messages with them ({label}) land during work hours (9am–6pm weekdays). This relationship lives in your professional life."
        ))
    return out


def _reply_gaps(df, label):
    """One side answers much faster (medians, enough replies on both sides)."""
    out = []
    total = df.groupby('contact_name').size()
    rt = calculate_response_times(df).set_index('contact_name')
    rt = rt.dropna(subset=['your_response_time_min', 'their_response_time_min'])
    rt = rt[(rt['your_response_count'] >= MIN_RESPONSES_FOR_RESPONSE_STATS)
            & (rt['their_response_count'] >= MIN_RESPONSES_FOR_RESPONSE_STATS)
            & (rt['your_response_time_min'] > 0) & (rt['their_response_time_min'] > 0)]
    rt = rt[rt.index.isin(total[total > 300].index)].copy()
    rt['ratio'] = rt['their_response_time_min'] / rt['your_response_time_min']

    eager = rt[rt['ratio'] > 3].sort_values('ratio', ascending=False)
    if not eager.empty:
        name = eager.index[0]
        you_t, them_t = rt.loc[name, 'your_response_time_min'], rt.loc[name, 'their_response_time_min']
        out.append((
            f"You're Eager: {name}",
            f"You typically reply in {_fmt_minutes(you_t)}, they take {_fmt_minutes(them_t)} (median, {label}). You're {them_t / you_t:.1f}x faster to respond."
        ))

    patient = rt[rt['ratio'] < 1 / 3].sort_values('ratio')
    if not patient.empty:
        name = patient.index[0]
        you_t, them_t = rt.loc[name, 'your_response_time_min'], rt.loc[name, 'their_response_time_min']
        out.append((
            f"They're Waiting: {name}",
            f"They typically reply in {_fmt_minutes(them_t)}, you take {_fmt_minutes(you_t)} (median, {label}). They're {you_t / them_t:.1f}x faster than you."
        ))
    return out


def _own_volume(everything, y0, y2, so_far, note):
    """How much more you text than two years ago, direct and group together like the headline totals."""
    sent = everything[everything['is_from_me'] == 1].groupby('year').size()
    before, now = int(sent.get(y0, 0)), int(sent.get(y2, 0))
    if not before or now <= before * 1.3:
        return []
    return [(
        "Your Texting Has Exploded",
        f"You sent {now:,} messages in {y2}{so_far} vs {before:,} in {y0}{note}. That's a {(now / before - 1) * 100:.0f}% increase in how much you text."
    )]


def _steady_or_brief(direct, last):
    """Friendships that held for years, and intense ones that ended (all-time report only)."""
    out = []
    by_year = direct.groupby(['contact_name', 'year']).size().unstack(fill_value=0)
    by_year = by_year[by_year.sum(axis=1) >= 500]  # Only people with significant history
    if by_year.empty:
        return out
    people = pd.DataFrame({
        'total': by_year.sum(axis=1),
        'years_active': (by_year > 50).sum(axis=1),  # Years with meaningful contact
        'max_year': by_year.idxmax(axis=1),
        'max_year_msgs': by_year.max(axis=1),
    })
    people['concentration'] = people['max_year_msgs'] / people['total']
    people['days_quiet'] = (last - direct.groupby('contact_name')['datetime'].max()).dt.days

    steady = people[(people['years_active'] >= 5) & (people['concentration'] < 0.4)]
    if not steady.empty:
        out.append((
            "Your Ride-or-Dies",
            "These friendships have stayed consistent across 5+ years without major peaks or valleys:"
        ))
        for p in steady.sort_values('total', ascending=False).head(4).itertuples():
            out.append((
                f"Consistent: {p.Index}",
                f"{p.total:,} total messages, with 50+ in each of {p.years_active} years. Peak year ({p.max_year}) was only {p.concentration*100:.0f}% of total - steady throughout."
            ))

    # Intense bursts that actually ended: peak before the latest year and quiet for months
    bursts = people[(people['concentration'] > 0.7) & (people['max_year'] < last.year)
                    & (people['days_quiet'] > BURST_FADED_DAYS)]
    if not bursts.empty:
        out.append((
            "Intense But Brief",
            "These relationships burned bright for a moment then faded:"
        ))
        for p in bursts.sort_values(['concentration', 'total'], ascending=False).head(4).itertuples():
            out.append((
                f"Burst: {p.Index}",
                f"{p.concentration*100:.0f}% of your {p.total:,} messages were in {p.max_year} ({p.max_year_msgs:,} that year). A concentrated chapter of your life."
            ))
    return out


def _wording(df):
    """How you write to different people (your sent messages that have text; attachments ignored)."""
    out = []
    counts = df.groupby('contact_name').size()
    known = counts[counts >= 100].index
    close = counts[counts >= 500].index

    sent = df[(df['is_from_me'] == 1) & df['contact_name'].isin(known)].copy()
    sent['ctext'] = text_series(sent)
    sent = sent[sent['ctext'] != '']
    if sent.empty:
        return out
    low = sent['ctext'].str.lower().str.replace('\u2019', "'", regex=False)

    sent['has_question'] = sent['ctext'].apply(is_question)
    sent['msg_length'] = sent['ctext'].str.len()
    for column, pattern in {
        'i_count': r"\b(?:i|me|my|mine|myself|im|ive|ill)\b",
        'you_count': r"\b(?:you|your|yours|yourself|u|ur|ya|yall|y'all)\b",
        'we_count': r"\b(?:we|us|our|ours|ourselves)\b",
        'vulnerable': r'\b(?:feel|feeling|worried|scared|anxious|stressed|sad|upset|hurt|afraid|lonely)\b',
        'advice': r'\bshould i\b|\bwhat do you think\b|\badvice\b|\bwhat should\b|\bdo you think\b|\bwhat do u think\b|\bdo u think\b',
        'intellectual': r'\b(?:think|interesting|wonder|idea|argument|reason|theory|concept)\b',
    }.items():
        sent[column] = low.str.count(pattern)

    g = sent.groupby('contact_name')
    n_text = g.size()
    question_rate = g['has_question'].mean()
    avg_length = g['msg_length'].mean()
    vulnerable_rate = g['vulnerable'].mean()
    advice_rate = g['advice'].mean()
    intellectual_rate = g['intellectual'].mean()
    sums = g[['i_count', 'you_count', 'we_count']].sum()

    # Who you go to for advice; who you rarely ask questions
    advice_seekers = advice_rate[advice_rate.index.isin(close) & (advice_rate >= 0.01)].nlargest(3)
    if not advice_seekers.empty:
        out.append((
            "Your Advisors",
            f"You seek advice and opinions most from: {', '.join(advice_seekers.index)}. These are relationships where you're uncertain and looking for guidance."
        ))

    declarative = question_rate[question_rate.index.isin(close)].nsmallest(3)
    if not declarative.empty:
        parts = [f"{n} ({_pct(question_rate[n])} questions)" if i == 0 else f"{n} ({_pct(question_rate[n])})"
                 for i, n in enumerate(declarative.index)]
        listed = parts[0] if len(parts) == 1 else ', '.join(parts[:-1]) + f", and {parts[-1]}"
        out.append((
            "No Questions Asked",
            f"With {listed}, you rarely ask questions (your overall rate is {_pct(sent['has_question'].mean())}). You're declarative, certain, just sharing rather than seeking."
        ))

    # Self-focused vs other-focused: total I/me/my vs you/u/your, with enough of each
    enough = sums[(sums['i_count'] >= 30) & (sums['you_count'] >= 30) & sums.index.isin(close)]
    i_you_ratio = enough['i_count'] / enough['you_count']
    if not i_you_ratio.empty:
        name, ratio = i_you_ratio.idxmax(), i_you_ratio.max()
        if ratio > 1.5:
            out.append((
                f"It's About You: {name}",
                f"You use 'I/me/my' {ratio:.1f}x as often as 'you/u/your' in this relationship. This might be a space where you process your own life out loud."
            ))
        name, ratio = i_you_ratio.idxmin(), i_you_ratio.min()
        if ratio < 0.7:
            out.append((
                f"Focused on Them: {name}",
                f"You use 'you/u/your' {1 / ratio:.1f}x as often as 'I/me/my' here. This relationship is oriented around them - their life, their needs, their updates."
            ))

    # Emotional vulnerability patterns
    most_vulnerable = vulnerable_rate.nlargest(3)
    if most_vulnerable.iloc[0] > 0.02:
        out.append((
            "Where You're Vulnerable",
            f"Your most emotionally open conversations (feeling words like worried, scared, stressed) are with: {', '.join(most_vulnerable.index)}. These people see a side of you others don't."
        ))

    # Intellectual sparring partners
    most_intellectual = intellectual_rate[intellectual_rate.index.isin(close) & (intellectual_rate >= 0.01)].nlargest(3)
    if not most_intellectual.empty:
        out.append((
            "Your Intellectual Sparring Partners",
            f"Highest density of 'think', 'interesting', 'idea', 'argument': {', '.join(most_intellectual.index)}. These are the people you do your thinking with."
        ))

    # Collaborative "we" relationships
    we_ok = sums[(sums['i_count'] >= 30) & sums.index.isin(close)]
    most_collaborative = (we_ok['we_count'] / we_ok['i_count']).nlargest(3)
    if not most_collaborative.empty and most_collaborative.iloc[0] > 0.15:
        out.append((
            "Partnership Mode",
            f"You use 'we/us/our' most with: {', '.join(most_collaborative.index)}. These feel like true partnerships - you're building something together, not just talking."
        ))

    # Shortest average among people with 500+ messages
    shortest = avg_length[avg_length.index.isin(close)].nsmallest(1)
    if not shortest.empty:
        name = shortest.index[0]
        out.append((
            f"Rapid Fire: {name}",
            f"Your messages to them average {shortest.iloc[0]:.0f} characters across {int(n_text[name]):,} texts. This is staccato conversation - quick exchanges, not essays."
        ))
    return out
