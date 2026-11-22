"""v0.9.0: one harvest plan, yield-ranked zones and farmer-defined waits between zones."""
from datetime import date, timedelta

import numpy as np
import pytest

from harvestplanner import sequence as Q
from harvestplanner import zones as Z
from harvestplanner.io import load_demo_fields

MON = date(2026, 11, 23)          # a Monday


@pytest.fixture(scope="module")
def cells():
    c = load_demo_fields("kg/ha")["AREA_1"].cells.copy()
    c["block"] = Z.yield_blocks(c, 3).str.replace("Block ", "Zone ").to_numpy()
    return c


ORDER = ["Zone A", "Zone B", "Zone C"]


def crew(**k):
    base = dict(workers=12, boxes_per_person_day=16, days_per_week=6, start=MON)
    base.update(k)
    return Q.Crew(**base)


def run(cells, waits, cr=None, status=None, cap=21):
    return Q.plan(cells, cr or crew(), ORDER, status or {}, cap, wait_after_previous=waits)


def sched(p):
    return p["blocks"].set_index("block")


# --------------------------------------------------------------------------- calendar rules
def test_zone_calendar_counts_full_calendar_days_after_the_finish():
    work = {"A": 2.4, "B": 1.0, "C": 0.5}
    cal = Q.zone_calendar(["A", "B", "C"], work, MON, 6, {"A": 3, "B": 5, "C": 10})
    assert cal["A"]["wait"] == 0                                             # first zone never waits
    assert cal["A"]["dates"] == [MON, MON + timedelta(1), MON + timedelta(2)]  # 2.4 days -> Mon, Tue, Wed
    assert cal["A"]["finish"] == date(2026, 11, 25)                          # Wednesday
    assert cal["B"]["start"] == date(2026, 12, 1)                            # Thu..Mon pass (5 days) -> Tuesday
    assert cal["C"]["start"] == date(2026, 12, 12)                           # Dec 2..11 pass -> Sat (harvest day)


def test_zero_wait_starts_on_the_next_harvest_day():
    cal = Q.zone_calendar(["A", "B"], {"A": 6.0, "B": 1.0}, MON, 6, {"B": 0})
    assert cal["A"]["finish"] == date(2026, 11, 28)                          # Saturday
    assert cal["B"]["start"] == date(2026, 11, 30)                           # Sunday is not a harvest day


def test_wait_landing_on_a_non_harvest_day_moves_to_the_next_one():
    cal = Q.zone_calendar(["A", "B"], {"A": 1.0, "B": 1.0}, MON, 5, {"B": 4})
    assert cal["A"]["finish"] == MON
    assert cal["B"]["start"] == date(2026, 11, 30)                           # Tue..Fri pass -> Sat -> Monday


def test_non_working_start_date():
    cal = Q.zone_calendar(["A"], {"A": 1.0}, date(2026, 11, 29), 6, {})      # a Sunday
    assert cal["A"]["start"] == date(2026, 11, 30)
    assert Q.first_working_day(date(2026, 11, 28), 5) == date(2026, 11, 30)


# --------------------------------------------------------------------------- the plan
def test_waits_shift_every_later_zone_and_accumulate(cells):
    p0, p5, p510 = (run(cells, w) for w in ({}, {"Zone B": 5}, {"Zone B": 5, "Zone C": 10}))
    s0, s5, s510 = sched(p0), sched(p5), sched(p510)
    assert s0.loc["Zone A", "start_date"] == s5.loc["Zone A", "start_date"] == MON
    assert s5.loc["Zone A", "finish_date"] == s0.loc["Zone A", "finish_date"]        # earlier zones unchanged
    for s, wb, wc in ((s0, 0, 0), (s5, 5, 0), (s510, 5, 10)):
        eb = s.loc["Zone A", "finish_date"] + timedelta(days=wb + 1)
        ec = s.loc["Zone B", "finish_date"] + timedelta(days=wc + 1)
        assert eb <= s.loc["Zone B", "start_date"] <= eb + timedelta(days=1)          # +1 only for a Sunday
        assert ec <= s.loc["Zone C", "start_date"] <= ec + timedelta(days=1)
    assert s510.loc["Zone C", "start_date"] > s5.loc["Zone C", "start_date"] > s0.loc["Zone C", "start_date"]
    assert list(s510["wait_before"]) == [0, 5, 10]
    assert p510["totals"]["wait_total"] == 15


