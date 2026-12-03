"""Item 3: the plain-language layer and the presentation views.
The layer must never sound more certain than the evidence, must quote the real numbers, and the views must change only what is shown."""
import copy
import re
import pytest

import epimodelstudio as E
from epimodelstudio import plain as PL, report as RE, repro, templates, analysis as A, verify as V
from epimodelstudio.summary import summary as make_summary

RANK = {A.DERIVED: 2, A.NUM: 1, A.NODEC: 0}
STRONG_HEDGES = ("the numbers indicate", "in the simulation", "in a simulation", "numerical")


def seir_units():
    d = repro.model_to_dict(templates.TEMPLATES["seir_demography"]())
    d.update(time_unit="day", population_unit="proportion")
    d["parameters"] = {"beta": {"value": 0.6, "unit": "1/day", "label": "Transmission rate"}, "sigma": {"duration": 5, "label": "Latent period"},
                       "gamma": {"duration": 7, "label": "Infectious period"}, "mu": {"duration": 70, "duration_unit": "year", "label": "Life expectancy"},
                       "Lambda": {"duration": 70, "duration_unit": "year", "label": "Birth rate"}}
    return repro.model_from_dict(d)


@pytest.fixture(scope="module")
def seir(tmp_path_factory):
    out = tmp_path_factory.mktemp("seir")
    m = seir_units(); r = E.run(m, str(out))
    return m, r, out


def analysed(name):
    m = templates.TEMPLATES[name](); return m, RE.analyse(m)


@pytest.fixture(scope="module")
def closed(): return analysed("sir_closed")


@pytest.fixture(scope="module")
def tb(): return analysed("tb_reinfection")


@pytest.fixture(scope="module")
def zero(): return analysed("sirs_nonlinear_hopf")


def point(pl, key):
    return next(p for p in pl["points"] if p["key"] == key)


# ------------------------------------------------------------------ wording follows the label
@pytest.mark.parametrize("fx", ["seir", "closed", "tb", "zero"])
def test_wording_matches_label(fx, request):
    m, r = request.getfixturevalue(fx)[:2]
    pl = PL.plain(m, r)
    assert pl["points"] and pl["trust"]
    for p in pl["points"]:
        low = p["text"].lower()
        if p["label"] == A.DERIVED:
            assert not any(h in low for h in STRONG_HEDGES + ("could not",)), p
        elif p["label"] == A.NUM:
            assert any(h in low for h in STRONG_HEDGES), p
        else:
            assert "could not" in low, p
        assert p["basis"] and p["see"]


@pytest.mark.parametrize("fx", ["seir", "closed", "tb", "zero"])
def test_plain_text_has_no_markup(fx, request):
    m, r = request.getfixturevalue(fx)[:2]
    pl = PL.plain(m, r)
    for t in [pl["headline"], pl["trust"]] + pl["cautions"] + [p["text"] for p in pl["points"]]:
        assert not re.search(r"[$\\`]|\*\*", t), t


@pytest.mark.parametrize("fx", ["seir", "closed", "tb", "zero"])
def test_never_stronger_than_the_technical_summary(fx, request):
    m, r = request.getfixturevalue(fx)[:2]
    pl = PL.plain(m, r)
    tab = {name: lab for name, _, lab in make_summary(m, r)}
    pairs = {"spread": "Basic reproduction number", "speed": "Early growth", "peak": "Epidemic peak", "herd": "Herd-immunity threshold"}
    for key, name in pairs.items():
        pts = [p for p in pl["points"] if p["key"] == key]
        if pts and name in tab:
            assert RANK[pts[0]["label"]] <= RANK[tab[name]], (key, pts[0]["label"], tab[name])
    att = [lab for name, lab in tab.items() if "infections" in name.lower() or "final epidemic size" in name.lower()]
    if att:
        assert RANK[point(pl, "attack")["label"]] <= RANK[att[0]]


# ------------------------------------------------------------------ numbers and units come from the results
def test_numbers_are_the_real_ones(seir):
    m, r, _ = seir
    pl = PL.plain(m, r)
    assert f"about {r['ngm'] and r['R0num']:.3g}" in point(pl, "spread")["text"]
    g = r["metrics"]["by_key"]["growth"]
    assert f"every {g['doubling']:.3g} days" in point(pl, "speed")["text"]
    pk = r["metrics"]["by_key"]["peak"]
    assert f"around day {pk['time']:.0f}" in point(pl, "peak")["text"]
    assert re.search(r"peaks at about \d+% of the population", point(pl, "peak")["text"])
    assert "Transmission rate [beta]" in point(pl, "sensitivity")["text"] or "Life expectancy [mu]" in point(pl, "sensitivity")["text"]


