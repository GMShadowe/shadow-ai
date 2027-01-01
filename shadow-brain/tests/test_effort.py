import json

import pytest

import context
import model
import orchestrator
import providers
from config import EFFORT_STEPS, PAID_STEPS, THINK_TOKENS, max_steps
from memory.short_term import ShortTermMemory
from orchestrator import handle_turn
from providers import Chunk, Msg
from tests.helpers import call, quiet_turn


class Thought(Msg):
    def __init__(self, thinking="", content="", tool_calls=None):
        super().__init__(content=content, tool_calls=tool_calls or [])
        self.thinking = thinking


def model_that(monkeypatch, *steps):
    queue, asked = list(steps), []

    def fake(name, messages, schemas, temperature, provider=None, think=False):
        asked.append({"think": think, "messages": [dict(m) for m in messages]})
        return iter([Chunk(m) for m in queue.pop(0)])
    monkeypatch.setattr(model, "_chat_stream", fake)
    return asked


def play(**kwargs):
    return list(model.stream_model([{"role": "system", "content": "s"}, {"role": "user", "content": "what's saved?"}],
                                   ["read_file", "task_output"], **kwargs))


def stops(events):
    return [e["result"] for e in events if e["type"] == "tool_end" and e["name"] == "out_of_steps"]


@pytest.mark.parametrize("effort, thinks", [("low", False), ("medium", False), ("high", True), ("extra", True), ("ultra", True)])
def test_only_high_effort_and_up_thinks(monkeypatch, effort, thinks):
    quiet_turn(monkeypatch)
    monkeypatch.setattr(providers, "can_think", lambda name: True)
    asked = model_that(monkeypatch, [Thought(content="Hello.")])
    handle_turn("hello there", ShortTermMemory(), effort=effort)
    assert asked[0]["think"] is thinks


def test_a_model_that_cannot_think_is_not_asked_to(monkeypatch):
    quiet_turn(monkeypatch)
    monkeypatch.setattr(providers, "can_think", lambda name: False)
    asked = model_that(monkeypatch, [Thought(content="Hello.")])
    handle_turn("hello there", ShortTermMemory(), effort="ultra")
    assert asked[0]["think"] is False


def test_a_spoken_turn_never_thinks(monkeypatch):
    quiet_turn(monkeypatch)
    monkeypatch.setattr(providers, "can_think", lambda name: True)
    asked = model_that(monkeypatch, [Thought(content="Hello.")])
    handle_turn("hello there", ShortTermMemory(), effort="ultra", voice=True)
    assert asked[0]["think"] is False


def test_the_thinking_stays_out_of_the_reply_and_goes_back_with_the_tool_call(monkeypatch):
    asked = model_that(monkeypatch, [Thought("I should look."), Thought(tool_calls=[call("read_file", {"path": "a.txt"})])],
                       [Thought("Not there."), Thought(content="There is no a.txt.")])
    events = play(think_tokens=100)
    assert events[-1] == {"type": "final", "text": "There is no a.txt."}
    assert "I should look" not in json.dumps([e for e in events if e["type"] != "final"])
    assert [m["thinking"] for m in asked[1]["messages"] if m.get("tool_calls")] == ["I should look."]


def test_thinking_that_never_ends_is_cut_and_answered_without(monkeypatch):
    asked = model_that(monkeypatch, [Thought("hmm " * 50) for _ in range(100)], [Thought(content="391")])
    events = play(think_tokens=100, max_steps=1)
    assert [a["think"] for a in asked] == [True, False]
    assert events[-1]["text"] == "391" and not stops(events)


def test_repeating_the_same_call_ends_the_turn_long_before_the_step_limit(monkeypatch):
    asked = model_that(monkeypatch, *[[Thought(tool_calls=[call("read_file", {"path": "a.txt"})])] for _ in range(40)])
    monkeypatch.setattr(model, "OUT_OF_STEPS", "stop")
    real = model._chat_stream
    monkeypatch.setattr(model, "_chat_stream", lambda *a, **k: iter([Chunk(Msg(content="Not found."))]) if a[2] is None else real(*a, **k))
    events = play(max_steps=40)
    assert len(asked) == 1 + model.STUCK_STEPS and stops(events) == ["It kept repeating the same step."]


def test_waiting_for_a_task_and_calls_that_differ_are_not_going_in_circles(monkeypatch):
    waits = [[Thought(tool_calls=[call("task_output", {"id": "1"})])] for _ in range(6)]
    looks = [[Thought(tool_calls=[call("read_file", {"path": f"{i}.txt"})])] for i in range(12)]
    model_that(monkeypatch, *waits, *looks, [Thought(content="All read.")])
    events = play(max_steps=40)
    assert events[-1]["text"] == "All read." and not stops(events)


def test_steps_are_generous_here_and_firm_where_each_one_is_paid_for():
    assert max_steps("medium") == EFFORT_STEPS["medium"] >= 20
    assert max_steps("medium", paid=True) == PAID_STEPS["medium"]
    assert all(PAID_STEPS[e] < EFFORT_STEPS[e] for e in EFFORT_STEPS)


def test_old_thinking_is_the_first_thing_to_go_when_the_chat_is_too_long():
    old = {"role": "assistant", "content": "", "thinking": "x" * 8000, "tool_calls": [{"function": {"name": "read_file", "arguments": {}}}]}
    result = {"role": "tool", "content": "y" * 2000}
    messages = [{"role": "system", "content": "s"}, {"role": "user", "content": "q"}, old, result] + [{"role": "tool", "content": "z"}] * 4
    out, _ = context.fit(messages, 4000)
    assert "thinking" not in out[2] and out[3] == result


def test_qwen_gets_the_softer_presence_penalty_and_other_models_their_own(monkeypatch):
    sent = []

    class Client:
        def chat(self, **kwargs):
            sent.append(kwargs)
    monkeypatch.setattr(providers, "_ollama_client", Client())
    monkeypatch.setattr(providers, "make_room", lambda name: None)
    providers.ollama_chat("qwen3.5:4b", [])
    providers.ollama_chat("gemma4:12b", [], think=True)
    assert sent[0]["options"]["presence_penalty"] == 1.2 and sent[0]["think"] is False
    assert "presence_penalty" not in sent[1]["options"] and sent[1]["think"] is True
