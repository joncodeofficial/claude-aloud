"""/aloud play speaks the session's latest response, even when auto-read is off."""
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
                  {"type": "user", "message": {"content": "<command-name>/aloud</command-name><command-args>play</command-args>"}}]:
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


def _user(content):
    return {"type": "user", "message": {"content": content}}


def test_play_skips_replies_to_our_own_commands(tmp_path):
    transcript = tmp_path / "s.jsonl"
    entries = [
        _user("explain the ASO book"),
        _assistant("The real answer about ASO, which is what /play should read."),
        _user("si"),
        {"type": "assistant", "message": {"model": "<synthetic>",
                                          "content": [{"type": "text", "text": "No response requested."}]}},
        _user("<command-name>/aloud</command-name><command-args>play</command-args>"),
        {"type": "user", "isMeta": True, "message": {"content": "## Read-aloud result"}},
        _assistant("Reading the latest response aloud."),
        _user("<command-name>/aloud</command-name><command-args>stop</command-args>"),
        _assistant("Reading stopped."),
        _user("<command-name>/aloud</command-name><command-args>play</command-args>"),
    ]
    transcript.write_text("".join(json.dumps(e) + "\n" for e in entries))
    assert claude.last_real_response(str(transcript)) == \
        "The real answer about ASO, which is what /play should read."


def test_play_with_only_command_turns_reads_nothing(tmp_path):
    transcript = tmp_path / "s.jsonl"
    transcript.write_text(json.dumps(_user("<command-name>/aloud</command-name><command-args>play</command-args>")) + "\n")
    assert claude.last_real_response(str(transcript)) == ""