def test_one_crew_never_on_two_zones(cells):
    p = run(cells, {"Zone B": 0, "Zone C": 3})
    s = p["blocks"]
    for a, b in zip(s.itertuples(), list(s.itertuples())[1:]):
        assert b.start_date > a.finish_date
    hc = p["cells"]
    for z1, z2 in zip(ORDER, ORDER[1:]):
        assert hc.loc[hc["block"] == z1, "end_wd"].max() <= hc.loc[hc["block"] == z2, "start_wd"].min()


def test_harvest_days_respect_days_per_week(cells):
    for dpw in (5, 6, 7):
        p = run(cells, {"Zone B": 2, "Zone C": 4}, crew(days_per_week=dpw))
        assert all(d.weekday() < dpw for d in p["cells"].attrs["dates"])
        for z, info in p["cells"].attrs["calendar"].items():
            assert all(d.weekday() < dpw for d in info["dates"])


def test_waits_never_change_production_boxes_or_active_time(cells):
    a, b = run(cells, {}), run(cells, {"Zone B": 9, "Zone C": 14})
    for k in ("production_kg", "boxes", "worker_days", "working_days"):
        assert a["totals"][k] == pytest.approx(b["totals"][k])
    assert a["totals"]["boxes"] == pytest.approx(cells["production_kg"].sum() / 25)
    assert b["totals"]["working_days"] == pytest.approx(b["totals"]["worker_days"] / 12)
    assert b["totals"]["plan_days"] == (b["totals"]["finish_date"] - b["totals"]["first_start"]).days + 1
    assert b["totals"]["plan_days"] > b["totals"]["working_days"]            # duration includes waits


def test_days_in_field_include_the_waits(cells):
    a, b = sched(run(cells, {})), sched(run(cells, {"Zone B": 10}))
    assert b.loc["Zone A", "wait_days"] == pytest.approx(a.loc["Zone A", "wait_days"])
    for z in ("Zone B", "Zone C"):
        assert b.loc[z, "days_to_start"] - a.loc[z, "days_to_start"] >= 10
        assert b.loc[z, "wait_days"] - a.loc[z, "wait_days"] >= 10


def test_growth_uses_the_central_rate_and_respects_condition(cells):
    st_ = {"Zone A": Q.NOT_CHECKED, "Zone B": Q.GROWING, "Zone C": Q.READY}
    p = run(cells, {"Zone B": 5}, status=st_, cap=60)
    s = sched(p)
    hc = p["cells"]
    m = hc["block"] == "Zone B"
    expect = (Q.TEXTBOOK_KG_HA_DAY["central"] * hc.loc[m, "area_ha"] * np.minimum(hc.loc[m, "wait_days"], 60)).sum()
    assert s.loc["Zone B", "extra_kg_central"] == pytest.approx(expect)
    assert s.loc["Zone C", "extra_kg_central"] == 0 and s.loc["Zone A", "extra_kg_central"] == 0
    q = run(cells, {"Zone B": 5}, status={z: Q.GROWING for z in ORDER}, cap=60)
    for k in ("production_kg", "boxes", "working_days"):                         # growth never changes the work
        assert q["totals"][k] == pytest.approx(p["totals"][k])
    assert (sched(q)["crew_days"] == s["crew_days"]).all()


def test_condition_never_changes_the_order_or_dates(cells):
    a = run(cells, {"Zone B": 3})
    b = run(cells, {"Zone B": 3}, status={"Zone C": Q.READY, "Zone A": Q.GROWING})
    assert list(a["blocks"]["block"]) == list(b["blocks"]["block"]) == ORDER
    assert (a["blocks"]["start_date"] == b["blocks"]["start_date"]).all()


def test_order_is_highest_yield_first(cells):
    s = Q.block_stats(cells)
    assert list(s.sort_values("mean_kg_ha", ascending=False)["block"]) == ORDER


def test_without_waits_the_v08_schedule_is_unchanged(cells):
    a = Q.plan(cells, crew(), ORDER, {}, 21)
    b = Q.compare(cells, crew(), ORDER, {}, 21)["progressive"]
    assert (a["blocks"]["start_date"] == b["blocks"]["start_date"]).all()
