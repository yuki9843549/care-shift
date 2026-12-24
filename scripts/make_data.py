"""架空の介護施設の、職員・希望休・前月末のシフトのデータを作るツール。

出力 : data/staff.csv、data/requests.csv、data/previous.csv
注意 : 施設名・氏名・希望はすべて架空。出力があれば止まる。作り直すときは --overwrite を付ける。

使い方: python scripts/make_data.py
"""

import argparse
import csv
import random
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from core.models import DATA_DIR, month_days    # noqa: E402

YEAR, MONTH = 2027, 2
SEED = 7
ALL = "早日遅夜"

# 氏名, 雇用形態, 役割, 担当できるシフト, 夜勤の上限, 勤務日数の下限, 上限, 働けない曜日, 前月末の5日間
STAFF = [
    ("青山 恵子", "常勤", "リーダー", ALL, 5, "", "", "", "日 遅 休 早 日"),
    ("石橋 大輔", "常勤", "リーダー", ALL, 5, "", "", "", "休 早 日 遅 夜"),
    ("上原 真由美", "常勤", "リーダー", ALL, 5, "", "", "", "夜 明 休 日 遅"),
    ("榎本 誠", "常勤", "リーダー", ALL, 5, "", "", "", "早 休 遅 夜 明"),
    ("大塚 由香", "常勤", "リーダー", ALL, 5, "", "", "", "遅 夜 明 休 早"),
    ("片桐 健一", "常勤", "リーダー", ALL, 5, "", "", "", "明 休 日 日 休"),
    ("北川 美穂", "常勤", "リーダー", ALL, 5, "", "", "", "日 早 休 休 日"),
    ("久保田 翔", "常勤", "一般", ALL, 5, "", "", "", "休 日 早 遅 夜"),
    ("小松 彩", "常勤", "一般", ALL, 5, "", "", "", "夜 明 休 早 遅"),
    ("坂本 直樹", "常勤", "一般", ALL, 5, "", "", "", "日 休 遅 夜 明"),
    ("篠原 千尋", "常勤", "一般", ALL, 5, "", "", "", "遅 夜 明 休 日"),
    ("関口 奈央", "常勤", "一般", "早日", 0, "", "", "", "早 日 休 休 早"),     # 時短勤務
    ("高木 亮太", "常勤", "新人", ALL, 3, "", "", "", "早 遅 休 日 日"),
    ("土屋 美咲", "常勤", "新人", "早日遅", 0, "", "", "", "休 日 早 日 休"),    # 夜勤はまだ
    ("中島 和子", "パート", "一般", "早日", 0, 10, 12, "土日", "日 早 日 休 休"),
    ("西田 裕子", "パート", "一般", "日", 0, 10, 13, "日", "休 日 日 日 休"),
    ("根本 里美", "パート", "一般", "日遅", 0, 8, 12, "水", "遅 日 休 遅 休"),
    ("野口 茂", "パート", "一般", "早", 0, 8, 12, "", "早 休 早 早 休"),
]
PAID_LEAVE = [("S03", 15), ("S08", 26), ("S12", 5), ("S16", 18)]
POPULAR = {11: 5, 13: 4, 14: 5, 20: 3, 23: 4, 27: 3}    # 希望が重なりやすい日（祝日や週末）


def main():
    parser = argparse.ArgumentParser(description="架空のデータを作ります")
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    if (DATA_DIR / "staff.csv").exists() and not args.overwrite:
        sys.exit("[エラー] データがすでにあります。作り直すときは --overwrite を付けてください。")

    ids = [f"S{i:02d}" for i in range(1, len(STAFF) + 1)]
    rng = random.Random(SEED)
    requests = {(sid, day): "有" for sid, day in PAID_LEAVE}
    for sid, row in zip(ids, STAFF):
        choices = list(range(1, len(month_days(YEAR, MONTH)) + 1))
        # 働けない曜日は、もともと休みなので希望には出さない
        choices = [d for d in choices if "月火水木金土日"[date(YEAR, MONTH, d).weekday()] not in row[7]]
        weights = [POPULAR.get(d, 1) for d in choices]
        wanted = rng.choice([2, 3, 3]) if row[1] == "常勤" else rng.choice([1, 2])
        while sum(key[0] == sid and kind == "休" for key, kind in requests.items()) < wanted:
            requests.setdefault((sid, rng.choices(choices, weights)[0]), "休")

    def write(name, head, rows):
        DATA_DIR.mkdir(exist_ok=True)
        with (DATA_DIR / name).open("w", encoding="utf-8-sig", newline="") as f:
            csv.writer(f).writerows([head, *rows])
        print(f"{name}: {len(rows)}件")

    write("staff.csv", ["職員ID", "氏名", "雇用形態", "役割", "担当できるシフト", "夜勤の上限",
                        "勤務日数の下限", "勤務日数の上限", "働けない曜日"],
          [[sid, *row[:8]] for sid, row in zip(ids, STAFF)])
    write("requests.csv", ["職員ID", "日付", "種類"],
          [[sid, date(YEAR, MONTH, day), kind] for (sid, day), kind in sorted(requests.items())])
    write("previous.csv", ["職員ID", "前月末のシフト"], [[sid, row[8]] for sid, row in zip(ids, STAFF)])


if __name__ == "__main__":
    main()
