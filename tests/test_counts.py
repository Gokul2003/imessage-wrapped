"""Every number in the report against the answers the generator worked out on its own.

Runs the real program on the demo Mac for all time, for 2026 (a year in progress) and for 2025.
"""
from collections import Counter

import pytest

from checks import base, check_groups, check_invariants, is_group_label, people_of

MODES = [pytest.param(n, marks=pytest.mark.runs(n)) for n in ("demo_all", "demo_2026", "demo_2025")]


@pytest.fixture(params=MODES)
def run(request, ran):
    return ran[request.param].ok()


@pytest.fixture
def stats(run):
    return run.stats


@pytest.fixture
def want(run):
    return run.expected


def test_all_messages(stats, want):
    assert (stats["total_messages"], stats["total_sent"], stats["total_received"]) == (want["total"], want["sent"], want["received"])


def test_direct_messages(stats, want):
    assert stats["direct"] == {k: want["direct"][k] for k in ("total", "sent", "received", "people")}


def test_group_messages(stats, want):
    assert {k: stats["group"][k] for k in ("total", "sent", "received", "chats")} \
        == {k: want["group"][k] for k in ("total", "sent", "received", "chats")}


def test_your_share_of_the_groups(stats, want):
    assert stats["group"]["your_share"] == pytest.approx(want["group"]["your_share"], abs=0.0051)


def test_invariants(stats):
    check_invariants(stats)


def test_number_of_people(stats, want):
    assert stats["total_contacts"] == want["direct"]["people"] == len(want["people"])


def test_top_people(run, want):
    """People are ranked by direct messages only, each with the right split."""
    top = run.inputs["top_contacts"]
    shown = [(base(r.contact_name), int(r.total_messages), int(r.sent), int(r.received)) for r in top.itertuples()]
    assert [n for _, n, _, _ in shown] == sorted((p["total"] for p in want["people"]), reverse=True)[:len(shown)]
    assert not Counter(shown) - people_of(want)
    assert len(shown) == min(15, len(want["people"]))
    assert len(set(top["contact_name"])) == len(top), "two people share a label"


def test_someone_only_in_groups_is_not_a_direct_person(run):
    assert "Tess Moreau" not in set(run.inputs["top_contacts"]["contact_name"])


def test_top_groups(stats, want):
    top = stats["group"]["top"]
    left = check_groups([(g["name"], g["total"], g["sent"], g["received"]) for g in top], want["groups"])
    assert len(left) == max(0, len(want["groups"]) - 10)
    for shown, right in zip(top, want["groups"]):
        if [g["total"] for g in want["groups"]].count(right["total"]) > 1:
            continue                                                                # a tie: any order
        assert is_group_label(shown["name"], right)
        assert (shown["named"], shown["members"]) == (right["named"], right["members"]), shown["name"]
        assert (str(shown["first_date"])[:10], str(shown["last_date"])[:10]) == (right["first"], right["last"]), shown["name"]


def test_top_groups_reach_the_report(run, want):
    top = run.inputs["top_groups"]
    assert int(top["total"].sum()) == sum(g["total"] for g in want["groups"][:len(top)])


def test_most_active_person_across_groups(stats, want):
    assert stats["group"]["top_talker"] in want["top_talker"]


def test_dates(stats, want):
    assert (stats["first_date"], stats["last_date"]) == (want["first_date"], want["last_date"])
    assert (stats["first_year"], stats["last_year"]) == (int(want["first_date"][:4]), int(want["last_date"][:4]))
    assert stats["years_covered"] == want["years_covered"]
    assert stats["days_in_range"] == want["days_in_range"]


def test_active_days(stats, want):
    assert stats["active_days"] == want["active_days"]


def test_average_per_day(stats, want):
    assert stats["avg_per_day"] == pytest.approx(want["total"] / want["days_in_range"], abs=0.051)


