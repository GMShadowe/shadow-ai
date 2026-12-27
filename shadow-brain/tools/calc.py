"""Arithmetic for the model, which can't be trusted with it: a college answer
converted €15,000 at ₹101.80 to "₹1.5 lakh", ten times too little.

The expression is parsed, never run: only numbers, + - * / % ** ^, brackets,
the functions in FUNCTIONS, the constants pi, e and tau, and lines that give a
result a name to use on a later line are accepted.
"""

import ast
import math
import operator
import re

MAX_LENGTH = 2000
MAX_POWER = 100
MAX_FACTORIAL = 170
MAX_BITS = 10_000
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
    "round": round, "int": math.trunc, "min": min, "max": max,
}
TAKES_SEVERAL = re.compile(r"\b(?:atan2|hypot|log|round|min|max)\s*\(")
GROUPED = re.compile(r"(?<![\d.,])\d{1,3}(?:,\d{2,3})*,\d{3}(?!\d)")
PERCENT = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?|\.\d+)\s*%(?=\s*(?:[)*/+\-,;]|$))", re.M)
# 550 - 20% is 440 on a calculator and 549.8 as plain maths; only 1 - 20% has one meaning.
UNCLEAR_PERCENT = re.compile(r"(?<!\b1)(?<!\b1 )[+\-]\s*(?:\d+(?:\.\d+)?)\s*%(?=\s*(?:[)+\-,;]|$))", re.M)
ALLOWED = "numbers, + - * / % ** ^, brackets, pi, e, tau and " + ", ".join(FUNCTIONS) + ", and lines like cost = 240 * 38"


class NotArithmetic(ValueError):
    pass


def _apply(op, left, right):
    whole = isinstance(left, int) and isinstance(right, int)
    if isinstance(op, ast.Pow):
        if abs(right) > MAX_POWER:
            raise NotArithmetic(f"powers above {MAX_POWER} aren't supported")
        if whole and left.bit_length() * right > MAX_BITS:
            raise OverflowError
    result = OPS[type(op)](left, right)
    if isinstance(result, int) and result.bit_length() > MAX_BITS:
        raise OverflowError
    return result


def _value(node, names: dict):
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return node.value
    if isinstance(node, ast.Name):
        if node.id in names:
            return names[node.id]
        if node.id in CONSTANTS:
            return CONSTANTS[node.id]
        raise NotArithmetic(f"'{node.id}' has no value; only {ALLOWED} are allowed")
    if isinstance(node, ast.BinOp) and type(node.op) in OPS:
        return _apply(node.op, _value(node.left, names), _value(node.right, names))
    if isinstance(node, ast.UnaryOp) and type(node.op) in OPS:
        return OPS[type(node.op)](_value(node.operand, names))
    if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in FUNCTIONS
            and not node.keywords):
        return FUNCTIONS[node.func.id](*[_value(a, names) for a in node.args])
    raise NotArithmetic(f"only {ALLOWED} are allowed")


def _shown(node) -> list:
    """print(...) around an answer is a habit of small models; its values are what counts."""
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "print" and not node.keywords:
        return [a for a in node.args if not (isinstance(a, ast.Constant) and isinstance(a.value, str))]
    return [node]


def _work(text: str) -> list[tuple[str, float]]:
    """Every line's (name or expression, value), in order."""
    names, out = {}, []
    for line in ast.parse(text).body:
        if isinstance(line, ast.Assign) and len(line.targets) == 1 and isinstance(line.targets[0], ast.Name):
            name = line.targets[0].id
            names[name] = _value(line.value, names)
            out.append((name, names[name]))
        elif isinstance(line, ast.AugAssign) and isinstance(line.target, ast.Name) and type(line.op) in OPS:
            name = line.target.id
            names[name] = _apply(line.op, _value(line.target, names), _value(line.value, names))
            out.append((name, names[name]))
        elif isinstance(line, ast.Expr):
            out += [(ast.unparse(node), _value(node, names)) for node in _shown(line.value)]
        else:
            raise NotArithmetic(f"only {ALLOWED} are allowed")
    return out


def _unused(text: str) -> list[str]:
    """Told that 4 mugs broke, the 4B wrote broken = 4 and never took them off."""
    tree = ast.parse(text)
    read = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}
    given = [line.targets[0].id for line in tree.body if isinstance(line, ast.Assign)]
    last = given[-1:] if tree.body and isinstance(tree.body[-1], ast.Assign) else []
    left = [name for name in dict.fromkeys(given) if name not in read and name not in last]
    return [f"Never used in a later line: {', '.join(left)}. If that should change the answer, do the sum again with it."] if left else []


def _tidy(text: str) -> str:
    text = re.sub(r"#.*", "", text)
    text = re.sub(r"[₹$€£]|\bRs\.?(?=\s*\d)", "", text)
    if GROUPED.search(text):
        if TAKES_SEVERAL.search(text):
            raise NotArithmetic("write big numbers without commas (15000, not 15,000) when a function takes several values")
        text = GROUPED.sub(lambda m: m[0].replace(",", ""), text)
    text = text.replace("×", "*").replace("÷", "/").replace("−", "-").replace("^", "**").replace("π", "pi")
    text = re.sub(r"%\s*of\b", "/100 *", text)
    if UNCLEAR_PERCENT.search(text):
        raise NotArithmetic("adding or taking off a percentage has two meanings; write 20% off 550 as 550 * (1 - 0.20)")
    text = PERCENT.sub(r"(\1/100)", text)
    # "food = 2840 / 3, cab = 500 / 4" on one line is two workings.
    text = re.sub(r"[,;]\s*(?=[A-Za-z_]\w*\s*=(?!=))", "\n", text)
    return "\n".join(line.strip().rstrip("= ") for line in text.splitlines()).strip()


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
    given = str(expression or "").strip()
    if len(given) > MAX_LENGTH:
        return f"Error: keep the expression under {MAX_LENGTH} characters."
    try:
        results = _work(_tidy(given))
        if not results:
            return "Error: give calculate an expression, like 15000 * 101.8."
        if any(isinstance(value, complex) for _, value in results):
            return "Error: that has no real-number result."
        if len(results) == 1 and "\n" not in given:
            name, value = results[0]
            return f"{name if name.isidentifier() else given} = {_format(value)}"
        return "\n".join([f"{name} = {_format(value)}" for name, value in results] + _unused(_tidy(given)))
    except ZeroDivisionError:
        return "Error: division by zero."
    except OverflowError:
        return "Error: the result is too large to work out."
    except (NotArithmetic, SyntaxError) as e:
        return f"Error: {e}."
    except (RecursionError, MemoryError):
        return "Error: that has too many brackets or signs inside each other. Split it over a few lines."
    except (ValueError, TypeError) as e:
        return f"Error: {e} (check the function's inputs; trig works in radians)."
