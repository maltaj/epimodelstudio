"""Windows readiness: time limits work with the 'spawn' start method (what Windows uses), text files are always UTF-8, a missing LaTeX install is harmless.
The spawn path is exercised here on Linux by forcing it; the real Windows run has not been tested on a Windows machine."""
import ast
import os
import pathlib
import subprocess
import sys
import time

import pytest
import sympy as sp

from epimodelstudio import analysis as A, templates, report
from epimodelstudio.summary import summary

ROOT = pathlib.Path(__file__).resolve().parents[1]


@pytest.fixture
def spawn(monkeypatch):
    monkeypatch.setenv("EPIMODELSTUDIO_START_METHOD", "spawn")


def test_spawn_returns_values_and_handles_closures(spawn):
    x = sp.Symbol("x")
    expr = (x + 1) ** 3
    assert A.call_with_timeout(lambda: sp.expand(expr), 60) == sp.expand(expr)       # a lambda capturing a SymPy object
    assert A.call_with_timeout(lambda: 21 * 2, 60) == 42


def test_spawn_enforces_the_time_limit_and_ignores_startup_time(spawn):
    t0 = time.time()
    assert A.call_with_timeout(lambda: time.sleep(60), 2) is None
    assert time.time() - t0 < 30                                                       # startup + 2 s limit, not 60 s


def test_spawn_failure_inside_the_child_returns_none(spawn):
    def boom():
        raise RuntimeError("no")
    assert A.call_with_timeout(boom, 30) is None


def test_spawn_solver_matches_direct_solve(spawn):
    a, b = sp.symbols("a b")
    eqs = [a + b - 3, a - b - 1]
    assert A.solve_with_timeout(eqs, [a, b], 60) == sp.solve(eqs, [a, b], dict=True)


def test_large_results_do_not_block_the_child():
    big = A.call_with_timeout(lambda: list(range(3_000_000)), 60)                     # far larger than a pipe buffer
    assert big is not None and len(big) == 3_000_000


def test_whole_analysis_under_spawn_equals_fork(monkeypatch):
    def rows():
        m = templates.TEMPLATES["seir_demography"]()
        r = report.analyse(m)
        return [(a, b, c) for a, b, c in summary(m, r)]
    monkeypatch.delenv("EPIMODELSTUDIO_START_METHOD", raising=False)
    fork_rows = rows()
    monkeypatch.setenv("EPIMODELSTUDIO_START_METHOD", "spawn")
    assert rows() == fork_rows


def _text_opens_without_encoding(path):
    bad = []
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "open":
            mode = ""
            if len(n.args) > 1 and isinstance(n.args[1], ast.Constant):
                mode = n.args[1].value
            for k in n.keywords:
                if k.arg == "mode" and isinstance(k.value, ast.Constant):
                    mode = k.value.value
            if "b" not in mode and not any(k.arg == "encoding" for k in n.keywords):
                bad.append(f"{path.name}:{n.lineno}")
    return bad


def test_every_text_file_is_opened_with_an_explicit_encoding():
    bad = [b for p in (ROOT / "epimodelstudio").glob("*.py") for b in _text_opens_without_encoding(p)]
    assert not bad, f"open() without encoding (breaks on Windows code pages): {bad}"


def test_full_run_never_relies_on_the_default_encoding(tmp_path):
    """Runs a whole report with Python's default-encoding warning turned into an error for our own modules."""
    code = (
        "import warnings; warnings.filterwarnings('error', category=EncodingWarning, module=r'epimodelstudio.*')\n"
        "import epimodelstudio as E\n"
        f"E.run(E.TEMPLATES['sir_closed'](), r'{tmp_path}')\n"
        "print('ok')\n")
    r = subprocess.run([sys.executable, "-X", "warn_default_encoding", "-c", code], cwd=ROOT, capture_output=True, text=True,
                       encoding="utf-8", timeout=280)
    assert r.returncode == 0 and "ok" in r.stdout, r.stderr[-1500:]
    assert (tmp_path / "report.html").read_bytes().decode("utf-8")                    # valid UTF-8 on disk


def test_missing_latex_install_does_not_crash(monkeypatch, tmp_path):
    from epimodelstudio import latex
    def nope(*a, **k):
        raise FileNotFoundError("latexmk")
    monkeypatch.setattr(latex.subprocess, "run", nope)
    ok, msg = latex.compile_pdf(str(tmp_path))
    assert ok is False and "not installed" in msg
