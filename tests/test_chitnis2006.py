"""T21 Malaria SEIRS-SEI: Chitnis, Cushing & Hyman, SIAM J. Appl. Math. 67(1) (2006) 24-45 (the original; read on 18 Nov 2026).

Checked from the printed paper: system (2.1) with infection rates (2.3) and total bites (2.4); the scaled system (2.8) is consistent with (2.1);
R0 = sqrt(Kvh*Khv) with (3.3); printed R0 = 0.9898 for Table 4.1, R0 = 1.155 for sigma_v = 0.7, sigma_h = 21, R0 = 1.6 for psi_v = 0.13, mu1_v = 0.033;
R0 = zeta*sqrt(AB) (4.3), so R0 = 1 at zeta = 7.494e-4 (delta_h = 3.454e-4) and zeta = 7.209e-4 (delta_h = 3.419e-5); the saddle-node at zeta = 7.417e-4;
three equilibria at Table 4.1 (stable disease-free, stable large endemic, unstable small endemic); Fig. 4.2 (two initial conditions, two outcomes).
Unlike the thesis (test T14), the printed R0 of the paper IS reproduced.
"""
import numpy as np
import pytest
import epimodelstudio as E
from epimodelstudio import analysis as A, backward as B

NAME = "malaria_chitnis_2006"
ORDER = ["Sh", "Eh", "Ih", "Rh", "Sv", "Ev", "Iv"]


def equilibrium_sizes(P):
    """N_h* and N_v* of (3.1)."""
    Nh = ((P["psi_h"] - P["mu1_h"]) + np.sqrt((P["psi_h"] - P["mu1_h"]) ** 2 + 4 * P["mu2_h"] * P["Lambda_h"])) / (2 * P["mu2_h"])
    return Nh, (P["psi_v"] - P["mu1_v"]) / P["mu2_v"]


def paper_rhs(P, y):
    """System (2.1)-(2.4), written out from the paper."""
    Sh, Eh, Ih, Rh, Sv, Ev, Iv = y
    Nh, Nv = Sh + Eh + Ih + Rh, Sv + Ev + Iv
    b = P["sigma_v"] * Nv * P["sigma_h"] * Nh / (P["sigma_v"] * Nv + P["sigma_h"] * Nh)             # (2.4)
    bh, bv = b / Nh, b / Nv
    lam_h = bh * P["beta_hv"] * Iv / Nv                                                              # (2.3)
    lam_v = bv * (P["beta_vh"] * Ih / Nh + P["beta_vh_r"] * Rh / Nh)
    fh, fv = P["mu1_h"] + P["mu2_h"] * Nh, P["mu1_v"] + P["mu2_v"] * Nv
    return np.array([P["Lambda_h"] + P["psi_h"] * Nh + P["rho_h"] * Rh - lam_h * Sh - fh * Sh,
                     lam_h * Sh - P["nu_h"] * Eh - fh * Eh,
                     P["nu_h"] * Eh - P["gamma_h"] * Ih - fh * Ih - P["delta_h"] * Ih,
                     P["gamma_h"] * Ih - P["rho_h"] * Rh - fh * Rh,
                     P["psi_v"] * Nv - lam_v * Sv - fv * Sv,
                     lam_v * Sv - P["nu_v"] * Ev - fv * Ev,
                     P["nu_v"] * Ev - fv * Iv])


def paper_R0(P):
    """R0 = sqrt(Kvh*Khv) with (3.3a), (3.3b), at the disease-free state."""
    Nh, Nv = equilibrium_sizes(P)
    den = P["sigma_v"] * Nv + P["sigma_h"] * Nh
    bh_star, bv_star = P["sigma_v"] * P["sigma_h"] * Nv / den, P["sigma_v"] * P["sigma_h"] * Nh / den
    fh, fv = P["mu1_h"] + P["mu2_h"] * Nh, P["mu1_v"] + P["mu2_v"] * Nv
    Khv = P["nu_v"] / (P["nu_v"] + fv) * bv_star * P["beta_hv"] / fv
    out_i = P["gamma_h"] + P["delta_h"] + fh
    Kvh = (P["nu_h"] / (P["nu_h"] + fh) * bh_star * P["beta_vh"] / out_i
           + P["nu_h"] / (P["nu_h"] + fh) * P["gamma_h"] / out_i * bh_star * P["beta_vh_r"] / (P["rho_h"] + fh))
    return float(np.sqrt(Kvh * Khv))


_R0_CACHE = {}


def engine_R0(**kw):
    """The engine's R0 (the symbolic next-generation step takes about 25 s per parameter set here, so results are kept)."""
    key = tuple(sorted(kw.items()))
    if key not in _R0_CACHE:
        m = E.TEMPLATES[NAME](**kw); d, free = A.dfe(m); assert free == []
        _R0_CACHE[key] = A.to_num(m, A.ngm(m, d)["R0"])
    return _R0_CACHE[key]


