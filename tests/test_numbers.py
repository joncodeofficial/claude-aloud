"""Pocket TTS misreads digits, so numbers are written out in Spanish first."""
import numpy as np
import pytest

from claude_aloud.text import spell_numbers
from fakes import FakeEngine


@pytest.mark.parametrize("text,spoken", [
    ("Leí las 321 páginas", "Leí las trescientos veintiuno páginas"),
    ("de 2023 a 2026", "de dos mil veintitrés a dos mil veintiséis"),
    ("subió un 50%", "subió un cincuenta por ciento"),
    ("pesa 2,5 kilos", "pesa dos coma cinco kilos"),
    ("cuesta 3.970 euros", "cuesta tres mil novecientos setenta euros"),
    ("Claude Code v2.1.287", "Claude Code dos punto uno punto doscientos ochenta y siete"),
    ("a las 8:52", "a las ocho:cincuenta y dos"),
])
def test_numbers_become_spanish_words(text, spoken):
    assert spell_numbers(text) == spoken


@pytest.mark.parametrize("text", ["mp3", "x86", "H2O", "sha256sum"])
def test_digits_inside_words_stay(text):
    assert spell_numbers(text) == text


def test_only_engines_that_ask_for_it_spell_numbers():
    spoken = []
    engine = FakeEngine(lambda s: spoken.append(s) or np.zeros(10, dtype=np.float32))
    list(engine.pieces("Son 3 tests.", "fake", 1.0, {}))
    engine.spell_numbers = True
    list(engine.pieces("Son 3 tests.", "fake", 1.0, {}))
    assert spoken == ["Son 3 tests.", "Son tres tests."]
