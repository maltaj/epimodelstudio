"""Safe parser for user-typed rate expressions.

The expression text is parsed to a Python syntax tree, every node is checked against a small whitelist, and the SymPy expression is built
by walking the tree ourselves. The text is never passed to eval/exec or to SymPy's own parser, so there is no route to run code.

Allowed: numbers, the model's compartment and parameter names, N (total population), pi, + - * / **, unary minus/plus, parentheses, and the
functions exp, log, sqrt, sin, cos, tan, tanh, abs, min, max.
Refused: everything else (attributes, indexing, strings, lambdas, comprehensions, comparisons, booleans, complex numbers, ^, keyword arguments),
unknown names, over-long or deeply nested text, absurd numeric literals, and huge constant powers such as 9**9**9.
"""
import ast
import difflib

import sympy as sp

MAX_LENGTH = 500
MAX_NODES = 250
MAX_DEPTH = 30
MAX_LITERAL = 1e12
MAX_CONST_EXPONENT = 100          # a purely numeric exponent may not exceed this in size

FUNCTIONS = {
    "exp": sp.exp, "log": sp.log, "sqrt": sp.sqrt, "sin": sp.sin, "cos": sp.cos, "tan": sp.tan, "tanh": sp.tanh,
    "abs": sp.Abs, "min": sp.Min, "max": sp.Max,
}
CONSTANTS = {"pi": sp.pi}
_BINOPS = (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow)


class ExpressionError(ValueError):
    """The rate expression is not allowed or cannot be read; the message says why and how to fix it."""


def _near(name, known):
    close = difflib.get_close_matches(name, list(known), n=1)
    return f" Did you mean '{close[0]}'?" if close else ""


def _check(node, names, depth, counter):
    counter[0] += 1
    if counter[0] > MAX_NODES:
        raise ExpressionError(f"The expression is too long or complicated (more than {MAX_NODES} parts).")
    if depth > MAX_DEPTH:
        raise ExpressionError(f"The expression is nested too deeply (more than {MAX_DEPTH} levels).")
    if isinstance(node, ast.Expression):
        return _check(node.body, names, depth + 1, counter)
    if isinstance(node, ast.Constant):
        v = node.value
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            raise ExpressionError(f"Only plain numbers are allowed, found {v!r}.")
        if abs(v) > MAX_LITERAL:
            raise ExpressionError(f"The number {v!r} is too large (limit {MAX_LITERAL:g}).")
        return
    if isinstance(node, ast.Name):
        if node.id not in names and node.id not in CONSTANTS:
            raise ExpressionError(f"Unknown name '{node.id}'. Rates may only use the model's compartments and parameters, N and "
                                  f"pi.{_near(node.id, names)}")
        return
    if isinstance(node, ast.BinOp):
        if not isinstance(node.op, _BINOPS):
            raise ExpressionError("Only + - * / and ** are allowed between terms (use ** for powers, not ^).")
        _check(node.left, names, depth + 1, counter)
        _check(node.right, names, depth + 1, counter)
        return
    if isinstance(node, ast.UnaryOp):
        if not isinstance(node.op, (ast.USub, ast.UAdd)):
            raise ExpressionError("Only a leading + or - is allowed in front of a term.")
        return _check(node.operand, names, depth + 1, counter)
    if isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name) or node.func.id not in FUNCTIONS:
            nm = node.func.id if isinstance(node.func, ast.Name) else "that call"
            raise ExpressionError(f"Function '{nm}' is not allowed. Allowed functions: {', '.join(sorted(FUNCTIONS))}."
                                  f"{_near(nm, FUNCTIONS) if isinstance(node.func, ast.Name) else ''}")
        if node.keywords or any(isinstance(a, ast.Starred) for a in node.args):
            raise ExpressionError("Function calls take plain arguments only.")
        if not node.args:
            raise ExpressionError(f"Function '{node.func.id}' needs at least one argument.")
        for a in node.args:
            _check(a, names, depth + 1, counter)
        return
    raise ExpressionError(f"This kind of syntax is not allowed in a rate ({type(node).__name__}). "
                          "Use numbers, names, + - * / **, parentheses and the allowed functions.")


def _build(node, syms):
    if isinstance(node, ast.Expression):
        return _build(node.body, syms)
    if isinstance(node, ast.Constant):
        v = node.value
        return sp.Integer(v) if isinstance(v, int) else sp.Float(repr(v))
    if isinstance(node, ast.Name):
        return syms[node.id] if node.id in syms else CONSTANTS[node.id]
    if isinstance(node, ast.UnaryOp):
        a = _build(node.operand, syms)
        return -a if isinstance(node.op, ast.USub) else a
    if isinstance(node, ast.BinOp):
        a, b = _build(node.left, syms), _build(node.right, syms)
        if isinstance(node.op, ast.Add): return a + b
        if isinstance(node.op, ast.Sub): return a - b
        if isinstance(node.op, ast.Mult): return a * b
        if isinstance(node.op, ast.Div): return a / b
        # power: refuse purely numeric exponents that are huge (9**9**9) before SymPy evaluates them
        if not b.free_symbols and abs(complex(sp.N(b))) > MAX_CONST_EXPONENT:
            raise ExpressionError(f"An exponent of size {sp.N(b):.6g} is too large (limit {MAX_CONST_EXPONENT}).")
        return a ** b
    if isinstance(node, ast.Call):
        return FUNCTIONS[node.func.id](*[_build(a, syms) for a in node.args])
    raise ExpressionError("Unsupported expression.")      # unreachable after _check


def parse_rate(text, symbols):
    """Parse the rate `text` into a SymPy expression. `symbols` maps each allowed name (compartments, parameters, 'N') to the SymPy object
    it stands for. Raises ExpressionError with a plain-language message when the text is not allowed."""
    if not isinstance(text, str):
        raise ExpressionError("The rate must be text, e.g. 'beta*S*I/N'.")
    if len(text) > MAX_LENGTH:
        raise ExpressionError(f"The expression is too long ({len(text)} characters; limit {MAX_LENGTH}).")
    if "\x00" in text:
        raise ExpressionError("The expression contains an invalid character.")
    if "^" in text:
        raise ExpressionError("'^' is not a power here. Write powers with ** (for example I**2).")
    try:
        tree = ast.parse(text.strip(), mode="eval")
    except SyntaxError as e:
        raise ExpressionError(f"The expression cannot be read (syntax error near position {e.offset}). Use * for products, "
                              "** for powers, e.g. 'beta*S*I/N'.") from None
    except (RecursionError, MemoryError, ValueError):
        raise ExpressionError("The expression is too deeply nested or malformed.") from None
    _check(tree, symbols, 0, [0])
    try:
        return _build(tree, symbols)
    except ExpressionError:
        raise
    except (ArithmeticError, TypeError, ValueError, RecursionError) as e:
        raise ExpressionError(f"The expression cannot be evaluated ({type(e).__name__}: {e}).") from None