def test_busiest_day(stats, want):
    b = stats["busiest_day"]
    assert b in [{k: w[k] for k in b} for w in want["busiest_day"]]
    assert {"date", "count", "direct_count", "group_count", "top_kind", "top_contact", "top_contact_count"} <= set(b)


def test_longest_streak_is_with_a_person(stats, want):
    assert stats["longest_streak"] in want["longest_streak"]


def test_busiest_hour_and_weekday(stats, want):
    assert stats["most_active_hour"] in want["most_active_hour"]
    assert stats["most_active_weekday"] in want["most_active_weekday"]


def test_late_night_share(stats, want):
    assert stats["late_night_pct"] == pytest.approx(want["late_night_pct"], abs=6e-5)
    assert stats["late_night_pct_sent"] == pytest.approx(want["late_night_pct_sent"], abs=6e-5)


def test_words_sent(stats, want):
    assert stats["words_sent"] == want["words_sent"]


def test_top_emoji(stats, want):
    assert {k: stats["top_emoji"][k] for k in ("emoji", "count", "texts")} in want["top_emoji"]


def test_every_emoji(run, want):
    for column, key in (("count", "emojis_sent"), ("texts", "emoji_texts")):
        shown = run.inputs["emojis_df"].groupby("emojis")[column].sum().to_dict()
        assert {k: int(v) for k, v in shown.items()} == want[key]


def test_reply_times_are_direct_only(stats, want):
    assert stats["reply_counts"] == want["reply_counts"]
    # Within a second: whether fractions of a second are kept is not a promise
    assert stats["median_reply_min_you"] == pytest.approx(want["median_reply_min_you"], abs=0.02)
    assert stats["median_reply_min_them"] == pytest.approx(want["median_reply_min_them"], abs=0.02)


def test_people_by_year(run):
    """The yearly ranking, which also feeds the leaders of each year: direct messages only."""
    table = run.inputs["top_by_year"]
    for year in sorted(set(table["year"])):
        want = people_of(run.mac.expected(int(year)))
        rows = table[table["year"] == year]
        shown = Counter((base(r.contact_name), int(r.total_messages), int(r.sent), int(r.received)) for r in rows.itertuples())
        assert not shown - want, year
        assert max(n for _, n, _, _ in shown) == max(n for _, n, _, _ in want), year
    years = {int(y) for y, v in run.mac.expected()["years"].items() if v["total"]}
    assert set(map(int, table["year"])) == (years if run.year is None else {run.year})


def test_person_of_each_month(run):
    focus = run.year or 2026
    months = run.mac.expected(focus)["monthly_top"]
    shown = {int(r.month): (base(r.contact_name), int(r.count)) for r in run.inputs["monthly_top_2025"].itertuples(index=False)
             for r in [r._replace(count=r[list(r._fields).index("count")])]}
    assert set(shown) == set(months)
    for month, (name, count) in shown.items():
        assert count == months[month]["count"] and name in months[month]["names"], month


def test_focus_year_people(run):
    want = people_of(run.mac.expected(run.year or 2026))
    top = run.inputs["top_2025"]
    shown = Counter((base(r.contact_name), int(r.total_messages), int(r.sent), int(r.received)) for r in top.itertuples())
    assert not shown - want
    assert sum(shown.values()) == min(10, sum(want.values()))


def test_phrase_counts_include_groups(run, want):
    """'purple otter parade' was sent 13 times to a group and 12 times to a person in 2026."""
    table = run.inputs["phrases_df"]
    found = table[table["phrase"] == "purple otter parade"]
    if run.year == 2025:
        assert found.empty
    else:
        assert found[["year", "count"]].astype(int).values.tolist() == [[2026, 25]]


def test_headline_arguments_match_the_stats(run, stats):
    kw = run.inputs
    assert (kw["total_messages"], kw["total_sent"], kw["total_received"], kw["total_contacts"]) == tuple(
        stats[k] for k in ("total_messages", "total_sent", "total_received", "total_contacts"))


# -- the charts -------------------------------------------------------------------------------------