def with_zeta(zeta, delta_h, theta=30.0):
    """sigma_v, sigma_h with sigma_h/sigma_v = theta and zeta = sigma_v sigma_h/(sigma_v Nv* + sigma_h Nh*) as in (4.2)."""
    P = E.TEMPLATES[NAME]().parameters; Nh, Nv = equilibrium_sizes(P)
    sv = zeta * (Nv + theta * Nh) / theta
    return dict(sigma_v=sv, sigma_h=theta * sv, delta_h=delta_h)


def test_T21_defaults_are_table_4_1():
    P = E.TEMPLATES[NAME]().parameters
    table = dict(Lambda_h=3.285e-2, psi_h=7.666e-5, psi_v=0.4, beta_vh=0.8333, beta_hv=2.0e-2, beta_vh_r=8.333e-2, sigma_v=0.6, sigma_h=18.0, nu_h=8.333e-2,
                 nu_v=0.1, gamma_h=3.704e-3, delta_h=3.454e-4, rho_h=1.46e-2, mu1_h=4.212e-5, mu1_v=0.1429, mu2_h=1.0e-7, mu2_v=2.279e-4)
    assert P == table


def test_T21_vector_field_equals_printed_system_2_1():
    m = E.TEMPLATES[NAME](); names, f = A.lam_rhs(m); assert [str(n) for n in names] == ORDER
    rng = np.random.default_rng(3)
    for _ in range(6):
        y = rng.uniform(5, 800, 7)
        assert f(0, y) == pytest.approx(paper_rhs(m.parameters, y), rel=1e-10, abs=1e-12)
    P2 = E.TEMPLATES[NAME](sigma_v=0.9, sigma_h=11.0, delta_h=1e-3).parameters; m2 = E.TEMPLATES[NAME](sigma_v=0.9, sigma_h=11.0, delta_h=1e-3)
    y = rng.uniform(5, 800, 7)
    assert A.lam_rhs(m2)[1](0, y) == pytest.approx(paper_rhs(P2, y), rel=1e-10, abs=1e-12)


def test_T21_printed_scaled_system_2_8_is_consistent_with_2_1():
    """The fractions e_h = Eh/Nh etc. obey (2.8a-c, e, f) when (2.1) is differentiated with (2.7)."""
    P = E.TEMPLATES[NAME]().parameters
    rng = np.random.default_rng(5)
    for _ in range(5):
        y = rng.uniform(5, 600, 7)
        Sh, Eh, Ih, Rh, Sv, Ev, Iv = y; Nh, Nv = Sh + Eh + Ih + Rh, Sv + Ev + Iv
        d = paper_rhs(P, y); dNh, dNv = d[0] + d[1] + d[2] + d[3], d[4] + d[5] + d[6]
        eh, ih, rh, ev, iv = Eh / Nh, Ih / Nh, Rh / Nh, Ev / Nv, Iv / Nv
        want = [d[1] / Nh - eh * dNh / Nh, d[2] / Nh - ih * dNh / Nh, d[3] / Nh - rh * dNh / Nh, d[5] / Nv - ev * dNv / Nv, d[6] / Nv - iv * dNv / Nv]   # (2.7)
        den = P["sigma_v"] * Nv + P["sigma_h"] * Nh; ext = P["Lambda_h"] / Nh
        printed = [P["sigma_v"] * P["sigma_h"] * Nv * P["beta_hv"] * iv / den * (1 - eh - ih - rh) - (P["nu_h"] + P["psi_h"] + ext) * eh + P["delta_h"] * ih * eh,       # (2.8a)
                   P["nu_h"] * eh - (P["gamma_h"] + P["delta_h"] + P["psi_h"] + ext) * ih + P["delta_h"] * ih ** 2,                                                  # (2.8b)
                   P["gamma_h"] * ih - (P["rho_h"] + P["psi_h"] + ext) * rh + P["delta_h"] * ih * rh,                                                                # (2.8c)
                   P["sigma_v"] * P["sigma_h"] * Nh / den * (P["beta_vh"] * ih + P["beta_vh_r"] * rh) * (1 - ev - iv) - (P["nu_v"] + P["psi_v"]) * ev,             # (2.8e)
                   P["nu_v"] * ev - P["psi_v"] * iv]                                                                                                                 # (2.8f)
        assert printed == pytest.approx(want, rel=1e-9, abs=1e-14)


