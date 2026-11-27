"""`/aloud voice` picks a voice or switches the language every engine speaks."""
import pytest

from claude_aloud import cli, config
from claude_aloud.engines.pocket import PocketEngine
from claude_aloud.text import spell_numbers


def test_a_language_code_switches_language_and_resets_voices():
    config.save(dict(config.default_config(), provider="edge",
                     voices={"edge": "es-MX-DaliaNeural"}))
    assert "English" in cli.cmd_voice(["en"])
    cfg = config.reload()
    assert cfg["language"] == "en" and cfg["voices"] == {}
    assert config.current_voice(cfg, "edge") == "en-US-AndrewNeural"
    assert config.current_voice(cfg, "pocket") == "alba"


def test_a_voice_of_another_language_switches_the_language_too():
    config.save(dict(config.default_config(), provider="edge"))
    cli.cmd_voice(["fr-FR-DeniseNeural"])
    cfg = config.reload()
    assert cfg["language"] == "fr"
    assert config.current_voice(cfg, "edge") == "fr-FR-DeniseNeural"
    assert config.current_voice(cfg, "pocket") == "estelle"  # fallback follows


def test_a_voice_of_the_same_language_only_changes_the_voice():
    config.save(dict(config.default_config(), provider="edge"))
    assert cli.cmd_voice(["es-AR-TomasNeural"]) == "edge voice → es-AR-TomasNeural"
    assert config.reload()["language"] == "es"


def test_listing_shows_the_language_and_the_others():
    config.save(dict(config.default_config(), provider="edge"))
    listing = cli.cmd_voice([])
    assert "▸ es-MX-JorgeNeural" in listing
    assert "language: es · other languages: en, fr" in listing


@pytest.mark.parametrize("lang,spoken", [
    ("es", "subió un cincuenta por ciento, dos coma cinco"),
    ("en", "subió un fifty percent, two point five"),
    ("fr", "subió un cinquante pour cent, deux virgule cinq"),
])
def test_numbers_are_spelled_in_the_chosen_language(lang, spoken):
    assert spell_numbers("subió un 50%, 2,5", lang) == spoken


def test_pocket_picks_the_model_and_voice_for_the_language():
    engine = PocketEngine()
    assert engine.default_voice("fr") == "estelle"
    assert engine.language_of("giovanni") == "it"
    assert set(engine.MODELS) == set(config.LANGUAGES)
