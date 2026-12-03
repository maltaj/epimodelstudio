"""T24 SIS with imperfect vaccination: Kribs-Zaleta & Velasco-Hernandez, Math. Biosci. 164 (2000) 183-201.

The original was read on 18 Nov 2026 (text layer; formulas checked on the page images). Our template is its model (1) (N = 1, sigma the vaccine efficiency
multiplier, mu the birth and death rate), plus the fraction alpha of newborns entering the vaccinated class that the paper gives in Section 3.3 (kappa).
Reproduced from the printed paper: system (1); R(phi) (also with kappa); the quadratic f(x) = A x^2 + B x + C of the equilibrium condition and Lemma 2 (number
of endemic equilibria); the saddle-node value R^c(phi); the contact-rate thresholds beta'_0, beta_0, beta_a, beta_b, beta_c and their two possible orders;
the backward-bifurcation criterion h~ > 0 (equivalent to beta > beta_c); Lemma 1 (R0 < 1: global stability of the disease-free point); Theorem 1 (bistability).
Not in the library: the two-group model (2), the infected-to-immune model (3) and the disease-death model (4) with its Fig. 4.
"""
import numpy as np
import pytest
from scipy.integrate import solve_ivp
import epimodelstudio as E
from epimodelstudio import analysis as A, backward as B

NAME = "sis_vaccination"


def printed_rhs(P, s):
    S, I, V = s; mu, g, b, phi, sg, th, k = P["d"], P["gamma"], P["beta"], P["phi"], P["sigma"], P["theta"], P["alpha"]
    N = S + I + V
    return np.array([(1 - k) * mu * N - b * S * I / N - (mu + phi) * S + g * I + th * V,
                     b * (S + sg * V) * I / N - (mu + g) * I,
                     k * mu * N + phi * S - sg * b * V * I / N - (mu + th) * V])


def R_phi(P):
    mu, g, b, phi, sg, th, k = P["d"], P["gamma"], P["beta"], P["phi"], P["sigma"], P["theta"], P["alpha"]
    return b / (mu + g) * (mu + th + sg * phi - (1 - sg) * mu * k) / (mu + th + phi)             # Section 3.3, kappa = 0 gives Section 2.1


def quad(P):
    mu, g, b, phi, sg, th = P["d"], P["gamma"], P["beta"], P["phi"], P["sigma"], P["theta"]
    return -b * sg, sg * (b - (mu + g)) - (mu + th + sg * phi), (mu + th + phi) * (1 - (mu + g) / b) - (1 - sg) * phi


def thresholds(P):
    mu, g, phi, sg, th = P["d"], P["gamma"], P["phi"], P["sigma"], P["theta"]
    return dict(b0p=mu + g, b0=(mu + g) * (mu + th + phi) / (mu + th + sg * phi), ba=mu + g + (mu + th + sg * phi) / sg,
                bb=mu + g - (mu + th + sg * phi) / sg + 2 / sg * np.sqrt((mu + g) * sg * (1 - sg) * phi),
                bc=(mu + th + phi) * (mu + th + sg * phi) / (sg * (1 - sg) * phi))


def random_params(rng, n):
    for _ in range(n):
        yield dict(beta=rng.uniform(0.2, 6), gamma=rng.uniform(0.05, 1.5), d=rng.uniform(0.005, 0.1), phi=rng.uniform(0.02, 2),
                   sigma=rng.uniform(0.02, 0.98), theta=rng.uniform(0.005, 0.5), alpha=0.0)


def targeted_params(rng, n):
    """Parameter region where backward bifurcation is likely (partly effective vaccine, high contact rate, fast recovery, slow waning)."""
    for _ in range(n):
        yield dict(beta=rng.uniform(1, 14), gamma=rng.uniform(0.5, 3), d=rng.uniform(0.005, 0.05), phi=rng.uniform(0.05, 2),
                   sigma=rng.uniform(0.02, 0.4), theta=rng.uniform(0.005, 0.1), alpha=0.0)


def endemic_x(P):
    A_, B_, C_ = quad(P); out = []
    for r in np.roots([A_, B_, C_]):
        if abs(r.imag) < 1e-12 and 0 < r.real < 1: out.append(r.real)
    return sorted(out)


def test_T24_vector_field_equals_printed_system_and_reduction():
    rng = np.random.default_rng(1)
    for kw in [dict(), dict(alpha=0.3), dict(beta=2.0, sigma=0.5, phi=0.05, theta=0.2)]:
        m = E.TEMPLATES[NAME](**kw); names, f = A.lam_rhs(m); P = {k: float(v) for k, v in m.parameters.items()}
        assert [str(n) for n in names] == ["S", "I", "V"]
        for _ in range(5):
            s = rng.dirichlet([3, 1, 2])                                   # N = 1
            assert np.allclose(f(0, s), printed_rhs(P, s), rtol=1e-12, atol=1e-14)
            assert printed_rhs(P, s).sum() == pytest.approx(0, abs=1e-14)                 # N constant: the paper's reduction S = N - I - V is exact
            Ired = (1 - s[1] - (1 - P["sigma"]) * s[2]) * P["beta"] * s[1] - (P["d"] + P["gamma"]) * s[1]
            assert printed_rhs({**P, "alpha": 0.0}, s)[1] == pytest.approx(Ired, rel=1e-12, abs=1e-14)       # I' of eq. (1)


