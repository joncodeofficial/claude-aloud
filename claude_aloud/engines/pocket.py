import numpy as np

from .base import Engine


class PocketEngine(Engine):
    name = "pocket"
    blurb = "local Pocket TTS (Kyutai), Spanish — best local quality"
    default_voice = "lola"
    module = "pocket_tts"
    spell_numbers = True  # it reads digits poorly in Spanish

    def __init__(self):
        self._model = None
        self._states = {}

    def voices(self):
        return {"lola": "Spanish female (Pocket TTS default)"}

    def load(self, voice: str):
        """Load the Spanish model once and cache each voice's state."""
        voice = voice or self.default_voice
        if self._model is None:
            try:
                from pocket_tts import TTSModel
            except ImportError:
                raise self.missing()
            self._model = TTSModel.load_model(language="spanish")
        if voice not in self._states:
            self._states[voice] = self._model.get_state_for_audio_prompt(voice)
        return self._model, self._states[voice]

    warm = load

    def synth_sentence(self, sentence, voice, speed):
        model, state = self.load(voice)
        audio = model.generate_audio(state, sentence).detach().cpu().numpy()
        return audio.astype(np.float32), model.sample_rate
