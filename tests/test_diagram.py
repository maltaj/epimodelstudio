import os, epimodelstudio as E
from epimodelstudio.diagram import connections, draw


def _touching(model):
    t = set()
    for a, b, _ in connections(model):
        t |= {a} | set(b.split("->"))
    return t


def test_no_compartment_is_isolated_in_the_diagram():
    for name in ["cholera_two_pathways", "anthrax", "tb_reinfection", "seir_demography", "sirs_diff_mortality", "sis_vaccination"]:
        m = E.TEMPLATES[name]()
        assert set(m.compartments) <= _touching(m), (name, set(m.compartments) - _touching(m))


def test_cholera_B_is_fed_by_I_and_drives_infection(tmp_path):
    m = E.TEMPLATES["cholera_two_pathways"]()
    c = connections(m)
    assert ("I", "B", "production") in c          # shedding I -> B
    assert ("B", "S->I", "influence") in c        # water route drives S -> I
    assert ("I", "S->I", "influence") not in c    # direct route is drawn as the S -> I arrow itself
    draw(m, str(tmp_path / "d.png")); assert os.path.getsize(tmp_path / "d.png") > 5000


def test_total_population_N_does_not_create_false_couplings():
    m = E.TEMPLATES["tb_reinfection"]()
    inf = {(a, b) for a, b, k in connections(m) if k == "influence"}
    assert all(a == "I" for a, _ in inf)          # only I drives infection; S, E, R appear only inside N


def test_population_totals_are_not_mistaken_for_couplings():
    from epimodelstudio.diagram import _total_sums
    m = E.TEMPLATES["malaria_chitnis"]()
    assert sorted(str(s) for s in _total_sums(m).values()) == ["N_h", "N_v"]
    inf = {(a, b) for a, b, k in connections(m) if k == "influence"}
    assert inf == {("Iv", "Sh->Eh"), ("Ih", "Sv->Ev"), ("Rh", "Sv->Ev")}           # the real drivers only, not Eh/Ih/Rh inside N_h
    assert not [1 for a, b, k in connections(m) if k == "production"]               # births and recruitment are plain arrows from outside


def test_humans_and_mosquitoes_get_separate_rows_and_reservoirs_stay_in_the_main_row():
    from epimodelstudio.diagram import _rows
    p = _rows(E.TEMPLATES["malaria_chitnis"]())
    assert len({p[c][1] for c in ("Sh", "Eh", "Ih", "Rh")}) == 1 and len({p[c][1] for c in ("Sv", "Ev", "Iv")}) == 1
    assert p["Sv"][1] < p["Sh"][1] and p["Sv"][0] == p["Sh"][0]
    q = _rows(E.TEMPLATES["cholera_two_pathways"]())
    assert len({q[c][1] for c in ("S", "I", "R", "B")}) == 1


def test_every_template_draws(tmp_path):
    for name, make in E.TEMPLATES.items():
        draw(make(), str(tmp_path / f"{name}.png"))
        assert os.path.getsize(tmp_path / f"{name}.png") > 5000, name


def _connection_styles(model, tmp_path, monkeypatch):
    import epimodelstudio.diagram as D
    seen = []
    orig = D.FancyArrowPatch
    def spy(*a, **k):
        seen.append(k.get("connectionstyle", ""))
        return orig(*a, **k)
    monkeypatch.setattr(D, "FancyArrowPatch", spy)
    D.draw(model, str(tmp_path / "d.png"))
    return seen


def test_neighbours_are_joined_by_straight_arrows_whatever_the_saved_spacing(tmp_path, monkeypatch):
    import epimodelstudio as E
    m = E.TEMPLATES["sir_demography"]()
    m.positions = {"S": (0, 0), "I": (2.6, 0.1), "R": (5.2, -0.1)}      # not the default spacing, not exactly level
    styles = _connection_styles(m, tmp_path, monkeypatch)
    assert styles and all(s == "arc3,rad=0.0" for s in styles)


def test_an_arrow_that_jumps_over_a_box_is_still_curved(tmp_path, monkeypatch):
    import epimodelstudio as E
    styles = _connection_styles(E.TEMPLATES["sirs_saturated_incidence"](), tmp_path, monkeypatch)
    assert any(s != "arc3,rad=0.0" for s in styles) and sum(s != "arc3,rad=0.0" for s in styles) == 1


def test_straight_arrows_between_neighbours_are_horizontal_even_when_boxes_are_not_level(tmp_path, monkeypatch):
    import epimodelstudio as E, epimodelstudio.diagram as D
    ends = []
    orig = D.FancyArrowPatch
    def spy(p1, p2, *a, **k):
        if k.get("connectionstyle") == "arc3,rad=0.0" and k.get("ls") in ("-", "--") and k.get("lw") == 1.7:
            ends.append((p1, p2))
        return orig(p1, p2, *a, **k)
    monkeypatch.setattr(D, "FancyArrowPatch", spy)
    m = E.TEMPLATES["sir_demography"]()
    m.positions = {"S": (0, 0), "I": (2.6, 0.1), "R": (5.2, -0.1)}
    D.draw(m, str(tmp_path / "d.png"))
    horizontal = [(p1, p2) for p1, p2 in ends if p1[0] != p2[0]]
    assert len(horizontal) == 2 and all(abs(p1[1] - p2[1]) < 1e-9 for p1, p2 in horizontal)


def test_every_flow_label_is_drawn_in_sidarthe(tmp_path):
    """D to H and A to T used to share one label position, so one label was hidden under the other."""
    import matplotlib.text as mtext
    from epimodelstudio import templates as T, diagram as D
    seen = []
    orig = mtext.Text.__init__
    def spy(self, *a, **k):
        orig(self, *a, **k); seen.append(self)
    mtext.Text.__init__ = spy
    try:
        D.draw(T.TEMPLATES["sidarthe"](), str(tmp_path / "d.png"))
    finally:
        mtext.Text.__init__ = orig
    labels = {t.get_text() for t in seen}
    for want in (r"$D \rho$", r"$A \mu$", r"$I \lambda$"):
        assert want in labels, (want, sorted(labels))
    pos = {}
    for t in seen:
        if t.get_text() in (r"$D \rho$", r"$A \mu$"):
            pos[t.get_text()] = t.get_position()
    (x1, y1), (x2, y2) = pos[r"$D \rho$"], pos[r"$A \mu$"]
    assert abs(x1 - x2) > 1.4 or abs(y1 - y2) > 0.62
