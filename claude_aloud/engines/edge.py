import numpy as np

from .base import Engine, ProviderError, whole_message

SAMPLE_RATE = 24000


class EdgeEngine(Engine):
    """Microsoft Edge neural voices: free and online (the text goes to
    Microsoft). MP3 is decoded in Python and word timings are exact."""

    name = "edge"
    blurb = "Microsoft Edge neural voices — free, online, text goes to Microsoft"
    default_voice = "es-ES-AlvaroNeural"
    module = "edge_tts"
    extra = "edge"

    def voices(self):
        return {
            "es-ES-AlvaroNeural": "Spain, male",
            "es-ES-ElviraNeural": "Spain, female",
            "es-ES-XimenaNeural": "Spain, female",
            "es-MX-JorgeNeural": "Mexico, male",
            "es-MX-DaliaNeural": "Mexico, female",
            "es-US-AlonsoNeural": "US, male",
            "es-US-PalomaNeural": "US, female",
            "es-AR-TomasNeural": "Argentina, male",
            "es-AR-ElenaNeural": "Argentina, female",
            "es-CO-GonzaloNeural": "Colombia, male",
            "es-CO-SalomeNeural": "Colombia, female",
        }

    def synth(self, text: str, voice: str, speed: float):
        try:
            import asyncio

            import edge_tts
            import miniaudio
        except ImportError:
            raise self.missing()
        rate = f"{int(round((speed - 1.0) * 100)):+d}%"

        async def fetch():
            comm = edge_tts.Communicate(text, voice or self.default_voice, rate=rate,
                                        boundary="WordBoundary")
            mp3, timings = bytearray(), []
            async for chunk in comm.stream():
                if chunk["type"] == "audio":
                    mp3.extend(chunk["data"])
                elif chunk["type"] == "WordBoundary":
                    start = chunk["offset"] / 1e7  # 100 ns units
                    timings.append((start, start + chunk["duration"] / 1e7))
            return bytes(mp3), timings

        try:
            mp3, timings = asyncio.run(fetch())
        except Exception as e:  # network errors, service changes
            raise ProviderError(f"edge-tts failed (needs internet): {e}")
        if not mp3:
            raise ProviderError("edge-tts returned no audio")
        decoded = miniaudio.decode(mp3, output_format=miniaudio.SampleFormat.FLOAT32,
                                   nchannels=1, sample_rate=SAMPLE_RATE)
        return np.asarray(decoded.samples, dtype=np.float32), SAMPLE_RATE, timings or None

    def pieces(self, text, voice, speed, pronunciations):
        # Neural voices read dev terms well; the pronunciation table is skipped.
        audio, rate, timings = self.synth(text, voice, speed)
        yield whole_message(text, audio, rate, timings)