def test_units_decide_the_time_words(seir, closed):
    assert "days" in point(PL.plain(*seir[:2]), "speed")["text"]
    t = point(PL.plain(*closed[:2]), "speed")["text"]
    assert "time units" in t and "days" not in t
    assert any("No time unit was declared" in c for c in PL.plain(*closed[:2])["cautions"])
    assert not any("No time unit was declared" in c for c in PL.plain(*seir[:2])["cautions"])


def test_closed_model_final_size_and_control_number(closed):
    pl = PL.plain(*closed[:2])
    assert "control reproduction number" in point(pl, "spread")["text"]
    assert "final size" in point(pl, "attack")["text"]


def test_totals_above_the_initial_population_are_not_printed_as_huge_percentages(seir):
    m, r, _ = seir
    t = point(PL.plain(m, r), "attack")["text"]
    assert not re.search(r"\d{3,}%", t)
    if r["metrics"]["by_key"]["attack"]["per_capita"] >= 1:
        assert "times the initial population" in t


# ------------------------------------------------------------------ special model types
def test_zero_r0_model_says_a_small_outbreak_cannot_start(zero):
    pl = PL.plain(*zero[:2])
    t = point(pl, "spread")["text"]
    assert "cannot take off" in t and "others at the start" not in t
    assert "herd" not in pl["headline"].lower()


def test_backward_bifurcation_is_in_the_headline(tb):
    m, r = tb
    assert r["bb"]["backward"]
    pl = PL.plain(m, r)
    assert "backward bifurcation" in pl["headline"] and point(pl, "bifurcation")["label"] == A.NUM
    assert pl["headline_label"] == A.NUM          # the caution is numerical evidence, so the headline cannot be 'proved'


def test_herd_immunity_not_decided_is_not_listed_as_a_reliability_caution(tb):
    pl = PL.plain(*tb[:2])
    assert point(pl, "herd")["label"] == A.NODEC
    assert not any("herd-immunity" in c for c in pl["cautions"])


# ------------------------------------------------------------------ fault injection: bad evidence must lower the wording
def test_a_failed_cross_check_puts_a_warning_in_front(seir):
    m, r, _ = seir
    r2 = dict(r); r2["verif"] = dict(r["verif"], any_fail=True)
    pl = PL.plain(m, r2)
    assert pl["headline"].startswith("Warning") and pl["headline_label"] == A.NODEC
    assert "failed" in pl["cautions"][0]


def test_without_a_closed_form_r0_the_statement_is_hedged(seir):
    m, r, _ = seir
    ng = dict(r["ngm"], closed_form=False)
    r2 = dict(r, ngm=ng)
    p = point(PL.plain(m, r2), "spread")
    assert p["label"] == A.NUM and p["text"].startswith("The numbers indicate") and "no closed form" in p["text"]


def test_a_failed_metric_check_becomes_not_decided_in_words(seir):
    m, r, _ = seir
    rows = copy.deepcopy(r["metrics"])
    rows["by_key"]["growth"]["label"] = A.NODEC
    p = point(PL.plain(m, dict(r, metrics=rows)), "speed")
    assert p["label"] == A.NODEC and "could not be established" in p["text"] and "doubles" not in p["text"]


def test_bifurcation_with_failed_assumptions_is_not_decided(tb):
    m, r = tb
    r2 = dict(r, bb=dict(r["bb"], assumptions_ok=False))
    p = point(PL.plain(m, r2), "bifurcation")
    assert p["label"] == A.NODEC and not p["text"].startswith("The numbers indicate")


def test_trust_line_counts_add_up(seir, tb):
    for m, r, *_ in (seir, tb):
        pl = PL.plain(m, r)
        n = len(pl["points"]); nums = [int(x) for x in re.findall(r"(\d+) (?:derived|checked numerically|not decided)", pl["trust"])]
        assert sum(nums) == n


# ------------------------------------------------------------------ views
@pytest.fixture(scope="module")
def blocks(seir):
    m, r, out = seir
    figs = RE.simulate_figs(m, r, str(out))
    return RE.build_blocks(m, r, figs, str(out))


def view(blocks, v): return RE._assemble(blocks, v)


