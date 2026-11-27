"""/aloud play speaks the session's latest response, even when auto-read is off."""
import json
import os

import pytest

from claude_aloud import claude, cli, config, daemon, speak, terminal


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
    monkeypatch.setattr(daemon, "speak_text", lambda text, **kw: sent.append(text) or {"queued": True})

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


def _session_with_reply(reply):
    project = os.path.join(claude.TRANSCRIPTS_DIR, "-p")
    os.makedirs(project, exist_ok=True)
    with open(os.path.join(project, "sid.jsonl"), "w") as f:
        f.write(json.dumps(_assistant(reply)) + "\n")


def test_play_continues_the_latest_response_when_it_is_the_one_paused(monkeypatch):
    _session_with_reply("The latest answer, paused halfway through.")
    sent, spoke = [], []
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "sid")
    monkeypatch.setattr(daemon, "alive", lambda: True)
    monkeypatch.setattr(daemon, "send", lambda p, **kw: sent.append(p) or {"ok": True, "resumed": True})
    monkeypatch.setattr(daemon, "speak_text", lambda text, **kw: spoke.append(text) or {"queued": True})
    assert cli.cmd_play([]) == "resumed"
    assert sent == [{"op": "resume", "text": "The latest answer, paused halfway through."}]
    assert spoke == []


def test_play_reads_the_latest_response_when_an_older_one_is_paused(monkeypatch):
    _session_with_reply("The newest answer.")
    spoke = []
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "sid")
    monkeypatch.setattr(daemon, "alive", lambda: True)
    monkeypatch.setattr(daemon, "send", lambda p, **kw: {"ok": True, "resumed": False})
    monkeypatch.setattr(daemon, "speak_text", lambda text, **kw: spoke.append(text) or {"queued": True})
    assert "reading" in cli.cmd_play([])
    assert spoke == ["The newest answer."]


def test_resume_only_continues_the_message_it_was_given(monkeypatch):
    from unittest import mock
    player = mock.Mock(paused=True)
    monkeypatch.setattr(speak, "_player", player)
    monkeypatch.setattr(speak, "_progress", {"id": 1, "words": ["Old", "reply."], "index": 0, "state": "paused"})
    assert speak.resume("A new reply.") is False
    assert speak.resume("Old reply.") is True


def test_a_command_typed_mid_turn_does_not_hide_that_turns_final_answer(tmp_path):
    transcript = tmp_path / "s.jsonl"
    entries = [
        _user("why is the highlight gone?"),
        _assistant("Checking the config."),  # the turn's first text
        {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Bash"}]}},
        _user("<command-name>/aloud</command-name><command-args>play</command-args>"),  # typed meanwhile
        {"type": "user", "message": {"content": [{"type": "tool_result", "content": "ok"}]}},
        _assistant("Found it: the real answer, after the tools."),
        _user("<command-name>/aloud</command-name><command-args>play</command-args>"),
    ]
    transcript.write_text("".join(json.dumps(e) + "\n" for e in entries))
    assert claude.last_real_response(str(transcript)) == "Found it: the real answer, after the tools."


@pytest.mark.parametrize("answer,message", [
    ({"queued": True, "provider": "edge", "cached": False},
     "fetching the audio from Edge, playback starts in a few seconds"),
    ({"queued": True, "provider": "edge", "cached": True}, "reading the latest response aloud"),
    ({"queued": True, "provider": "pocket", "cached": False}, "reading the latest response aloud"),
])
def test_play_says_when_edge_is_still_fetching(monkeypatch, answer, message):
    _session_with_reply("The newest answer.")
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "sid")
    monkeypatch.setattr(daemon, "alive", lambda: False)
    monkeypatch.setattr(daemon, "speak_text", lambda text, **kw: answer)
    assert cli.cmd_play([]) == message
