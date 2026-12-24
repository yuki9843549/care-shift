"""画面の動きの確認。

使い方: python -m pytest tests -q
"""

from io import BytesIO
from pathlib import Path

from openpyxl import load_workbook
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parent.parent / "app.py")


def open_app():
    app = AppTest.from_file(APP, default_timeout=60).run()
    assert not app.exception
    return app


def metric(app, label):
    return next(m.value for m in app.metric if m.label == label)


def button(app, text):
    return next(b for b in app.button if b.label.startswith(text))


def test_first_view():
    app = open_app()
    assert metric(app, "守れていない条件") == "0件"
    assert button(app, "固定した所を残して").disabled


def test_absent_staff_shows_shortage():
    app = open_app()
    app.multiselect[0].set_value(["S02"]).run()
    assert any("条件を変えました" in i.value for i in app.info)
    button(app, "シフトを作る").click().run()
    assert not app.exception
    assert metric(app, "守れていない条件") != "0件"
    assert any("足りません" in m.value for m in app.markdown)


def test_fix_and_rebuild():
    app = open_app()
    problem, table = app.session_state["problem"], app.session_state["table"]
    key = next((s.id, d) for s in problem.staff for d in problem.days[5:]
               if s.role == "リーダー" and table[s.id, d] == "日")
    app.session_state["table"][key] = app.session_state["fixed"][key] = "休"
    app.run()
    assert metric(app, "守れていない条件") != "0件"
    button(app, "固定した所を残して").click().run()
    assert not app.exception
    assert app.session_state["table"][key] == "休"
    assert len(app.session_state["moved"]) <= 20       # 表全体が変わっていないか
    assert metric(app, "守れていない条件") == "0件"


def test_excel():
    from core.checker import check, summarize
    from core.excel import make_excel
    app = open_app()
    problem, table = app.session_state["problem"], app.session_state["table"]
    colors = dict.fromkeys("早日遅夜明休有", "#FFFFFF")
    data = make_excel(problem, table, summarize(problem, table), check(problem, table), colors, "#FF0000")
    book = load_workbook(BytesIO(data))
    assert book.sheetnames == ["2027年2月", "職員ごとの集計", "守れていない条件"]
    assert book.active.cell(5, 2).value == table[problem.staff[0].id, problem.days[0]]
