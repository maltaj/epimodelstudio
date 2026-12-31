"""The web app in a real browser (Chrome driven by Playwright) against a real server: drawing, editing, validation, import/export,
a full analysis, and safety of text the user typed. Skipped when Playwright, Chrome or the built web app is missing."""
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.request

import pytest

pw = pytest.importorskip("playwright.sync_api")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHROME = next((p for p in (os.environ.get("CHROME_PATH"), "/usr/bin/google-chrome", shutil.which("google-chrome"), shutil.which("chromium")) if p and os.path.exists(p)), None)
pytestmark = [pytest.mark.skipif(CHROME is None, reason="Chrome not found (set CHROME_PATH)"),
              pytest.mark.skipif(not os.path.exists(os.path.join(ROOT, "web", "dist", "index.html")), reason="web app not built (cd web && npm run build)")]


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    env = dict(os.environ, EPIMODELSTUDIO_DATA_DIR=str(tmp_path_factory.mktemp("data")), PYTHONPATH=ROOT)
    proc = subprocess.Popen([sys.executable, "-m", "epimodelstudio_api", "--port", str(port)], cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    url = f"http://127.0.0.1:{port}"
    for _ in range(80):
        try:
            urllib.request.urlopen(url + "/api/health", timeout=1); break
        except Exception:
            time.sleep(0.25)
    else:
        proc.kill(); pytest.fail("server did not start")
    yield url
    proc.terminate(); proc.wait(timeout=10)


@pytest.fixture(scope="module")
def browser():
    with pw.sync_playwright() as p:
        b = p.chromium.launch(executable_path=CHROME, args=["--no-sandbox"])
        yield b
        b.close()


@pytest.fixture()
def page(browser, server):
    ctx = browser.new_context(viewport={"width": 1400, "height": 900}, accept_downloads=True)
    pg = ctx.new_page(); pg.problems = []; pg.dialogs = []
    pg.accept_next = False
    pg.on("dialog", lambda d: (pg.dialogs.append(d.message), (d.accept() if pg.accept_next else d.dismiss()), setattr(pg, "accept_next", False)))      # injected script would announce itself with alert()
    pg.on("pageerror", lambda e: pg.problems.append(f"pageerror: {e}"))
    pg.on("console", lambda m: pg.problems.append(f"console {m.type}: {m.text}") if m.type == "error" and "status of 422" not in m.text and "ERR_TUNNEL" not in m.text else None)  # 422 = the server refusing an invalid model, by design
    pg.on("requestfailed", lambda r: None if ("cdn.jsdelivr.net" in r.url or "ERR_ABORTED" in (r.failure or "")) else pg.problems.append(f"request failed: {r.url}"))   # the report's equation renderer comes from a CDN; this sandbox has no internet
    pg.goto(server)
    pg.wait_for_selector(".react-flow__node")
    yield pg
    assert pg.problems == [], pg.problems
    ctx.close()


def nodes(pg): return sorted(t.strip() for t in pg.locator(".react-flow__node-compartment .cname").all_text_contents())
def n_edges(pg): return pg.locator(".react-flow__edge").count()
def valid(pg): pw.expect(pg.locator(".status")).to_have_text("valid", timeout=15000)
def count(pg, sel, n): pw.expect(pg.locator(sel)).to_have_count(n, timeout=15000)
def name_shown(pg, name): pw.expect(pg.locator(".cname", has_text=re.compile(f"^{name}$"))).to_have_count(1, timeout=15000)


def drag_connect(pg, src, side, dst, dside):
    a = pg.locator(f'.react-flow__node[data-id="{src}"] .react-flow__handle-{side}').bounding_box()
    b = pg.locator(f'.react-flow__node[data-id="{dst}"] .react-flow__handle-{dside}').bounding_box()
    pg.mouse.move(a["x"] + a["width"] / 2, a["y"] + a["height"] / 2); pg.mouse.down()
    pg.mouse.move(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2, steps=20); pg.mouse.up()


# ------------------------------------------------------------------ drawing and editing
def test_opens_with_a_valid_starter_model(page):
    assert nodes(page) == ["I", "R", "S"] and n_edges(page) == 2
    valid(page)
    assert page.get_by_role("button", name="Run analysis").is_enabled()


def open_file_menu(page):
    page.locator("summary", has_text="File").click()


def test_template_loads_with_one_outside_marker_per_flow(page):
    page.select_option("select[aria-label='Start from a template']", label="SEIR with demography")
    count(page, ".react-flow__node-compartment", 4)
    assert nodes(page) == ["E", "I", "R", "S"] and page.locator(".react-flow__node-outside").count() == 5
    assert "SEIR with demography" in page.locator(".banner").inner_text()
    valid(page)


def test_rename_updates_the_canvas_and_undo_restores_it(page):
    page.locator('.react-flow__node[data-id="S"]').click()
    page.get_by_label("Compartment name").fill("Susc"); page.get_by_label("Compartment name").press("Enter")
    name_shown(page, "Susc")
    pw.expect(page.locator(".elabel", has_text="beta*Susc*I")).to_have_count(1, timeout=15000)
    page.get_by_role("button", name="Undo").click()
    name_shown(page, "S")
    assert nodes(page) == ["I", "R", "S"]
    page.get_by_role("button", name="Redo").click()
    name_shown(page, "Susc")


def test_a_refused_rename_explains_why_and_changes_nothing(page):
    page.locator('.react-flow__node[data-id="S"]').click()
    page.get_by_label("Compartment name").fill("I"); page.get_by_label("Compartment name").press("Enter")
    assert "already used" in page.locator(".banner").inner_text() and nodes(page) == ["I", "R", "S"]


def test_dragging_between_boxes_adds_a_flow_with_a_ready_parameter(page):
    drag_connect(page, "S", "bottom", "R", "top")
    count(page, ".react-flow__edge", 3)
    assert "Flow: S → R" in page.locator(".panel h3").inner_text()
    page.get_by_role("tab", name="Model").click()
    assert page.get_by_label("Name of r_S_R").input_value() == "r_S_R"
    valid(page)


def test_add_a_flow_lists_add_outside_markers(page):
    page.locator('.react-flow__node[data-id="S"]').click()
    page.get_by_label("Add a flow into S").select_option(label="Outside the model (births, immigration)")
    page.locator('.react-flow__node[data-id="S"]').click()
    page.get_by_label("Add a flow out of S").select_option(label="Outside the model (death, emigration)")
    count(page, ".react-flow__node-outside", 2)
    valid(page)


def test_add_a_flow_from_the_panel_between_two_compartments_and_to_a_new_one(page):
    before = n_edges(page)
    page.locator('.react-flow__node[data-id="I"]').click()
    page.get_by_label("Add a flow out of I").select_option(label="S")
    count(page, ".react-flow__edge", before + 1)
    pw.expect(page.get_by_role("heading", name="Flow: I → S")).to_be_visible()      # the new flow is selected, ready for its rate
    page.get_by_label("Flow rate").fill("0.3*I"); page.get_by_label("Flow rate").press("Enter")
    page.locator('.react-flow__node[data-id="I"]').click()
    nodes = page.locator(".react-flow__node-compartment").count()
    page.get_by_label("Add a flow into I").select_option(label="A new compartment…")
    count(page, ".react-flow__node-compartment", nodes + 1)
    count(page, ".react-flow__edge", before + 2)
    pw.expect(page.get_by_role("heading", name="Flow: X → I")).to_be_visible()
    page.get_by_role("tab", name="Model").click()
    pw.expect(page.get_by_label("Add a flow out of I")).to_have_count(0)               # the panel now shows the flow, not the compartment


def test_double_click_adds_a_compartment_and_delete_key_removes_it(page):
    box = page.locator(".react-flow__pane").bounding_box()
    page.mouse.dblclick(box["x"] + 150, box["y"] + 120)
    count(page, ".react-flow__node-compartment", 4)
    new = page.locator('.react-flow__node[data-id="X"]'); new.click(); page.keyboard.press("Delete")
    count(page, ".react-flow__node-compartment", 3)


def test_deleting_a_compartment_removes_its_flows(page):
    page.locator('.react-flow__node[data-id="I"]').click(); page.keyboard.press("Delete")
    count(page, ".react-flow__node-compartment", 2)
    assert n_edges(page) == 0


def test_bad_rate_blocks_running_and_explains(page):
    page.locator(".elabel", has_text="gamma*I").click()
    page.get_by_label("Flow rate").fill("beta*S^I"); page.get_by_label("Flow rate").press("Enter")
    pw.expect(page.locator(".status")).to_have_text("needs attention", timeout=15000)
    assert page.get_by_role("button", name="Run analysis").is_disabled()
    page.get_by_role("tab", name="Setup (1)").click()
    assert "cannot be analysed" in page.locator("[role=alert]").inner_text() and "**" in page.locator("[role=alert]").inner_text()
    page.get_by_role("tab", name="Model").click(); page.get_by_label("Flow rate").fill("gamma*I"); page.get_by_label("Flow rate").press("Enter")
    valid(page); assert page.get_by_role("button", name="Run analysis").is_enabled()


def test_undefined_names_can_be_added_in_one_click(page):
    page.locator(".elabel", has_text="gamma*I").click()
    page.get_by_label("Flow rate").fill("kappa*I"); page.get_by_label("Flow rate").press("Enter")
    page.get_by_role("tab", name="Model").click()
    assert "kappa" in page.locator(".note.warn").inner_text()
    page.get_by_role("button", name="Add them").click()
    assert page.get_by_label("Name of kappa").input_value() == "kappa"
    valid(page)


def test_units_and_durations_are_entered_in_the_parameter_table(page):
    page.get_by_role("tab", name="Setup").click(); page.get_by_label("Time unit").select_option("day")
    page.get_by_role("tab", name="Model").click()
    page.get_by_label("Entry mode of gamma").select_option("duration")
    page.get_by_label("Duration of gamma").fill("5")
    page.get_by_label("Meaning of gamma").fill("Infectious period")
    page.get_by_label("Unit of beta").fill("1/day")
    valid(page)
    page.get_by_role("tab", name="Setup").click()
    assert "model is valid" in page.locator(".note.ok").inner_text()


def test_the_draft_survives_a_reload(page):
    page.get_by_role("tab", name="Setup").click()
    page.get_by_label("Model name").fill("My draft"); page.get_by_label("Model name").press("Enter")
    page.wait_for_timeout(300); page.reload(); page.wait_for_selector(".react-flow__node")
    page.get_by_role("tab", name="Setup").click()
    assert page.get_by_label("Model name").input_value() == "My draft"


# ------------------------------------------------------------------ import and export
def test_export_then_import_gives_the_same_model(page, tmp_path):
    page.select_option("select[aria-label='Start from a template']", label="SEIR with demography")
    count(page, ".react-flow__node-compartment", 4)
    with page.expect_download() as d:
        open_file_menu(page); page.get_by_role("button", name="Export model").click()
    path = tmp_path / "out.json"; d.value.save_as(str(path))
    doc = json.loads(path.read_text(encoding="utf-8"))
    assert doc["schema"] == "epimodel-model/2" and doc["model"]["compartments"] == ["S", "E", "I", "R"] and "hash" not in doc
    page.accept_next = True          # "replace the model you are editing?"
    open_file_menu(page); page.get_by_role("button", name="New").click()
    count(page, ".react-flow__node-compartment", 0)
    page.locator("input[type=file][accept*='json']").set_input_files(str(path))
    count(page, ".react-flow__node-compartment", 4)
    assert "Imported out.json" in page.locator(".banner").inner_text()


def test_importing_the_wrong_kind_of_file_shows_an_error_and_keeps_the_model(page, tmp_path):
    bad = tmp_path / "bad.json"; bad.write_text('{"hello": 1}', encoding="utf-8")
    page.locator("input[type=file][accept*='json']").set_input_files(str(bad))
    pw.expect(page.locator(".banner")).to_contain_text("does not look like a model file"); assert nodes(page) == ["I", "R", "S"]
    notjson = tmp_path / "x.json"; notjson.write_text("{nope", encoding="utf-8")
    page.locator("input[type=file][accept*='json']").set_input_files(str(notjson))
    pw.expect(page.locator(".banner")).to_contain_text("not valid JSON")


# ------------------------------------------------------------------ a full analysis
def test_run_shows_findings_with_labels_and_the_full_report(page, server):
    page.get_by_role("tab", name="Model").click()
    page.get_by_label("Meaning of beta").fill("<img src=x onerror=alert(1)> Transmission")
    page.get_by_role("tab", name="Setup").click()
    page.get_by_label("Model name").fill("<script>alert(2)</script>Closed SIR"); page.get_by_label("Model name").press("Enter")
    valid(page)
    page.get_by_role("button", name="Run analysis").click()
    page.wait_for_selector(".findings", timeout=240000)
    head = page.locator(".headline p").inner_text()
    assert "control reproduction number" in head or "reproduction number" in head
    labels = page.locator(".findings .badge").all_inner_texts()
    assert "DERIVED" in labels and "CHECKED NUMERICALLY" in labels and set(labels) <= {"DERIVED", "CHECKED NUMERICALLY", "NOT DECIDED"}
    assert page.locator(".findings .basis").first.inner_text()
    assert "Transmission" in page.locator(".findings").inner_text()          # the user's label is shown as text, never as markup
    assert page.dialogs == []
    page.get_by_role("tab", name="Full report").click()
    fr = page.frame_locator("iframe.report")
    fr.locator("nav.views").wait_for(timeout=30000)
    assert fr.locator("section.view.on h2").first.inner_text() == "What this analysis says"
    fr.get_by_role("button", name="Mathematics").click()
    assert "Governing equations" in fr.locator("section.view.on").inner_text()
    page.wait_for_timeout(1500); assert page.dialogs == []
    page.get_by_role("tab", name="Files").click()
    href = page.get_by_role("link", name="Report (PDF)").get_attribute("href")
    from urllib.parse import urljoin
    assert urllib.request.urlopen(urljoin(server + "/", href)).status == 200
    assert page.locator(".pics img").count() >= 3


def test_cancel_stops_a_running_analysis(page):
    page.select_option("select[aria-label='Start from a template']", label="SEIR with demography")
    count(page, ".react-flow__node-compartment", 4)
    valid(page)
    page.get_by_role("button", name="Run analysis").click()
    page.get_by_role("button", name="Cancel").click()
    page.wait_for_selector(".results", state="detached")
    assert page.get_by_role("button", name="Run analysis").is_enabled()


def test_rate_labels_can_be_dragged_and_put_back(page):
    page.select_option("select[aria-label='Start from a template']", label="SEIR with demography")
    count(page, ".react-flow__node-compartment", 4); valid(page)
    lab = page.locator(".elabel", has_text="beta*S*I").first
    b = lab.bounding_box()
    page.mouse.move(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2); page.mouse.down()
    page.mouse.move(b["x"] + b["width"] / 2 + 10, b["y"] + b["height"] / 2 - 80, steps=10); page.mouse.up()
    a = page.locator(".elabel", has_text="beta*S*I").first.bounding_box()
    assert abs(a["y"] - (b["y"] - 80)) < 6
    page.locator(".elabel", has_text="beta*S*I").first.dblclick()
    r = page.locator(".elabel", has_text="beta*S*I").first.bounding_box()
    assert abs(r["y"] - b["y"]) < 6
    assert nodes(page) == ["E", "I", "R", "S"]               # dragging a label must not move boxes


def test_glossary_tab_searches_and_expands(page):
    page.get_by_role("tab", name="Help").click(); page.get_by_role("button", name="Glossary").click()
    pw.expect(page.locator(".glossary .term").first).to_be_visible(timeout=15000)
    assert page.locator(".glossary .term").count() == 32
    page.get_by_label("Search the glossary").fill("backward")
    pw.expect(page.locator(".glossary .term")).to_have_count(1)
    page.locator(".glossary .term h4 button").click()
    assert "R0 is below 1" in page.locator(".glossary .detail").inner_text() or "below 1" in page.locator(".glossary .detail").inner_text()
    page.get_by_label("Search the glossary").fill("zzzz")
    assert "No term matches" in page.locator(".glossary").inner_text()


def test_finding_links_open_the_matching_definition(page):
    valid(page)
    page.get_by_role("button", name="Run analysis").click()
    page.wait_for_selector(".findings", timeout=240000)
    page.locator(".findings .chip", has_text="What is Basic reproduction number").first.click()
    pw.expect(page.locator(".glossary .term.open h4")).to_have_text("Basic reproduction number (R0)", timeout=15000)
    assert "next-generation" in page.locator(".glossary .detail").inner_text().lower() or "spectral radius" in page.locator(".glossary .detail").inner_text()
    page.get_by_role("tab", name="Model").click()
    page.locator(".findings .chip[aria-label='What do the labels mean?']").click()
    pw.expect(page.locator(".glossary .term.open h4")).to_contain_text("DERIVED")


def test_advisor_suggests_and_loads_a_library_model(page):

    page.get_by_role("button", name="Advisor").click()
    dlg = page.get_by_role("dialog", name="Model advisor")
    pw.expect(dlg).to_be_visible()
    dlg.get_by_label("Through a carrier species such as a mosquito (a vector)").click()
    dlg.get_by_label("Yes, one exposed (latent) period").click()
    pw.expect(dlg.locator(".suggestion").first).to_contain_text("Malaria SEIRS-SEI", timeout=10000)
    assert dlg.locator(".suggestion").count() <= 3
    dlg.locator(".suggestion").first.get_by_role("button", name="What is Vector and host?").click()
    pw.expect(dlg.locator(".definition")).to_be_visible()
    dlg.get_by_label("Through a carrier species such as a mosquito (a vector)").click()          # clicking again clears the answer
    dlg.get_by_label("Through a carrier species such as a mosquito (a vector)").click()
    dlg.locator(".suggestion").first.get_by_role("button", name="Use this model").click()
    pw.expect(dlg).to_have_count(0)
    pw.expect(page.locator(".react-flow__node").first).to_be_visible()
    pw.expect(page.locator(".banner")).to_contain_text("Loaded the template \"Malaria SEIRS-SEI", timeout=10000)


def test_reloading_or_rerunning_does_not_leave_analyses_holding_server_slots(page, server):
    def running():
        return json.loads(urllib.request.urlopen(server + "/api/health").read())["running"]
    page.get_by_label("Start from a template").select_option(label="\u21b3 SEIR with 5 latent stages")     # not analysed by other tests, so never answered from the cache
    pw.expect(page.locator(".banner")).to_contain_text("5 latent stages", timeout=10000)
    page.get_by_role("button", name="Run analysis").click()
    pw.expect(page.locator(".results .note")).to_be_visible(timeout=15000)
    for _ in range(40):
        if running() >= 1: break
        page.wait_for_timeout(250)
    assert running() >= 1
    page.reload(); page.wait_for_selector(".react-flow__node")            # the old analysis must be ended by the new page
    for _ in range(60):
        if running() == 0: break
        page.wait_for_timeout(250)
    assert running() == 0


def test_a_second_run_replaces_the_unfinished_one(page, server):
    def running():
        return json.loads(urllib.request.urlopen(server + "/api/health").read())["running"]
    page.get_by_label("Start from a template").select_option(label="\u21b3 SEIR with 5 latent stages")     # not analysed by other tests, so never answered from the cache
    pw.expect(page.locator(".banner")).to_contain_text("5 latent stages", timeout=10000)
    btn = page.get_by_role("button", name="Run analysis")
    btn.click()
    for _ in range(40):
        if running() == 1: break
        page.wait_for_timeout(250)
    assert running() == 1
    btn.click()
    peak = 0
    for _ in range(12):
        peak = max(peak, running()); page.wait_for_timeout(250)
    assert peak <= 1, peak


def test_source_tab_shows_where_a_library_model_comes_from(page):
    page.get_by_label("Start from a template").select_option(label="SIS with imperfect vaccination")
    pw.expect(page.locator(".banner")).to_contain_text("Loaded the template", timeout=10000)
    page.get_by_role("tab", name="Help").click()
    panel = page.locator(".evidence")
    pw.expect(panel).to_contain_text("Kribs-Zaleta", timeout=10000)
    pw.expect(panel).to_contain_text("Arino")
    pw.expect(panel).to_contain_text("looked up and confirmed")
    open_file_menu(page); page.get_by_role("button", name="New").click()
    page.get_by_role("tab", name="Help").click()
    pw.expect(page.locator(".evidence")).to_have_count(0)
    pw.expect(page.get_by_text("did not come from the library")).to_be_visible()


def test_plain_starts_blank_canvas_and_simple_sir(page):
    sel = "select[aria-label='Start from a template']"
    groups = page.locator(sel + " optgroup").evaluate_all("g => g.map(x => x.label)")
    assert groups[0] == "Plain" and "SIS family (no lasting immunity)" in groups and "Library models" not in groups
    page.select_option(sel, label="Simple SIR")          # nothing edited yet, so no question is asked
    count(page, ".react-flow__node-compartment", 3)
    pw.expect(page.get_by_role("button", name="Run analysis")).to_be_enabled()
    assert page.locator(".canvas-hint").count() == 0
    page.select_option(sel, label="Blank canvas (draw your own)")
    count(page, ".react-flow__node-compartment", 0)
    pw.expect(page.locator(".canvas-hint")).to_contain_text("Add a compartment")
    pw.expect(page.locator(".canvas-hint")).to_contain_text("connect two with an arrow")
    pw.expect(page.get_by_role("button", name="Run analysis")).to_be_disabled()
    page.get_by_role("tab", name="Setup").click()
    pw.expect(page.locator("aside")).to_contain_text("no compartments")
    box = page.locator(".react-flow__pane").bounding_box()
    page.mouse.dblclick(box["x"] + 150, box["y"] + 120)
    count(page, ".react-flow__node-compartment", 1)
    pw.expect(page.locator(".canvas-hint")).to_contain_text("second compartment")
    page.mouse.dblclick(box["x"] + 350, box["y"] + 120)
    count(page, ".react-flow__node-compartment", 2)
    pw.expect(page.locator(".canvas-hint")).to_have_count(0)


def test_new_asks_before_discarding_changes_and_declining_keeps_the_model(page):
    page.select_option("select[aria-label='Start from a template']", label="SEIR with demography")
    count(page, ".react-flow__node-compartment", 4)
    box = page.locator(".react-flow__pane").bounding_box()
    page.mouse.dblclick(box["x"] + 150, box["y"] + 120)          # an edit, so the model now has unsaved changes
    count(page, ".react-flow__node-compartment", 5)
    open_file_menu(page); page.get_by_role("button", name="New").click()
    count(page, ".react-flow__node-compartment", 5)             # asked, declined: nothing lost
    page.accept_next = True
    open_file_menu(page); page.get_by_role("button", name="New").click()
    count(page, ".react-flow__node-compartment", 0)


def test_a_blank_draft_survives_a_reload(page):
    page.accept_next = True
    open_file_menu(page); page.get_by_role("button", name="New").click()
    count(page, ".react-flow__node-compartment", 0)
    page.reload()
    page.wait_for_selector(".canvas-hint")
    count(page, ".react-flow__node-compartment", 0)


def test_blank_canvas_to_runnable_model_with_one_click_fixes(page):
    page.select_option("select[aria-label='Start from a template']", label="Blank canvas (draw your own)")
    box = page.locator(".react-flow__pane").bounding_box()
    page.mouse.dblclick(box["x"] + 200, box["y"] + 200)
    page.mouse.dblclick(box["x"] + 500, box["y"] + 200)
    count(page, ".react-flow__node-compartment", 2)
    ids = page.locator(".react-flow__node-compartment").evaluate_all("n => n.map(x => x.closest('.react-flow__node').dataset.id)")
    page.wait_for_timeout(800)                                   # let the view settle after the boxes appear
    drag_connect(page, ids[0], "bottom", ids[1], "top")
    count(page, ".react-flow__edge", 1)
    page.get_by_role("tab", name="Setup (1)").click()
    pw.expect(page.locator("[role=alert]")).to_contain_text("No infected compartments", timeout=15000)
    page.get_by_role("button", name=f"Mark {ids[1]} as infected", exact=True).click()
    pw.expect(page.locator("[role=alert]")).to_contain_text("initial values are zero", timeout=15000)
    page.get_by_role("button", name=f"Start with 1 in {ids[0]}", exact=True).click()
    pw.expect(page.locator("[role=alert]")).to_contain_text("new infection", timeout=15000)
    page.get_by_role("button", name=f"Mark {ids[0]} → {ids[1]} as new infection").click()
    valid(page)
    assert page.get_by_role("button", name="Run analysis").is_enabled()


def test_unknown_rate_name_offers_to_add_the_parameter(page):
    page.locator(".elabel", has_text="gamma*I").click()
    page.get_by_label("Flow rate").fill("gamma*I*test"); page.get_by_label("Flow rate").press("Enter")
    page.get_by_role("tab", name="Setup (1)").click()
    page.get_by_role("button", name="Add parameter test").click()
    valid(page)


def test_fresh_start_opens_simple_sir_with_a_starting_point_note(page):
    count(page, ".react-flow__node-compartment", 3)
    pw.expect(page.locator(".banner")).to_contain_text("Starting point: a simple SIR model")
    pw.expect(page.get_by_role("button", name="Advisor")).to_be_visible()
    page.reload()                                          # the draft now exists: the page reopens the draft, with no starting-point note
    count(page, ".react-flow__node-compartment", 3)
    pw.expect(page.locator(".banner")).to_have_count(0)


def test_step_hint_follows_the_work_and_file_menu_holds_new_import_export(page):
    hint = page.locator(".stephint")
    pw.expect(hint).to_contain_text("Step 3 of 3")                     # the starting SIR model is valid
    page.get_by_role("button", name="New").count() == 0                # not on the toolbar: inside the File menu
    open_file_menu(page)
    for name in ("New", "Import", "Export model", "Export project"):
        pw.expect(page.get_by_role("button", name=name)).to_be_visible()
    page.get_by_role("button", name="New").click()
    pw.expect(hint).to_contain_text("Step 1 of 3")
    pw.expect(page.locator(".filemenu .menu")).not_to_be_visible()      # the menu closes after a choice
    assert [t.inner_text() for t in page.get_by_role("tab").all()][:1] == ["Model"]
    assert len(page.get_by_role("tab").all()) == 4


def test_outside_markers_are_small(page):
    page.get_by_label("Start from a template").select_option(label="SIS with imperfect vaccination")
    pw.expect(page.locator(".banner")).to_contain_text("Loaded the template", timeout=10000)
    box = page.locator(".react-flow__node-outside").first.bounding_box()
    assert box["width"] < 40 and box["height"] < 40


def test_save_open_and_delete_a_project(page):
    page.get_by_label("Start from a template").select_option(label="SIS with imperfect vaccination")
    pw.expect(page.locator(".banner")).to_contain_text("Loaded the template", timeout=10000)
    open_file_menu(page); page.get_by_role("button", name="Projects").click()
    dlg = page.get_by_role("dialog", name="Saved projects")
    pw.expect(dlg).to_contain_text("Nothing saved yet")
    pw.expect(dlg).to_contain_text("not on a server")
    page.get_by_label("Project name").fill("My vaccination study")
    dlg.get_by_role("button", name="Save").click()
    pw.expect(page.locator(".banner")).to_contain_text("Saved")
    pw.expect(dlg).to_contain_text("My vaccination study (open now)")
    page.keyboard.press("Escape")
    page.accept_next = True
    open_file_menu(page); page.get_by_role("button", name="New").click()
    count(page, ".react-flow__node-compartment", 0)
    open_file_menu(page); page.get_by_role("button", name="Projects").click()
    dlg.get_by_role("button", name="Open").click()
    count(page, ".react-flow__node-compartment", 3)
    pw.expect(page.locator(".banner")).to_contain_text("Opened")
    pw.expect(page.locator(".cnode", has_text="V")).to_be_visible()
    open_file_menu(page); page.get_by_role("button", name="Projects").click()
    page.accept_next = True
    page.get_by_role("button", name="Delete My vaccination study").click()
    pw.expect(dlg).to_contain_text("Nothing saved yet")
    assert any("Delete the saved project" in d for d in page.dialogs)


def test_a_dragged_label_position_is_saved_with_the_project(page):
    page.get_by_label("Start from a template").select_option(label="SIS with imperfect vaccination")
    pw.expect(page.locator(".banner")).to_contain_text("Loaded the template", timeout=10000)
    page.wait_for_timeout(1200)
    lab = page.locator(".elabel", has_text="d*S").first
    b0 = lab.bounding_box()
    page.mouse.move(b0["x"] + b0["width"] / 2, b0["y"] + b0["height"] / 2)
    page.mouse.down(); page.mouse.move(b0["x"] + b0["width"] / 2 + 60, b0["y"] + b0["height"] / 2 + 30, steps=5); page.mouse.up()
    moved = lab.bounding_box()
    assert abs(moved["x"] - b0["x"]) > 30
    open_file_menu(page); page.get_by_role("button", name="Projects").click()
    page.get_by_role("dialog", name="Saved projects").get_by_role("button", name="Save").click()
    page.keyboard.press("Escape")
    page.accept_next = True
    open_file_menu(page); page.get_by_role("button", name="New").click()
    open_file_menu(page); page.get_by_role("button", name="Projects").click()
    page.get_by_role("dialog", name="Saved projects").get_by_role("button", name="Open").click()
    page.wait_for_timeout(1500)
    again = page.locator(".elabel", has_text="d*S").first.bounding_box()
    assert abs(again["x"] - moved["x"]) < 12 and abs(again["y"] - moved["y"]) < 12, (moved, again)


def test_ctrl_s_saves_an_open_project_and_asks_for_a_name_the_first_time(page):
    page.locator(".react-flow__pane").click(position={"x": 40, "y": 40})
    page.keyboard.press("Control+s")
    dlg = page.get_by_role("dialog", name="Saved projects")
    pw.expect(dlg).to_be_visible()
    dlg.get_by_role("button", name="Save").click()
    page.keyboard.press("Escape")
    page.locator(".react-flow__pane").click(position={"x": 40, "y": 40})
    page.get_by_role("button", name="Dismiss").click()
    page.keyboard.press("Control+s")
    pw.expect(page.locator(".banner")).to_contain_text("Saved")
    pw.expect(dlg).not_to_be_visible()


def test_exported_project_file_brings_back_the_model_and_the_dragged_label(page, tmp_path):
    page.get_by_label("Start from a template").select_option(label="SIS with imperfect vaccination")
    pw.expect(page.locator(".banner")).to_contain_text("Loaded the template", timeout=10000)
    page.wait_for_timeout(1200)
    lab = page.locator(".elabel", has_text="d*S").first
    b0 = lab.bounding_box()
    page.mouse.move(b0["x"] + b0["width"] / 2, b0["y"] + b0["height"] / 2)
    page.mouse.down(); page.mouse.move(b0["x"] + b0["width"] / 2 + 60, b0["y"] + b0["height"] / 2 + 30, steps=5); page.mouse.up()
    moved = lab.bounding_box()
    open_file_menu(page)
    with page.expect_download() as dl:
        page.get_by_role("button", name="Export project").click()
    path = tmp_path / "study.json"
    dl.value.save_as(str(path))
    import json
    saved = json.loads(path.read_text())
    assert saved["format"] == "epimodel-project" and saved["doc"]["model"]["name"] and saved["layout"]["labels"]
    page.accept_next = True
    open_file_menu(page); page.get_by_role("button", name="New").click()
    count(page, ".react-flow__node-compartment", 0)
    page.accept_next = True
    page.locator("input[type=file][accept*='json']").set_input_files(str(path))
    count(page, ".react-flow__node-compartment", 3)
    pw.expect(page.locator(".banner")).to_contain_text("project file")
    page.wait_for_timeout(1500)
    again = page.locator(".elabel", has_text="d*S").first.bounding_box()
    assert abs(again["x"] - moved["x"]) < 12 and abs(again["y"] - moved["y"]) < 12, (moved, again)


def test_a_saved_project_can_be_exported_from_the_projects_window_and_a_bad_file_is_refused(page, tmp_path):
    open_file_menu(page); page.get_by_role("button", name="Projects").click()
    dlg = page.get_by_role("dialog", name="Saved projects")
    page.get_by_label("Project name").fill("To export")
    dlg.get_by_role("button", name="Save").click()
    with page.expect_download() as dl:
        dlg.get_by_role("button", name="Export To export").click()
    assert dl.value.suggested_filename == "To_export.json"
    bad = tmp_path / "bad.json"
    bad.write_text('{"format": "epimodel-project", "version": 7, "doc": {}}')
    page.keyboard.press("Escape")
    page.locator("input[type=file][accept*='json']").set_input_files(str(bad))
    pw.expect(page.locator(".banner.error")).to_contain_text("newer version")


def test_a_saved_project_can_be_renamed_in_the_projects_window(page):
    open_file_menu(page); page.get_by_role("button", name="Projects").click()
    dlg = page.get_by_role("dialog", name="Saved projects")
    page.get_by_label("Project name").fill("First name")
    dlg.get_by_role("button", name="Save").click()
    dlg.get_by_role("button", name="Rename First name").click()
    box = dlg.get_by_label("New name for First name")
    box.fill("Second name"); box.press("Enter")
    pw.expect(dlg.get_by_text("Second name")).to_be_visible()
    pw.expect(dlg.get_by_text("First name")).to_have_count(0)
    dlg.get_by_role("button", name="Rename Second name").click()
    dlg.get_by_label("New name for Second name").fill("   ")
    dlg.get_by_role("button", name="Done renaming Second name").click()
    pw.expect(dlg.get_by_role("alert")).to_contain_text("needs a name")


def test_about_shows_the_engine_version_and_the_diagnostics_text(page):
    page.get_by_role("tab", name="Help").click()
    page.get_by_role("button", name="About").click()
    pw.expect(page.get_by_text("Engine version")).to_be_visible(timeout=10000)
    txt = page.get_by_label("Diagnostics text").input_value()
    assert "Engine: " in txt and "Model: " in txt and '"compartments"' in txt


def test_a_dragged_compartment_position_is_saved_with_the_project_and_the_project_file(page, tmp_path):
    node = page.locator('.react-flow__node[data-id="I"]')
    b0 = node.bounding_box()
    page.mouse.move(b0["x"] + b0["width"] / 2, b0["y"] + b0["height"] / 2)
    page.mouse.down(); page.mouse.move(b0["x"] + b0["width"] / 2 + 40, b0["y"] + b0["height"] / 2 + 120, steps=6); page.mouse.up()
    moved = node.bounding_box()
    s_box = page.locator('.react-flow__node[data-id="S"]').bounding_box()
    assert abs(moved["y"] - b0["y"]) > 60
    page.get_by_role("tab", name="Model").click()
    open_file_menu(page); page.get_by_role("button", name="Projects").click()
    dlg = page.get_by_role("dialog", name="Saved projects")
    dlg.get_by_role("button", name="Save").click()
    with page.expect_download() as dl:
        dlg.get_by_role("button", name="Export Simple SIR").click() if dlg.get_by_role("button", name="Export Simple SIR").count() else dlg.get_by_role("button", name=re.compile("^Export ")).first.click()
    path = tmp_path / "moved.json"; dl.value.save_as(str(path))
    assert json.loads(path.read_text())["doc"]["model"]["positions"]["I"]            # the position is in the project file
    page.keyboard.press("Escape")
    page.accept_next = True
    open_file_menu(page); page.get_by_role("button", name="New").click()
    open_file_menu(page); page.get_by_role("button", name="Projects").click()
    page.get_by_role("dialog", name="Saved projects").get_by_role("button", name="Open").click()
    page.wait_for_timeout(1500)
    again = page.locator('.react-flow__node[data-id="I"]').bounding_box()
    s_again = page.locator('.react-flow__node[data-id="S"]').bounding_box()
    # the view is fitted again on opening, so compare the position of I relative to S
    assert abs((again["x"] - s_again["x"]) - (moved["x"] - s_box["x"])) < 6 and abs((again["y"] - s_again["y"]) - (moved["y"] - s_box["y"])) < 6, (moved, s_box, again, s_again)


LABEL_HITS_JS = """() => {
  const labels = [...document.querySelectorAll('.react-flow .elabel')].map(el => ({i: Number(el.dataset.index), r: el.getBoundingClientRect()}));
  const paths = [...document.querySelectorAll('.react-flow__edge')].map(g => ({i: Number((g.getAttribute('data-id')||'').replace(/^f/, '')), p: g.querySelector('path.react-flow__edge-path')})).filter(x => x.p);
  const pts = paths.map(({i, p}) => { const m = p.getScreenCTM(), L = p.getTotalLength(), out = []; for (let l = 0; l <= L; l += 4) { const q = p.getPointAtLength(l); out.push([m.a*q.x + m.c*q.y + m.e, m.b*q.x + m.d*q.y + m.f]); } return {i, out}; });
  let hits = 0;
  for (const {i, r} of labels) { const pad = 3; if (pts.some(s => s.i !== i && s.out.some(([x, y]) => x >= r.left-pad && x <= r.right+pad && y >= r.top-pad && y <= r.bottom+pad))) hits++; }
  return hits;
}"""


@pytest.mark.parametrize("template", ["sidarthe", "sepia_gatto"])
def test_rate_labels_are_kept_off_the_lines_of_other_arrows_on_the_big_models(page, template):
    page.get_by_label("Start from a template").select_option(value=template)
    pw.expect(page.locator(".banner")).to_contain_text("Loaded the template", timeout=10000)
    page.wait_for_timeout(3500)
    # a label may still touch another arrow at a corner (8 such labels remain over all 31 templates, none worse than 2 in one model)
    assert page.evaluate(LABEL_HITS_JS) <= 2


def test_files_tab_offers_the_bundle_and_copy_buttons_for_the_citation(page, server):
    page.context.grant_permissions(["clipboard-read", "clipboard-write"])
    page.get_by_role("button", name="Run analysis").click()
    page.wait_for_selector(".findings", timeout=240000)
    page.get_by_role("tab", name="Files").click()
    from urllib.parse import urljoin
    href = page.get_by_role("link", name="Download the bundle").get_attribute("href")
    data = urllib.request.urlopen(urljoin(server + "/", href)).read()
    import zipfile, io
    names = zipfile.ZipFile(io.BytesIO(data)).namelist()
    assert "README.txt" in names and "model.json" in names and "run_record.json" in names and "SHA256SUMS.txt" in names
    pw.expect(page.locator(".citebox")).to_contain_text("Epidemic Model Studio (epimodelstudio), version")
    page.get_by_role("button", name="Copy methods paragraph").click()
    pw.expect(page.locator(".citebox [role=status]")).to_have_text("Copied the methods paragraph.")
    clip = page.evaluate("navigator.clipboard.readText()")
    assert "next-generation matrix" in clip and "SHA-256" in clip and "`" not in clip
    page.get_by_role("button", name="Copy BibTeX").click()
    assert page.evaluate("navigator.clipboard.readText()").startswith("@misc{")
    assert page.get_by_role("link", name="How to cite (text, BibTeX, methods)").count() == 1
    assert page.dialogs == []


def test_a_dragged_label_survives_a_reload_with_the_draft(page):
    page.get_by_label("Start from a template").select_option(label="SIS with imperfect vaccination")
    pw.expect(page.locator(".banner")).to_contain_text("Loaded the template", timeout=10000)
    page.wait_for_timeout(1500)
    node = lambda: page.locator(".react-flow__node-compartment", has_text="S").first.bounding_box()
    rel = lambda: (lambda l, n: (l["x"] - n["x"], l["y"] - n["y"]))(page.locator(".elabel", has_text="d*S").first.bounding_box(), node())
    before = rel()
    lab = page.locator(".elabel", has_text="d*S").first
    b0 = lab.bounding_box()
    page.mouse.move(b0["x"] + b0["width"] / 2, b0["y"] + b0["height"] / 2)
    page.mouse.down(); page.mouse.move(b0["x"] + b0["width"] / 2 + 70, b0["y"] + b0["height"] / 2 + 40, steps=5); page.mouse.up()
    moved = rel()
    assert abs(moved[0] - before[0]) > 30 or abs(moved[1] - before[1]) > 20
    page.wait_for_timeout(300)
    page.reload(); page.wait_for_selector(".react-flow__node"); page.wait_for_timeout(1800)
    after = rel()
    assert abs(after[0] - moved[0]) < 12 and abs(after[1] - moved[1]) < 12, (before, moved, after)


def test_help_has_a_limits_panel_that_names_the_labels_and_where_work_is_kept(page):
    page.get_by_role("tab", name="Help").click()
    page.get_by_role("button", name="Limits").click()
    box = page.locator(".limits")
    for text in ("DERIVED", "CHECKED NUMERICALLY", "NOT DECIDED", "Fitting to data", "ESTIMATED", "Export project", "no time variable"):
        pw.expect(box).to_contain_text(text)
    assert page.dialogs == []


def test_the_diagram_can_be_exported_as_svg_and_png_from_the_file_menu(page, tmp_path):
    for fmt, magic in (("SVG", b"<"), ("PNG", b"\x89PNG")):
        open_file_menu(page)
        with page.expect_download() as dl:
            page.get_by_role("button", name=f"Export diagram ({fmt})").click()
        assert dl.value.suggested_filename.endswith(f"_diagram.{fmt.lower()}")
        p = tmp_path / dl.value.suggested_filename; dl.value.save_as(str(p))
        data = p.read_bytes()
        assert data.startswith(magic) and len(data) > 2000
        if fmt == "SVG": assert b"<svg" in data[:3000]
    assert page.dialogs == []


def test_the_report_prints_without_its_view_buttons(browser, tmp_path):
    import epimodelstudio as E
    from epimodelstudio import report
    report.run(E.TEMPLATES["seir_demography"](), str(tmp_path))
    pg = browser.new_page()
    pg.route("**/cdn.jsdelivr.net/**", lambda r: r.abort())          # the equation renderer comes from a CDN; this sandbox has no internet
    pg.goto((tmp_path / "report.html").as_uri())
    pg.get_by_role("button", name="Print or save as PDF").wait_for()
    pg.emulate_media(media="print")
    assert pg.evaluate("getComputedStyle(document.querySelector('nav.views')).display") == "none"
    pg.emulate_media(media="screen")
    pg.get_by_role("button", name="Mathematics").click()
    pg.emulate_media(media="print")
    assert "Mathematics view" in pg.evaluate("getComputedStyle(document.querySelector('h1'), '::after').content")
    pdf = pg.pdf(print_background=True)
    assert pdf[:4] == b"%PDF" and len(pdf) > 20000
    pg.close()


AXE = os.path.join(ROOT, "web", "node_modules", "axe-core", "axe.min.js")


@pytest.mark.skipif(not os.path.exists(AXE), reason="axe-core not installed (cd web && npm install)")
def test_main_screens_have_no_automatic_accessibility_violations(browser, server):
    """axe-core with the WCAG 2.0/2.1 A and AA rules over the main screens. Items axe cannot decide (for example text over the canvas) are not
    counted here; the ones found so far were checked by hand (icon-only buttons carry labels; the red tag measures above 4.5:1)."""
    ctx = browser.new_context(viewport={"width": 1400, "height": 900}, bypass_csp=True)      # only this test context lets axe be injected; the app itself refuses injected scripts
    pg = ctx.new_page()
    pg.route("**/cdn.jsdelivr.net/**", lambda r: r.abort())
    pg.goto(server); pg.wait_for_selector(".react-flow__node"); pg.wait_for_timeout(1200)
    pg.add_script_tag(path=AXE)
    found = []

    def scan(name):
        res = pg.evaluate("axe.run(document, {runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa']}}).then(r => ({passes: r.passes.length, v: r.violations.map(v => v.id + ' x' + v.nodes.length + ' ' + v.nodes[0].target.join(' '))}))")
        assert res["passes"] > 10, f"axe did not run on {name}"
        found.extend(f"{name}: {v}" for v in res["v"])

    scan("model")
    pg.get_by_role("tab", name="Setup").click(); scan("setup")
    pg.get_by_role("tab", name="Help").click()
    for t in ("Limits", "Glossary", "About", "Source"):
        pg.get_by_role("button", name=t).click(); pg.wait_for_timeout(300); scan("help/" + t)
    pg.get_by_role("button", name="Advisor").click(); pg.wait_for_timeout(400); scan("advisor"); pg.keyboard.press("Escape")
    if pg.get_by_role("dialog").count(): pg.get_by_role("button", name="Close").first.click()
    open_file_menu(pg); pg.get_by_role("button", name="Projects").click(); pg.wait_for_timeout(300); scan("projects"); pg.get_by_role("button", name="Close").first.click()
    pg.get_by_role("button", name="Run analysis").click(); pg.wait_for_selector(".findings", timeout=240000); scan("findings")
    pg.get_by_role("tab", name="Files").click(); scan("files")
    ctx.close()
    assert found == [], found


def test_a_failed_import_keeps_undo_and_a_second_tab_is_told_about_the_shared_draft(page, server, tmp_path):
    page.get_by_role("tab", name="Setup").click()
    page.get_by_label("Model name").fill("Tab one"); page.get_by_label("Model name").press("Enter")
    page.wait_for_timeout(300)
    bad = tmp_path / "x.json"; bad.write_text("{nope", encoding="utf-8")
    page.locator("input[type=file][accept*='json']").set_input_files(str(bad))
    pw.expect(page.locator(".banner")).to_contain_text("not valid JSON")
    pw.expect(page.get_by_role("button", name="Undo")).to_be_enabled()         # the message did not wipe the history
    # a second tab at the same address changes the shared draft
    other = page.context.new_page(); other.goto(server); other.wait_for_selector(".react-flow__node")
    other.get_by_role("tab", name="Setup").click()
    other.get_by_label("Model name").fill("Tab two"); other.get_by_label("Model name").press("Enter")
    pw.expect(page.locator(".banner")).to_contain_text("another tab", timeout=10000)
    other.close()


# ---------------------------------------------------------------------------------------------------- fitting (step 9)
FIT_CSV = "date,cases,deaths\n" + "".join(f"{d},{c},0\n" for d, c in zip(
    ["2020-03-02", "2020-03-09", "2020-03-16", "2020-03-23", "2020-03-30", "2020-04-06", "2020-04-13", "2020-04-20"], [37, 91, 210, 420, 640, 590, 380, 190]))


def read_data(page, tmp_path):
    f = tmp_path / "cases.csv"; f.write_text(FIT_CSV)
    page.get_by_role("tab", name="Setup").click()
    page.get_by_label("Time unit").select_option("day")
    page.get_by_role("tab", name="Data").click()
    page.set_input_files("input[type=file][accept*='csv']", str(f))
    page.get_by_role("button", name="Read the file with these choices").click()
    page.wait_for_selector("text=How the counts were measured")


def test_the_data_tab_will_not_fit_until_the_reading_is_confirmed_and_something_is_ticked(page, tmp_path):
    read_data(page, tmp_path)
    go = page.get_by_role("button", name="Fit the model to the data")
    pw.expect(go).to_be_disabled()
    page.get_by_role("button", name="The first day of the period").click()
    page.wait_for_selector("text=new infections in the 7 days starting on that date", timeout=15000)
    assert "Confirm how your data will be read." in page.inner_text(".datatab")
    page.get_by_label("This is how my data should be read.").check()
    assert "Tick at least one parameter" in page.inner_text(".datatab")
    page.get_by_role("tab", name="Model").click()
    page.get_by_label("Fit beta to the data").check()
    page.get_by_role("tab", name="Data").click()
    pw.expect(go).to_be_enabled()
    page.get_by_role("button", name="The last day of the period").click()           # changing the reading withdraws the confirmation
    pw.expect(go).to_be_disabled(timeout=15000)


def test_a_count_can_be_the_sum_of_several_compartments_and_the_reading_says_so(page, tmp_path):
    f = tmp_path / "cases.csv"; f.write_text(FIT_CSV)
    page.get_by_role("tab", name="Setup").click()
    page.get_by_label("Time unit").select_option("day")
    page.get_by_role("tab", name="Data").click()
    page.set_input_files("input[type=file][accept*='csv']", str(f))
    page.get_by_label("Quantity 1").select_option("I")
    group = page.get_by_role("group", name="Compartments added up for cases")
    pw.expect(group).to_be_visible()
    group.get_by_label("R", exact=True).check()
    pw.expect(page.get_by_label("Quantity 1")).to_have_value("I+R")
    page.get_by_role("button", name="Read the file with these choices").click()
    page.wait_for_selector("text=the sum of the compartments I and R", timeout=15000)
    group.get_by_label("I", exact=True).uncheck()
    group.get_by_label("R", exact=True).click()                          # the last compartment cannot be taken away
    pw.expect(page.get_by_label("Quantity 1")).to_have_value("R")
    pw.expect(group.get_by_label("R", exact=True)).to_be_checked()


def test_the_start_date_can_be_set_fitted_and_the_reading_says_so(page, tmp_path):
    read_data(page, tmp_path)
    page.get_by_role("button", name="The first day of the period").click()
    page.wait_for_selector("text=This is how my data should be read", timeout=15000)
    page.get_by_label("The epidemic began before the first date").check()
    page.get_by_label("Time before the first date").fill("3")
    page.get_by_label("fit it").last.check()
    pw.expect(page.get_by_label("max of the time before the first date")).to_have_value("10")
    pw.expect(page.get_by_label("min of the time before the first date")).to_have_value("0")
    pw.expect(page.locator(".datatab")).to_contain_text("This is how my data should be read", timeout=15000)
    pw.expect(page.get_by_label("This is how my data should be read.")).not_to_be_checked()   # a change of the reading must be confirmed again
    page.get_by_label("The epidemic began before the first date").uncheck()
    pw.expect(page.get_by_label("Time before the first date")).to_have_count(0)


def test_a_fit_runs_from_the_file_to_a_labelled_result_and_goes_stale_when_the_model_changes(page, tmp_path):
    read_data(page, tmp_path)
    page.get_by_role("button", name="The first day of the period").click()
    page.wait_for_selector("text=This is how my data should be read", timeout=15000)
    page.get_by_label("This is how my data should be read.").check()
    page.get_by_label("Intervals for each estimate (profile likelihood)").uncheck()
    page.get_by_label("A band around the fitted curve, and the range of R0").uncheck()
    page.get_by_label("Check whether the data can separate the fitted quantities").uncheck()
    page.get_by_role("tab", name="Model").click()
    page.get_by_label("Fit beta to the data").check()
    page.get_by_role("tab", name="Data").click()
    page.get_by_label("Time allowed in minutes").fill("1")
    page.get_by_role("button", name="Fit the model to the data").click()
    page.wait_for_selector(".fitresults", timeout=240000)
    text = page.inner_text(".fitresults")
    assert ("ESTIMATED" in text or "NOT DECIDED" in text) and "beta" in text and "no interval was computed" in text
    assert "Last fit:" in page.inner_text(".datatab")
    page.get_by_role("tab", name="Files").click()
    assert "Download the bundle" in page.inner_text(".fitresults")
    page.get_by_role("tab", name="Model").click()
    page.get_by_label("Value of beta").fill("0.9")
    pw.expect(page.locator(".fitresults")).to_contain_text("belongs to an earlier version of the model", timeout=15000)


def test_an_exported_project_keeps_the_data_and_the_fit_settings(page, tmp_path):
    read_data(page, tmp_path)
    page.get_by_role("button", name="The first day of the period").click()
    page.get_by_role("tab", name="Model").click()
    page.get_by_label("Fit beta to the data").check()
    open_file_menu(page)
    with page.expect_download() as d:
        page.get_by_role("button", name="Export project").click()
    out = tmp_path / "p.json"; d.value.save_as(str(out))
    doc = json.loads(out.read_text())
    assert doc["fit"]["data"]["series"][0]["name"] == "cases" and "beta" in doc["fit"]["settings"]["parameters"] and doc["fit"]["spec"]["series"][0]["anchor"] == "start"
    assert "deaths" not in json.dumps(doc["fit"]["data"])                                 # only the mapped column is kept
    page.reload(); page.wait_for_selector(".react-flow__node")
    open_file_menu(page)
    page.accept_next = True
    page.set_input_files("input[type=file][accept*='json']", str(out))
    page.get_by_role("tab", name="Data").click()
    pw.expect(page.locator(".datatab")).to_contain_text("This project already holds data: cases, 8 rows", timeout=15000)
    page.get_by_role("tab", name="Model").click()
    pw.expect(page.get_by_label("Fit beta to the data")).to_be_checked()


def test_a_saved_project_gets_its_report_and_downloads_back_without_fitting_again(page, tmp_path):
    read_data(page, tmp_path)
    page.get_by_role("button", name="The first day of the period").click()
    page.wait_for_selector("text=This is how my data should be read", timeout=15000)
    page.get_by_label("This is how my data should be read.").check()
    page.get_by_label("Intervals for each estimate (profile likelihood)").uncheck()
    page.get_by_label("A band around the fitted curve, and the range of R0").uncheck()
    page.get_by_label("Check whether the data can separate the fitted quantities").uncheck()
    page.get_by_role("tab", name="Model").click()
    page.get_by_label("Fit beta to the data").check()
    page.get_by_role("tab", name="Data").click()
    page.get_by_label("Time allowed in minutes").fill("1")
    page.get_by_role("button", name="Fit the model to the data").click()
    page.wait_for_selector(".fitresults", timeout=240000)
    pw.expect(page.get_by_role("tab", name="Files")).to_be_visible(timeout=60000)
    estimate_before = page.inner_text(".fitresults")
    open_file_menu(page)
    with page.expect_download() as d:
        page.get_by_role("button", name="Export project").click()
    out = tmp_path / "p.json"; d.value.save_as(str(out))
    assert json.loads(out.read_text())["fit"]["record"]["estimate"]
    page.evaluate("sessionStorage.clear()")
    page.reload(); page.wait_for_selector(".react-flow__node")
    open_file_menu(page)
    page.accept_next = True
    page.set_input_files("input[type=file][accept*='json']", str(out))
    pw.expect(page.locator(".fitresults")).to_be_visible(timeout=15000)
    assert page.get_by_role("tab", name="Files").count() == 0                           # no report yet: the server no longer holds the fit
    page.get_by_role("button", name="Rebuild them from this saved fit").click()
    pw.expect(page.get_by_role("tab", name="Files")).to_be_visible(timeout=120000)
    page.get_by_role("tab", name="Fit").click()
    pw.expect(page.locator(".fitfig")).to_be_visible(timeout=15000)
    assert "beta" in page.inner_text(".fitresults")
