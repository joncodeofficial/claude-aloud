"""Regression coverage for the combined voice contributions."""
import threading
from types import SimpleNamespace
from unittest import mock

import numpy as np
import pytest

from claude_aloud import audio, engines, speak
from claude_aloud import text as cv


@pytest.mark.parametrize("text,extra,expected", [
    ("--json", {"json": "jason"}, "dash dash jason"),
    ("--pytest", {"pytest": "pie test"}, "dash dash pie test"),
    ("--json=value", {"json": "jason"}, "dash dash jason equals value"),
    ("--json-output", {"json": "jason"}, "dash dash jason output"),
    ("-j", {"j": "jay"}, "dash jay"),
])
def test_pronunciation_inside_flag(text, extra, expected):
    assert cv.fix_pronunciation(text, extra) == expected


def test_streaming_applies_custom_pronunciation():
    spoken = []

    def pipe(sentence, **kwargs):
        spoken.append(sentence)
        yield SimpleNamespace(audio=SimpleNamespace(numpy=lambda: np.ones(100)))

    kokoro = engines.ENGINES["kokoro"]
    with mock.patch.object(kokoro, "pipe", return_value=pipe):
        list(kokoro.pieces("pytest.", "ef_dora", 1.0, {"pytest": "pie test"}))
    assert spoken == ["pie test."]


def test_preempted_producer_cannot_overlap_new_synthesis():
    first_entered = threading.Event()
    release_first = threading.Event()
    second_requested = threading.Event()
    second_entered = threading.Event()
    errors = []

    def pieces(provider, text, voice, speed, cfg):
        if text == "first":
            first_entered.set()
            if not release_first.wait(5):
                raise RuntimeError("test producer timed out")
        else:
            second_entered.set()
        return
        yield

    def say(text):
        if text == "second":
            second_requested.set()
        try:
            speak.speak(text, render=False)
        except Exception as exc:
            errors.append(exc)

    with (mock.patch.object(audio, "require_audio"),
          mock.patch.object(speak, "_pieces", pieces)):
        first = threading.Thread(target=say, args=("first",))
        second = threading.Thread(target=say, args=("second",))
        try:
            first.start()
            assert first_entered.wait(2)
            speak._player.stop()
            first.join(2)
            assert not first.is_alive(), "stop should stay responsive"
            second.start()
            assert second_requested.wait(2)
            assert not second_entered.wait(0.15)
            release_first.set()
            assert second_entered.wait(2)
        finally:
            release_first.set()
            first.join(5)
            if second.ident is not None:
                second.join(5)
    assert not errors
    assert not second.is_alive()
