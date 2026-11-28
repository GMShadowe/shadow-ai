"""Arithmetic for the model, which can't be trusted with it: a college answer
converted €15,000 at ₹101.80 to "₹1.5 lakh", ten times too little.

Pure arithmetic. The expression is parsed, never run: only numbers, + - * /
% ** and brackets are accepted.
"""

import ast
import operator

MAX_LENGTH = 200
MAX_POWER = 100
OPS = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
    ast.Mod: operator.mod, ast.Pow: operator.pow, ast.USub: operator.neg, ast.UAdd: operator.pos,
}


class NotArithmetic(ValueError):
    pass


def _value(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in OPS:
        left, right = _value(node.left), _value(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > MAX_POWER:
            raise NotArithmetic(f"powers above {MAX_POWER} aren't supported")
        return OPS[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in OPS:
        return OPS[type(node.op)](_value(node.operand))
    raise NotArithmetic("only numbers, + - * / % ** and brackets are allowed")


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


def calculate(expression: str) -> str:
    text = str(expression or "").replace(",", "").replace("×", "*").replace("÷", "/").strip()
    if not text:
        return "Error: give calculate an expression, like 15000 * 101.8."
    if len(text) > MAX_LENGTH:
        return f"Error: keep the expression under {MAX_LENGTH} characters."
    try:
        result = _value(ast.parse(text, mode="eval").body)
    except ZeroDivisionError:
        return "Error: division by zero."
    except (NotArithmetic, SyntaxError) as e:
        return f"Error: {e}."
    rounded = round(result, 2)
    plain = f"{rounded:,.2f}".rstrip("0").rstrip(".")
    line = f"{expression} = {plain}"
    if abs(rounded) >= 1000:
        words = _words(rounded)
        line += f" (Indian grouping: {_indian(rounded)}" + (f" = {words}" if words else "") + ")"
    return line