def test_overview_is_plain_and_has_no_proofs(blocks):
    t = view(blocks, "overview")
    assert "What this analysis says" in t and "Read with care" in t and "diagram.png" in t and "timeseries" in t
    for absent in ("Routh", "Governing equations", "Theorem", "Cross-checks", "Computational verification", "Appendix"):
        assert absent not in t


def test_mathematics_view_has_the_proofs_and_not_the_plain_panel(blocks):
    t = view(blocks, "mathematics")
    for present in ("Governing equations", "Routh", "Theorem", "Reproduction number (next-generation matrix)", "Computational verification"):
        assert present in t
    assert "What this analysis says" not in t and "![timeseries]" not in t


def test_epidemiology_view_has_outcomes_and_simulations_but_no_derivations(blocks):
    t = view(blocks, "epidemiology")
    for present in ("Outcome measures", "![timeseries]", "![phase]", "R0 sensitivity", "What this analysis says"):
        assert present in t
    for absent in ("Governing equations", "Routh", "Theorem (van den Driessche"):
        assert absent not in t


def test_everything_view_contains_every_section_of_every_other_view(blocks):
    ev = view(blocks, "everything")
    for v in ("overview", "epidemiology", "mathematics"):
        for tag, txt in blocks:
            if tag in ("title", "views_note", "figures_main") or any(x in RE.VIEWS[v] for x in tag.split("|")) is False:
                continue
            if "figures_main" in tag.split("|") and "sim" not in tag.split("|"):
                continue
            assert txt in ev, (v, tag)


def test_labels_are_never_changed_by_a_view(blocks):
    import collections
    for v in RE.VIEWS:
        t = view(blocks, v)
        assert set(re.findall(r"`\[(DERIVED|CHECKED NUMERICALLY|NOT DECIDED)\]`", t)) <= {"DERIVED", "CHECKED NUMERICALLY", "NOT DECIDED"}
    # every plain-language row in the overview appears with its label next to it
    t = view(blocks, "overview")
    assert len(re.findall(r"\| `\[[A-Z ]+\]` ", t)) >= 5


def test_the_html_has_four_views_and_opens_on_the_overview(seir):
    _, _, out = seir
    h = (out / "report.html").read_text(encoding="utf-8")
    assert h.count('<section class="view"') == 4 and h.count("<button type=\"button\" data-view=") == 4
    assert "show('overview')" in h and "<noscript>" in h
    assert h.index('data-view="overview"') < h.index('data-view="mathematics"')
    assert "Routh" in h and "What this analysis says" in h
    assert (out / "report.md").read_text(encoding="utf-8").count("## What this analysis says") == 1


def test_latex_report_has_the_plain_panel(seir):
    _, r, out = seir
    tex = (out / "report.tex").read_text(encoding="utf-8")
    assert "What this analysis says" in tex and "Read with care" in tex
    assert tex.index("What this analysis says") < tex.index("Summary}")
    assert r["pdf_ok"] in (True, False)


# ------------------------------------------------------------------ the long-run state must not stop early (found while checking the Overview)
def test_slow_demography_does_not_make_the_infection_look_extinct():
    """With a 70-year life expectancy in days, the epidemic fades to ~1e-13 within the simulated period and only returns over decades.
    The long-run state must still be the endemic equilibrium, otherwise the Overview would say 'the infection dies out' wrongly."""
    m = seir_units()
    y, res = A.numeric_endemic(m)
    b, s, g = 0.6, 0.2, 1 / 7; mu = 1 / (70 * 365.25)
    Sstar = (s + mu) * (g + mu) / (b * s)
    assert y[m.compartments.index("S")] == pytest.approx(Sstar, rel=1e-6)
    assert y[m.compartments.index("I")] > 1e-5 and res < 1e-12


def test_models_that_really_die_out_still_report_extinction():
    for name in ("sir_closed", "tb_reinfection"):
        m = templates.TEMPLATES[name](); y, _ = A.numeric_endemic(m)
        assert sum(y[m.compartments.index(c)] for c in m.infected) < 1e-6, name


def test_overview_says_the_infection_persists_for_the_slow_demography_model(seir):
    m, r, _ = seir
    t = point(PL.plain(m, r), "longrun")["text"]
    assert "stays in the population" in t and "dies out" not in t


def test_cross_check_section_has_no_false_mismatch_for_slow_demography(seir):
    _, _, out = seir
    md = (out / "report.md").read_text(encoding="utf-8")
    sec = md[md.index("## 10. Cross-checks"):md.index("## Appendix")]
    assert "MISMATCH" not in sec and "disease persists" in sec
