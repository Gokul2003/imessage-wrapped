"""Everything report.generate_report needs, computed from the counted messages.

Scopes: volume, hours, weekdays, emoji and phrases use every message. Anything about a person uses
direct chats only, because a group message is not a message to somebody in particular.
"""
import calendar
import json

import pandas as pd

from analysis.content import (
    add_sentiment_to_df,
    get_question_ratio_by_year,
    get_sentiment_by_contact,
    get_top_emojis_by_year,
    get_top_phrases_by_year,
    get_topics_by_year,
)
from analysis.insights import build_insights
from analysis.people import (
    calculate_lopsidedness,
    calculate_response_times,
    get_message_volume_over_time,
    get_top_contacts_alltime,
    get_top_contacts_by_year,
)
from analysis.summary import build_stats, count_excluded, find_mismatches, split_direct_group
from analysis.temporal import get_hour_day_heatmap, get_longest_streaks, get_peak_hours_by_year, get_yearly_volume
from config import DATA_DIR, MIN_MESSAGES_FOR_SENTIMENT, MIN_RESPONSES_FOR_RESPONSE_STATS, TIMEZONE, WrappedError
from visualize import (
    create_emoji_grid,
    create_hour_day_heatmap,
    create_lopsidedness_scatter,
    create_monthly_top_contacts,
    create_peak_hours_small_multiples,
    create_question_ratio_line,
    create_sentiment_bar,
    create_stacked_area,
    create_yearly_volume_bar,
)


def build_report_inputs(df_all, drop_log, year=None):
    """The keyword arguments of generate_report. Also saves the data files.

    df_all: counted messages of every year. drop_log: [message_id, year, reason, is_group] of the rest.
    year: the year to report on; None = everything.
    """
    year_mode = year is not None
    # Focus year: the requested year, or the latest one in the data for the all-time report
    focus_year = int(year if year_mode else df_all['year'].max())
    df = df_all[df_all['year'] == focus_year] if year_mode else df_all
    if df.empty:
        raise WrappedError(f"There are no messages in {focus_year}. Years with messages: "
                           f"{', '.join(str(y) for y in sorted(df_all['year'].unique()))}.")
    direct, _ = split_direct_group(df)
    direct_all, _ = split_direct_group(df_all)
    direct_fy = direct_all[direct_all['year'] == focus_year]

    print("\n[3/6] Analyzing people and times...")
    top_contacts = get_top_contacts_alltime(direct)
    top_by_year = get_top_contacts_by_year(direct)
    yearly_volume = get_yearly_volume(df)
    peak_hours, hourly_by_year = get_peak_hours_by_year(df)
    monthly_top = _top_per_month(direct_fy)

    print("\n[4/6] Analyzing content (this may take a while)...")
    # Exact per-year counts for the report (summed for all-time); top 10 per year for the grid chart
    emoji_counts = get_top_emojis_by_year(df, top_n=None)
    phrases = get_top_phrases_by_year(df)
    topics_by_year = get_topics_by_year(df)
    scored = add_sentiment_to_df(direct)
    sentiment = get_sentiment_by_contact(scored, min_messages=MIN_MESSAGES_FOR_SENTIMENT)

    print("\n[5/6] Building charts and insights...")
    charts = {
        # Every person: the chart keeps the top ones and folds the rest into "N others"
        'stacked_area': _chart(create_stacked_area, get_message_volume_over_time(
            direct, contacts=direct['contact_name'].unique().tolist())),
        'lopsidedness': _chart(create_lopsidedness_scatter, calculate_lopsidedness(direct).head(30)),
        'heatmap': create_hour_day_heatmap(get_hour_day_heatmap(df)),
        'yearly_volume': create_yearly_volume_bar(yearly_volume),
        'peak_hours': _chart(create_peak_hours_small_multiples, hourly_by_year),
        'sentiment_best': _chart(create_sentiment_bar, sentiment, title="Best Vibes", top_n=15),
        'sentiment_worst': _chart(create_sentiment_bar, sentiment, title="Worst Vibes", top_n=15, worst=True),
        'emoji_grid': _chart(create_emoji_grid, emoji_counts[emoji_counts['rank'] <= 10]),
        'question_ratio': _chart(create_question_ratio_line, get_question_ratio_by_year(df)),
        'fastest_responses_2025': _fastest_replies(direct_fy),
    }
    if year_mode:
        charts['monthly_top'] = _chart(create_monthly_top_contacts, monthly_top,
                                       title=f"Top Contact Each Month ({focus_year})")
        months = get_yearly_volume(df.assign(year=df['month']))
        months['year'] = [calendar.month_abbr[m] for m in months['year']]
        charts['yearly_volume'] = create_yearly_volume_bar(months, title=f"Messages Per Month ({focus_year})")
        charts['yearly_volume'].update_layout(xaxis_title='Month')

    insights, window = build_insights(direct_all, df_all, focus_year, year_mode)

    log = drop_log[drop_log['year'] == focus_year] if year_mode else drop_log
    stats = build_stats(df, mode='year' if year_mode else 'all', focus_year=focus_year,
                        excluded=count_excluded(log), streaks=get_longest_streaks(direct))
    stats['excluded_by_kind'] = {'direct': count_excluded(log[~log['is_group'].astype(bool)]),
                                 'group': count_excluded(log[log['is_group'].astype(bool)])}
    stats['deep_dive_year'] = focus_year
    stats['insight_window'] = window
    stats['timezone'] = TIMEZONE
    if year_mode:
        d, g = stats['direct'], stats['group']
        print(f"In {focus_year}: {stats['total_messages']:,} messages = {d['total']:,} with {d['people']:,} people "
              f"+ {g['total']:,} in {g['chats']:,} groups")
    for problem in find_mismatches(stats, df):
        print(f"WARNING: the numbers do not add up: {problem}")

    _write_json(f"stats_{focus_year}.json" if year_mode else "stats.json", stats)
    if not year_mode:
        moods = [c for c in scored.columns if c.startswith('sentiment_')]
        df.join(scored[moods]).to_parquet(DATA_DIR / "messages.parquet")
        sentiment.to_parquet(DATA_DIR / "sentiment_scores.parquet")
        topics_by_year.to_parquet(DATA_DIR / "topics.parquet")
        _write_json("yearly_stats.json", {
            'yearly_volume': yearly_volume.to_dict('records'),
            'top_by_year': top_by_year.to_dict('records'),
            'peak_hours': peak_hours.to_dict('records'),
        })

    # The "_2025" names are historical: they hold the focus year
    return dict(
        total_messages=stats['total_messages'],
        total_sent=stats['total_sent'],
        total_received=stats['total_received'],
        total_contacts=stats['total_contacts'],
        top_contacts=top_contacts,
        top_groups=pd.DataFrame(stats['group']['top']),
        charts=charts,
        phrases_df=phrases,
        emojis_df=emoji_counts,
        topics_df=topics_by_year,
        insights=insights,
        top_2025=get_top_contacts_alltime(direct_fy, n=10)[['contact_name', 'total_messages', 'sent', 'received']],
        top_by_year=top_by_year,
        monthly_top_2025=monthly_top,
        year_mode=year_mode,
        focus_year=focus_year,
        stats=stats,
    )


