"""サンプルのデータでシフトを作り、条件を守れているかを確かめるツール。

出力 : data/sample_shift.csv … アプリを開いたときに、最初に表示する表

使い方: python scripts/solve_sample.py
        python scripts/solve_sample.py --seconds 60
"""

import argparse
import sys
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_DIR))
from core.checker import check, summarize                   # noqa: E402
from core.models import (                                   # noqa: E402
    DATA_DIR, STAFFED, WEEKDAYS, load_problem, save_table,
)
from core.solver import solve                               # noqa: E402


def main():
    parser = argparse.ArgumentParser(description="サンプルのシフトを作ります")
    parser.add_argument("--seconds", type=float, default=20)
    args = parser.parse_args()
    problem = load_problem(2027, 2)
    print(f"職員{len(problem.staff)}人・{len(problem.days)}日分のシフトを作っています（最大{args.seconds:.0f}秒）...")
    result = solve(problem, seconds=args.seconds)
    if result is None:
        sys.exit("[エラー] 条件を守れるシフトが見つかりませんでした。")
    table = result.table

    print("\n" + " " * 12 + " ".join(f"{d.day:2d}" for d in problem.days))
    print(" " * 12 + " ".join(WEEKDAYS[d.weekday()] for d in problem.days))
    for s in problem.staff:
        name = s.name + "　" * (6 - len(s.name))
        print(name + " ".join(table[s.id, d] for d in problem.days))
    for k in STAFFED:
        print(f"{k}の人数　　" + " ".join(
            f"{sum(table[s.id, d] == k for s in problem.staff):2d}" for d in problem.days))

    spots, summary = check(problem, table), summarize(problem, table)
    print(f"\n計算時間: {result.seconds:.1f}秒"
          f"（{'これが最良の表です' if result.is_optimal else '時間内で見つけた一番良い表です'}）")
    print(f"点数: {result.objective:.0f}（これより下がらない線: {result.bound:.0f}）")
    print(f"守れていない条件: {len(spots)}件")
    for spot in spots:
        print("  " + spot.message)
    print(f"希望休: {summary['requested']}件のうち{summary['granted']}件をかなえました")
    for sid, d in summary["denied"]:
        print(f"  かなえられなかった希望: {next(s.name for s in problem.staff if s.id == sid)}さん {d.month}/{d.day}")
    print("\n氏名          早 日 遅 夜 休 有 土日休 希望")
    for r in summary["rows"]:
        print(r["氏名"] + "　" * (7 - len(r["氏名"])) + " ".join(f"{r[k]:2d}" for k in "早日遅夜休有")
              + f"  {r['土日の休み']:2d}    {r['希望休']}")

    save_table(problem, table, DATA_DIR / "sample_shift.csv")
    print(f"\n保存先: {DATA_DIR / 'sample_shift.csv'}（アプリを開いたときに表示する表）")


if __name__ == "__main__":
    main()