def total(values):
    """Sum of a plotly value: a list, nested lists, or an array."""
    if hasattr(values, "tolist"):
        values = values.tolist()
    return sum(total(v) if isinstance(v, (list, tuple)) else int(v or 0) for v in values)


def test_heatmap_counts_every_message(run, want):
    chart = run.inputs["charts"]["heatmap"].data[0]
    assert total(chart.z) == want["total"]
    by_day = {str(day)[:3]: total(row) for day, row in zip(chart.y, chart.z)}
    assert by_day == dict(zip(("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"), want["weekdays"]))


def test_volume_chart_counts_every_message(run, want):
    chart = run.inputs["charts"]["yearly_volume"]
    assert sorted(total(bars.y) for bars in chart.data) == sorted((want["sent"], want["received"]))
    if run.year is None:
        columns = Counter()
        for bars in chart.data:
            columns.update({str(x): int(y) for x, y in zip(bars.x, bars.y)})
        assert {k: v for k, v in columns.items() if v} == {y: v["total"] for y, v in want["years"].items()}


def test_hours_chart_counts_every_message(run, want):
    chart = run.inputs["charts"]["peak_hours"]
    hours = Counter()
    for bars in chart.data:
        hours.update({int(x): int(y) for x, y in zip(bars.x, bars.y)})
    assert [hours[h] for h in range(24)] == want["hours"]


def test_people_over_time_chart_is_direct_only(run, want):
    assert sum(total(layer.y) for layer in run.inputs["charts"]["stacked_area"].data) == want["direct"]["total"]


# -- what was left out ------------------------------------------------------------------------------

# fakemac's reason -> the report's key
EXCLUDED = {"reaction": "reactions", "sticker_or_app_update": "stickers_app_updates", "one_sided": "one_sided_msgs",
            "unnamed": "unnamed_contact_msgs", "self_chat": "self_chat_msgs", "unknown_group": "unknown_group_msgs",
            "event": "system_events", "empty": "empty_msgs", "unsent": "unsent_msgs", "not_sent": "not_sent_msgs", "scheduled": "scheduled_msgs", "future": "future_msgs",
            "orphan": "no_chat_msgs", "duplicate": "duplicates"}


def left_out(run, kind=None):
    """{key: rows} from the generator's list."""
    out = Counter()
    for r in run.mac.rows:
        if (run.year is None or r.local.year == run.year) and kind in (None, r.convo.kind if r.convo else "direct"):
            if r.outcome != "counted":
                out[EXCLUDED[r.outcome]] += 1
    return {k: v for k, v in out.items() if v}


def test_left_out_messages_are_explained(run, stats):
    assert {k: v for k, v in stats["excluded"].items() if v} == left_out(run)


def test_left_out_by_kind_of_chat(run, stats):
    for kind in ("direct", "group"):
        assert {k: v for k, v in stats["excluded_by_kind"][kind].items() if v} == left_out(run, kind), kind


def test_every_row_is_either_counted_or_explained(run, stats):
    """Also the ones that are filed in two chats."""
    rows = [r for r in run.mac.rows if run.year in (None, r.local.year)]
    assert any(r.joins > 1 for r in rows) or run.year == 2025
    assert stats["total_messages"] + sum(stats["excluded"].values()) == len(rows)


def test_counted_groups_are_not_listed_as_left_out(stats):
    assert not stats["excluded"].get("group_chat_msgs")


def test_the_printed_totals_are_those_of_the_report(run, want):
    """With --year, the terminal must not show only the totals of all years."""
    period = "In %d" % run.year if run.year else "Counted, all years"
    d, g = want["direct"], want["group"]
    assert "{}: {:,} messages = {:,} with {:,} people + {:,} in {:,} groups".format(
        period, want["total"], d["total"], d["people"], g["total"], g["chats"]) in run.out


def test_the_program_found_no_mismatch(run):
    assert "do not add up" not in run.said
