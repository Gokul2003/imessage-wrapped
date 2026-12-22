"""Main orchestration script for iMessage Wrapped."""
import calendar
import json
import os
import pickle
import re

import numpy as np
import pandas as pd

from config import (
    DATA_DIR,
    EXCLUDED_CONTACTS,
    MIN_TWO_WAY_RATIO,
    MIN_MESSAGES_FOR_SENTIMENT,
    MIN_RESPONSES_FOR_RESPONSE_STATS,
)
from extract import extract_messages, get_excluded_message_log, get_own_handles_from_db
from contacts import (
    get_contacts_from_macos,
    get_me_card_handles,
    create_contact_mappings,
    save_contact_mappings,
    load_contact_overrides,
    prompt_for_unresolved,
    resolve_contact_key,
)
from analysis.people import (
    get_top_contacts_alltime,
    get_top_contacts_by_year,
    calculate_lopsidedness,
    get_conversation_initiator_stats,
    calculate_response_times,
    find_rising_stars,
    find_faded_connections,
    get_message_volume_over_time,
)
from analysis.temporal import (
    get_hour_day_heatmap,
    get_peak_hours_by_year,
    get_yearly_volume,
    get_longest_streaks,
)
from analysis.content import (
    get_top_emojis_by_year,
    get_emoji_by_contact,
    get_question_ratio_by_year,
    get_question_ratio_by_contact,
    get_sentiment_by_contact,
    get_top_phrases_by_year,
    get_unique_words_by_year,
    get_topics_by_year,
    get_topics_by_contact,
    add_sentiment_to_df,
    is_question,
    text_series,
)
from analysis.summary import build_stats
from visualize import (
    create_bump_chart,
    create_stacked_area,
    create_lopsidedness_scatter,
    create_hour_day_heatmap,
    create_yearly_volume_bar,
    create_peak_hours_small_multiples,
    create_sentiment_bar,
    create_emoji_grid,
    create_question_ratio_line,
    create_monthly_top_contacts,
)
from report import generate_report, save_report

# Burst relationships only count as "faded" after this much silence
BURST_FADED_DAYS = 180


def is_phone_or_code(name):
    """True for names that are really an unresolved handle: numbers, short codes, emails."""
    if not name:
        return True
    name_str = str(name).strip()
    if not name_str or name_str.lower() == 'unknown':
        return True
    if '@' in name_str:  # unresolved email handle
        return True
    # If it's all digits, it's a phone number or short code
    if name_str.isdigit():
        return True
    # If it starts with +, it's a phone number
    if name_str.startswith('+'):
        return True
    # If it's mostly digits (more than 50% digits), treat as number
    digits = re.sub(r'\D', '', name_str)
    if len(digits) > 0 and len(digits) / len(name_str) > 0.5:
        return True
    return False


def fmt_minutes(m):
    """Human-friendly duration from minutes."""
    if m is None or not np.isfinite(m):
        return "?"
    if m < 1:
        return f"{m * 60:.0f} sec"
    if m < 90:
        return f"{m:.0f} min"
    return f"{m / 60:.1f} hr"


def seconds_into_year(dt):
    """Seconds since Jan 1 00:00 of the row's own (local) year, for year-to-date clipping."""
    return ((dt.dt.day_of_year - 1) * 86400 + dt.dt.hour * 3600 + dt.dt.minute * 60 + dt.dt.second)


def warn_shared_names(df, contacts_map, card_ids, overrides):
    """Warn when one display name is backed by several Contacts cards with overlapping activity
    (possibly two different people merged under one name)."""
    if not card_ids:
        return
    ids = df['contact_id'].astype(str).unique()
    id_to_card = {}
    for cid in ids:
        if overrides and (cid in overrides or cid.lower() in overrides):
            continue
        key = resolve_contact_key(cid, contacts_map)
        if key is not None and key in card_ids:
            id_to_card[cid] = card_ids[key]
    if not id_to_card:
        return
    tmp = df[['contact_name', 'contact_id', 'datetime']].copy()
    tmp['card'] = tmp['contact_id'].astype(str).map(id_to_card)
    tmp = tmp.dropna(subset=['card'])
    multi = tmp.groupby('contact_name')['card'].nunique()
    multi = multi[multi > 1].index
    flagged = 0
    for name in multi:
        spans = tmp[tmp['contact_name'] == name].groupby('card')['datetime'].agg(['min', 'max', 'size'])
        spans = spans.sort_values('min')
        # A card overlaps if it starts before an earlier card's activity ended
        overlap = (spans['min'] < spans['max'].cummax().shift(1)).any()
        if overlap:
            flagged += 1
            sizes = ' + '.join(f"{n:,}" for n in spans['size'].sort_values(ascending=False))
            print(f"  Note: '{name}' combines {len(spans)} Contacts cards with overlapping activity "
                  f"({sizes} msgs). If they are different people, split them in contacts_overrides.json.")
    if len(multi):
        print(f"Names backed by more than one Contacts card: {len(multi)} ({flagged} with overlapping activity)")


