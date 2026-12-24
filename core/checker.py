"""シフト表が条件を守っているかを調べる。

最適化の計算とは別に、表だけを見て確かめる。人が手で直した表にも使える。
"""

from collections import Counter
from dataclasses import dataclass
from datetime import date

from .models import (
    AFTER, DAY, EARLY, FULL, LATE, LEADER, NIGHT, OFF, PAID, REST, ROOKIE, STAFFED,
)


@dataclass(frozen=True)
class Spot:
    rule: str               # 条件の名前
    message: str
    staff_id: str | None    # 職員の行の問題なら職員ID、日ごとの人数の問題ならNone
    day: date | None        # 月全体の問題ならNone


def check(problem, table):
    """守れていない所の一覧を返す。空なら、すべての条件を守っている。"""
    found, days, rules = [], problem.days, problem.rules

    def add(rule, message, staff_id=None, day=None):
        found.append(Spot(rule, message, staff_id, day))

    for s in problem.staff:
        past = list(problem.previous.get(s.id, ()))
        row = past + [table[s.id, d] for d in days]
        run = 0
        for i, shift in enumerate(row):
            run = 0 if shift in REST else run + 1
            if i < len(past):
                continue
            d, last = days[i - len(past)], row[i - 1] if i else None

            def warn(rule, text):
                add(rule, f"{s.name}さん {d.month}/{d.day}：{text}", s.id, d)

            if shift in STAFFED and shift not in s.shifts:
                warn("担当できるシフト", f"「{shift}」は担当できません")
            if shift in STAFFED and d.weekday() in s.no_weekdays:
                warn("働けない曜日", "働けない曜日です")
            if last == NIGHT and shift != AFTER:
                warn("夜勤の翌日は明け", "夜勤の翌日が「明」になっていません")
            if last != NIGHT and shift == AFTER:
                warn("夜勤の翌日は明け", "前の日が夜勤ではないのに「明」になっています")
            if last == AFTER and shift not in REST:
                warn("明けの翌日は休み", "夜勤明けの翌日が休みになっていません")
            if last == LATE and shift == EARLY:
                warn("遅番の翌日の早番", "遅番の翌日が早番になっています")
            if run > rules.max_consecutive:
                warn("連続勤務", f"{run}日連続の勤務です（上限{rules.max_consecutive}日）")
            requested = problem.requests.get((s.id, d))
            if requested == PAID and shift != PAID:
                warn("有給休暇", "有給休暇の日に勤務が入っています")
            if shift == PAID and requested != PAID:
                warn("有給休暇", "申請のない日が有給休暇になっています")

        counts = Counter(row[len(past):])
        if counts[NIGHT] > s.max_nights:
            add("夜勤の上限", f"{s.name}さん：夜勤が{counts[NIGHT]}回です（上限{s.max_nights}回）", s.id)
        if s.employment == FULL:
            if counts[OFF] != rules.days_off:
                add("公休の日数", f"{s.name}さん：公休が{counts[OFF]}日です（決まりは{rules.days_off}日）", s.id)
        else:
            worked = len(days) - counts[OFF] - counts[PAID]
            if not s.min_days <= worked <= s.max_days:
                add("パートの勤務日数",
                    f"{s.name}さん：勤務が{worked}日です（{s.min_days}〜{s.max_days}日）", s.id)

    for d in days:
        on = {k: [s for s in problem.staff if table[s.id, d] == k] for k in STAFFED}
        label = f"{d.month}/{d.day}"
        for k in STAFFED:
            limit = rules.max_day_shift if k == DAY else rules.required[k]
            if len(on[k]) < rules.required[k]:
                add("必要な人数", f"{label}：「{k}」が{rules.required[k] - len(on[k])}人足りません", day=d)
            elif len(on[k]) > limit:
                add("必要な人数", f"{label}：「{k}」が{len(on[k]) - limit}人多すぎます", day=d)
        if not any(s.role == LEADER for s in on[NIGHT]):
            add("夜勤のリーダー", f"{label}：夜勤にリーダーがいません", day=d)
        if sum(s.role == ROOKIE for s in on[NIGHT]) > rules.max_rookies_at_night:
            add("夜勤の新人", f"{label}：夜勤の新人が多すぎます", day=d)
    return found


def summarize(problem, table):
    """希望をどれだけかなえたか、負担に差がないかをまとめる。"""
    days = problem.days
    wishes = [(key, table[key] in REST) for key, kind in problem.requests.items() if kind == OFF]
    weekend = [d for d in days if d.weekday() >= 5]
    rows = []
    for s in problem.staff:
        counts = Counter(table[s.id, d] for d in days)
        mine = [ok for (sid, _), ok in wishes if sid == s.id]
        rows.append({
            "職員ID": s.id, "氏名": s.name, "雇用形態": s.employment, "役割": s.role,
            **{k: counts[k] for k in (EARLY, DAY, LATE, NIGHT, OFF, PAID)},
            "土日の休み": sum(table[s.id, d] in REST for d in weekend),
            "希望休": f"{sum(mine)}/{len(mine)}",
        })
    return {"granted": sum(ok for _, ok in wishes), "requested": len(wishes),
            "denied": [key for key, ok in wishes if not ok], "rows": rows}
