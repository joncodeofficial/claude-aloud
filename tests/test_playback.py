"""Streaming playback: start early, pause/resume/stop on one cursor."""

import threading
import time
from types import SimpleNamespace
import unittest
from unittest import mock

import numpy as np

from claude_aloud import audio, engines, speak
from fakes import FakeEngine



class FakeStream:
    """Drives the Player callback from a thread, like PortAudio would."""

    instances = []

    def __init__(self, samplerate, channels, dtype, callback):
        self.callback = callback
        self.frames = []
        self._run = threading.Event()
        self._closed = False
        FakeStream.instances.append(self)

    def start(self):
        self._run.set()
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        while self._run.is_set():
            out = np.zeros((4800, 1), dtype=np.float32)
            self.callback(out, 4800, None, None)
            self.frames.append(out[:, 0].copy())
            time.sleep(0.002)

    def stop(self):
        self._run.clear()

    abort = stop

    def close(self):
        self._closed = True


def fake_sd():
    return SimpleNamespace(OutputStream=FakeStream, play=lambda *a, **k: None,
                           wait=lambda: None, stop=lambda: None)


class PlayerTests(unittest.TestCase):
    def setUp(self):
        FakeStream.instances = []
        patcher = mock.patch.object(audio, "sd", fake_sd())
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_plays_all_audio_then_drains_and_closes(self):
        p = audio.Player(24000)
        p.append(np.ones(24000, dtype=np.float32))
        p.finish_input()
        self.assertTrue(p.drained.wait(2))
        self.assertAlmostEqual(p.position, 1.0)
        time.sleep(0.1)
        self.assertTrue(FakeStream.instances[0]._closed)

    def test_pause_holds_position_and_resume_continues(self):
        p = audio.Player(24000)
        p.append(np.ones(24000 * 60, dtype=np.float32))
        time.sleep(0.02)
        self.assertTrue(p.pause())
        time.sleep(0.02)
        held = p.position
        time.sleep(0.05)
        self.assertEqual(p.position, held)
        p.resume()
        time.sleep(0.05)
        self.assertGreater(p.position, held)
        p.stop()

    def test_resume_after_finish_restarts(self):
        p = audio.Player(24000)
        p.append(np.ones(2400, dtype=np.float32))
        p.finish_input()
        self.assertTrue(p.drained.wait(2))
        p.resume()
        self.assertFalse(p.drained.is_set())
        self.assertTrue(p.drained.wait(2))

    def test_stop_cannot_pause(self):
        p = audio.Player(24000)
        p.append(np.ones(24000 * 60, dtype=np.float32))
        p.stop()
        self.assertFalse(p.pause())


class StreamingSpeakTests(unittest.TestCase):
    def setUp(self):
        FakeStream.instances = []

    def speak(self, text, slow_sentence_s=0.0, stop_after=None):
        synthesized = []

        def synth(sentence):
            if synthesized:
                time.sleep(slow_sentence_s)
            synthesized.append(sentence)
            return np.full(len(sentence.split()) * 2400, 0.5, dtype=np.float32)

        if stop_after is not None:
            threading.Timer(stop_after, lambda: speak._player.stop()).start()
        with (
            mock.patch.object(audio, "sd", fake_sd()),
            mock.patch.dict(engines.ENGINES, {"fake": FakeEngine(synth)}),
        ):
            return speak.speak(text, provider="fake", render=False), synthesized

    def test_first_audio_does_not_wait_for_later_sentences(self):
        stats, _ = self.speak("One two. Three four. Five six.", slow_sentence_s=0.3)
        self.assertLess(stats["ttfa"], 0.2)
        self.assertGreater(stats["gen_time"], 0.5)
        self.assertTrue(stats["finished"])
        self.assertEqual(stats["words"], 6)

    def test_stop_ends_playback_and_synthesis(self):
        stats, synthesized = self.speak("A b. C d. E f. G h.", slow_sentence_s=0.2, stop_after=0.1)
        self.assertFalse(stats["finished"])
        time.sleep(0.5)
        self.assertLess(len(synthesized), 4)

    def test_no_chime_when_nothing_was_spoken(self):
        speak.CHIME = True  # restored by the autouse fixture
        device = fake_sd()
        device.play = mock.Mock()
        with (
            mock.patch.object(audio, "sd", device),
            mock.patch.dict(engines.ENGINES, {"fake": FakeEngine(
                lambda s: np.zeros(0, dtype=np.float32))}),
        ):
            speak.speak("Hello.", provider="fake", render=False)
        device.play.assert_not_called()


