"""数理最適化（OR-Tools CP-SAT）で、1か月分のシフトを作る。

必ず守る条件は制約に、できるだけ守りたいことは点数にして、点数の合計が最も小さい表を探す。
人数だけは「足りない人数」として大きな点数を付け、人手が足りない月でも表を返せるようにする。
"""

from dataclasses import dataclass

from ortools.sat.python import cp_model

from .models import (
    AFTER, DAY, EARLY, FULL, LATE, LEADER, NIGHT, OFF, PAID, REST, ROOKIE, SHIFTS, STAFFED,
)

# できなかったときの点数。大きいものほど優先する
SHORTAGE = 10000        # 必要な人数に1人足りない
NO_LEADER = 5000        # 夜勤にリーダーがいない
REQUEST = 100           # 希望休を1日かなえられない
NIGHT_GAP = 30          # 夜勤の回数の差（1回につき）
WEEKEND_GAP = 15        # 土日の休みの差（1日につき）
NIGHT_REPEAT = 8        # 夜勤 → 明け → 休み の翌日に、また夜勤（1回につき）
SINGLE_WORK = 4         # 休みにはさまれた1日だけの勤務
CHANGE = 10             # 組み直しで、元の表から1マス変わる
LATE_OVER = 6           # 常勤の遅番が、月にLATE_LIMIT回を超える（1回につき）
LATE_LIMIT = 8
SHIFT_GAP = 3           # 早番・遅番の回数の差（1回につき）


@dataclass(frozen=True)
class Result:
    table: dict             # {(職員ID, 日付): シフト}
    is_optimal: bool        # これより良い表がないと確かめられたか
    objective: float
    bound: float
    seconds: float


