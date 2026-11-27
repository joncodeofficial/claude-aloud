"""What every TTS engine provides, and the shared sentence-by-sentence loop."""
import importlib.util

from ..text import (estimate_word_timings, fix_pronunciation, remap_timings, spell_numbers,
                    split_sentences)


class ProviderError(Exception):
    """An engine can't speak: missing package, bad voice, failed synthesis."""


class Engine:
    """A TTS engine. Subclasses set the class attributes and either implement
    `synth_sentence` (streamed one sentence at a time, so playback starts
    early) or override `pieces` (the whole message at once)."""

    name = ""
    blurb = ""
    module = ""   # import name of the optional package it needs
    extra = ""    # pip extra that installs it: claude-aloud[<extra>]; "" = core
    spell_numbers = False  # write digits out in Spanish before synthesis

    def voices(self, lang: str) -> dict[str, str]:
        """Voices for a language, the default first."""
        return {}

    def default_voice(self, lang: str) -> str:
        return next(iter(self.voices(lang)), "")

    def language_of(self, voice: str) -> str | None:
        """The language a voice speaks, when the engine can tell."""
        return None

    def warm(self, voice: str, lang: str) -> None:
        """Load models ahead of the first request (daemon start)."""

    def checks(self) -> list[tuple[str, bool, str]]:
        """(label, ok, hint) rows for `doctor`."""
        if not self.module:
            return []
        ok = importlib.util.find_spec(self.module) is not None
        return [(f"{self.name} engine installed", ok, self.install_hint())]

    def install_hint(self) -> str:
        package = f"'claude-aloud[{self.extra}]'" if self.extra else "claude-aloud"
        return f"uv tool install --reinstall {package}"

    def missing(self) -> ProviderError:
        return ProviderError(f"{self.name} is not installed. Run: {self.install_hint()}  "
                             "— or switch engines: claude-aloud provider system")

    def synth_sentence(self, sentence: str, voice: str, speed: float, lang: str):
        """Return (float32 audio, sample_rate) for one spoken sentence."""
        raise NotImplementedError

    def pieces(self, text: str, voice: str, speed: float, pronunciations: dict | None,
               lang: str = "es"):
        """Yield (audio, rate, display_words, word_timings) as audio is ready."""
        # Split the display text once: pronunciation fixes such as "vs." ->
        # "versus" drop punctuation, so re-splitting would misalign timings.
        for display in split_sentences(text):
            spoken = fix_pronunciation(display, pronunciations)
            if self.spell_numbers:
                spoken = spell_numbers(spoken, lang)
            audio, rate = self.synth_sentence(spoken, voice, speed, lang)
            words = display.split()
            yield audio, rate, words, estimate_word_timings(words, len(audio) / rate)


def whole_message(text: str, audio, rate: int, timings=None):
    """The single piece of an engine that renders the whole message at once."""
    words = text.split()
    if timings:
        timings = remap_timings(timings, len(words))
    if not timings or len(timings) != len(words):
        timings = estimate_word_timings(words, len(audio) / rate)
    return audio, rate, words, timings
