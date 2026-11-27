import shutil

import numpy as np

from .base import Engine

SAMPLE_RATE = 24000


class KokoroEngine(Engine):
    name = "kokoro"
    blurb = "local Kokoro 82M — free, private, no key"
    default_voice = "ef_dora"
    module = "kokoro"
    extra = "kokoro"

    def __init__(self):
        self._pipes = {}

    def voices(self):
        return {
            "ef_dora": "Spanish female",
            "em_alex": "Spanish male",
            "em_santa": "Spanish male, jolly",
        }

    def pipe(self, voice: str):
        # The voice prefix picks the language: ef_ -> "e" (Spanish).
        lang = (voice or self.default_voice)[0]
        if lang not in self._pipes:
            try:
                from kokoro import KPipeline
            except ImportError:
                raise self.missing()
            self._pipes[lang] = KPipeline(lang_code=lang, repo_id="hexgrad/Kokoro-82M")
        return self._pipes[lang]

    warm = pipe

    def checks(self):
        return super().checks() + [("espeak-ng (Kokoro Spanish phonemes)",
                                    bool(shutil.which("espeak-ng")), "brew install espeak-ng")]

    def synth_sentence(self, sentence, voice, speed):
        chunks = [r.audio.numpy() for r in self.pipe(voice)(sentence, voice=voice, speed=speed)]
        audio = np.concatenate(chunks) if chunks else np.zeros(0, dtype=np.float32)
        return audio, SAMPLE_RATE
