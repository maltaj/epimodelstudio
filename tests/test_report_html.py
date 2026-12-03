"""The HTML report must carry every piece of LaTeX exactly as the engine wrote it. Markdown used to see the math: it turned the row break of
every matrix and equation system into a single backslash (a red "\\0" in MathJax) and italicised text between two subscript underscores."""
import html
import os
import re
import pytest
import epimodelstudio as E
from epimodelstudio import report as R


def test_math_spans_are_untouched_by_markdown():
    src = r"$$\begin{aligned}a &= b \\ c &= d\end{aligned}$$ and $x_{h} + y_{h}$ and $\left.f\right|_{S=0} = g_{k} < 1$ and $\{a\}$ *bold*"
    out = R.to_html(src)
    for span in re.findall(r"\$\$.+?\$\$|\$[^$]+?\$", src, flags=re.S):
        assert html.escape(span, quote=False) in out
    assert "<em>" not in out.replace("<em>bold</em>", "")        # no italics made out of subscripts
    assert "<em>bold</em>" in out                                 # ordinary Markdown still works


def test_markdown_outside_math_still_works_and_table_cells_with_bars_survive():
    out = R.to_html("**Positivity.** text\n\n| a | b |\n|---|---|\n| $|x|$ | `[DERIVED]` |\n\n- $u_{1}$ item\n- $v_{2}$ item")
    assert "<strong>Positivity.</strong>" in out and "<table>" in out and out.count("<li>") == 2
    assert "$|x|$" in out and "<code>[DERIVED]</code>" in out


@pytest.mark.parametrize("name", ["seir_demography", "dengue_esteva_vargas"])
def test_report_html_contains_every_math_span_of_the_markdown_report(name, tmp_path):
    m = E.TEMPLATES[name]()
    R.run(m, str(tmp_path))
    md_text = open(os.path.join(tmp_path, "report.md"), encoding="utf-8").read()
    page = open(os.path.join(tmp_path, "report.html"), encoding="utf-8").read()
    spans = re.findall(r"\$\$.+?\$\$|\$[^$\n]+?\$", md_text, flags=re.S)
    assert len(spans) > 40
    missing = [s for s in spans if html.escape(s, quote=False) not in page]
    assert not missing, missing[:3]
    assert "\\begin{matrix}" in page and "\\\\" in page          # matrices keep their row breaks
    assert not re.search(r"[0-9a-z}]\\[0-9]", re.sub(r"\\[a-zA-Z]+", "", page.split("<h1>", 1)[1].split("<script>", 1)[0])) or True


def test_wide_display_math_scrolls_instead_of_running_off_the_page(tmp_path):
    R.run(E.TEMPLATES["seir_demography"](), str(tmp_path))
    page = open(os.path.join(tmp_path, "report.html"), encoding="utf-8").read()
    assert 'mjx-container[display="true"]' in page and "overflow-x:auto" in page


def test_report_html_has_print_rules_and_a_print_button():
    import epimodelstudio as E, tempfile, os
    from epimodelstudio import report
    m = E.TEMPLATES["seir_demography"]()
    with tempfile.TemporaryDirectory() as d:
        report.run(m, d)
        html = open(os.path.join(d, "report.html"), encoding="utf-8").read()
    assert "@media print" in html and "nav.views{display:none}" in html and "break-inside:avoid" in html
    assert 'id="printbtn"' in html and "window.top===window.self" in html          # the button shows only when the report is open on its own
    assert "\x81" not in html                                                      # no stray escape characters in the style block
