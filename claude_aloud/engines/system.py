import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import wave

import numpy as np

from ..text import fix_pronunciation
from .base import Engine, ProviderError, whole_message


def wav_to_float(data: bytes):
    with wave.open(io.BytesIO(data)) as w:
        rate, channels, width = w.getframerate(), w.getnchannels(), w.getsampwidth()
        raw = w.readframes(w.getnframes())
    if width == 2:
        audio = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    elif width == 4:
        audio = np.frombuffer(raw, dtype=np.int32).astype(np.float32) / 2147483648.0
    elif width == 1:
        audio = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
    else:
        raise ProviderError(f"unsupported wav sample width: {width}")
    if channels > 1:
        audio = audio.reshape(-1, channels).mean(axis=1)
    return audio, rate


def _espeak() -> str | None:
    return shutil.which("espeak-ng") or shutil.which("espeak")


class SystemEngine(Engine):
    name = "system"
    blurb = "your OS voice (say / espeak) — zero install"
    # macOS ships Spanish voices (Paulina, Mónica); espeak-ng uses language codes.
    default_voice = "Paulina" if sys.platform == "darwin" else "es"

    def voices(self):
        if sys.platform == "darwin":
            try:
                out = subprocess.run(["say", "-v", "?"], capture_output=True, text=True,
                                     timeout=10).stdout
                found = {}
                for line in out.splitlines():
                    m = re.match(r"^(\S+(?: \S+)*?)\s{2,}(\S+)\s+#\s*(.*)$", line)
                    if m and m.group(2).startswith("es"):
                        found[m.group(1)] = m.group(3)[:50]
                if found:
                    return found
            except (OSError, subprocess.TimeoutExpired):
                pass
        return {"(system default)": "leave voice unset"}

    def checks(self):
        if sys.platform == "darwin":
            return []
        return [("espeak-ng (system engine)", bool(_espeak()), "apt install espeak-ng")]

    def pieces(self, text, voice, speed, pronunciations):
        speech = fix_pronunciation(text, pronunciations)
        rate_wpm = str(int(175 * speed))
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
            path = f.name
        try:
            if sys.platform == "darwin":
                cmd = ["say", "-o", path, "--data-format=LEI16@22050", "-r", rate_wpm]
            else:
                binary = _espeak()
                if not binary:
                    raise ProviderError("no system TTS found (install espeak-ng)")
                cmd = [binary, "-w", path, "-s", rate_wpm]
            if voice:
                cmd += ["-v", voice]
            p = subprocess.run(cmd + [speech], capture_output=True)
            if p.returncode != 0:
                raise ProviderError(f"system TTS failed: {p.stderr.decode(errors='replace')[:200]}")
            with open(path, "rb") as f:
                data = f.read()
        finally:
            try:
                os.unlink(path)
            except OSError:
                pass
        audio, rate = wav_to_float(data)
        yield whole_message(text, audio, rate)
