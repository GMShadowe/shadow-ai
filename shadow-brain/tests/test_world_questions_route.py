""""help me explore colleges for IT in ahmedabad and uk ... give me exchange
rate of euros and inr" scored research at 23% and came in as plain chat, which
said it couldn't browse."""
from router.classifier import _explicit_routes


def test_questions_about_changing_facts_go_to_research():
    for text in ["help me explore colleges for IT in ahmedabad and uk, then compare their prices",
                 "whats the euro to rupee exchange rate today",
                 "tuition for computer science at manchester",
                 "price of an iphone 17 in india",
                 "cheap flights to london in december"]:
        assert "research" in _explicit_routes(text), text


def test_private_and_file_questions_do_not():
    for text in ["what should i cook today", "sort the prices of the items in prices.csv file",
                 "rename the colleges in this folder"]:
        assert "research" not in _explicit_routes(text), text