def solve(problem, seconds=20, workers=2, fixed=None, keep=None):
    """シフト表を作る。作れなければNoneを返す。

    fixed: {(職員ID, 日付): シフト} … 人が決めた所。そのまま残して、ほかを組む。
    keep : {(職員ID, 日付): シフト} … 今の表。渡すと、できるだけ変えずに組み直す。
    """
    model = cp_model.CpModel()
    staff, days, rules = problem.staff, problem.days, problem.rules
    x = {(s.id, d, k): model.new_bool_var(f"{s.id}_{d}_{k}")
         for s in staff for d in days for k in SHIFTS}
    cost = []

    def before(s, i, k):
        """i日目（負なら前月）に、シフトkに入っているか。"""
        if i >= 0:
            return x[s.id, days[i], k]
        past = problem.previous.get(s.id, ())
        return int(-i <= len(past) and past[i] == k)

    for s in staff:
        for i, d in enumerate(days):
            model.add_exactly_one(x[s.id, d, k] for k in SHIFTS)

            # 担当できないシフト、働けない曜日
            for k in STAFFED:
                if k not in s.shifts or (d.weekday() in s.no_weekdays):
                    model.add(x[s.id, d, k] == 0)
            # 有給は申請のある日だけ。申請があれば必ず取る
            model.add(x[s.id, d, PAID] == (problem.requests.get((s.id, d)) == PAID))

            # 夜勤 → 明け → 休み
            model.add(x[s.id, d, AFTER] == before(s, i - 1, NIGHT))
            model.add(sum(x[s.id, d, k] for k in REST) >= before(s, i - 1, AFTER))
            # 遅番の翌日は早番にしない
            model.add(x[s.id, d, EARLY] + before(s, i - 1, LATE) <= 1)
            # 連続勤務の上限
            span = range(i - rules.max_consecutive, i + 1)
            if -span[0] <= len(problem.previous.get(s.id, ())) or span[0] >= 0:
                model.add(sum(before(s, j, k) for j in span for k in REST) >= 1)

            # 夜勤が中1日の休みで続くのを減らす
            if NIGHT in s.shifts:
                repeat = model.new_bool_var("")
                model.add(repeat >= x[s.id, d, NIGHT] + before(s, i - 3, NIGHT) - 1)
                cost.append(NIGHT_REPEAT * repeat)

            # 休みにはさまれた、1日だけの勤務を減らす
            if 0 < i < len(days) - 1:
                single = model.new_bool_var("")
                model.add(single >= 1 - sum(x[s.id, d, k] for k in REST)
                          + sum(before(s, i - 1, k) for k in REST)
                          + sum(x[s.id, days[i + 1], k] for k in REST) - 2)
                cost.append(SINGLE_WORK * single)

        nights = sum(x[s.id, d, NIGHT] for d in days)
        model.add(nights <= s.max_nights)
        if s.employment == FULL:
            model.add(sum(x[s.id, d, OFF] for d in days) == rules.days_off)
        else:
            worked = sum(1 - x[s.id, d, OFF] - x[s.id, d, PAID] for d in days)
            model.add(worked >= s.min_days)
            model.add(worked <= s.max_days)

    for d in days:
        for k in STAFFED:
            lack = model.new_int_var(0, rules.required[k], "")
            model.add(sum(x[s.id, d, k] for s in staff) + lack >= rules.required[k])
            cost.append(SHORTAGE * lack)
        for k in (EARLY, LATE, NIGHT):
            model.add(sum(x[s.id, d, k] for s in staff) <= rules.required[k])
        model.add(sum(x[s.id, d, DAY] for s in staff) <= rules.max_day_shift)
        no_leader = model.new_bool_var("")
        model.add(sum(x[s.id, d, NIGHT] for s in staff if s.role == LEADER) + no_leader >= 1)
        cost.append(NO_LEADER * no_leader)
        model.add(sum(x[s.id, d, NIGHT] for s in staff if s.role == ROOKIE)
                  <= rules.max_rookies_at_night)

    for (sid, d), kind in problem.requests.items():
        if kind == OFF:
            cost.append(REQUEST * (1 - sum(x[sid, d, k] for k in REST)))

    def add_gap(members, count, weight):
        """人による回数の差（最多－最少）を小さくする。"""
        if len(members) > 1:
            high, low = model.new_int_var(0, 31, ""), model.new_int_var(0, 31, "")
            for s in members:
                model.add(count(s) <= high)
                model.add(count(s) >= low)
            cost.append(weight * (high - low))

    full = [s for s in staff if s.employment == FULL]
    night_staff = [s for s in full if NIGHT in s.shifts]
    regulars = [s for s in night_staff if s.role != ROOKIE]
    weekend = [d for d in days if d.weekday() >= 5]
    add_gap(regulars, lambda s: sum(x[s.id, d, NIGHT] for d in days), NIGHT_GAP)
    add_gap(full, lambda s: sum(x[s.id, d, k] for d in weekend for k in REST), WEEKEND_GAP)
    for shift in (EARLY, LATE):
        add_gap(night_staff, lambda s, k=shift: sum(x[s.id, d, k] for d in days), SHIFT_GAP)

    for s in full:
        over = model.new_int_var(0, 31, "")
        model.add(over >= sum(x[s.id, d, LATE] for d in days) - LATE_LIMIT)
        cost.append(LATE_OVER * over)

    for (sid, d), k in (fixed or {}).items():
        model.add(x[sid, d, k] == 1)

    for (sid, d), now in (keep or {}).items():
        cost.append(CHANGE * (1 - x[sid, d, now]))
        for k in SHIFTS:
            model.add_hint(x[sid, d, k], k == now)

    model.minimize(sum(cost))
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = seconds
    solver.parameters.num_workers = workers
    solver.parameters.random_seed = 1
    status = solver.solve(model)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return None
    table = {(s.id, d): next(k for k in SHIFTS if solver.value(x[s.id, d, k]))
             for s in staff for d in days}
    return Result(table, status == cp_model.OPTIMAL, solver.objective_value,
                  solver.best_objective_bound, solver.wall_time)
