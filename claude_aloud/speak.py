"""Speak one text: synthesize on a worker thread, play as audio arrives, and
highlight the current word or line on the user's terminal."""
import signal
import sys
import threading
import time

from . import audio, config, engines, terminal
from .engines import ProviderError

CHIME = True  # short sound when speech starts and ends

# The current (or most recent) Player, so stop/pause can reach it.
_player: audio.Player | None = None
_interrupted = threading.Event()
_synthesis_lock = threading.Lock()

# What is being read, for `claude-aloud watch` (the highlight mod): an id per
# reading, its display words and the index of the word sounding now.
_progress = {"id": 0, "words": [], "index": -1, "state": "idle", "provider": None}

# The last fully synthesized reading, so replaying it doesn't synthesize again.
_cache: tuple | None = None  # (key, pieces)


def _cache_key(provider: str, voice: str, text: str, cfg: dict) -> tuple:
    return (provider, voice, float(cfg.get("speed", 1.0)), config.language(cfg), text,
            tuple(sorted((cfg.get("pronunciations") or {}).items())))


def is_cached(text: str, provider: str, voice: str) -> bool:
    """Whether this reading's audio is ready, so it starts without synthesis."""
    return _cache is not None and _cache[0] == _cache_key(provider, voice, text, config.load())


def progress(with_words: bool = False) -> dict:
    snapshot = {k: v for k, v in _progress.items() if k != "words"}
    snapshot["count"] = len(_progress["words"])  # grows as sentences are synthesized
    if with_words:
        snapshot["words"] = list(_progress["words"])
    return snapshot


def stop() -> None:
    _interrupted.set()
    if _player is not None:
        _player.stop()


def pause() -> dict:
    """Pause the current message. Pausing twice keeps it paused."""
    if _player is not None and _player.paused:
        return {"ok": True, "already": True}
    if _player is not None and _player.pause():
        return {"ok": True}
    return {"error": "nothing is playing"}  # finished, stopped or never started


def resume(text: str | None = None) -> bool:
    """Continue a paused message from where it stopped; False if none is paused,
    or when `text` is given and the paused message isn't that text."""
    if text is not None and _progress["words"] != text.split():
        return False
    if _player is not None and _player.paused:
        _player.resume()
        return True
    return False


def pause_if_playing() -> bool:
    return _player is not None and _player.pause()


def install_signal_handlers() -> None:
    """Ctrl+C in a direct `claude-aloud "text"` run: stop audio, fix the terminal."""
    def handle(sig, frame):
        stop()
        terminal.restore()
        sys.exit(0)

    signal.signal(signal.SIGINT, handle)
    signal.signal(signal.SIGTERM, handle)


def _pieces(provider: str, text: str, voice: str, speed: float, cfg: dict):
    """Seam for tests: the engine's (audio, rate, words, timings) pieces."""
    return engines.get(provider).pieces(text, voice, speed, cfg.get("pronunciations"),
                                        config.language(cfg))