def test_T21_printed_R0_values():
    assert engine_R0() == pytest.approx(0.9898, abs=5e-5)                                            # Table 4.1 caption: R0 = 0.9898
    assert engine_R0() == pytest.approx(paper_R0(E.TEMPLATES[NAME]().parameters), rel=1e-6)          # (3.3), (3.4)
    assert engine_R0(sigma_v=0.7, sigma_h=21.0) == pytest.approx(1.155, abs=5e-4)                    # Fig. 4.1 caption
    assert engine_R0(psi_v=0.13, mu1_v=0.033) == pytest.approx(1.6, abs=0.05)                        # end of Section 4: "more realistic values ... R0 = 1.6"


def test_T21_R0_is_linear_in_zeta_and_equals_one_at_the_printed_bifurcation_points():
    assert engine_R0(**with_zeta(7.494e-4, 3.454e-4)) == pytest.approx(1.0, abs=2e-3)            # subcritical case: zeta = 7.494e-4
    assert engine_R0(**with_zeta(7.209e-4, 3.419e-5)) == pytest.approx(1.0, abs=2e-3)            # supercritical case: zeta = 7.209e-4
    base = engine_R0(**with_zeta(7.0e-4, 3.454e-4))
    assert engine_R0(**with_zeta(1.4e-3, 3.454e-4)) == pytest.approx(2 * base, rel=1e-9)         # (4.3): R0 = zeta*sqrt(AB)
    P = E.TEMPLATES[NAME]().parameters; Nh, Nv = equilibrium_sizes(P)
    assert P["sigma_v"] * P["sigma_h"] / (P["sigma_v"] * Nv + P["sigma_h"] * Nh) == pytest.approx(7.417e-4, rel=2e-4)     # Table 4.1 sits at the saddle-node zeta


def positive_equilibria(m, **over):
    return [(y, st) for y, st in B.equilibria(m, overrides=over) if np.all(y > 1e-6)]


def test_T21_three_equilibria_at_table_4_1_stable_disease_free_stable_large_unstable_small():
    m = E.TEMPLATES[NAME](); assert engine_R0() < 1
    endemic = sorted(positive_equilibria(m), key=lambda t: t[0][2])
    assert len(endemic) == 2                                                                         # "two endemic equilibrium points inside the positive orthant"
    (small, st_small), (large, st_large) = endemic
    assert st_large and not st_small                                                                 # the larger is locally stable, the smaller unstable
    f = A.lam_rhs(m)[1]
    assert np.abs(f(0, large)).max() < 1e-7 and np.abs(f(0, small)).max() < 1e-7
    dfe = np.array([equilibrium_sizes(m.parameters)[0], 0, 0, 0, equilibrium_sizes(m.parameters)[1], 0, 0])
    assert np.linalg.eigvals(A.jac_num(m, dfe)).real.max() < 0                                       # the disease-free state is locally stable below one


def test_T21_saddle_node_below_one_only_for_the_larger_disease_death_rate():
    """Fig. 4.1: with delta_h = 3.454e-4 endemic states exist for zeta above the saddle-node 7.417e-4 (R0 < 1); with delta_h = 3.419e-5 only above 7.209e-4 (R0 = 1)."""
    hi, lo = 3.454e-4, 3.419e-5
    m = E.TEMPLATES[NAME]()
    assert len(positive_equilibria(m, **with_zeta(7.35e-4, hi))) == 0                                # below the saddle-node
    assert len(positive_equilibria(m, **with_zeta(7.45e-4, hi))) == 2                                # between the saddle-node and R0 = 1
    assert len(positive_equilibria(m, **with_zeta(7.15e-4, lo))) == 0                                # supercritical: nothing below R0 = 1
    assert len(positive_equilibria(m, **with_zeta(7.30e-4, lo))) == 1                                # one stable endemic state above R0 = 1


def test_T21_fig_4_2_two_initial_conditions_two_outcomes():
    m = E.TEMPLATES[NAME](); stable_large = max(positive_equilibria(m), key=lambda t: t[0][2])[0]
    t, y = A.simulate(m, t_end=200000, n=300, y0=[400, 10, 30, 0, 1000, 100, 50])                    # initial condition 1
    assert y[2, -1] == pytest.approx(stable_large[2], rel=0.05)                                      # approaches the stable endemic state (slowly, damped)
    t, y = A.simulate(m, t_end=200000, n=300, y0=[700, 10, 30, 0, 1000, 100, 50])                    # initial condition 2
    assert y[2, -1] < 0.1                                                                            # approaches the disease-free state


def test_T21_death_rate_per_year_quoted_in_section_4():
    assert E.TEMPLATES[NAME]().parameters["delta_h"] * 365.25 == pytest.approx(0.1262, abs=1e-4)    # "12.62% of infectious humans per year" (365.25-day year)
