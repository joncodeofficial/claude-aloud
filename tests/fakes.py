"""A stand-in engine for speak/playback tests: no model, no packages."""
from claude_aloud.engines import Engine

RATE = 24000


class FakeEngine(Engine):
    """Streams sentence by sentence through the shared Engine.pieces loop.

    `synth(sentence)` returns the float32 samples for one spoken sentence.
    """

    name = "fake"

    def __init__(self, synth):
        self.synth = synth

    def voices(self, lang):
        return {"fake": "test voice"}

    def synth_sentence(self, sentence, voice, speed, lang):
        return self.synth(sentence), RATE
