import os, epimodelstudio as E

def test_latex_export_compiles_and_has_structure(tmp_path):
    out = str(tmp_path / "o")
    r = E.run(E.TEMPLATES["sir_demography"](), out)
    assert r["pdf_ok"] and os.path.getsize(os.path.join(out, "report.pdf")) > 10_000
    tex = open(os.path.join(out, "report.tex")).read()
    for needle in [r"\begin{theorem}", r"\begin{proof}", r"\label{eq:R0}", r"\bibitem{vdDW}", r"\cite{vdDW}"]:
        assert needle in tex
    assert os.path.exists(os.path.join(out, "latex_bundle.zip"))


def test_latex_report_has_the_glossary_and_escapes_it(tmp_path):
    from epimodelstudio import glossary as G, latex as TX, plain as PL
    out = str(tmp_path / "o")
    r = E.run(E.TEMPLATES["sir_demography"](), out)
    assert r["pdf_ok"]
    tex = open(os.path.join(out, "report.tex")).read()
    assert r"\section{Terms used in this report}" in tex and tex.index("Terms used in this report") < tex.index(r"\section{Reproducibility}")
    block = tex.split("Terms used in this report")[1].split(r"\section{Reproducibility}")[0]
    used = PL.plain(E.TEMPLATES["sir_demography"](), r)["terms"]
    assert len(used) >= 5
    for i in used:
        assert TX.esc_gl(G.BY_ID[i]["term"]) in block, i
    assert block.count(r"\item[") >= 5


def test_esc_gl_escapes_every_special_character_once():
    from epimodelstudio.latex import esc_gl
    assert esc_gl(r"a_b %x ^2 {y} ~ & # $ \ < >") == r"a\_b \%x \textasciicircum{}2 \{y\} \textasciitilde{} \& \# \$ \textbackslash{} \textless{} \textgreater{}"


def test_units_with_powers_do_not_break_the_pdf(tmp_path):
    out = str(tmp_path / "o")
    r = E.run(E.TEMPLATES["sirs_nonlinear_hopf"](), out)          # its units contain "individual^2"
    assert r["pdf_ok"], r["pdf_log"][-500:]
    assert r"textasciicircum" in open(os.path.join(out, "report.tex")).read()
