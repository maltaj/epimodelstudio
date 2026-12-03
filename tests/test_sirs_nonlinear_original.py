"""T25  SIRS with incidence k I^2 S/(1+a I^2): the ORIGINAL paper, Ruan & Wang (2003), J. Differential Equations 188:135-163, model (1.1)-(1.3).
Rescaled: p = a(d+n)/k, A = N0 sqrt(k/(d+n)), m = (d+g)/(d+n), q = g/(d+n). Equilibria: (mp+q+1) I^2 - A I + m = 0 (2.1), R = qI;
I1 saddle, I2 stable under (2.2), unstable under (2.3), A_c^2 as in Theorem 2.1.  Worked example of Section 4 (printed): d=0.8, n=1.2, g=7.2, a=0.1, k=1
-> m=4, p=0.2, q=3.6; no endemic state for N0 < 13.14534138, I2 unstable up to 13.97187651, stable beyond."""
import numpy as np
import epimodelstudio as E
from epimodelstudio import analysis as A

def model(N0, d, n, g, a, k):
    return E.TEMPLATES["sirs_nonlinear_hopf"](b=d * N0, delta=d, kappa=k, alpha=a, gamma=g, nu=n)

def eqs(N0, **kw):
    m = model(N0, **kw); sols, st, _ = A.endemic(m, closed=False)
    return m, sols, A.endemic_stability(m, sols) if sols else []

EX = dict(d=0.8, n=1.2, g=7.2, a=0.1, k=1.0)

def test_T25_printed_example_parameters_and_thresholds():
    s = EX["d"] + EX["n"]; m_ = (EX["d"] + EX["g"]) / s; p = EX["a"] * s / EX["k"]; q = EX["g"] / s
    assert (m_, round(p, 12), q) == (4.0, 0.2, 3.6)
    c = m_ * p + q + 1
    N_ex = 2 * np.sqrt(m_ * c) / np.sqrt(EX["k"] / s)                 # A^2 = 4 m (mp+q+1)
    Ac = np.sqrt((m_ * q + 2 * m_ - 1 - q + 2 * m_**2 * p) ** 2 / ((m_ - 1) * (m_ * p + p + 1)))
    N_c = Ac / np.sqrt(EX["k"] / s)
    assert abs(N_ex - 13.14534138) < 1e-7 and abs(N_c - 13.97187651) < 1e-7

def test_T25_regimes_around_the_printed_values():
    lo, hi = 13.14534138, 13.97187651
    _, sols, st = eqs(lo - 0.05, **EX); assert len(st) == 0                    # no endemic state: disease-free state globally stable
    _, sols, st = eqs(lo + 0.3, **EX); assert len(st) == 2
    assert st[0]["stable"] is False                                              # I2 unstable between the two values (Theorem 2.1 (ii))
    _, sols, st = eqs(hi + 0.3, **EX); assert len(st) == 2 and st[0]["stable"] is True   # stable beyond A_c

def test_T25_I1_is_a_saddle_and_I2_has_positive_determinant():
    for N0 in (13.5, 14.5, 18.0):
        m, sols, st = eqs(N0, **EX)
        assert len(st) == 2
        lo, hi = st[1], st[0]
        ev = lo["eig"][np.abs(lo["eig"] + EX["d"]) > 1e-6]; assert np.any(ev.real > 0) and np.any(ev.real < 0)   # saddle
        ev2 = hi["eig"][np.abs(hi["eig"] + EX["d"]) > 1e-6]                      # drop the extra eigenvalue -delta of the 3-D form
        assert len(ev2) == 2 and np.prod(ev2).real > 0                           # node, focus or centre

def test_T25_theorem_2_1_conditions_random():
    rng = np.random.default_rng(3); seen = {"stable": 0, "unstable": 0}
    for _ in range(60):
        d, n, g, a, k = rng.uniform(0.2, 2, 2).tolist() + [rng.uniform(0.5, 10), rng.uniform(0.02, 0.5), rng.uniform(0.5, 2)]
        s = d + n; m_ = (d + g) / s; p = a * s / k; q = g / s
        if m_ <= 1: continue
        Ac2 = (m_ * q + 2 * m_ - 1 - q + 2 * m_**2 * p) ** 2 / ((m_ - 1) * (m_ * p + p + 1))
        A2min = 4 * m_ * (m_ * p + q + 1)
        for A2 in (A2min * 1.02 if A2min * 1.02 < Ac2 else None, Ac2 * 1.2):
            if A2 is None or A2 <= A2min: continue
            N0 = np.sqrt(A2) / np.sqrt(k / s)
            m, sols, st = eqs(N0, d=d, n=n, g=g, a=a, k=k)
            unstable_pred = q > (2 * m_ * p + 1) / (m_ - 1) and A2 < Ac2
            assert st[0]["stable"] == (not unstable_pred)
            seen["unstable" if unstable_pred else "stable"] += 1
    assert seen["stable"] > 5 and seen["unstable"] > 5
