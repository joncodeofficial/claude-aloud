"""setup/uninstall must never overwrite an unparseable ~/.claude/settings.json."""
import json
import os

import pytest

from claude_aloud import claude, cli, daemon


@pytest.fixture(autouse=True)
def no_daemon(monkeypatch):
    monkeypatch.setattr(daemon, "alive", lambda: False)
    monkeypatch.setattr(cli, "_invoker", lambda: "/usr/bin/claude-aloud")


def write(text):
    with open(claude.SETTINGS_PATH, "w") as f:
        f.write(text)


def read():
    with open(claude.SETTINGS_PATH) as f:
        return f.read()


def test_missing_file_loads_as_empty():
    assert claude.load_settings() == {}


@pytest.mark.parametrize("content", ['{"permissions": {"allow": ["Bash"]},}', "[]"])
def test_malformed_or_non_object_settings_raise(content):
    write(content)
    with pytest.raises(claude.SettingsError):
        claude.load_settings()


def test_setup_refuses_to_overwrite_malformed_settings():
    broken = '{"model": "opus", "permissions": {"allow": ["Bash"]},}'
    write(broken)
    with pytest.raises(cli.UsageError):
        cli.cmd_setup([])
    assert read() == broken
    assert not os.path.exists(claude.ALOUD_COMMAND_PATH)


def test_uninstall_refuses_to_overwrite_malformed_settings():
    broken = '{"hooks": {"Stop": [{"hooks": [{"command": "claude-aloud"}]}]},'
    write(broken)
    os.makedirs(claude.COMMANDS_DIR)
    with open(claude.ALOUD_COMMAND_PATH, "w") as f:
        f.write("stub")
    with pytest.raises(cli.UsageError):
        cli.cmd_uninstall([])
    assert read() == broken
    assert os.path.exists(claude.ALOUD_COMMAND_PATH)


def test_setup_then_uninstall_preserves_other_settings():
    original = {
        "model": "opus",
        "permissions": {"allow": ["Bash(git:*)"]},
        "hooks": {"Stop": [{"matcher": "", "hooks": [{"type": "command", "command": "other-tool"}]}]},
    }
    write(json.dumps(original))
    cli.cmd_setup([])
    after = json.loads(read())
    assert after["model"] == "opus" and after["permissions"] == original["permissions"]
    assert len(after["hooks"]["Stop"]) == 2
    assert after["hooks"]["UserPromptSubmit"][0]["hooks"][0]["command"].endswith(" on-prompt")
    assert os.listdir(claude.COMMANDS_DIR) == ["aloud.md"]  # everything lives under /aloud
    cli.cmd_uninstall([])
    assert json.loads(read()) == original
    assert not os.path.exists(claude.ALOUD_COMMAND_PATH)


def test_status_tolerates_malformed_settings():
    write("{not json")
    assert claude.hook_installed() is False


def test_save_is_atomic_and_leaves_no_temp_file():
    claude.save_settings({"a": 1})
    assert json.loads(read()) == {"a": 1}
    assert not os.path.exists(claude.SETTINGS_PATH + ".claude-aloud.tmp")


def test_setup_replaces_an_old_play_command_but_not_someone_elses(tmp_path):
    os.makedirs(claude.COMMANDS_DIR)
    with open(claude.LEGACY_PLAY_PATH, "w") as f:
        f.write("!`/usr/bin/claude-aloud play`")
    cli.cmd_setup([])
    assert not os.path.exists(claude.LEGACY_PLAY_PATH)
    with open(claude.LEGACY_PLAY_PATH, "w") as f:
        f.write("another plugin's /play")
    cli.cmd_setup([])
    assert os.path.exists(claude.LEGACY_PLAY_PATH)


def test_aloud_command_asks_for_a_terse_english_reply_and_hints_its_arguments():
    cli.cmd_setup([])
    with open(claude.ALOUD_COMMAND_PATH) as f:
        command = f.read()
    assert 'argument-hint: "[play|pause|finish' in command
    assert "exactly as written, in English" in command
