"""Arithmetic for the model, which can't be trusted with it: a college answer
converted €15,000 at ₹101.80 to "₹1.5 lakh", ten times too little.

The expression is parsed, never run: only numbers, + - * / % ** ^, brackets,
the functions in FUNCTIONS and the constants pi, e and tau are accepted.
"""

import ast
import math
import operator

MAX_LENGTH = 200
MAX_POWER = 100
MAX_FACTORIAL = 170
OPS = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
    ast.Mod: operator.mod, ast.Pow: operator.pow, ast.USub: operator.neg, ast.UAdd: operator.pos,
}
CONSTANTS = {"pi": math.pi, "e": math.e, "tau": math.tau}


def _factorial(n):
    if n != int(n) or not 0 <= n <= MAX_FACTORIAL:
        raise NotArithmetic(f"factorial takes a whole number from 0 to {MAX_FACTORIAL}")
    return math.factorial(int(n))


FUNCTIONS = {
    "sqrt": math.sqrt, "cbrt": math.cbrt, "exp": math.exp, "abs": abs,
    "ln": math.log, "log": math.log, "log10": math.log10, "log2": math.log2,
    "sin": math.sin, "cos": math.cos, "tan": math.tan,
    "asin": math.asin, "acos": math.acos, "atan": math.atan, "atan2": math.atan2,
    "sinh": math.sinh, "cosh": math.cosh, "tanh": math.tanh,
    "radians": math.radians, "degrees": math.degrees,
    "floor": math.floor, "ceil": math.ceil, "factorial": _factorial, "hypot": math.hypot,
}
ALLOWED = "numbers, + - * / % ** ^, brackets, pi, e, tau and " + ", ".join(FUNCTIONS)


class NotArithmetic(ValueError):
    pass


def _value(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return node.value
    if isinstance(node, ast.Name) and node.id in CONSTANTS:
        return CONSTANTS[node.id]
    if isinstance(node, ast.BinOp) and type(node.op) in OPS:
        left, right = _value(node.left), _value(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > MAX_POWER:
            raise NotArithmetic(f"powers above {MAX_POWER} aren't supported")
        return OPS[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in OPS:
        return OPS[type(node.op)](_value(node.operand))
    if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in FUNCTIONS
            and not node.keywords):
        return FUNCTIONS[node.func.id](*[_value(a) for a in node.args])
    raise NotArithmetic(f"only {ALLOWED} are allowed")


def _indian(number: float) -> str:
    """12,34,567: the last three digits, then pairs."""
    whole = f"{abs(number):.0f}"
    head, tail = whole[:-3], whole[-3:]
    pairs = []
    while len(head) > 2:
        pairs.insert(0, head[-2:])
        head = head[:-2]
    grouped = ",".join(([head] if head else []) + pairs + [tail])
    return ("-" if number < 0 else "") + grouped


def _words(number: float) -> str:
    size = abs(number)
    if size >= 1e7:
        return f"{number / 1e7:.2f} crore"
    if size >= 1e5:
        return f"{number / 1e5:.2f} lakh"
    return ""


def _format(result) -> str:
    """Money-sized numbers to two decimals; small and huge ones keep their
    significant figures, or 1.6e-19 * 2 would come out as 0."""
    size = abs(result)
    if 1000 <= size < 1e15:
        rounded = round(result, 2)
        plain = f"{rounded:,.2f}".rstrip("0").rstrip(".")
        words = _words(rounded)
        return plain + f" (Indian grouping: {_indian(rounded)}" + (f" = {words}" if words else "") + ")"
    return f"{result:.10g}"


def calculate(expression: str) -> str:
    text = (str(expression or "").replace(",", "").replace("×", "*").replace("÷", "/")
            .replace("^", "**").replace("π", "pi").strip())
    if not text:
        return "Error: give calculate an expression, like 15000 * 101.8."
    if len(text) > MAX_LENGTH:
        return f"Error: keep the expression under {MAX_LENGTH} characters."
    try:
        result = _value(ast.parse(text, mode="eval").body)
    except ZeroDivisionError:
        return "Error: division by zero."
    except OverflowError:
        return "Error: the result is too large to work out."
    except (NotArithmetic, SyntaxError) as e:
        return f"Error: {e}."
    except (ValueError, TypeError) as e:
        return f"Error: {e} (check the function's inputs; trig works in radians)."
    if isinstance(result, complex):
        return "Error: that has no real-number result."
    return f"{expression} = {_format(result)}"