def speak(text: str, provider: str | None = None, voice: str | None = None,
          tty_path: str = "/dev/tty", render: bool = True) -> dict:
    global _player
    cfg = config.load()
    provider = provider or config.provider(cfg)
    voice = voice or config.current_voice(cfg, provider)
    speed = float(cfg.get("speed", 1.0))
    mode = cfg.get("highlight", "word")
    audio.require_audio()
    _interrupted.clear()

    t0 = time.monotonic()
    player = audio.Player()
    _player = player
    words: list[str] = []
    # "loading" until the first audio arrives: an online engine takes seconds.
    _progress.update(id=_progress["id"] + 1, words=words, index=-1, state="loading",
                     provider=provider)
    timings: list[tuple[float, float]] = []
    state = {"error": None, "ttfa": None, "gen_time": None}

    def pieces():
        """The first engine in the fallback chain that can start speaking,
        or the cached audio when the same text was read just before."""
        global _cache
        nonlocal provider, voice
        chain = config.fallback_chain(provider)
        for i, name in enumerate(chain):
            if i:
                provider, voice = name, config.current_voice(cfg, name)
                _progress["provider"] = provider
            key = _cache_key(provider, voice, text, cfg)
            if _cache is not None and _cache[0] == key:
                yield from _cache[1]
                return
            try:
                made = []
                for piece in _pieces(provider, text, voice, speed, cfg):
                    made.append(piece)
                    yield piece
                _cache = (key, made)  # only a reading synthesized to the end
                return
            except ProviderError as e:
                if state["ttfa"] is not None or i == len(chain) - 1:
                    raise  # audio already played, or nothing left to try
                sys.stderr.write(f"claude-aloud: {provider} unavailable ({e}); "
                                 f"trying {chain[i + 1]}\n")
                words.clear()
                timings.clear()

    def produce():
        with _synthesis_lock:
            try:
                if player.stopped:
                    return
                for chunk, rate, piece_words, piece_timings in pieces():
                    if player.stopped:
                        return
                    first = state["ttfa"] is None and len(chunk) > 0
                    if first and CHIME:
                        player.append(audio.start_chime(rate), rate)
                    offset = player.duration
                    words.extend(piece_words)
                    timings.extend((offset + ws, offset + we) for ws, we in piece_timings)
                    if not len(chunk):
                        continue
                    player.append(chunk, rate)
                    if first:
                        state["ttfa"] = time.monotonic() - t0
                if CHIME and state["ttfa"] is not None and not player.stopped:
                    player.append(audio.end_chime(player.rate))
            except Exception as e:
                state["error"] = e
                player.stop()
            finally:
                state["gen_time"] = time.monotonic() - t0
                player.finish_input()

    out = terminal.open_tty(tty_path) if render else None
    done = threading.Event()
    if out is not None:
        out.write(terminal.HIDE_CURSOR)
        terminal.on_keypress(tty_path, stop, done)
    threading.Thread(target=produce, daemon=True).start()

    cols = terminal.term_width(out) if out else 0
    drew = False
    while not (player.stopped or _interrupted.is_set()):
        if player.drained.wait(0.05):
            break
        if state["ttfa"] is None:
            continue
        idx = max(0, sum(1 for ws, _ in timings if ws <= player.position) - 1)
        _progress.update(index=idx, state="paused" if player.paused else "playing")
        if out is None:
            continue
        drew = True
        out.write(f"\r\033[K  {terminal.render_line(words, idx, cols, mode)}")
        out.flush()

    done.set()
    _progress["state"] = "done"
    if _interrupted.is_set():
        player.stop()
    error = state["error"]
    finished = player.drained.is_set() and not player.stopped and error is None
    terminal.restore()
    if out is not None:
        if drew:
            terminal.clear_line(out)
        else:
            out.write(terminal.SHOW_CURSOR)
            out.flush()

    # Report failures after clearing the highlight so the message stays visible.
    # A later sentence can fail even though the first one already played.
    if error is not None:
        if out is not None:
            out.write(f"  ✗ claude-aloud ({provider}): {error}\n")
            out.flush()
        sys.stderr.write(f"claude-aloud: {provider}: {error}\n")
    if out is not None:
        out.close()

    stats = {
        "ttfa": state["ttfa"] or 0.0,
        "gen_time": state["gen_time"] or 0.0,
        "audio_duration": player.duration,
        "total_time": time.monotonic() - t0,
        "words": len(words),
        "provider": provider,
        "voice": voice,
        "finished": finished,
    }
    if error is not None:
        stats["error"] = str(error)
    outcome = "failed" if error is not None else ("done" if finished else "stopped")
    sys.stderr.write(f"claude-aloud: ttfa={stats['ttfa']:.2f}s gen={stats['gen_time']:.2f}s "
                     f"total={stats['total_time']:.2f}s words={len(words)} "
                     f"provider={provider} voice={voice} {outcome}\n")
    # Let the daemon's audio-device retry run when nothing has played yet.
    # Once playback began, return the partial failure instead of replaying it.
    if error is not None and state["ttfa"] is None and not isinstance(error, ProviderError):
        raise error
    return stats
