"""Initial controls and failures after the first streamed audio chunk."""

import threading
from types import SimpleNamespace
from unittest import mock

import numpy as np
import pytest

from claude_aloud import audio as audio_mod, cli, daemon, speak, terminal
from claude_aloud.engines import ProviderError


class RecordingStream:
    """Record the device format without opening a real audio device."""

    instances = []

    def __init__(self, samplerate, channels, dtype, callback):
        self.samplerate = samplerate
        self.closed = threading.Event()
        RecordingStream.instances.append(self)

    def start(self):
        pass

    def stop(self):
        pass

    abort = stop

    def close(self):
        self.closed.set()


@pytest.fixture
def audio(monkeypatch):
    RecordingStream.instances = []
    monkeypatch.setattr(audio_mod, "sd", SimpleNamespace(OutputStream=RecordingStream))
    yield RecordingStream.instances
    if speak._player is not None:
        speak._player.stop()
    for stream in RecordingStream.instances:
        assert stream.closed.wait(2), "output stream did not close"


@pytest.mark.parametrize("rate", [22050, 44100])
def test_resume_before_first_audio_waits_for_actual_rate(audio, rate):
    player = audio_mod.Player()
    try:
        assert player.pause()
        player.resume()
        assert not audio, "the first chunk must establish the output sample rate"
        player.append(np.ones(rate, dtype=np.float32), rate)
        assert len(audio) == 1
        assert audio[0].samplerate == player.rate == rate
    finally:
        player.stop()


def test_resume_on_completed_empty_audio_does_not_open_stream(audio):
    player = audio_mod.Player()
    try:
        player.finish_input()
        player.resume()
        assert not audio
        assert player.drained.is_set()
    finally:
        player.stop()


def test_first_chunk_without_early_controls_keeps_its_rate(audio):
    player = audio_mod.Player()
    try:
        player.append(np.ones(22050, dtype=np.float32), 22050)
        assert audio[0].samplerate == player.rate == 22050
    finally:
        player.stop()


@pytest.mark.parametrize("error_type", [ProviderError, RuntimeError])
def test_midstream_failure_reports_cause_and_partial_result(audio, monkeypatch,
                                                          capsys, error_type):
    failure = "second-sentence synthesis failure"

    def pieces(*args, **kwargs):
        yield np.ones(2400, dtype=np.float32), 24000, ["First"], [(0.0, 0.1)]
        raise error_type(failure)

    monkeypatch.setattr(speak, "_pieces", pieces)
    result = speak.speak("First. Second.", provider="system", render=False)
    stderr = capsys.readouterr().err
    assert result["finished"] is False
    assert result["audio_duration"] == 0.1
    assert result["error"] == failure
    assert failure in stderr
    assert "failed" in stderr


def test_device_failure_before_first_audio_still_reaches_daemon_retry(audio,
                                                                    monkeypatch,
                                                                    capsys):
    def pieces(*args, **kwargs):
        raise RuntimeError("device unavailable")
        yield

    monkeypatch.setattr(speak, "_pieces", pieces)
    with pytest.raises(RuntimeError, match="device unavailable"):
        speak.speak("Hello.", render=False)
    assert "device unavailable" in capsys.readouterr().err


def test_daemon_does_not_replay_partial_audio_after_failure(audio, monkeypatch, capsys):
    monkeypatch.setattr(daemon, "log", lambda message: None)
    calls = []

    def pieces(*args, **kwargs):
        calls.append(args[1])
        yield np.ones(2400, dtype=np.float32), 24000, ["First"], [(0.0, 0.1)]
        raise RuntimeError("late device failure")

    monkeypatch.setattr(speak, "_pieces", pieces)
    conn = mock.Mock()
    conn.recv.return_value = b'{"op":"speak","text":"First. Second.","render":false}\n'
    daemon.handle(conn)
    assert calls == ["First. Second."]
    assert "late device failure" in capsys.readouterr().err


@pytest.mark.parametrize("error", ["synthesis failed", ""])
def test_direct_cli_failure_exits_nonzero(monkeypatch, error):
    monkeypatch.setattr(terminal, "resolve_tty", lambda: "/dev/null")
    monkeypatch.setattr(cli.os, "isatty", lambda fd: False)
    monkeypatch.setattr(speak, "install_signal_handlers", lambda: None)
    monkeypatch.setattr(speak, "speak", lambda *args, **kwargs: {"finished": False, "error": error})
    with pytest.raises(SystemExit) as result:
        cli.main(["--no-daemon", "Hello."])
    assert result.value.code == 1
