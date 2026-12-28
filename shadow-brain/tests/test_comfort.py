"""Comfort is for something that hurts, not for every message about someone's life ("yo its me again" switched it on)."""
import pytest

import settings
import talk
from memory.short_term import ShortTermMemory
from router import laya_router
from tests.helpers import quiet_turn, system_text


@pytest.fixture
def laya(monkeypatch):
    settings.update_settings({"router": "laya"})
    hurts = {}
    monkeypatch.setattr(laya_router, "predict_routes", lambda *a: ({"chat": .9, "files": .05}, 1))
    monkeypatch.setattr(laya_router, "predict_kind", lambda *a: {"personal": .92, "ordinary": .03})
    monkeypatch.setattr(laya_router, "predict_comfort", lambda text, previous=None: hurts.get(text, 0.05))
    return hurts


def test_comfort_starts_with_something_that_hurts_and_ends_with_the_subject(client, monkeypatch, laya):
    from orchestrator import handle_turn
    laya.update({"my dog died": .95, "i already said bye to him": .45})
    memory = ShortTermMemory()

    def comforted(text):
        fake, _ = quiet_turn(monkeypatch, "ok")
        handle_turn(text, memory)
        return talk.FEELING_NOTE in system_text(fake.seen[0])

    assert not comforted("yo its me again")
    assert comforted("my dog died")
    assert comforted("i already said bye to him")
    assert not comforted("anyway when are my exams")
    assert not comforted("i already said bye to him")
