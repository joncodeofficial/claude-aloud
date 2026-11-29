"""Audio output: a Player that starts before synthesis finishes, plus chimes."""
import os
import sys
import threading
import time

try:
    import numpy as np
except ImportError:
    np = None

try:
    import sounddevice as sd
except (ImportError, OSError):
    # PortAudio may be absent on headless hosts; keep NumPy for mocked tests.
    sd = None

from .engines.base import ProviderError

SAMPLE_RATE = 24000
HANG_TIMEOUT = 20  # seconds a PortAudio call may take before it counts as hung

# PortAudio isn't thread safe: one open, close or reset at a time.
_device_lock = threading.Lock()


def _die() -> None:
    sys.stderr.write("claude-aloud: the audio device hung; exiting\n")
    sys.stderr.flush()
    os._exit(1)


on_hang = _die  # the daemon replaces it, to remove its socket first


def device_call(fn):
    """Run a PortAudio call alone, and end the process if it never returns:
    a call stuck in CoreAudio can't be interrupted from Python."""
    with _device_lock:
        watchdog = threading.Timer(HANG_TIMEOUT, on_hang)
        watchdog.daemon = True
        watchdog.start()
        try:
            return fn()
        finally:
            watchdog.cancel()


def reset() -> None:
    """Reinitialize PortAudio, to drop handles to a device that is gone."""
    if sd is not None:
        def restart():
            sd._terminate()
            sd._initialize()
        device_call(restart)


def require_audio() -> None:
    if np is None or sd is None:
        raise ProviderError(
            "numpy/sounddevice not installed in this Python. Run: pip install sounddevice numpy"
        )


# Chimes are samples for the reading's own stream: a second stream for them
# (sd.play) stops itself while the voice's stream opens, and both deadlock.
def _chime(f0: float, f1: float, amp: float, rate: int):
    t = np.linspace(0, 0.08, int(rate * 0.08), False)
    freq = np.linspace(f0, f1, len(t))
    tone = np.sin(2 * np.pi * freq * t) * amp
    tone *= np.minimum(t / 0.02, 1.0) * np.minimum((0.08 - t) / 0.02, 1.0)
    return tone.astype(np.float32)


def start_chime(rate: int):
    return _chime(600, 900, 0.15, rate)


def end_chime(rate: int):
    return _chime(900, 600, 0.12, rate)


class Player:
    """Plays a buffer that keeps growing while synthesis runs.

    Playback starts as soon as the first sentence is appended instead of after
    the whole message. Pause, resume and stop all move one sample cursor that
    the audio callback reads, so they work mid-synthesis too.
    """

    def __init__(self, rate: int = SAMPLE_RATE):
        self.rate = rate
        self.paused = False
        self.stopped = False
        self.drained = threading.Event()
        self._buf = np.zeros(0, dtype=np.float32)
        self._pos = 0
        self._input_done = False
        self._stream = None
        self._lock = threading.Lock()

    @property
    def position(self) -> float:
        return self._pos / self.rate

    @property
    def duration(self) -> float:
        return len(self._buf) / self.rate

    @property
    def active(self) -> bool:
        return self._stream is not None and not self.paused and not self.stopped

    def append(self, audio, rate: int | None = None) -> None:
        audio = np.asarray(audio, dtype=np.float32).reshape(-1)
        with self._lock:
            if rate and not len(self._buf):
                self.rate = rate
            self._buf = np.concatenate([self._buf, audio])
        if not self.stopped:
            self._ensure_stream()

    def finish_input(self) -> None:
        with self._lock:
            self._input_done = True
            if self._pos >= len(self._buf):
                self.drained.set()

    def pause(self) -> bool:
        with self._lock:
            if self.stopped or self.drained.is_set():
                return False
            self.paused = True
            return True

    def resume(self) -> None:
        """Continue from the cursor; restart from the top if it already finished."""
        with self._lock:
            if self.drained.is_set():
                self._pos = 0
                self.drained.clear()
            self.paused = False
            self.stopped = False
        self._ensure_stream()

    def stop(self) -> None:
        with self._lock:
            self.stopped = True

    def _callback(self, outdata, frames, time_info, status):
        with self._lock:
            outdata.fill(0)
            if self.paused or self.stopped:
                return
            chunk = self._buf[self._pos:self._pos + frames]
            outdata[:len(chunk), 0] = chunk
            self._pos += len(chunk)
            if self._input_done and self._pos >= len(self._buf):
                self.drained.set()

    def _ensure_stream(self) -> None:
        if self._stream is not None or self.stopped:
            return
        stream = device_call(self._open_stream)
        if stream is not None:
            threading.Thread(target=self._close_when_done, args=(stream,), daemon=True).start()

    def _open_stream(self):
        """Open and start the output stream, or None if none is needed. The
        player's lock is not held meanwhile, so pause and stop never block."""
        with self._lock:
            if self._stream is not None or self.stopped:
                return None
            # Resume can arrive while the engine is still synthesizing.
            # The first nonempty chunk establishes its actual sample rate.
            if not len(self._buf):
                if self._input_done:
                    self.drained.set()
                return None
        stream = sd.OutputStream(samplerate=self.rate, channels=1, dtype="float32",
                                 callback=self._callback)
        try:
            stream.start()
        except Exception:
            stream.close()
            raise
        self._stream = stream
        return stream

    def _close_when_done(self, stream) -> None:
        # Paused streams stay open (emitting silence) so resume is instant.
        while True:
            time.sleep(0.05)
            with self._lock:
                if self.stopped or self.drained.is_set():
                    if self._stream is stream:
                        self._stream = None
                    stopped = self.stopped
                    break

        def close():
            if stopped:
                stream.abort()
            else:
                stream.stop()  # lets queued buffers play out
            stream.close()

        try:
            device_call(close)
        except Exception:
            pass
