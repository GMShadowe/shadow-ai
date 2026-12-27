import platform

import pytest

import settings
from tools import files, registry, shell


@pytest.fixture
def workspace(tmp_path, data_dir):
    ws = tmp_path / "ws"
    ws.mkdir()
    settings.update_settings({"workspace": str(ws)})
    (data_dir / "custom_models.json").write_text('{"key": "sk-secret"}')
    return ws


def test_commands_do_not_inherit_the_brains_environment(workspace, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-leak")
    monkeypatch.setenv("SHADOW_UI_ORIGIN", "x")
    out = shell.run_command("env")
    assert "sk-leak" not in out and "SHADOW_UI_ORIGIN" not in out
    assert "PATH=" in out  # but a command can still find programs


@pytest.mark.skipif(platform.system() != "Darwin", reason="sandbox-exec is macOS only")
def test_commands_cannot_read_or_write_the_data_folder(workspace, data_dir):
    out = shell.run_command(f"cat {data_dir}/custom_models.json; echo x > {data_dir}/planted")
    assert "sk-secret" not in out and "Operation not permitted" in out
    assert not (data_dir / "planted").exists()
    assert "hello" in shell.run_command("echo hello > a.txt && cat a.txt")


def test_file_tools_refuse_the_data_folder_even_inside_the_workspace(tmp_path, data_dir):
    settings.update_settings({"workspace": str(tmp_path)})
    with pytest.raises(ValueError, match="data folder"):
        files.read_file("data/custom_models.json")
    result = registry.call_tool("read_file", {"path": "data/custom_models.json"})
    assert result.startswith("Error:") and "data folder" in result and "bug" not in result


def test_the_approval_card_says_what_a_command_can_reach(monkeypatch):
    from tools import shell
    monkeypatch.setattr(shell, "_can_sandbox", lambda: True)
    assert "only change files inside your workspace" in registry.preview("run_command", {"command": "make"})
    monkeypatch.setattr(shell, "_can_sandbox", lambda: False)
    assert "change any file you can" in registry.preview("run_command", {"command": "make"})
