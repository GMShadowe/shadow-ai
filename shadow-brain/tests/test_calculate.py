"""A college answer converted €15,000 at ₹101.80 to "₹1.5 lakh", ten times
too little. The research adapter does its arithmetic with a tool."""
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