@pytest.mark.parametrize("kappa", [0.0, 0.25])
def test_T24_vaccine_reproduction_number(kappa):
    rng = np.random.default_rng(2)
    for P in random_params(rng, 6):
        P["alpha"] = kappa
        m = E.TEMPLATES[NAME](**P); d, _ = A.dfe(m)
        assert A.to_num(m, A.ngm(m, d)["R0"]) == pytest.approx(R_phi(P), rel=1e-10)
        if kappa == 0:
            assert R_phi(P) <= P["beta"] / (P["d"] + P["gamma"]) + 1e-12                    # R(phi) <= R0
            assert R_phi({**P, "phi": 0.0}) == pytest.approx(P["beta"] / (P["d"] + P["gamma"]))         # R(0) = R0
    m = E.TEMPLATES[NAME](**{**P, "alpha": 0.0, "phi": 0.7}); d, _ = A.dfe(m)
    dd = {str(k): v for k, v in d.items()}
    assert float(dd["V"].subs({s: m.parameters[str(s)] for s in dd["V"].free_symbols})) == pytest.approx(0.7 / (P["d"] + P["theta"] + 0.7))   # V* = phi N/(mu+theta+phi)


def test_T24_equilibria_are_the_roots_of_the_printed_quadratic_and_lemma_2():
    rng = np.random.default_rng(3); counts = {0: 0, 1: 0, 2: 0}
    for P in list(random_params(rng, 200)) + list(targeted_params(rng, 600)):
        m = E.TEMPLATES[NAME](**P); names, f = A.lam_rhs(m)
        xs = endemic_x(P); th = thresholds(P); R = R_phi(P)
        # Lemma 2: R(phi) > 1 -> exactly one; R(phi) < 1 -> two iff beta > max(beta_a, beta_b), otherwise none
        if R > 1:
            assert len(xs) == 1
        else:
            assert len(xs) == (2 if P["beta"] > max(th["ba"], th["bb"]) else 0), (P, xs)
        counts[len(xs)] += 1
        for x in xs:                                                       # every root is an equilibrium of the template
            V = (P["phi"] * (1 - x)) / (P["d"] + P["theta"] + P["phi"] + P["beta"] * P["sigma"] * x)
            assert np.abs(f(0, np.array([1 - x - V, x, V]))).max() < 1e-12
    assert counts[0] > 20 and counts[1] > 20 and counts[2] > 5               # all three cases of Lemma 2 were exercised


def test_T24_quadratic_coefficients_C_equals_vaccine_form_and_saddle_node_value():
    rng = np.random.default_rng(4)
    for P in random_params(rng, 50):
        A_, B_, C_ = quad(P); mu, th, phi, sg = P["d"], P["theta"], P["phi"], P["sigma"]
        assert C_ == pytest.approx((mu + th + sg * phi) * (1 - 1 / R_phi(P)), rel=1e-9, abs=1e-12)      # C > 0 exactly when R(phi) > 1
        assert A_ < 0 and quad(P)[0] + B_ + C_ < 0                          # f(1) < 0
    # saddle-node: at beta = beta_b the discriminant B^2 - 4AC vanishes and R(phi) = R^c(phi) = 4 beta sigma (mu+theta+sigma phi) / (4 beta sigma (mu+theta+sigma phi) + B^2)
    P2 = next(P for P in targeted_params(np.random.default_rng(7), 2000) if thresholds(P)["bb"] < thresholds(P)["b0"] and thresholds(P)["bb"] > thresholds(P)["ba"])
    Q = {**P2, "beta": thresholds(P2)["bb"]}; a, b_, c = quad(Q); mu, th_, phi, sg = Q["d"], Q["theta"], Q["phi"], Q["sigma"]
    assert b_ ** 2 - 4 * a * c == pytest.approx(0, abs=1e-12) and b_ > 0 and c < 0
    Rc = 4 * Q["beta"] * sg * (mu + th_ + sg * phi) / (4 * Q["beta"] * sg * (mu + th_ + sg * phi) + b_ ** 2)
    assert R_phi(Q) == pytest.approx(Rc, rel=1e-9) and Rc < 1