def build_story_inputs(report_kwargs, df_all):
    """(keyword arguments, rows of the period, rows of every year) for story.generate_story.

    The story is about one-on-one chats; it only mentions how many messages were in groups.
    """
    direct_all, _ = split_direct_group(df_all)
    year = report_kwargs['focus_year'] if report_kwargs['year_mode'] else None
    direct = direct_all if year is None else direct_all[direct_all['year'] == year]
    full = report_kwargs['stats']
    stats = build_stats(direct, mode=full['mode'], focus_year=year, excluded=full['excluded'],
                        streaks=get_longest_streaks(direct))
    stats['excluded']['group_chat_msgs'] = full['group']['total']
    totals = {k: stats.get(k, 0) for k in ('total_messages', 'total_sent', 'total_received', 'total_contacts')}
    return {**report_kwargs, **totals, 'stats': stats}, direct, direct_all


def _chart(build, data, **options):
    """A chart, or None when there is nothing to draw (the report leaves it out)."""
    return build(data, **options) if len(data) else None


def _write_json(name, data):
    with open(DATA_DIR / name, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False, default=str)


def _top_per_month(direct):
    """The person with the most messages in each month: [month, month_name, contact_name, count, rank]."""
    top = direct.groupby(['month', 'contact_name']).size().reset_index(name='count')
    top.insert(1, 'month_name', [calendar.month_abbr[m] for m in top['month']])
    top['rank'] = top.groupby('month')['count'].rank(ascending=False, method='first')
    return top[top['rank'] == 1].sort_values('month')


def _fastest_replies(direct):
    """The three people you answer quickest (median, with enough replies to be meaningful)."""
    times = calculate_response_times(direct).dropna(subset=['your_response_time_min'])
    times = times[times['your_response_count'] >= MIN_RESPONSES_FOR_RESPONSE_STATS]
    return [{'contact_name': t.contact_name, 'response_time_min': t.your_response_time_min,
             'responses': int(t.your_response_count)}
            for t in times.sort_values('your_response_time_min').head(3).itertuples()]
