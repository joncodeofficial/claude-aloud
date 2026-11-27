"""Prompt submit: pause whatever is being read and prewarm the daemon."""
import json
from unittest import mock

import pytest

from claude_aloud import claude, cli, daemon, speak


@pytest.fixture
def hook(monkeypatch):
    sent, spawned = [], []
    monkeypatch.setattr(daemon, "send", lambda p, **k: sent.append(p))
    monkeypatch.setattr(daemon, "spawn", lambda: spawned.append(True))

    def run(prompt, alive=True):
        monkeypatch.setattr(claude, "read_hook_json", lambda: {"prompt": prompt})
        monkeypatch.setattr(daemon, "alive", lambda: alive)
        cli.cmd_on_prompt([])
        return sent, spawned
    return run


def test_new_prompt_pauses_speech(hook):
    sent, _ = hook("next question")
    assert sent == [{"op": "prompt"}]


def test_aloud_command_does_not_pause(hook):
    sent, _ = hook("/aloud pause")
    assert sent == []


def test_cold_daemon_is_prewarmed(hook):
    sent, spawned = hook("hi", alive=False)
    assert spawned == [True] and sent == []


def send_prompt(monkeypatch, player):
    monkeypatch.setattr(speak, "_player", player)
    monkeypatch.setattr(daemon, "log", lambda msg: None)
    conn = mock.Mock()
    conn.recv.side_effect = [b'{"op": "prompt"}\n', b""]
    daemon.handle(conn)
    return json.loads(conn.sendall.call_args[0][0])


def test_prompt_op_pauses_current_speech(monkeypatch):
    player = mock.Mock()
    player.pause.return_value = True
    assert send_prompt(monkeypatch, player) == {"ok": True, "paused": True}
    player.pause.assert_called_once()


def test_prompt_op_with_nothing_playing_is_a_no_op(monkeypatch):
    assert send_prompt(monkeypatch, None) == {"ok": True, "paused": False}