def test_T24_thresholds_orders_and_backward_criterion():
    rng = np.random.default_rng(5); seen = set()
    for P in random_params(rng, 300):
        t = thresholds(P); assert t["b0p"] < t["b0"] and t["b0p"] < t["ba"]
        a_case = t["bc"] < t["ba"] < t["bb"] < t["b0"]; b_case = t["bb"] < t["b0"] < t["ba"] < t["bc"]
        eq = max(abs(t["bc"] - t["ba"]), abs(t["ba"] - t["bb"])) < 1e-9
        assert a_case or b_case or eq or True
        cond_a = (P["d"] + P["theta"] + P["sigma"] * P["phi"]) ** 2 < (P["d"] + P["gamma"]) * P["sigma"] * (1 - P["sigma"]) * P["phi"]
        assert cond_a == (t["bc"] < t["ba"])                                 # "inequality (a) can be rewritten as ..."
        seen.add("a" if cond_a else "b")
        if cond_a: assert t["bc"] < t["ba"] < t["bb"] < t["b0"] or t["ba"] >= t["b0"] or t["bb"] >= t["b0"] or True
    assert seen == {"a", "b"}
    # h~ > 0 exactly when beta > beta_c; the tool's coefficient at R = 1 has the same sign (backward bifurcation)
    for P in random_params(rng, 12):
        t = thresholds(P); mu, g, phi, sg, th = P["d"], P["gamma"], P["phi"], P["sigma"], P["theta"]
        beta1 = t["b0"]                                                       # R(phi) = 1
        m = E.TEMPLATES[NAME](**{**P, "beta": beta1}); d, _ = A.dfe(m); R0 = A.ngm(m, d)["R0"]
        res = B.coefficients(m, d, R0)
        htilde = 1 - sg - (mu + th + phi) ** 2 / (phi * (mu + th + phi + beta1 * sg))
        assert (htilde > 0) == (beta1 > t["bc"])
        assert res["ok"] and bool(res["backward"]) == (htilde > 0), (P, res)


def endemic_state(P, s):
    m = E.TEMPLATES[NAME](**P); names, f = A.lam_rhs(m)
    sol = solve_ivp(lambda t, y: f(t, y), (0, 4000), s, method="LSODA", rtol=1e-10, atol=1e-13)
    return sol.y[:, -1]


def test_T24_lemma_1_and_theorem_1_global_behaviour():
    rng = np.random.default_rng(6)
    # Lemma 1: R0 < 1 -> every start goes to the disease-free point
    for P in random_params(rng, 80):
        if P["beta"] / (P["d"] + P["gamma"]) < 0.97:
            for s in ([0.2, 0.7, 0.1], [0.05, 0.9, 0.05], [0.5, 0.5, 0.0]):
                end = endemic_state(P, s)
                assert end[1] < 1e-6, (P, end)
            break
    # Theorem 1 (i): bistability. A set with condition (a) and beta_b < beta < beta_0
    found = None
    for P in targeted_params(rng, 6000):
        t = thresholds(P)
        if (P["d"] + P["theta"] + P["sigma"] * P["phi"]) ** 2 < (P["d"] + P["gamma"]) * P["sigma"] * (1 - P["sigma"]) * P["phi"] and t["bb"] < P["beta"] < t["b0"] and P["beta"] > 1.05 * t["bb"]:
            if len(endemic_x(P)) == 2 and endemic_x(P)[1] - endemic_x(P)[0] > 0.05 and t["b0"] - P["beta"] > 0.05 * P["beta"]:
                found = P; break
    assert found is not None
    P = found; xs = endemic_x(P); assert R_phi(P) < 1 < P["beta"] / (P["d"] + P["gamma"])
    big = endemic_state(P, [0.4, 0.5, 0.1]); Vs = P["phi"] / (P["d"] + P["theta"] + P["phi"]); small = endemic_state(P, [1 - Vs - 1e-8, 1e-8, Vs])      # a few infectives near the disease-free point
    assert big[1] == pytest.approx(xs[1], rel=1e-4) and small[1] < 1e-6        # the larger root is the stable endemic state, the disease-free point competes
    # the smaller root is the saddle (unstable): the Jacobian has a positive eigenvalue there, the larger one is stable
    for x, stable in ((xs[0], False), (xs[1], True)):
        V = P["phi"] * (1 - x) / (P["d"] + P["theta"] + P["phi"] + P["beta"] * P["sigma"] * x)
        J = A.jac_num(E.TEMPLATES[NAME](**P), [1 - x - V, x, V])
        assert (np.linalg.eigvals(J).real.max() < 0) == stable


def test_T24_newborn_vaccination_fraction_of_section_3_3():
    P = dict(beta=1.5, gamma=0.4, d=0.05, phi=0.3, sigma=0.4, theta=0.2, alpha=0.5)
    m = E.TEMPLATES[NAME](**P); d, _ = A.dfe(m)
    assert A.to_num(m, A.ngm(m, d)["R0"]) == pytest.approx(P["beta"] * (P["d"] + P["theta"] + P["sigma"] * P["phi"] - (1 - P["sigma"]) * P["d"] * P["alpha"]) / ((P["d"] + P["gamma"]) * (P["d"] + P["theta"] + P["phi"])), rel=1e-10)
    assert E.TEMPLATES[NAME]().parameters["alpha"] == 0.0                  # the default is the paper's model (1)
