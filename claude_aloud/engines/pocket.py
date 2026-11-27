import numpy as np

from .base import Engine


class PocketEngine(Engine):
    name = "pocket"
    blurb = "local Pocket TTS (Kyutai), Spanish — best local quality"
    module = "pocket_tts"
    spell_numbers = True  # it reads digits poorly in Spanish

    # language code -> (Pocket model, its built-in voice)
    MODELS = {"es": ("spanish", "lola"), "en": ("english", "alba"), "fr": ("french", "estelle"),
              "de": ("german", "juergen"), "it": ("italian", "giovanni"),
              "pt": ("portuguese", "rafael"), "nl": ("dutch", "daan")}

    def __init__(self):
        self._models = {}
        self._states = {}

    def voices(self, lang):
        return {self.MODELS[lang][1]: f"{self.MODELS[lang][0]} model voice"}

    def language_of(self, voice):
        return next((lang for lang, (_, v) in self.MODELS.items() if v == voice), None)

    def load(self, voice: str, lang: str = "es"):
        """Load a language's model once and cache each voice's state."""
        model_name, default = self.MODELS[lang]
        voice = voice or default
        if lang not in self._models:
            try:
                from pocket_tts import TTSModel
            except ImportError:
                raise self.missing()
            self._models[lang] = TTSModel.load_model(language=model_name)
        if (lang, voice) not in self._states:
            self._states[lang, voice] = self._models[lang].get_state_for_audio_prompt(voice)
        return self._models[lang], self._states[lang, voice]

    warm = load

    def synth_sentence(self, sentence, voice, speed, lang):
        model, state = self.load(voice, lang)
        audio = model.generate_audio(state, sentence).detach().cpu().numpy()
        return audio.astype(np.float32), model.sample_rate
