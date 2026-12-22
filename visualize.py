"""Generate Plotly visualizations for the report.

Every figure shares one dark theme (WRAPPED_TEMPLATE). Series colors come from a
fixed, validated palette that is assigned by rank and never cycled; anything past
7 named series folds into a neutral "Other". Figures carry no in-figure titles:
the report's section copy names each chart.
"""
import math

import plotly.graph_objects as go
from plotly.subplots import make_subplots
import pandas as pd

# ---------------------------------------------------------------------------
# Design tokens (kept in sync with report.py CSS custom properties)
# ---------------------------------------------------------------------------
FONT = '-apple-system, BlinkMacSystemFont, "SF Pro Text", "Segoe UI", Roboto, sans-serif'

# Categorical series palette, validated on dark surfaces #15151F / #0E0E16.
SERIES = ['#3D8BFF', '#F2672A', '#00B38F', '#D28E05', '#EC4F95', '#1DB33A', '#9A85FF', '#F05A5A']
OTHER = '#5C5C70'
SENT = '#3D8BFF'       # iMessage blue = you
RECEIVED = '#9A9AAE'   # bubble gray = them
HEAT = [[0, '#1A1C2E'], [0.15, '#0F4A96'], [0.4, '#2370CD'], [0.7, '#519CED'], [1, '#CCE3FD']]

INK = '#F5F5F7'
INK_2 = '#C4C4D4'
MUTED = '#A1A1B5'
CARD = '#15151F'
CARD_2 = '#1E1E2B'
GRID = '#2A2A3A'
AXIS = '#3A3A4D'

MAX_NAMED_SERIES = 7

# Backwards-compatible aliases (older callers imported these names)
COLORS = SERIES
BG_COLOR = 'rgba(0,0,0,0)'
PAPER_COLOR = 'rgba(0,0,0,0)'
TEXT_COLOR = INK_2
GRID_COLOR = GRID

WRAPPED_TEMPLATE = go.layout.Template(layout=dict(
    paper_bgcolor='rgba(0,0,0,0)',
    plot_bgcolor='rgba(0,0,0,0)',
    colorway=SERIES,
    font=dict(family=FONT, size=13, color=INK_2),
    title=dict(text=''),
    margin=dict(l=8, r=8, t=8, b=8),
    xaxis=dict(
        automargin=True, showgrid=False, zeroline=False,
        linecolor=AXIS, ticks='outside', tickcolor=AXIS, ticklen=4,
        tickfont=dict(size=12, color=MUTED),
        title=dict(text='', font=dict(size=12, color=MUTED)),
        fixedrange=True,
    ),
    yaxis=dict(
        automargin=True, gridcolor=GRID, zeroline=False, showline=False,
        tickfont=dict(size=12, color=MUTED), tickformat='~s',
        title=dict(text=''), fixedrange=True,
    ),
    legend=dict(
        orientation='h', x=0, xanchor='left', y=-0.14, yanchor='top',
        font=dict(size=12, color=INK_2), bgcolor='rgba(0,0,0,0)',
        itemclick='toggleothers', itemdoubleclick='toggle',
    ),
    hoverlabel=dict(
        bgcolor=CARD_2, bordercolor=AXIS,
        font=dict(family=FONT, size=13, color=INK), align='left',
    ),
    hovermode='x unified',
    dragmode=False,
    bargap=0.28,
    bargroupgap=0.08,
    barcornerradius=4,
))


def mask_name(name):
    """Never show a raw email handle as a person's name."""
    s = '' if name is None else str(name)
    return 'Unsaved contact' if '@' in s else s


def series_color(rank):
    """Color for the series at 0-based `rank` (largest first). Never cycles."""
    return SERIES[rank] if 0 <= rank < MAX_NAMED_SERIES else OTHER


def style_fig(fig):
    """Apply the shared Wrapped theme. Safe to call more than once."""
    fig.update_layout(template=WRAPPED_TEMPLATE, title_text='')
    return fig


def _finite(v, default=0.0):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return default
    return f if math.isfinite(f) else default


# ---------------------------------------------------------------------------
# Rendered charts
# ---------------------------------------------------------------------------