if __name__ == "__main__":
    unittest.main()


class PauseResumeTests(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.object(audio, "sd", fake_sd())
        patcher.start()
        self.addCleanup(patcher.stop)

    def with_player(self, player, fn):
        with mock.patch.object(speak, "_player", player):
            return fn()

    def test_pause_only_pauses_and_resume_continues(self):
        p = audio.Player(24000)
        p.append(np.ones(24000 * 60, dtype=np.float32))
        self.assertEqual(self.with_player(p, speak.pause), {"ok": True})
        self.assertEqual(self.with_player(p, speak.pause), {"ok": True, "already": True})
        self.assertTrue(p.paused)
        self.assertTrue(self.with_player(p, speak.resume))
        self.assertFalse(p.paused)
        self.assertFalse(self.with_player(p, speak.resume))  # not paused any more
        p.stop()

    def test_finished_or_stopped_speech_reports_nothing_playing(self):
        done = audio.Player(24000)
        done.finish_input()
        stopped = audio.Player(24000)
        stopped.append(np.ones(24000, dtype=np.float32))
        stopped.stop()
        for player in (None, done, stopped):
            self.assertEqual(self.with_player(player, speak.pause), {"error": "nothing is playing"})
            self.assertFalse(self.with_player(player, speak.resume))


class FallbackTests(unittest.TestCase):
    """Edge → Pocket → system: an engine that can't start hands over to the next."""

    def speak_with(self, engines_by_name, provider):
        with (
            mock.patch.object(audio, "sd", fake_sd()),
            mock.patch.dict(engines.ENGINES, engines_by_name),
        ):
            return speak.speak("Hola mundo.", provider=provider, render=False)

    @staticmethod
    def broken(sentence):
        raise engines.ProviderError("offline")

    def test_falls_back_in_order_until_one_speaks(self):
        ok = FakeEngine(lambda s: np.full(2400, 0.5, dtype=np.float32))
        stats = self.speak_with({"edge": FakeEngine(self.broken), "pocket": FakeEngine(self.broken),
                                 "system": ok}, "edge")
        self.assertTrue(stats["finished"])
        self.assertEqual(stats["provider"], "system")

    def test_last_engine_failing_reports_the_error(self):
        stats = self.speak_with({"system": FakeEngine(self.broken)}, "system")
        self.assertEqual(stats["error"], "offline")


class CacheAndProgressTests(unittest.TestCase):
    def speak_counting(self, text, calls):
        def synth(sentence):
            calls.append(sentence)
            return np.full(2400, 0.5, dtype=np.float32)
        with (
            mock.patch.object(audio, "sd", fake_sd()),
            mock.patch.dict(engines.ENGINES, {"fake": FakeEngine(synth)}),
        ):
            return speak.speak(text, provider="fake", render=False)

    def test_replaying_the_same_text_reuses_the_audio(self):
        calls = []
        self.speak_counting("Uno. Dos.", calls)
        stats = self.speak_counting("Uno. Dos.", calls)
        self.assertEqual(calls, ["Uno.", "Dos."])  # synthesized once
        self.assertTrue(stats["finished"])
        self.speak_counting("Otro texto.", calls)
        self.assertEqual(calls[-1], "Otro texto.")

    def test_progress_reports_words_and_the_last_index(self):
        self.speak_counting("Hola mundo bonito.", [])
        p = speak.progress(with_words=True)
        self.assertEqual(p["words"], ["Hola", "mundo", "bonito."])
        self.assertEqual(p["state"], "done")
        self.assertEqual(p["provider"], "fake")
        self.assertEqual(p["id"], 1)
        self.assertNotIn("words", speak.progress())
        self.assertEqual(speak.progress()["count"], 3)


class ChimeTests(unittest.TestCase):
    def test_chime_never_waits_on_the_audio_device(self):
        device = fake_sd()
        device.wait = mock.Mock(side_effect=AssertionError("sd.wait() can hang forever"))
        device.play = mock.Mock()
        with mock.patch.object(audio, "sd", device):
            audio.play_chime_end()
        device.play.assert_called_once()
        device.wait.assert_not_called()
