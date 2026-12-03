"""Item 1: rate expressions are parsed by a whitelist parser, never evaluated as code."""
import time
import pytest
import sympy as sp
from sympy.parsing.sympy_parser import parse_expr

from epimodelstudio import templates
from epimodelstudio.model import Model, Flow
from epimodelstudio.safeparse import parse_rate, ExpressionError
from epimodelstudio.validate import ModelError

SYMS = {n: sp.Symbol(n, positive=True) for n in ["S", "I", "R", "beta", "gamma", "mu", "k", "alpha"]}
SYMS["N"] = sp.Symbol("N", positive=True)


def test_every_template_parses_identically_to_the_old_parser():
    """No behaviour change for legitimate models: same expressions as SymPy's parser for every template flow."""
    checked = 0
    for name, make in templates.TEMPLATES.items():
        m = make()
        loc = {**m.x, **m.p, "N": m.N}
        for f in m.flows:
            assert parse_rate(f.rate, loc) == parse_expr(f.rate, local_dict=loc), (name, f.rate)
            checked += 1
    assert checked > 40


@pytest.mark.parametrize("text,expected", [
    ("beta*S*I/N", SYMS["beta"] * SYMS["S"] * SYMS["I"] / SYMS["N"]),
    ("-gamma*I + 2", -SYMS["gamma"] * SYMS["I"] + 2),
    ("I**2*S/(1+alpha*I**2)", SYMS["I"] ** 2 * SYMS["S"] / (1 + SYMS["alpha"] * SYMS["I"] ** 2)),
    ("0.5*beta", sp.Float("0.5") * SYMS["beta"]),
    ("exp(-mu)", sp.exp(-SYMS["mu"])),
    ("min(beta, gamma)*I", sp.Min(SYMS["beta"], SYMS["gamma"]) * SYMS["I"]),
    ("sqrt(S)*pi", sp.sqrt(SYMS["S"]) * sp.pi),
])
def test_allowed_expressions(text, expected):
    assert parse_rate(text, SYMS) == expected


ATTACKS = [
    "__import__('os').system('echo pwned')",
    "().__class__.__bases__[0].__subclasses__()",
    "beta.__class__",
    "S.free_symbols",
    "open('/etc/passwd').read()",
    "eval('1+1')",
    "exec('x=1')",
    "(lambda: 1)()",
    "[x for x in range(10)]",
    "{'a': 1}",
    "'abc'",
    "S if I else R",
    "S < I",
    "S and I",
    "not S",
    "True",
    "1j*S",
    "S[0]",
    "beta*S*I/N; import os",
    "x := 5",
    "S @ I",
    "S // I",
    "S % I",
    "S << 2",
    "~S",
    "f'{S}'",
    "beta(S)",
    "exp(S, key=1)",
    "exp(*[S])",
    "exp()",
    "Symbol('x')",
    "sympify('1')",
    "os",
    "gama*I",                    # typo: unknown name
    "1e999",                     # literal too large
    "10**100000",                # huge constant power
    "9**9**9",                   # tower
    "2**(2**(2**5))",
    "S ^ 2",                     # xor is not a power
    "",                          # empty
    "   ",
    "1 +",
    "((((((((",
    "\x00",
    "S" + "+S" * 5000,           # too long
    "(" * 2000 + "S" + ")" * 2000,
]


@pytest.mark.parametrize("text", ATTACKS)
def test_attacks_and_junk_are_refused_quickly(text):
    t0 = time.time()
    with pytest.raises(ExpressionError):
        parse_rate(text, SYMS)
    assert time.time() - t0 < 1.0


def test_deep_nesting_within_length_limit_is_refused():
    text = "-" * 400 + "S"
    t0 = time.time()
    with pytest.raises(ExpressionError):
        parse_rate(text, SYMS)
    assert time.time() - t0 < 1.0


def test_non_string_is_refused():
    for bad in (None, 5, ["beta"], b"beta"):
        with pytest.raises(ExpressionError):
            parse_rate(bad, SYMS)


def test_nothing_is_executed(tmp_path):
    """An expression that would create a file if it ran as code must be refused and leave no file."""
    target = tmp_path / "pwned.txt"
    text = f"open({str(target)!r}, 'w').write('x')"
    with pytest.raises(ExpressionError):
        parse_rate(text, SYMS)
    assert not target.exists()


def test_unknown_name_message_suggests_the_fix():
    with pytest.raises(ExpressionError, match="Did you mean 'gamma'"):
        parse_rate("gama*I", SYMS)


def test_user_names_override_constants_and_functions_are_separate():
    syms = {"pi": sp.Symbol("pi", positive=True), "S": sp.Symbol("S")}
    assert parse_rate("pi*S", syms) == syms["pi"] * syms["S"]          # a parameter called pi stays a parameter


def _model(rate):
    return Model("t", ["S", "I", "R"], {"beta": 0.5, "gamma": 0.1, "mu": 0.01},
                 [Flow(None, "S", "mu"), Flow("S", "I", rate, infection=True), Flow("I", "R", "gamma*I")],
                 ["I"], dict(S=0.99, I=0.01, R=0.0), t_end=100)


def test_model_refuses_attack_with_clear_message():
    with pytest.raises(ModelError, match="not allowed"):
        _model("__import__('os').system('true')")


def test_model_refuses_unknown_name_in_rate():
    with pytest.raises(ModelError, match="Unknown name 'bta'"):
        _model("bta*S*I/N")


def test_model_accepts_normal_rate():
    m = _model("beta*S*I/N")
    assert m.rhs
