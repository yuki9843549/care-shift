"""介護施設のシフト調整アプリ（Streamlitの画面）。

起動: streamlit run app.py
"""

from dataclasses import replace

import pandas as pd
import streamlit as st

from core.checker import check, summarize
from core.excel import make_excel
from core.models import (
    FULL, HOURS, NIGHT, OFF, PAID, REST, SHIFTS, STAFFED, WEEKDAYS, Rules, load_problem, load_table,
)
from core.solver import solve

YEAR, MONTH = 2027, 2
SECONDS = 15            # 計算を打ち切る時間
COLORS = {"早": "#FFE9B8", "日": "#DDF0D9", "遅": "#FFD9C2", "夜": "#C9D3F2",
          "明": "#E6E9F7", "休": "#FFFFFF", "有": "#EAD9F0"}
WISH, ALERT = "#CDEBEA", "#D64545"
WEEKEND = {5: "#1F5FA8", 6: "#B3261E"}     # 曜日の文字の色
FIXED_MARK = "*"

st.set_page_config(page_title="介護施設のシフト調整", page_icon="🗓️", layout="wide")
# #portal は、選択中のマスをもう一度押すと開く拡大表示。スクロールするとマスから離れて残るため、出さない
st.html("<style>.stMainBlockContainer{padding:3.5rem 2rem 2rem} h1{font-size:1.9rem!important}"
        "#portal{display:none}</style>")


# ===== 1. 状態 =====
def set_shift(problem, table, seconds=None, fixed=None, original=None, moved=None):
    """original: 「手で直す前に戻す」で戻る表。指定がなければ、今の表を覚える
    moved: 組み直しで変わった所 [(職員ID, 日付, 前, 後)]"""
    st.session_state.update(
        problem=problem, table=table, original=dict(original or table), seconds=seconds,
        fixed=dict(fixed or {}), moved=moved,
    )
    st.session_state.grid_version = st.session_state.get("grid_version", 0) + 1


def make_problem(rules, absent):
    """画面の設定から、計算の条件を作る。absent: 今月は働けない職員のID"""
    base = load_problem(YEAR, MONTH, rules=rules)
    return replace(
        base, staff=tuple(s for s in base.staff if s.id not in absent),
        requests={k: v for k, v in base.requests.items() if k[0] not in absent},
    )


def rebuild(problem, fixed):
    with st.spinner(f"条件に合う組み合わせを探しています…（最大{SECONDS}秒）"):
        now = st.session_state.table if fixed else None
        result = solve(problem, seconds=SECONDS, fixed=fixed, keep=now)
    if result is None:
        st.session_state.error = (
            "条件を守れる表が見つかりませんでした。" + (
                "固定した所が、ほかの条件とぶつかっています。赤いマスを見直してください。" if fixed
                else "左の条件をゆるめてください。"))
        return
    if not fixed:
        set_shift(problem, result.table, result.seconds)
        return
    moved = [(*key, now[key], k) for key, k in result.table.items() if now[key] != k]
    set_shift(problem, result.table, result.seconds, fixed, st.session_state.original, moved)


if "table" not in st.session_state:
    set_shift(make_problem(Rules(), ()), load_table("sample_shift.csv"))


# ===== 2. 左の設定 =====
with st.sidebar:
    st.header("条件")
    everyone = {s.id: s for s in load_problem(YEAR, MONTH).staff}
    absent = st.multiselect(
        "今月は働けない職員", list(everyone), format_func=lambda i: everyone[i].name,
        placeholder="休職・退職などを試す", help="人手が足りない月に、どの日が不足するかを調べられます。")
    days_off = st.slider("常勤の公休（日）", 7, 11, Rules.days_off)
    max_consecutive = st.slider("連続勤務の上限（日）", 3, 6, Rules.max_consecutive)
    rules = Rules(days_off=days_off, max_consecutive=max_consecutive)
    wanted = make_problem(rules, absent)
    if st.button("シフトを作る", type="primary", width="stretch"):
        rebuild(wanted, {})
    if wanted != st.session_state.problem:
        st.info("条件を変えました。「シフトを作る」を押すと、表に反映されます。")
    st.caption("「シフトを作る」を押すと、手で直した所は消えます。残したいときは、「固定した所を残して組み直す」を使ってください。")

problem, table = st.session_state.problem, st.session_state.table
fixed = st.session_state.fixed
spots, summary = check(problem, table), summarize(problem, table)
names = {s.id: s.name for s in problem.staff}


