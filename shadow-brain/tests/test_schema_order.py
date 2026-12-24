from tools.registry import get_schemas


def names(schemas):
    return [s["function"]["name"] for s in schemas]


def test_the_same_tools_picked_in_another_order_reach_the_model_the_same():
    coding_first = ["write_file", "run_command", "web_search", "fetch_url", "about_me"]
    research_first = ["web_search", "fetch_url", "write_file", "run_command", "about_me"]
    assert get_schemas(coding_first) == get_schemas(research_first)
    assert sorted(names(get_schemas(coding_first))) == sorted(coding_first)


def test_an_unknown_name_is_left_out():
    assert names(get_schemas(["read_file", "no_such_tool"])) == ["read_file"]