def create_stacked_area(monthly_df, title="Message Volume Over Time", top_n=MAX_NAMED_SERIES):
    """Stacked monthly volume for the top people, largest at the bottom.

    The top `top_n` people (by total) get palette slots by rank; everyone else
    in `monthly_df` is summed into a single gray "N others" band on top.
    Ticks are yearly when the data spans several years, monthly otherwise.
    """
    df = monthly_df.copy()
    df['contact_name'] = df['contact_name'].map(mask_name)
    ym = pd.to_datetime(df['year_month'])
    if getattr(ym.dt, 'tz', None) is not None:
        ym = ym.dt.tz_localize(None)
    df['year_month'] = ym
    pivot = df.pivot_table(index='year_month', columns='contact_name', values='count',
                           aggfunc='sum', fill_value=0).sort_index()

    # Fill missing months so the stack never interpolates across gaps
    if len(pivot.index) > 1:
        full = pd.date_range(pivot.index.min(), pivot.index.max(), freq='MS')
        pivot = pivot.reindex(full, fill_value=0)

    order = pivot.sum().sort_values(ascending=False).index.tolist()
    if len(order) > top_n + 1:
        named, folded = order[:top_n], order[top_n:]
    else:
        named, folded = order, []

    x_values = [d.strftime('%Y-%m-%d') for d in pivot.index]
    fig = go.Figure()
    colors = {}
    for rank, contact in enumerate(named):
        color = series_color(rank)
        colors[contact] = color
        fig.add_trace(go.Scatter(
            x=x_values, y=[int(v) for v in pivot[contact].tolist()],
            mode='lines', name=contact, stackgroup='one',
            line=dict(width=0.5, color=CARD), fillcolor=color,
            hovertemplate='%{fullData.name}: %{y:,}<extra></extra>',
        ))
    if folded:
        other_name = f"{len(folded)} others" if len(folded) > 1 else folded[0]
        colors[other_name] = OTHER
        fig.add_trace(go.Scatter(
            x=x_values, y=[int(v) for v in pivot[folded].sum(axis=1).tolist()],
            mode='lines', name=other_name, stackgroup='one',
            line=dict(width=0.5, color=CARD), fillcolor=OTHER,
            hovertemplate='%{fullData.name}: %{y:,}<extra></extra>',
        ))

    multi_year = len(pivot.index) > 0 and pivot.index.min().year != pivot.index.max().year
    xaxis = dict(type='date', hoverformat='%b %Y')
    if multi_year:
        xaxis.update(tickformat='%Y', dtick='M12', tick0='2000-01-01')
    else:
        xaxis.update(tickformat='%b', dtick='M1')
    if len(pivot.index) > 1:
        # Small pad so the first/last month tick labels are not clipped
        pad = pd.Timedelta(days=12 if multi_year else 6)
        xaxis['range'] = [(pivot.index[0] - pad).strftime('%Y-%m-%d'),
                          (pivot.index[-1] + pad).strftime('%Y-%m-%d')]

    style_fig(fig)
    fig.update_layout(
        xaxis=xaxis,
        yaxis=dict(rangemode='tozero'),
        legend=dict(traceorder='normal'),
        meta=dict(wr='stacked_area', colors=colors, folded=len(folded)),
    )
    return fig


def create_hour_day_heatmap(heatmap_df, title="When the conversations happen"):
    """Day-of-week x hour heatmap (Mon at top), single-hue sequential scale."""
    days_full = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
    hm = heatmap_df.copy()
    # Accept either day-name or 0-6 integer index
    if pd.api.types.is_integer_dtype(hm.index):
        hm.index = [days_full[int(i) % 7] for i in hm.index]
    else:  # accept 'Mon' / 'monday' as well as 'Monday'
        hm.index = [next((d for d in days_full if str(i).strip().lower()[:3] == d[:3].lower()), i)
                    for i in hm.index]
    hm.columns = [int(c) for c in hm.columns]
    hm = hm.reindex(index=days_full, columns=list(range(24)), fill_value=0).fillna(0)

    def hour_label(h):
        return f"{12 if h % 12 == 0 else h % 12} {'AM' if h < 12 else 'PM'}"

    x_labels = [hour_label(h) for h in range(24)]
    y_labels = [d[:3] for d in days_full]
    z = [[int(round(_finite(v))) for v in row] for row in hm.values.tolist()]
    custom = [[d] * 24 for d in days_full]

    fig = go.Figure(go.Heatmap(
        z=z, x=x_labels, y=y_labels, customdata=custom,
        colorscale=HEAT, xgap=2, ygap=2, zmin=0,
        hovertemplate='%{customdata}, %{x}<br>%{z:,} messages<extra></extra>',
        colorbar=dict(
            thickness=8, len=0.9, outlinewidth=0, tickformat='~s',
            tickfont=dict(size=11, color=MUTED),
            title=dict(text='msgs', font=dict(size=11, color=MUTED)),
        ),
    ))
    tickvals = [hour_label(h) for h in range(0, 24, 3)]
    ticktext = [f"{12 if h % 12 == 0 else h % 12}{'a' if h < 12 else 'p'}" for h in range(0, 24, 3)]
    style_fig(fig)
    fig.update_layout(
        hovermode='closest',
        xaxis=dict(type='category', tickmode='array', tickvals=tickvals, ticktext=ticktext,
                   showline=False, ticks='', showgrid=False),
        yaxis=dict(type='category', autorange='reversed', showgrid=False, ticks='',
                   tickformat=''),
        meta=dict(wr='heatmap'),
    )
    return fig