# ===== 3. 結果のまとめ =====
st.title("介護施設のシフト調整")
st.caption(f"{YEAR}年{MONTH}月・職員{len(problem.staff)}人。自主制作のサンプルで、施設・氏名・希望はすべて架空です。")
if message := st.session_state.pop("error", None):
    st.error(message)

nights = [r[NIGHT] for r, s in zip(summary["rows"], problem.staff)
          if NIGHT in s.shifts and s.role != "新人"]
weekends = [r["土日の休み"] for r, s in zip(summary["rows"], problem.staff) if s.employment == FULL]


def span(values):
    return f"{min(values)}回" if min(values) == max(values) else f"{min(values)}〜{max(values)}回"


for column, (label, value, note) in zip(st.columns(4), [
    ("守れていない条件", f"{len(spots)}件", "人数の不足も含みます"),
    ("かなえた希望休", f"{summary['granted']} / {summary['requested']}件", "有給休暇は別に、すべて入れています"),
    ("1人あたりの夜勤", span(nights), "新人を除く"),
    ("常勤の土日の休み", span(weekends).replace("回", "日"), "少ない人〜多い人"),
]):
    column.metric(label, value, help=note, border=True)

if spots:
    with st.expander(f"守れていない条件（{len(spots)}件）", expanded=True, icon=":material/warning:"):
        shown = 8
        st.markdown("\n".join(f"- {s.message}" for s in spots[:shown])
                    + (f"\n- ほか{len(spots) - shown}件（「集計」で確認できます）" if len(spots) > shown else ""))
elif st.session_state.seconds is not None:
    st.success(f"すべての条件を守った表です。計算時間は{st.session_state.seconds:.1f}秒でした。")
if moved := st.session_state.moved:
    with st.expander(f"組み直しで変わった所（{len(moved)}か所）", icon=":material/sync_alt:"):
        st.markdown("\n".join(f"- {names[i]}さん {d.month}/{d.day}（{WEEKDAYS[d.weekday()]}）：{a} → {b}"
                              for i, d, a, b in sorted(moved, key=lambda m: (m[1], m[0]))))


# ===== 4. シフト表 =====
def make_grid():
    """表示する文字と、マスの色を作る。"""
    columns = [str(d.day) for d in problem.days]
    text = [[WEEKDAYS[d.weekday()] for d in problem.days]]
    style = [[f"color: {WEEKEND.get(d.weekday(), '#51636A')}; background-color: #F2F6F6"
              for d in problem.days]]
    bad = {(s.staff_id, s.day) for s in spots}
    bad_people = {s.staff_id for s in spots if s.staff_id and s.day is None}
    for s in problem.staff:
        words, looks = [], []
        for d in problem.days:
            key, shift = (s.id, d), table[s.id, d]
            words.append(shift + (FIXED_MARK if key in fixed else ""))
            color = WISH if problem.requests.get(key) == OFF and shift in REST else COLORS[shift]
            looks.append(f"background-color: {ALERT}; color: #FFFFFF" if key in bad
                         else f"background-color: {color}; color: #1F2A2E")
        text.append(words)
        style.append(looks)
    for k in STAFFED:
        counts = [sum(table[s.id, d] == k for s in problem.staff) for d in problem.days]
        text.append([str(c) for c in counts])
        style.append([f"background-color: {ALERT}; color: #FFFFFF" if c < problem.rules.required[k]
                      else "background-color: #F2F6F6; color: #51636A" for c in counts])
    index = ["曜日"] + [("⚠ " if s.id in bad_people else "") + s.name for s in problem.staff] \
        + [f"{k}の人数" for k in STAFFED]
    frame = pd.DataFrame(text, index=pd.Index(index, name="氏名"), columns=columns)
    looks = pd.DataFrame(style, index=frame.index, columns=columns)
    return frame.style.apply(lambda _: looks, axis=None)


