"""Engines, with their libraries stubbed out."""

import sys
import types

import numpy as np
import pytest

from claude_aloud import config, engines
from claude_aloud.engines import ProviderError
from claude_aloud.engines.edge import SAMPLE_RATE, EdgeEngine
from claude_aloud.engines.pocket import PocketEngine


class _FakeCommunicate:
    last_kwargs = None

    def __init__(self, text, voice, **kwargs):
        _FakeCommunicate.last_kwargs = dict(kwargs, voice=voice)

    async def stream(self):
        yield {"type": "WordBoundary", "offset": 1_000_000, "duration": 2_000_000, "text": "Hola"}
        yield {"type": "audio", "data": b"mp3-bytes"}
        yield {"type": "WordBoundary", "offset": 4_000_000, "duration": 1_000_000, "text": "mundo"}


@pytest.fixture
def fake_edge(monkeypatch):
    monkeypatch.setitem(sys.modules, "edge_tts", types.SimpleNamespace(Communicate=_FakeCommunicate))
    decoded = types.SimpleNamespace(samples=np.zeros(2400, dtype=np.float32))
    miniaudio = types.SimpleNamespace(
        SampleFormat=types.SimpleNamespace(FLOAT32="f32"),
        decode=lambda data, **kw: decoded if data == b"mp3-bytes" else None,
    )
    monkeypatch.setitem(sys.modules, "miniaudio", miniaudio)


def test_edge_returns_exact_word_timings(fake_edge):
    audio, rate, timings = EdgeEngine().synth("Hola mundo", "es-MX-JorgeNeural", 1.25)
    assert rate == SAMPLE_RATE
    assert len(audio) == 2400
    assert timings == [(0.1, pytest.approx(0.3)), (0.4, pytest.approx(0.5))]
    assert _FakeCommunicate.last_kwargs["rate"] == "+25%"
    assert _FakeCommunicate.last_kwargs["voice"] == "es-MX-JorgeNeural"
    assert _FakeCommunicate.last_kwargs["boundary"] == "WordBoundary"


def test_edge_missing_library_gives_install_hint(monkeypatch):
    monkeypatch.setitem(sys.modules, "edge_tts", None)
    with pytest.raises(ProviderError, match=r"uv tool install --reinstall claude-aloud "):
        EdgeEngine().synth("Hola", "", 1.0)


class _FakeTensor:
    def __init__(self, n):
        self._a = np.ones(n, dtype=np.float32)

    def detach(self):
        return self

    def cpu(self):
        return self

    def numpy(self):
        return self._a


class _FakePocketModel:
    sample_rate = 24000

    def get_state_for_audio_prompt(self, voice):
        return {"voice": voice}

    def generate_audio(self, state, text):
        return _FakeTensor(2400 * len(text.split()))


def test_pocket_yields_one_piece_per_sentence(monkeypatch):
    engine = PocketEngine()
    engine._models["es"] = _FakePocketModel()
    pieces = list(engine.pieces("Hola mundo. Todo bien.", "lola", 1.0, {}))
    assert [p[2] for p in pieces] == [["Hola", "mundo."], ["Todo", "bien."]]
    assert all(rate == 24000 for _, rate, _, _ in pieces)
    assert engine._states == {("es", "lola"): {"voice": "lola"}}


def test_pocket_missing_library_gives_install_hint(monkeypatch):
    monkeypatch.setitem(sys.modules, "pocket_tts", None)
    with pytest.raises(ProviderError, match=r"uv tool install --reinstall claude-aloud "):
        PocketEngine().load("lola")


def test_every_engine_has_a_default_voice_and_resolves_by_alias():
    for lang in config.LANGUAGES:
        assert all(e.default_voice(lang) for e in engines.ENGINES.values()), lang
    assert engines.resolve("Microsoft") == "edge"
    with pytest.raises(ProviderError):
        engines.resolve("loquendo")
