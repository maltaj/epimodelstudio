"""Display names for symbols: the one place where a parameter name becomes LaTeX.

Python reserves ``lambda``, so models name that parameter ``lam`` (SIDARTHE has one). Left alone, SymPy
prints ``lam`` as three italic letters; here it is printed as a Greek letter. Names that SymPy already
knows (``epsilon``, ``zeta``, ``Lambda``) are not listed: SymPy prints those itself.
"""
import sympy as sp

# Spellings of a Greek letter that SymPy does not recognise, mapped to the LaTeX it should print.
ALIASES = {
    "lam": r"\lambda",
    "lamb": r"\lambda",
    "lamda": r"\lambda",
    "Lam": r"\Lambda",
}


def alias_names(expr):
    """symbol_names mapping for the symbols of ``expr`` that have an alias; empty if none."""
    syms = getattr(expr, "free_symbols", None) or set()
    return {s: ALIASES[s.name] for s in syms if getattr(s, "name", None) in ALIASES}


def tex(expr, **kw):
    """sp.latex with the aliases applied. A symbol_names the caller passes wins over an alias."""
    names = alias_names(expr)
    names.update(kw.pop("symbol_names", None) or {})
    return sp.latex(expr, symbol_names=names, **kw)


def sym_tex(name):
    """LaTeX for a parameter or compartment given by name."""
    return tex(sp.Symbol(name))
