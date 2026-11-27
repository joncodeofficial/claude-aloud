"""/play speaks the session's latest response, even when auto-read is off."""
import json
import os

import pytest

from claude_aloud import claude, cli, config, daemon, terminal


def _assistant(text):
    return {"type": "assistant", "message": {"content": [{"type": "text", "text": text}]}}


def test_play_speaks_latest_response_even_when_auto_read_is_off(monkeypatch):
    project = os.path.join(claude.TRANSCRIPTS_DIR, "-Users-me-project")
    os.makedirs(project)
    with open(os.path.join(project, "abc-123.jsonl"), "w") as f:
        for e in [_assistant("An older answer that should not be read."),
                  {"type": "user", "message": {"content": "another question"}},
                  _assistant("The latest answer from Claude, long enough to be read."),
                  {"type": "user", "message": {"content": "<command-name>/play</command-name>"}}]:
            f.write(json.dumps(e) + "\n")
    config.save(dict(config.default_config(), enabled=False))
    sent = []
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "abc-123")
    monkeypatch.setattr(terminal, "resolve_tty", lambda: "/dev/ttys001")
    monkeypatch.setattr(daemon, "speak_text", lambda text, **kw: sent.append(text) or True)

    assert "reading" in cli.cmd_play([])
    assert sent == ["The latest answer from Claude, long enough to be read."]


def test_play_without_session_reports_error(monkeypatch):
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID", raising=False)
    with pytest.raises(cli.UsageError):
        cli.cmd_play([])


def test_session_transcript_rejects_path_like_ids():
    assert claude.session_transcript("../../etc/passwd") is None
    assert claude.session_transcript("") is None