def create_yearly_volume_bar(yearly_df, title="Messages Per Year"):
    """Grouped bars: what you sent vs what you received, per period."""
    x = [str(v) for v in yearly_df['year'].tolist()]
    fig = go.Figure()
    fig.add_trace(go.Bar(
        x=x, y=[int(_finite(v)) for v in yearly_df['sent'].tolist()],
        name='You sent', marker_color=SENT,
        hovertemplate='%{fullData.name}: %{y:,}<extra></extra>',
    ))
    fig.add_trace(go.Bar(
        x=x, y=[int(_finite(v)) for v in yearly_df['received'].tolist()],
        name='You received', marker_color=RECEIVED,
        hovertemplate='%{fullData.name}: %{y:,}<extra></extra>',
    ))
    style_fig(fig)
    fig.update_layout(
        barmode='group',
        xaxis=dict(type='category'),
        yaxis=dict(rangemode='tozero'),
        meta=dict(wr='yearly_volume'),
    )
    return fig


def create_monthly_top_contacts(monthly_data, title="Top Contact Each Month", color_map=None):
    """Fallback bar chart for 'person of the month' (the report prefers HTML tiles)."""
    months = [str(m) for m in monthly_data['month_name'].tolist()]
    contacts = [mask_name(c) for c in monthly_data['contact_name'].tolist()]
    counts = [int(_finite(c)) for c in monthly_data['count'].tolist()]

    if color_map is None:
        totals = {}
        for c, n in zip(contacts, counts):
            totals[c] = totals.get(c, 0) + n
        ranked = sorted(totals, key=totals.get, reverse=True)
        color_map = {c: series_color(i) for i, c in enumerate(ranked)}
    colors = [color_map.get(c, OTHER) for c in contacts]

    fig = go.Figure(go.Bar(
        x=months, y=counts, text=contacts, customdata=contacts,
        textposition='outside', cliponaxis=False,
        textfont=dict(color=INK_2, size=12),
        marker_color=colors,
        hovertemplate='%{x}: %{customdata}<br>%{y:,} messages<extra></extra>',
    ))
    style_fig(fig)
    ymax = max(counts) if counts else 1
    fig.update_layout(
        hovermode='closest',
        uniformtext=dict(minsize=11, mode='show'),
        xaxis=dict(type='category'),
        yaxis=dict(range=[0, ymax * 1.15]),
        showlegend=False,
        meta=dict(wr='monthly_top'),
    )
    return fig


# ---------------------------------------------------------------------------
# Charts kept for compatibility (not rendered by the report)
# ---------------------------------------------------------------------------

def create_bump_chart(rankings_df, title="Contact Rankings Over Time"):
    """Bump chart of ranking changes over years (not rendered)."""
    fig = go.Figure()
    contacts = rankings_df['contact_name'].unique().tolist()
    for i, contact in enumerate(contacts):
        contact_data = rankings_df[rankings_df['contact_name'] == contact]
        name = mask_name(contact)
        fig.add_trace(go.Scatter(
            x=contact_data['year'].tolist(), y=contact_data['rank'].tolist(),
            mode='lines+markers', name=name,
            line=dict(width=2, color=series_color(i)), marker=dict(size=8),
            hovertemplate=f'{name}: #%{{y}}<extra></extra>',
        ))
    style_fig(fig)
    fig.update_layout(yaxis=dict(autorange='reversed', dtick=1, tickformat='d'),
                      xaxis=dict(type='category'))
    return fig


