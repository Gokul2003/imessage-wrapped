"""The numbers behind the report's charts.

Each create_* function turns a table into a Chart: a few named series of x and y values. report.py
draws them as plain HTML and SVG, so the page needs no script and no chart library.
"""
from types import SimpleNamespace

import pandas as pd

DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
MAX_PEOPLE = 7      # people with a series of their own; everybody else is one series together


class Chart:
    """Named series, in drawing order: chart.data[0].name, .x, .y and, for a grid, .z."""

    def __init__(self, *series):
        self.data = [SimpleNamespace(**{'name': None, 'x': [], 'y': [], 'z': None, **s}) for s in series]

    def update_layout(self, **options):
        """Looks are decided in report.py; this is only here for callers that still pass titles."""
        return self


def _ints(values):
    return [int(v) for v in values]


def create_stacked_area(monthly_df, top_n=MAX_PEOPLE):
    """Messages per month for the top people, biggest first, then all the others as one series.

    monthly_df: year_month, contact_name, count. Months without messages are filled in as zero.
    """
    months = pd.to_datetime(monthly_df['year_month'])
    table = monthly_df.assign(year_month=months).pivot_table(
        index='year_month', columns='contact_name', values='count', aggfunc='sum', fill_value=0)
    table = table.reindex(pd.date_range(months.min(), months.max(), freq='MS'), fill_value=0)

    order = table.sum().sort_values(ascending=False, kind='stable').index.tolist()
    x = [f'{m:%Y-%m-%d}' for m in table.index]
    own = order if len(order) == top_n + 1 else order[:top_n]      # "1 others" would be silly
    series = [dict(name=who, x=x, y=_ints(table[who])) for who in own]
    if len(order) > len(own):
        series.append(dict(name=f'{len(order) - len(own)} others', x=x,
                           y=_ints(table[order[len(own):]].sum(axis=1))))
    return Chart(*series)


def create_hour_day_heatmap(heatmap_df):
    """Messages per weekday (rows, Monday first) and hour (columns, 0 to 23)."""
    grid = heatmap_df.reindex(index=DAYS, columns=range(24), fill_value=0).fillna(0)
    return Chart(dict(x=list(range(24)), y=DAYS, z=[_ints(row) for row in grid.values]))


def create_yearly_volume_bar(yearly_df, title=None):
    """What you sent and what you received, per year or per month."""
    x = [str(v) for v in yearly_df['year']]
    return Chart(dict(name='You sent', x=x, y=_ints(yearly_df['sent'])),
                 dict(name='You received', x=x, y=_ints(yearly_df['received'])))


def create_peak_hours_small_multiples(hourly_by_year_df):
    """Messages per hour, one series per year. The report does not show it."""
    return Chart(*(dict(name=str(year), x=_ints(rows['hour']), y=_ints(rows['count']))
                   for year, rows in hourly_by_year_df.groupby('year')))


def _not_shown(data, **options):
    """For charts that analysis/report_inputs.py still asks for and the report has no place for."""


create_monthly_top_contacts = create_lopsidedness_scatter = create_sentiment_bar = _not_shown
create_emoji_grid = create_question_ratio_line = _not_shown