def main(year=None):
    year_mode = year is not None
    print("=" * 60)
    print("iMessage Wrapped Generator")
    print("=" * 60)

    # Step 1: Extract messages
    print("\n[1/8] Extracting messages...")
    own_handles = get_own_handles_from_db() | get_me_card_handles()
    print(f"Your own handles (self-chats excluded): {len(own_handles)}")
    df, dropped_in_extract = extract_messages(exclude_handles=own_handles, return_dropped=True)
    drop_logs = [dropped_in_extract, get_excluded_message_log()]

    def log_drop(mask, reason):
        d = df.loc[mask, ['message_id', 'year']].copy()
        d['reason'] = reason
        drop_logs.append(d)
        return int(mask.sum())

    # Step 2: Resolve contacts
    print("\n[2/8] Resolving contacts...")
    contacts_map, card_ids = get_contacts_from_macos(return_card_ids=True)
    overrides = load_contact_overrides()
    mappings = create_contact_mappings(df, contacts_map, overrides)
    save_contact_mappings(mappings)
    df['contact_name'] = df['contact_id'].astype(str).map(mappings)

    # Filter out excluded contacts (self, businesses, etc.)
    excluded_names = {c.lower() for c in EXCLUDED_CONTACTS}
    mask = df['contact_name'].str.lower().isin(excluded_names)
    print(f"\nFiltered out excluded contacts: {log_drop(mask, 'excluded_contact'):,} messages removed")
    df = df[~mask]

    # Unresolved handles (phone numbers, short codes, emails) are dropped. List the biggest
    # two-way ones so they can be named in contacts_overrides.json.
    unresolved_ids = {cid for cid, name in mappings.items() if name == cid or is_phone_or_code(name)}
    unresolved_mappings = {cid: (cid if cid in unresolved_ids else name) for cid, name in mappings.items()}
    unresolved_top = prompt_for_unresolved(df, unresolved_mappings, top_n=25, two_way_only=True)
    if unresolved_top:
        print("Top unresolved two-way handles (add names in contacts_overrides.json to include them):")
        for contact_id, count in unresolved_top[:10]:
            print(f"  {contact_id}: {count:,} messages")
        with open(DATA_DIR / "unresolved_handles.json", 'w') as f:
            json.dump([{'handle': h, 'messages': n} for h, n in unresolved_top], f, indent=2)

    mask = df['contact_id'].astype(str).isin(unresolved_ids)
    print(f"Filtered out unnamed contacts (numbers/codes/emails): {log_drop(mask, 'unnamed_contact'):,} messages removed")
    df = df[~mask]

    # Filter out one-sided contacts (notifications, etc.)
    contact_stats = df.groupby('contact_name').agg(
        total=('message_id', 'count'),
        sent=('is_from_me', 'sum')
    )
    contact_stats['received'] = contact_stats['total'] - contact_stats['sent']
    contact_stats['sent_ratio'] = contact_stats['sent'] / contact_stats['total']

    # Keep contacts where both sent and received are at least MIN_TWO_WAY_RATIO of total
    two_way_contacts = contact_stats[
        (contact_stats['sent_ratio'] >= MIN_TWO_WAY_RATIO) &
        (contact_stats['sent_ratio'] <= (1 - MIN_TWO_WAY_RATIO))
    ].index.tolist()

    mask = ~df['contact_name'].isin(two_way_contacts)
    print(f"Filtered out one-sided contacts: {log_drop(mask, 'one_sided'):,} messages removed")
    df = df[~mask].copy()
    print(f"Remaining: {len(df):,} messages with {df['contact_name'].nunique()} contacts")

    warn_shared_names(df, contacts_map, card_ids, overrides)

    df_all = df
    last_dt = df_all['datetime'].max()
    data_last_year = int(last_dt.year)
    # Focus year: the requested year, or the latest year in the data for the all-time report
    FY = year if year_mode else data_last_year
    Y0, Y1, Y2 = FY - 2, FY - 1, FY
    if year_mode:
        df = df_all[df_all['year'] == FY].copy()
        print(f"Year filter {FY}: {len(df):,} messages with {df['contact_name'].nunique()} contacts")
        if df.empty:
            raise SystemExit(f"No messages in {FY}.")

    # Step 3: People analysis
    print("\n[3/8] Analyzing relationships...")
    top_contacts = get_top_contacts_alltime(df)
    top_by_year = get_top_contacts_by_year(df)
    lopsidedness = calculate_lopsidedness(df)
    initiators = get_conversation_initiator_stats(df)
    response_times = calculate_response_times(df)

    top_names = top_contacts['contact_name'].head(10).tolist()
    # Every contact: create_stacked_area keeps the top people and folds the rest into "N others"
    monthly_volume = get_message_volume_over_time(df, contacts=df['contact_name'].unique().tolist())

    # Step 4: Temporal analysis
    print("\n[4/8] Analyzing temporal patterns...")
    heatmap_data = get_hour_day_heatmap(df)
    peak_hours, hourly_by_year = get_peak_hours_by_year(df)
    yearly_volume = get_yearly_volume(df)
    streaks = get_longest_streaks(df)

    # Step 5: Content analysis
    print("\n[5/8] Analyzing content (this may take a while)...")
    # Exact per-year counts for the report (summed for all-time); top 10 per year for the grid chart
    emoji_counts = get_top_emojis_by_year(df, top_n=None)
    emojis_by_year = emoji_counts[emoji_counts['rank'] <= 10]
    emojis_by_contact = get_emoji_by_contact(df)
    question_ratio = get_question_ratio_by_year(df)
    question_by_contact = get_question_ratio_by_contact(df)

    print("  - Computing sentiment...")
    df = add_sentiment_to_df(df)
    sentiment_by_contact = get_sentiment_by_contact(df, min_messages=MIN_MESSAGES_FOR_SENTIMENT)

    print("  - Extracting phrases...")
    phrases = get_top_phrases_by_year(df)
    unique_words = get_unique_words_by_year(df)

    print("  - Topic modeling...")
    topics_by_year = get_topics_by_year(df)
    topics_by_contact = get_topics_by_contact(df, contacts=top_names[:10])

    # Step 6: Save data for follow-up queries
    print("\n[6/8] Saving data for follow-up queries...")
    if not year_mode:
        df.to_parquet(DATA_DIR / "messages.parquet")
        sentiment_by_contact.to_parquet(DATA_DIR / "sentiment_scores.parquet")
        topics_by_year.to_parquet(DATA_DIR / "topics.parquet")

        yearly_stats = {
            'yearly_volume': yearly_volume.to_dict('records'),
            'top_by_year': top_by_year.to_dict('records'),
            'peak_hours': peak_hours.to_dict('records'),
        }
        with open(DATA_DIR / "yearly_stats.json", 'w') as f:
            json.dump(yearly_stats, f, indent=2, default=str)

    # Focus-year deep dive (kwarg names keep their historical "_2025" suffix)
    print(f"\n[6.5/8] Generating {FY} deep dive...")
    df_fy = df_all[df_all['year'] == FY].copy()

    top_fy = df_fy.groupby('contact_name').agg(
        total_messages=('message_id', 'count'),
        sent=('is_from_me', 'sum'),
    ).reset_index()
    top_fy['received'] = top_fy['total_messages'] - top_fy['sent']
    top_fy = top_fy.sort_values('total_messages', ascending=False).head(10)

    df_fy['month'] = df_fy['datetime'].dt.month
    df_fy['month_name'] = df_fy['datetime'].dt.strftime('%b')

    monthly_top = df_fy.groupby(['month', 'month_name', 'contact_name']).size().reset_index(name='count')
    monthly_top['rank'] = monthly_top.groupby('month')['count'].rank(ascending=False, method='first')
    monthly_top_1 = monthly_top[monthly_top['rank'] == 1].sort_values('month')

    # Who you reply to fastest in the focus year (median, with enough replies to be meaningful)
    response_times_fy = calculate_response_times(df_fy)
    fastest_responses_fy = []
    if not response_times_fy.empty:
        valid = response_times_fy.dropna(subset=['your_response_time_min'])
        valid = valid[valid['your_response_count'] >= MIN_RESPONSES_FOR_RESPONSE_STATS]
        if not valid.empty:
            fastest = valid.sort_values('your_response_time_min').head(3)
            fastest_responses_fy = [
                {'contact_name': row['contact_name'], 'response_time_min': row['your_response_time_min'],
                 'responses': int(row['your_response_count'])}
                for _, row in fastest.iterrows()
            ]

    # Step 7: Generate visualizations
    print("\n[7/8] Generating visualizations...")
    charts = {
        'stacked_area': create_stacked_area(monthly_volume),
        'lopsidedness': create_lopsidedness_scatter(lopsidedness.head(30)),
        'heatmap': create_hour_day_heatmap(heatmap_data),
        'yearly_volume': create_yearly_volume_bar(yearly_volume),
        'peak_hours': create_peak_hours_small_multiples(hourly_by_year),
        'sentiment_best': create_sentiment_bar(sentiment_by_contact, title="Best Vibes", top_n=15),
        'sentiment_worst': create_sentiment_bar(sentiment_by_contact, title="Worst Vibes", top_n=15, worst=True),
        'emoji_grid': create_emoji_grid(emojis_by_year),
        'question_ratio': create_question_ratio_line(question_ratio),
        'fastest_responses_2025': fastest_responses_fy,
    }
    if year_mode:
        charts['monthly_top'] = create_monthly_top_contacts(monthly_top_1, title=f"Top Contact Each Month ({FY})")
        monthly_vol = df.assign(m=df['datetime'].dt.month).groupby('m').agg(
            total=('message_id', 'count'), sent=('is_from_me', 'sum')).reset_index()
        monthly_vol['received'] = monthly_vol['total'] - monthly_vol['sent']
        monthly_vol['year'] = monthly_vol['m'].map(lambda m: calendar.month_abbr[int(m)])
        charts['yearly_volume'] = create_yearly_volume_bar(monthly_vol, title=f"Messages Per Month ({FY})")
        charts['yearly_volume'].update_layout(xaxis_title='Month')

    # Build insights about relationship dynamics
    print("  - Generating relationship insights...")
    insights = {'ai_insights': []}
    add = insights['ai_insights'].append

    # Year-over-year comparisons use Y0..Y2. When the focus year is the latest (partial) year in
    # the data, every year is clipped to the same point in the calendar (year-to-date).
    df_window = df_all[df_all['year'].isin([Y0, Y1, Y2])].copy()
    ytd = (FY == data_last_year) and not (last_dt.month == 12 and last_dt.day == 31)
    if ytd:
        cutoff = seconds_into_year(pd.Series([last_dt])).iloc[0]
        df_yoy = df_window[seconds_into_year(df_window['datetime']) <= cutoff]
        through = f"Jan 1–{last_dt.strftime('%b')} {last_dt.day}"
        ytd_note = f" (comparing {through} of each year)"
        so_far = " so far"
    else:
        df_yoy = df_window
        through, ytd_note, so_far = None, "", ""

    yearly_counts = (df_yoy.groupby(['contact_name', 'year']).size()
                     .unstack(fill_value=0)
                     .reindex(columns=[Y0, Y1, Y2], fill_value=0))

    # 1. Dramatic relationship changes - people who exploded in Y2
    change = yearly_counts[Y2] - yearly_counts[Y1]
    explosions = change[change > 1000].sort_values(ascending=False)
    for name in explosions.head(3).index:
        old = int(yearly_counts.loc[name, Y1])
        new = int(yearly_counts.loc[name, Y2])
        if old < 100:  # Truly new relationship
            add((
                f"New Major Relationship: {name}",
                f"From {old} messages in {Y1} to {new:,} in {Y2}{so_far}{ytd_note}. This person went from barely on your radar to one of your most frequent contacts."
            ))
        else:
            add((
                f"Relationship Intensified: {name}",
                f"Jumped from {old:,} messages in {Y1} to {new:,} in {Y2}{so_far} (+{new-old:,}){ytd_note}. Something changed significantly in this relationship."
            ))

    # 2. The "comeback" pattern - dropped then came back
    comebacks = yearly_counts[
        (yearly_counts[Y0] > 1000) &
        (yearly_counts[Y1] < yearly_counts[Y0] * 0.3) &
        (yearly_counts[Y2] > yearly_counts[Y0] * 0.8)
    ]
    for name in comebacks.index:
        a, b, c = (int(yearly_counts.loc[name, y]) for y in (Y0, Y1, Y2))
        add((
            f"The Comeback: {name}",
            f"A friendship that nearly went silent. {a:,} msgs in {Y0}, dropped to just {b} in {Y1}, then roared back to {c:,} in {Y2}{so_far}{ytd_note}."
        ))

    # 3. Complete fadeouts - top 15 in Y0, nearly zero now
    top_y0 = yearly_counts[Y0].sort_values(ascending=False).head(15).index
    fadeouts = yearly_counts.loc[top_y0]
    fadeouts = fadeouts[(fadeouts[Y0] > 500) & (fadeouts[Y2] < 50)]
    for name in fadeouts.index[:2]:
        a = int(yearly_counts.loc[name, Y0])
        c = int(yearly_counts.loc[name, Y2])
        add((
            f"Faded Connection: {name}",
            f"Once a top contact with {a:,} messages in {Y0}, now down to just {c} in {Y2}{so_far}{ytd_note}. This relationship has gone quiet."
        ))

    # Pattern insights cover the report scope: the focus year in year mode, Y0..Y2 otherwise
    if year_mode:
        df_recent = df.copy()
        window_label = f"{FY}"
    else:
        df_recent = df_window
        window_label = f"{Y0}–{Y2}"
    total = df_recent.groupby('contact_name').size()

    # 4. Late night confidant (one late-night insight only)
    late_mask = df_recent['hour'] < 4
    late_counts = df_recent[late_mask].groupby('contact_name').size()
    late_pct = (late_counts / total).dropna()
    late_heavy = late_pct[(late_pct > 0.15) & (total.reindex(late_pct.index) > 200)]
    if not late_heavy.empty:
        name = late_heavy.sort_values(ascending=False).index[0]
        add((
            f"Late Night Confidant: {name}",
            f"{late_heavy[name] * 100:.0f}% of your conversation with them ({int(late_counts[name]):,} of {int(total[name]):,} messages, {window_label}) happens between midnight and 4am. This is your go-to person for those sleepless nights."
        ))
    else:
        sent_recent = df_recent[df_recent['is_from_me'] == 1]
        late_sent = sent_recent[sent_recent['hour'] < 4].groupby('contact_name').size()
        late_sent_pct = (late_sent / sent_recent.groupby('contact_name').size()).dropna()
        high_late = late_sent_pct[(late_sent_pct > 0.1) & (late_sent.reindex(late_sent_pct.index) > 50)]
        if not high_late.empty:
            name = high_late.sort_values(ascending=False).index[0]
            add((
                f"3am Thoughts: {name}",
                f"{high_late[name] * 100:.0f}% of the messages you send them ({int(late_sent[name]):,}, {window_label}) go out between midnight and 4am. When you can't sleep, this is who you reach for."
            ))

    # 5. Work hours relationships (big in Y2 and mostly 9-6 on weekdays)
    is_work = (df_recent['hour'] >= 9) & (df_recent['hour'] < 18) & (df_recent['datetime'].dt.day_of_week < 5)
    work_ratio = (df_recent[is_work].groupby('contact_name').size() / total).dropna()
    big_now = yearly_counts[yearly_counts[Y2] > 500].index
    work_heavy = work_ratio[(work_ratio > 0.75) & work_ratio.index.isin(big_now)]
    for name in work_heavy.sort_values(ascending=False).head(2).index:
        add((
            f"Professional Relationship: {name}",
            f"{work_ratio[name] * 100:.0f}% of your {int(total[name]):,} messages with them ({window_label}) land during work hours (9am–6pm weekdays). This relationship lives in your professional life."
        ))

    # 6. Response time asymmetries (medians, enough replies on both sides)
    rt = calculate_response_times(df_recent).set_index('contact_name')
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
        add((
            f"You're Eager: {name}",
            f"You typically reply in {fmt_minutes(you_t)}, they take {fmt_minutes(them_t)} (median, {window_label}). You're {them_t / you_t:.1f}x faster to respond."
        ))

    patient = rt[rt['ratio'] < 1 / 3].sort_values('ratio')
    if not patient.empty:
        name = patient.index[0]
        you_t, them_t = rt.loc[name, 'your_response_time_min'], rt.loc[name, 'their_response_time_min']
        add((
            f"They're Waiting: {name}",
            f"They typically reply in {fmt_minutes(them_t)}, you take {fmt_minutes(you_t)} (median, {window_label}). They're {you_t / them_t:.1f}x faster than you."
        ))

    # 7. Your own sending volume, Y2 vs Y0 (same period of the year when Y2 is partial)
    yearly_sent = df_yoy[df_yoy['is_from_me'] == 1].groupby('year').size()
    if Y0 in yearly_sent.index and Y2 in yearly_sent.index:
        s0, s2 = int(yearly_sent[Y0]), int(yearly_sent[Y2])
        if s0 > 0 and s2 > s0 * 1.3:
            add((
                "Your Texting Has Exploded",
                f"You sent {s2:,} messages in {Y2}{so_far} vs {s0:,} in {Y0}{ytd_note}. That's a {(s2 / s0 - 1) * 100:.0f}% increase in how much you text."
            ))

    # 8. Burst vs consistent relationships (all-time report only)
    if not year_mode:
        print("  - Analyzing burst vs consistent relationships...")
        yearly_by_contact = df_all.groupby(['contact_name', 'year']).size().unstack(fill_value=0)
        last_seen = df_all.groupby('contact_name')['datetime'].max()

        consistency_data = []
        for contact in yearly_by_contact.index:
            yearly_msgs = yearly_by_contact.loc[contact]
            total_msgs = yearly_msgs.sum()
            if total_msgs < 500:  # Only analyze people with significant history
                continue
            active = yearly_msgs[yearly_msgs > 0]
            mean_msgs = active.mean()
            consistency_data.append({
                'contact': contact,
                'total_msgs': total_msgs,
                'years_active': int((yearly_msgs > 50).sum()),  # Years with meaningful contact
                'max_year': int(yearly_msgs.idxmax()),
                'max_year_msgs': yearly_msgs.max(),
                'concentration': yearly_msgs.max() / total_msgs,
                'cv': active.std() / mean_msgs if mean_msgs > 0 else 0,
                'days_since_last': (last_dt - last_seen[contact]).days,
            })

        if consistency_data:
            consistency_df = pd.DataFrame(consistency_data)

            # Most consistent long-term friendships: many years active, low concentration
            consistent = consistency_df[
                (consistency_df['years_active'] >= 5) &
                (consistency_df['concentration'] < 0.4)
            ].sort_values('total_msgs', ascending=False)

            if not consistent.empty:
                add((
                    "Your Ride-or-Dies",
                    "These friendships have stayed consistent across 5+ years without major peaks or valleys:"
                ))
                for _, row in consistent.head(4).iterrows():
                    add((
                        f"Consistent: {row['contact']}",
                        f"{int(row['total_msgs']):,} total messages, with 50+ in each of {int(row['years_active'])} years. Peak year ({int(row['max_year'])}) was only {row['concentration']*100:.0f}% of total - steady throughout."
                    ))

            # Intense bursts that actually ended: peak before the latest year and quiet for months
            bursts = consistency_df[
                (consistency_df['concentration'] > 0.7) &
                (consistency_df['max_year'] < data_last_year) &
                (consistency_df['days_since_last'] > BURST_FADED_DAYS)
            ].sort_values('concentration', ascending=False)

            if not bursts.empty:
                add((
                    "Intense But Brief",
                    "These relationships burned bright for a moment then faded:"
                ))
                for _, row in bursts.head(4).iterrows():
                    add((
                        f"Burst: {row['contact']}",
                        f"{row['concentration']*100:.0f}% of your {int(row['total_msgs']):,} messages were in {int(row['max_year'])} ({int(row['max_year_msgs']):,} that year). A concentrated chapter of your life."
                    ))

    # 9. Content-based patterns (your sent messages that have text; attachments ignored).
    # Same scope as the other pattern insights (window_label), which the report labels them with.
    print("  - Analyzing message content patterns...")
    contact_msg_counts = df_recent.groupby('contact_name').size()
    valid_contacts = contact_msg_counts[contact_msg_counts >= 100].index
    top_500 = contact_msg_counts[contact_msg_counts >= 500].index

    sent_msgs = df_recent[(df_recent['is_from_me'] == 1) & df_recent['contact_name'].isin(valid_contacts)].copy()
    sent_msgs['ctext'] = text_series(sent_msgs)
    sent_msgs = sent_msgs[sent_msgs['ctext'] != '']
    low = sent_msgs['ctext'].str.lower().str.replace('\u2019', "'", regex=False)

    def count(pattern):
        return low.str.count(pattern)

    sent_msgs['has_question'] = sent_msgs['ctext'].apply(is_question)
    sent_msgs['msg_length'] = sent_msgs['ctext'].str.len()
    sent_msgs['i_count'] = count(r"\b(?:i|me|my|mine|myself|im|ive|ill)\b")
    sent_msgs['you_count'] = count(r"\b(?:you|your|yours|yourself|u|ur|ya|yall|y'all)\b")
    sent_msgs['we_count'] = count(r"\b(?:we|us|our|ours|ourselves)\b")
    sent_msgs['vulnerable'] = count(r'\b(?:feel|feeling|worried|scared|anxious|stressed|sad|upset|hurt|afraid|lonely)\b')
    sent_msgs['advice'] = count(r'\bshould i\b|\bwhat do you think\b|\badvice\b|\bwhat should\b|\bdo you think\b|\bwhat do u think\b|\bdo u think\b')
    sent_msgs['intellectual'] = count(r'\b(?:think|interesting|wonder|idea|argument|reason|theory|concept)\b')

    g = sent_msgs.groupby('contact_name')
    n_text = g.size()
    question_rate = g['has_question'].mean()
    avg_length = g['msg_length'].mean()
    vulnerable_rate = g['vulnerable'].mean()
    advice_rate = g['advice'].mean()
    intellectual_rate = g['intellectual'].mean()
    sums = g[['i_count', 'you_count', 'we_count']].sum()

    # Who you go to for advice; who you rarely ask questions
    advice_seekers = advice_rate[advice_rate.index.isin(top_500) & (advice_rate >= 0.01)].nlargest(3)
    if not advice_seekers.empty:
        names = ', '.join(advice_seekers.index.tolist())
        add((
            "Your Advisors",
            f"You seek advice and opinions most from: {names}. These are relationships where you're uncertain and looking for guidance."
        ))

    def pct(x):
        return f"{x * 100:.1f}%" if x < 0.01 else f"{x * 100:.0f}%"

    declarative = question_rate[question_rate.index.isin(top_500)].nsmallest(3)
    if not declarative.empty:
        parts = [f"{n} ({pct(question_rate[n])} questions)" if i == 0 else f"{n} ({pct(question_rate[n])})"
                 for i, n in enumerate(declarative.index)]
        listed = parts[0] if len(parts) == 1 else ', '.join(parts[:-1]) + f", and {parts[-1]}"
        add((
            "No Questions Asked",
            f"With {listed}, you rarely ask questions (your overall rate is {pct(sent_msgs['has_question'].mean())}). You're declarative, certain, just sharing rather than seeking."
        ))

    # Self-focused vs other-focused: total I/me/my vs you/u/your, with enough of each
    enough = sums[(sums['i_count'] >= 30) & (sums['you_count'] >= 30) & sums.index.isin(top_500)]
    i_you_ratio = (enough['i_count'] / enough['you_count']).replace([np.inf, -np.inf], np.nan).dropna()
    i_you_ratio = i_you_ratio[i_you_ratio > 0]
    if not i_you_ratio.empty:
        name, ratio = i_you_ratio.idxmax(), i_you_ratio.max()
        if ratio > 1.5:
            add((
                f"It's About You: {name}",
                f"You use 'I/me/my' {ratio:.1f}x as often as 'you/u/your' in this relationship. This might be a space where you process your own life out loud."
            ))
        name, ratio = i_you_ratio.idxmin(), i_you_ratio.min()
        if ratio < 0.7:
            add((
                f"Focused on Them: {name}",
                f"You use 'you/u/your' {1 / ratio:.1f}x as often as 'I/me/my' here. This relationship is oriented around them - their life, their needs, their updates."
            ))

    # Emotional vulnerability patterns
    most_vulnerable = vulnerable_rate[vulnerable_rate.index.isin(valid_contacts)].nlargest(3)
    if not most_vulnerable.empty and most_vulnerable.iloc[0] > 0.02:
        names = ', '.join(most_vulnerable.index.tolist())
        add((
            "Where You're Vulnerable",
            f"Your most emotionally open conversations (feeling words like worried, scared, stressed) are with: {names}. These people see a side of you others don't."
        ))

    # Intellectual sparring partners
    most_intellectual = intellectual_rate[intellectual_rate.index.isin(top_500) & (intellectual_rate >= 0.01)].nlargest(3)
    if not most_intellectual.empty:
        names = ', '.join(most_intellectual.index.tolist())
        add((
            "Your Intellectual Sparring Partners",
            f"Highest density of 'think', 'interesting', 'idea', 'argument': {names}. These are the people you do your thinking with."
        ))

    # Collaborative "we" relationships
    we_ok = sums[(sums['i_count'] >= 30) & sums.index.isin(top_500)]
    we_i_ratio = (we_ok['we_count'] / we_ok['i_count']).dropna()
    most_collaborative = we_i_ratio.nlargest(3)
    if not most_collaborative.empty and most_collaborative.iloc[0] > 0.15:
        names = ', '.join(most_collaborative.index.tolist())
        add((
            "Partnership Mode",
            f"You use 'we/us/our' most with: {names}. These feel like true partnerships - you're building something together, not just talking."
        ))

    # Short message rapid-fire relationships (shortest average among contacts with 500+ messages)
    shortest = avg_length[avg_length.index.isin(top_500)].nsmallest(1)
    if not shortest.empty:
        name, length = shortest.index[0], shortest.iloc[0]
        add((
            f"Rapid Fire: {name}",
            f"Your messages to them average {length:.0f} characters across {int(n_text[name]):,} texts. This is staccato conversation - quick exchanges, not essays."
        ))

    # Step 8: Generate report
    print("\n[8/8] Generating HTML report...")

    total_messages = len(df)
    total_sent = df['is_from_me'].sum()
    total_received = total_messages - total_sent
    total_contacts = df['contact_name'].nunique()

    # Transparency counts for messages the filters removed (same scope as the report)
    drop_log = pd.concat([d for d in drop_logs if d is not None and len(d)], ignore_index=True)
    if year_mode:
        drop_log = drop_log[drop_log['year'] == FY]
    reasons = drop_log['reason'].value_counts()
    excluded = {
        'group_chat_msgs': int(reasons.get('group_chat', 0)),
        'reactions': int(reasons.get('reaction', 0)),
        'unnamed_contact_msgs': int(reasons.get('unnamed_contact', 0)),
        'one_sided_msgs': int(reasons.get('one_sided', 0)),
        'self_chat_msgs': int(reasons.get('self_chat', 0)),
        'duplicates': int(reasons.get('duplicate', 0)),
        'stickers_app_updates': int(reasons.get('sticker_or_app_update', 0)),
        'excluded_contact_msgs': int(reasons.get('excluded_contact', 0)),
    }

    stats = build_stats(df, mode='year' if year_mode else 'all', focus_year=FY,
                        excluded=excluded, streaks=streaks)
    stats['deep_dive_year'] = int(FY)
    stats['insight_window'] = {
        'start_year': int(FY if year_mode else Y0),
        'end_year': int(FY),
        'yoy_years': [int(Y0), int(Y1), int(Y2)],
        'ytd': bool(ytd),
        'through': through,
    }
    with open(DATA_DIR / (f"stats_{FY}.json" if year_mode else "stats.json"), 'w') as f:
        json.dump(stats, f, indent=2, ensure_ascii=False)
    print(f"Stats: {stats['total_messages']:,} messages, {stats['total_contacts']} contacts, "
          f"{stats.get('first_date')} to {stats.get('last_date')}")

    report_kwargs = dict(
        total_messages=total_messages,
        total_sent=int(total_sent),
        total_received=int(total_received),
        total_contacts=total_contacts,
        top_contacts=top_contacts,
        charts=charts,
        phrases_df=phrases,
        emojis_df=emoji_counts,
        topics_df=topics_by_year,
        insights=insights,
        top_2025=top_fy,
        top_by_year=top_by_year,
        monthly_top_2025=monthly_top_1,
        year_mode=year_mode,
        focus_year=FY,
        stats=stats,
    )

    # Test hook: dump the report inputs so the UI can be iterated on without rerunning analysis
    if os.environ.get("WRAPPED_DUMP_INPUTS"):
        with open(os.environ["WRAPPED_DUMP_INPUTS"], "wb") as f:
            pickle.dump(report_kwargs, f)

    html = generate_report(**report_kwargs)

    output_path = save_report(html, filename=f"wrapped_{FY}.html" if year_mode else "wrapped.html")

    print("\n" + "=" * 60)
    print("Done!")
    print(f"Report saved to: {output_path}")
    print(f"Data saved to: {DATA_DIR}")
    print("\nOpen the report with:")
    print(f"  open {output_path}")
    print("=" * 60)

    return output_path


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="iMessage Wrapped")
    parser.add_argument("--year", type=int, help="Only analyze this year (writes output/wrapped_<year>.html)")
    main(parser.parse_args().year)
