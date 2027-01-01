"""A college answer converted €15,000 at ₹101.80 to "₹1.5 lakh", ten times
too little. The research adapter does its arithmetic with a tool."""
import pytest

from adapters.registry import get_adapter
from tools.calc import calculate
from tools.registry import call_tool


def test_conversions_come_out_right_in_lakh():
    assert calculate("15000 * 101.8") == "15000 * 101.8 = 1,527,000 (Indian grouping: 15,27,000 = 15.27 lakh)"
    assert calculate("2.5e7 / 2").endswith("= 1.25 crore)")
    assert calculate("12 % 5") == "12 % 5 = 2"


def test_only_arithmetic_is_accepted():
    for text in ['__import__("os").system("ls")', "open('x')", "[1, 2]", "a + 1", "2 ** 1000", "True + 1"]:
        assert calculate(text).startswith("Error"), text
    assert calculate("1/0") == "Error: division by zero."


def test_research_has_it_and_it_is_a_normal_tool():
    assert "calculate" in get_adapter("research")["tools"]
    assert call_tool("calculate", {"expression": "9535 + 31000"}) == "9535 + 31000 = 40,535 (Indian grouping: 40,535)"


def test_science_maths_keeps_its_significant_figures():
    assert calculate("1.6e-19 * 2") == "1.6e-19 * 2 = 3.2e-19"
    assert calculate("sqrt(2)") == "sqrt(2) = 1.414213562"
    assert calculate("2^10") == "2^10 = 1,024 (Indian grouping: 1,024)"
    assert calculate("sin(pi/2)") == "sin(pi/2) = 1"
    assert calculate("6.674e-11 * 5.972e24 / 6.371e6**2") == "6.674e-11 * 5.972e24 / 6.371e6**2 = 9.819532033"
    assert calculate("factorial(5)") == "factorial(5) = 120"
    assert calculate("0.1 + 0.2") == "0.1 + 0.2 = 0.3"
    assert calculate("6.022e23 * 2") == "6.022e23 * 2 = 1.2044e+24"


def test_bad_maths_is_a_plain_error():
    assert calculate("sqrt(-1)").startswith("Error: expected a nonnegative input")
    assert calculate("(-8) ** 0.5") == "Error: that has no real-number result."
    assert calculate("factorial(1000)").startswith("Error: factorial takes")
    assert calculate("exp(1000)") == "Error: the result is too large to work out."
    for text in ["pow(2, 3)", "sqrt(x=4)", "math.sqrt(4)", "e.real"]:
        assert calculate(text).startswith("Error"), text


def test_workings_over_several_lines():
    out = calculate("""# the shop
cost = 240 * ₹38
sold = 240 * 65%
income = sold * 55 + (240 - sold - 6) * 55 * (1 - 20%)
profit = income - cost - ₹1,150
print("Profit:", profit)""")
    assert out.splitlines()[-1] == "profit = 1,742 (Indian grouping: 1,742)"
    assert "sold = 156" in out


@pytest.mark.parametrize("text, value", [
    ("hypot(3,4)", "5"), ("max(3, 9, 4)", "9"), ("round(2.567, 2)", "2.57"), ("12,34,567 / 1000", "1,234.57"),
    ("18% of 2400", "432"), ("200 * 65% + 10", "140"), ("17 % 5", "2"), ("5 + 3 =", "8"), ("total = 4 * 5", "20"),
])
def test_ways_a_sum_is_written(text, value):
    assert calculate(text).split(" = ", 1)[1].split(" (")[0].endswith(value)


@pytest.mark.parametrize("text", [
    "550 - 20%", "max(1,200, 5)", "3,4", "a = [1]", "import os", "x.y = 3", "for i in 3: i", "9**99**99", "print(open(1))",
    "a = 9**100\n" + "a = a**100\n" * 5, "-" * 1900 + "1", "(" * 900 + "1" + ")" * 900, "factorial(170)**2",
])
def test_what_is_unclear_or_not_maths_is_refused(text):
    assert calculate(text).startswith("Error"), text


def test_a_part_that_was_left_out_is_pointed_at():
    out = calculate("broken = 4\nsold = 35\nmade = sold * 90")
    assert out.splitlines()[-1].startswith("Never used in a later line: broken.")
    assert "Never used" not in calculate("a = 2\nb = a * 3")
