import json, os
import numpy as np
import epimodelstudio as E
from epimodelstudio import analysis as A
from epimodelstudio.summary import summary


def test_summary_rows_and_labels():
    m = E.TEMPLATES["seir_demography"](); r = E.analyse(m)
    rows = {i: (t, l) for i, t, l in summary(m, r)}
    assert "Basic reproduction number" in rows and rows["Basic reproduction number"][1] == A.DERIVED
    assert "stable" in rows["Disease-free equilibrium"][0]
    assert all(l in (A.DERIVED, A.NUM, A.NODEC) for _, _, l in summary(m, r))


def test_summary_flags_backward_bifurcation_as_local_only():
    m = E.TEMPLATES["tb_reinfection"](); r = E.analyse(m)
    rows = {i: t for i, t, l in summary(m, r)}
    assert "local only" in rows["Disease-free equilibrium"] and "BACKWARD" in rows["Bifurcation at $R_0=1$"]


def test_summary_comes_first_in_both_reports(tmp_path):
    E.run(E.TEMPLATES["sir_demography"](), str(tmp_path))
    md = (tmp_path / "report.md").read_text()
    assert md.index("## Summary") < md.index("## 1. Compartment diagram")
    tex = (tmp_path / "report.tex").read_text()
    assert tex.index("Summary") < tex.index("Governing equations")


def test_apply_layout_moves_boxes_and_validates(tmp_path):
    m = E.TEMPLATES["cholera_two_pathways"]()
    pos = E.apply_layout(m, {"B": [6.5, -2.0]})
    assert pos["B"] == (6.5, -2.0) and pos["S"] == (0.0, 0.0)
    f = tmp_path / "layout.json"; f.write_text(json.dumps({"I": [3.5, 1.0]}))
    assert E.apply_layout(m, str(f))["I"] == (3.5, 1.0)
    try: E.apply_layout(m, {"Z": [0, 0]}); assert False
    except ValueError: pass
    from epimodelstudio.diagram import draw
    draw(m, str(tmp_path / "d.png")); assert os.path.getsize(tmp_path / "d.png") > 5000


def test_editor_contains_model_and_drag_updates_layout(tmp_path):
    m = E.TEMPLATES["cholera_two_pathways"]()
    path = E.export_editor(m, str(tmp_path / "ed.html"))
    assert "cholera" in open(path).read().lower()
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        pg = b.new_page(viewport={"width": 1100, "height": 700}); errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.goto("file://" + path)
        box = pg.locator("#b_B").bounding_box()
        pg.mouse.move(box["x"] + 20, box["y"] + 20); pg.mouse.down(); pg.mouse.move(box["x"] - 250, box["y"] + 180, steps=8); pg.mouse.up()
        lay = json.loads(pg.inner_text("#out")); b.close()
    assert not errs and lay["B"][1] < -1.5 and lay["S"] == [0, 0]
    E.apply_layout(m, lay)             # the editor's output is accepted by the engine