table_tab, total_tab, rule_tab = st.tabs(["シフト表", "集計", "条件の説明"])
with table_tab:
    def chip(label, color, ink="#1F2A2E"):
        return (f'<span style="background:{color};color:{ink};border:1px solid #C5CFD1;border-radius:4px;'
                f'padding:1px 8px;margin:0 6px 6px 0;display:inline-block">{label}</span>')

    st.html('<div style="font-size:13px;line-height:1.9">'
            + "".join(chip(f"{k} {HOURS[k]}", COLORS[k]) for k in SHIFTS)
            + chip("かなえた希望休", WISH) + chip("守れていない所", ALERT, "#FFFFFF")
            + f"{FIXED_MARK} 手で直して固定した所</div>")
    editor = st.container(border=True)      # 押したマスを直す欄。中身は表の後で入れる
    event = st.dataframe(
        make_grid(), key=f"grid_{st.session_state.grid_version}", height=35 * (len(problem.staff) + 6) + 3,
        width="stretch", on_select="rerun", selection_mode="single-cell",
        column_config={"氏名": st.column_config.TextColumn(width=110),
                       **{str(d.day): st.column_config.TextColumn(width=38) for d in problem.days}},
    )

    cells = [(row, column) for row, column in event.selection.cells if 0 < row <= len(problem.staff)]
    with editor:
        if not cells:
            st.markdown("**表のマスを押すと、ここでシフトを変えられます。** 直した所は固定され、組み直しても残ります。")
        else:
            row, column = cells[0]
            person, d = problem.staff[row - 1], problem.days[int(column) - 1]
            key = (person.id, d)
            wish = problem.requests.get(key)
            st.markdown(f"**{person.name}さん　{d.month}/{d.day}（{WEEKDAYS[d.weekday()]}）**"
                        + {OFF: "　希望休が出ています", PAID: "　有給休暇の申請があります"}.get(wish, ""))
            options = [k for k in SHIFTS if k in person.shifts or k not in STAFFED]
            options = [k for k in options if k != PAID or wish == PAID]
            if table[key] not in options:
                options.append(table[key])

            def change(key=key, widget=f"choice_{person.id}_{d}"):
                shift = st.session_state[widget]
                if shift:
                    st.session_state.table[key] = shift
                    st.session_state.fixed[key] = shift
                    st.session_state.seconds = None
                    st.session_state.moved = None

            left, right = st.columns([3, 1], vertical_alignment="bottom")
            widget = f"choice_{person.id}_{d}"
            st.session_state[widget] = table[key]
            left.segmented_control("シフトを選ぶ", options, key=widget, on_change=change)
            if key in fixed and right.button("この固定を外す", width="stretch"):
                del st.session_state.fixed[key]
                st.rerun()

        left, right = st.columns(2)
        if left.button(f"固定した所を残して組み直す（{len(fixed)}か所）", disabled=not fixed,
                       type="primary", width="stretch"):
            rebuild(problem, fixed)
            st.rerun()
        if right.button("手で直す前に戻す", disabled=table == st.session_state.original and not fixed,
                        width="stretch"):
            set_shift(problem, st.session_state.original)
            st.rerun()

    st.download_button(
        "Excelで保存", make_excel(problem, table, summary, spots, COLORS, "#F2A7A7"),
        file_name=f"シフト表_{YEAR}年{MONTH}月.xlsx", icon=":material/download:")


# ===== 5. 集計と条件の説明 =====
with total_tab:
    st.dataframe(pd.DataFrame(summary["rows"]).drop(columns="職員ID"), hide_index=True, width="stretch",
                 height=35 * (len(problem.staff) + 1) + 3)
    if summary["denied"]:
        st.markdown("**かなえられなかった希望休**")
        st.markdown("\n".join(f"- {names[i]}さん {d.month}/{d.day}（{WEEKDAYS[d.weekday()]}）"
                              for i, d in sorted(summary["denied"], key=lambda x: x[1])))
    if spots:
        st.markdown("**守れていない条件**")
        st.dataframe(pd.DataFrame([(s.rule, s.message) for s in spots], columns=["条件", "内容"]),
                     hide_index=True, width="stretch")

with rule_tab:
    st.markdown(f"""
**必ず守る条件**
- 夜勤の翌日は「明」、その翌日は休み。遅番の翌日は早番にしない
- 連続勤務は{problem.rules.max_consecutive}日まで（「明」も1日と数え、前月末からの続きも数える）
- 常勤の公休は{problem.rules.days_off}日。申請のある有給休暇は必ず入れる
- 夜勤の回数は1人ごとの上限まで。同じ夜勤に入る新人は{problem.rules.max_rookies_at_night}人まで
- 担当できるシフト、働けない曜日、パートの勤務日数を守る

**足りなければ赤く知らせる条件**
- 1日の必要人数：{"、".join(f"{k}{n}人" for k, n in problem.rules.required.items())}
- 夜勤にはリーダーが1人以上

**できるだけ守ること（優先する順）**
1. 希望休をかなえる
2. 夜勤の回数、土日の休みの差を小さくする
3. 夜勤が続くのを減らす。1日だけの勤務を減らす
4. 常勤1人の遅番が、月に8回を超えないようにする
5. 早番・遅番の回数の差を小さくする

組み直しでは、今の表からできるだけ変えないようにします。

組み合わせは、数理最適化（OR-Tools）で探しています。条件と数値はこのサンプルのために決めたもので、法令や人員配置基準への適合を示すものではありません。
""")
