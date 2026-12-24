"""シフトの種類、守る条件の数値、データの読み込み。"""

import csv
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

EARLY, DAY, LATE, NIGHT, AFTER, OFF, PAID = "早", "日", "遅", "夜", "明", "休", "有"
SHIFTS = [EARLY, DAY, LATE, NIGHT, AFTER, OFF, PAID]
STAFFED = [EARLY, DAY, LATE, NIGHT]     # 必要な人数を決めているシフト
REST = [OFF, PAID]                      # 働かない日
HOURS = {EARLY: "7:00〜16:00", DAY: "9:00〜18:00", LATE: "11:00〜20:00",
         NIGHT: "17:00〜翌9:30", AFTER: "夜勤明け", OFF: "公休", PAID: "有給休暇"}
WEEKDAYS = "月火水木金土日"

FULL, PART = "常勤", "パート"
LEADER, GENERAL, ROOKIE = "リーダー", "一般", "新人"


@dataclass(frozen=True)
class Staff:
    id: str
    name: str
    employment: str                 # 常勤・パート
    role: str                       # リーダー・一般・新人
    shifts: tuple[str, ...]         # 担当できるシフト
    max_nights: int                 # 月の夜勤の上限
    min_days: int                   # パートの勤務日数の下限
    max_days: int                   # パートの勤務日数の上限
    no_weekdays: tuple[int, ...]    # 働けない曜日（月=0）


@dataclass(frozen=True)
class Rules:
    required: dict = field(default_factory=lambda: {EARLY: 2, DAY: 2, LATE: 2, NIGHT: 2})
    max_day_shift: int = 4          # 日勤の上限（人が偏らないように）
    max_consecutive: int = 5        # 連続勤務の上限（夜勤明けも1日と数える）
    days_off: int = 9               # 常勤の公休の日数
    max_rookies_at_night: int = 1   # 同じ夜勤に入る新人の上限


@dataclass(frozen=True)
class Problem:
    staff: tuple[Staff, ...]
    days: tuple[date, ...]
    requests: dict                  # {(職員ID, 日付): 「休」か「有」}
    previous: dict                  # {職員ID: 前月末のシフト（古い順）}
    rules: Rules = Rules()


def month_days(year, month):
    first = date(year, month, 1)
    following = date(year + month // 12, month % 12 + 1, 1)
    return tuple(first + timedelta(i) for i in range((following - first).days))


def read_csv(name, folder=DATA_DIR):
    with (Path(folder) / name).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def load_problem(year, month, folder=DATA_DIR, rules=None):
    staff = tuple(Staff(
        id=r["職員ID"], name=r["氏名"], employment=r["雇用形態"], role=r["役割"],
        shifts=tuple(r["担当できるシフト"]), max_nights=int(r["夜勤の上限"] or 0),
        min_days=int(r["勤務日数の下限"] or 0), max_days=int(r["勤務日数の上限"] or 0),
        no_weekdays=tuple(WEEKDAYS.index(w) for w in r["働けない曜日"]),
    ) for r in read_csv("staff.csv", folder))
    requests = {(r["職員ID"], date.fromisoformat(r["日付"])): r["種類"]
                for r in read_csv("requests.csv", folder)}
    previous = {r["職員ID"]: tuple(r["前月末のシフト"].split()) for r in read_csv("previous.csv", folder)}
    return Problem(staff, month_days(year, month), requests, previous, rules or Rules())


def save_table(problem, table, path):
    with Path(path).open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["職員ID", "氏名", *problem.days])
        writer.writerows([s.id, s.name, *(table[s.id, d] for d in problem.days)] for s in problem.staff)


def load_table(name, folder=DATA_DIR):
    return {(r["職員ID"], date.fromisoformat(day)): shift for r in read_csv(name, folder)
            for day, shift in r.items() if day not in ("職員ID", "氏名")}
