"""Shared test setup: no chimes, and no test ever touches the real user's
config, Claude Code settings, transcripts or daemon."""
import pytest

from claude_aloud import claude, config, daemon, speak


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(speak, "CHIME", False)
    monkeypatch.setattr(config, "CONFIG_PATH", str(tmp_path / "config.json"))
    monkeypatch.setattr(config, "_cache", None)
    monkeypatch.setattr(claude, "SETTINGS_PATH", str(tmp_path / "settings.json"))
    monkeypatch.setattr(claude, "COMMANDS_DIR", str(tmp_path / "commands"))
    monkeypatch.setattr(claude, "ALOUD_COMMAND_PATH", str(tmp_path / "commands" / "aloud.md"))
    monkeypatch.setattr(claude, "LEGACY_PLAY_PATH", str(tmp_path / "commands" / "play.md"))
    monkeypatch.setattr(claude, "TRANSCRIPTS_DIR", str(tmp_path / "projects"))
    runtime = tmp_path / "runtime"
    monkeypatch.setattr(daemon, "RUNTIME_DIR", str(runtime))
    monkeypatch.setattr(daemon, "SOCK_PATH", str(runtime / "daemon.sock"))
    monkeypatch.setattr(daemon, "PID_PATH", str(runtime / "daemon.pid"))
    monkeypatch.setattr(daemon, "LOG_PATH", str(runtime / "daemon.log"))
    monkeypatch.setattr(speak, "_player", None)
    monkeypatch.setattr(speak, "_cache", None)
    monkeypatch.setattr(speak, "_progress", {"id": 0, "words": [], "index": -1, "state": "idle", "provider": None})
    return tmp_path