def create_lopsidedness_scatter(lopsidedness_df, title="Conversation Balance"):
    """Diverging bars of your share of each conversation, centered at 50%.

    Kept under its historical name. Linear axis, no log scales; blue = you send
    more, gray = they send more.
    """
    df = lopsidedness_df.copy()
    if 'received' not in df.columns and 'total' in df.columns:
        df['received'] = df['total'] - df['sent']
    df['total'] = df['sent'] + df['received']
    df = df[df['total'] > 0]
    df['share'] = df['sent'] / df['total'] * 100
    df = df.sort_values('total', ascending=False).head(20).sort_values('share')
    names = [mask_name(n) for n in df['contact_name'].tolist()]
    dev = [s - 50 for s in df['share'].tolist()]
    fig = go.Figure(go.Bar(
        x=dev, y=names, base=50, orientation='h',
        marker_color=[SENT if d >= 0 else RECEIVED for d in dev],
        customdata=df['share'].tolist(),
        hovertemplate='%{y}: you sent %{customdata:.0f}%<extra></extra>',
    ))
    style_fig(fig)
    fig.update_layout(
        hovermode='closest', showlegend=False,
        xaxis=dict(range=[0, 100], ticksuffix='%', dtick=25, showgrid=True, gridcolor=GRID),
        yaxis=dict(type='category', tickformat=''),
        shapes=[dict(type='line', x0=50, x1=50, y0=0, y1=1, yref='paper',
                     line=dict(color=AXIS, width=1))],
    )
    return fig


def create_peak_hours_small_multiples(hourly_by_year_df, title="Peak Hours By Year"):
    """Small multiples of the hourly distribution per year (not rendered)."""
    years = sorted(hourly_by_year_df['year'].unique().tolist())
    n_years = max(len(years), 1)
    cols = 3
    rows = (n_years + cols - 1) // cols
    fig = make_subplots(rows=rows, cols=cols, subplot_titles=[str(y) for y in years],
                        shared_xaxes=True, shared_yaxes=True,
                        vertical_spacing=0.08, horizontal_spacing=0.05)
    for i, year in enumerate(years):
        year_data = hourly_by_year_df[hourly_by_year_df['year'] == year]
        fig.add_trace(go.Bar(x=year_data['hour'].tolist(), y=year_data['count'].tolist(),
                             marker_color=SERIES[0], showlegend=False),
                      row=i // cols + 1, col=i % cols + 1)
    style_fig(fig)
    fig.update_layout(height=200 * rows)
    return fig


def create_sentiment_bar(sentiment_df, title="Best Vibes", top_n=15, worst=False):
    """Horizontal bars of average sentiment by contact (not rendered)."""
    df = (sentiment_df.tail(top_n) if worst else sentiment_df.head(top_n)).copy()
    df = df.sort_values('avg_sentiment')
    sentiments = df['avg_sentiment'].tolist()
    fig = go.Figure(go.Bar(
        x=sentiments, y=[mask_name(n) for n in df['contact_name'].tolist()], orientation='h',
        marker_color=[SERIES[1] if x < 0 else SERIES[0] for x in sentiments],
        hovertemplate='%{y}: %{x:.3f}<extra></extra>',
    ))
    style_fig(fig)
    fig.update_layout(hovermode='closest', height=max(400, top_n * 30),
                      yaxis=dict(type='category', tickformat=''), xaxis=dict(tickformat='.2f'))
    return fig


def create_emoji_grid(emoji_df, title="Your Emoji Story"):
    """Annotation grid of top emoji per year (not rendered; the report uses HTML)."""
    years = sorted(emoji_df['year'].unique().tolist())
    fig = go.Figure()
    for i, year in enumerate(years):
        year_emojis = emoji_df[emoji_df['year'] == year].sort_values('rank').head(5)
        for j, (_, row) in enumerate(year_emojis.iterrows()):
            fig.add_annotation(x=j, y=len(years) - i - 1, text=str(row['emojis']),
                               font=dict(size=24), showarrow=False)
    style_fig(fig)
    fig.update_layout(
        xaxis=dict(showgrid=False, zeroline=False, showticklabels=False, range=[-0.5, 5.5]),
        yaxis=dict(showgrid=False, zeroline=False, tickmode='array',
                   tickvals=list(range(len(years))),
                   ticktext=[str(y) for y in reversed(years)], tickformat=''),
        height=50 * len(years) + 100,
    )
    return fig


def create_question_ratio_line(question_df, title="Questions Over Time"):
    """Linear line of question share by year (not rendered)."""
    fig = go.Figure(go.Scatter(
        x=[str(y) for y in question_df['year'].tolist()], y=question_df['question_pct'].tolist(),
        mode='lines+markers', name='Questions',
        line=dict(color=SERIES[0], width=2), marker=dict(size=8),
        hovertemplate='%{x}: %{y:.1f}%<extra></extra>',
    ))
    style_fig(fig)
    fig.update_layout(xaxis=dict(type='category'),
                      yaxis=dict(rangemode='tozero', ticksuffix='%', tickformat=''))
    return fig


if __name__ == "__main__":
    print("Visualization module loaded successfully")
