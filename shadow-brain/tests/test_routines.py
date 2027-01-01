from datetime import datetime

import pytest

import assistants
import routines
from tests.helpers import call, quiet_turn

THURSDAY_8 = datetime(2026, 12, 24, 8, 0)


def make(now=datetime(2026, 12, 24, 6, 0), **over):
    return routines.upsert({"name": "Morning", "message": "what's on today?", "newspaper": False, "time": "07:00",
                            "days": [0, 1, 2, 3, 4], "aid": assistants.active_id(), "enabled": True, **over}, now)


def test_due_only_on_its_day_after_its_time_and_not_hours_late(data_dir):
    make()
    assert not routines.due(datetime(2026, 12, 24, 6, 59))
    assert routines.due(datetime(2026, 12, 24, 7, 0))
    assert routines.due(datetime(2026, 12, 24, 9, 59))
    assert not routines.due(datetime(2026, 12, 24, 10, 1))
    assert not routines.due(datetime(2026, 12, 26, 7, 0))


def test_runs_once_a_day_even_when_it_fails(data_dir, monkeypatch):
    monkeypatch.setattr(routines, "enough_power", lambda: True)
    make()
    ran = []

    def turn(routine):
        ran.append(routine["name"])
        raise RuntimeError("no model")

    routines.tick(turn, THURSDAY_8)
    routines.tick(turn, THURSDAY_8)
    assert ran == ["Morning"]
    assert not routines.public()[0]["running"]


def test_waits_for_power(data_dir, monkeypatch):
    make()
    monkeypatch.setattr(routines, "enough_power", lambda: False)
    routines.tick(lambda r: pytest.fail("ran on an empty battery"), THURSDAY_8)
    assert routines.due(THURSDAY_8)


def test_saved_after_its_time_or_turned_off_does_not_run(data_dir):
    late = make(now=THURSDAY_8)
    assert not routines.due(THURSDAY_8)
    make(id=late["id"], enabled=False)
    assert not routines.due(THURSDAY_8)


@pytest.mark.parametrize("bad", [{"time": "7am"}, {"time": "24:00"}, {"days": []}, {"days": [7]}, {"name": " "},
                                 {"message": " "}, {"aid": "nobody"}])
def test_refuses_what_could_never_run(data_dir, bad):
    with pytest.raises(routines.RoutineError):
        make(**bad)


def test_a_damaged_file_is_reported_and_kept(data_dir, client):
    with open(routines.PATH, "w") as f:
        f.write("{oops")
    assert client.get("/routines").status_code == 500
    assert open(routines.PATH).read() == "{oops"


def test_a_run_is_a_new_chat_and_nothing_that_asks_runs(client, monkeypatch, data_dir):
    import server
    import storage
    import tools.registry as registry

    fake, _ = quiet_turn(monkeypatch, [call("run_command", {"command": "touch made.txt"})], "I couldn't run that.")
    monkeypatch.setitem(registry.TOOLS["run_command"], "fn", lambda **k: pytest.fail("ran without approval"))
    server._routine_turn(make(message="run touch made.txt in the terminal"))
    chat = storage.list_conversations()[0]
    assert chat["title"] == "Morning"
    assert [m["role"] for m in storage.get_conversation(chat["id"])["messages"]] == ["user", "assistant"]
    told = [m["content"] for m in fake.seen[-1] if m.get("role") == "tool"]
    assert "had no way to ask" in told[-1]
    assert chat["id"] not in server._busy


def test_never_uses_a_model_that_sends_the_chat_out(client, monkeypatch, data_dir):
    import server

    used = []
    monkeypatch.setattr(server, "load_tier_config", lambda m: {"kind": "byok"})
    monkeypatch.setattr(server, "handle_turn", lambda text, memory, model, aid: used.append(model) or
                        {"reply": "ok", "tools": []})
    server._routine_turn(make())
    assert used == ["default"]


def test_deleting_an_assistant_takes_its_routines(client, data_dir):
    other = client.post("/assistants", json={"name": "Nova"}).json()
    aid = next(i for i in assistants.list_ids() if i != "default")
    make(aid=aid)
    assert client.delete(f"/assistants/{aid}").status_code == 200, other
    assert client.get("/routines").json()["routines"] == []
