"""シフト作成と条件チェックの確認。

使い方: python -m pytest tests -q
"""

import sys
from collections import Counter
from dataclasses import replace
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from core.checker import check, summarize       # noqa: E402
from core.models import NIGHT, PAID, load_problem, load_table    # noqa: E402
from core.solver import solve                   # noqa: E402


@pytest.fixture(scope="module")
def problem():
    return load_problem(2027, 2)


@pytest.fixture(scope="module")
def table(problem):
    return solve(problem, seconds=20).table


def find(problem, table, shift, **conditions):
    """条件に合う職員が、そのシフトに入っている所を1つ返す。"""
    return next((s, d) for s in problem.staff for d in problem.days
                if table[s.id, d] == shift and all(getattr(s, k) == v for k, v in conditions.items()))


def rules(problem, table):
    return {spot.rule for spot in check(problem, table)}


def test_sample_follows_all_rules(problem, table):
    assert check(problem, table) == []
    assert summarize(problem, table)["requested"] == 42


@pytest.mark.parametrize("before, after, rule", [
    ("明", "日", "夜勤の翌日は明け"),
    ("夜", "日", "必要な人数"),
    ("早", "日", "必要な人数"),
    ("休", "日", "公休の日数"),
    ("有", "日", "有給休暇"),
])
def test_checker_finds_broken_cell(problem, table, before, after, rule):
    s, d = find(problem, table, before, employment="常勤", role="リーダー") \
        if before != "有" else find(problem, table, before)
    assert rule in rules(problem, {**table, (s.id, d): after})


def test_checker_finds_other_rules(problem, table):
    days, broken = problem.days, dict(table)
    first, rookie = problem.staff[0].id, next(s.id for s in problem.staff if s.role == "新人")
    part = next(s for s in problem.staff if s.no_weekdays)
    for i, shift in enumerate(["遅", "早", "日", "日", "日", "日", "日", "夜", "明", "日"]):
        broken[first, days[i]] = shift
    broken[part.id, next(d for d in days if d.weekday() in part.no_weekdays)] = "夜"
    for d in days[:10]:
        broken[rookie, d] = NIGHT
    assert {"遅番の翌日の早番", "連続勤務", "明けの翌日は休み", "働けない曜日", "担当できるシフト",
            "夜勤の上限", "夜勤の翌日は明け"} <= rules(problem, broken)


def test_checker_uses_previous_month(problem, table):
    # 前月末が夜勤の人は、1日が「明」でなければならない
    s = next(s for s in problem.staff if problem.previous[s.id][-1] == NIGHT)
    assert "夜勤の翌日は明け" in rules(problem, {**table, (s.id, problem.days[0]): "日"})


def test_missing_leader(problem, table):
    d = problem.days[3]
    broken = dict(table)
    for s in problem.staff:
        if broken[s.id, d] == NIGHT and s.role == "リーダー":
            broken[s.id, d] = "日"
    assert "夜勤のリーダー" in rules(problem, broken)


def test_short_of_people(problem):
    """夜勤のできる人が3人抜けても、足りない所を示した表を返す。"""
    small = replace(problem, staff=tuple(s for s in problem.staff if s.id not in ("S01", "S02", "S08")))
    small = replace(small, requests={k: v for k, v in small.requests.items()
                                     if k[0] in {s.id for s in small.staff}})
    result = solve(small, seconds=20)
    found = Counter(spot.rule for spot in check(small, result.table))
    assert found["必要な人数"] > 0
    assert set(found) <= {"必要な人数", "夜勤のリーダー"}


def test_fixed_cells_are_kept(problem, table):
    s, d = find(problem, table, "日", employment="常勤", role="リーダー")
    fixed = {(s.id, d): "休"}
    again = solve(problem, seconds=20, fixed=fixed).table
    assert again[s.id, d] == "休" and check(problem, again) == []


def test_paid_leave_is_always_given(problem, table):
    assert all(table[key] == PAID for key, kind in problem.requests.items() if kind == PAID)


def test_first_table_in_app(problem):
    """アプリを開いたときに表示する表が、今のデータと条件に合っているか。"""
    assert check(problem, load_table("sample_shift.csv")) == []
