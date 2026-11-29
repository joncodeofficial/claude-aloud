"""A background process that keeps the TTS model loaded.

Loading the Pocket TTS model takes seconds, and Claude Code starts a fresh
process for every hook. The daemon loads the model once and serves requests
over a Unix socket, so speech starts in well under a second and the hook
returns in ~50 ms instead of blocking Claude Code.
"""
import fcntl
import json
import os
import signal
import socket
import subprocess
import sys
import threading
import time

from . import audio, config, engines, speak

RUNTIME_DIR = os.path.expanduser("~/.cache/claude-aloud")
SOCK_PATH = os.path.join(RUNTIME_DIR, "daemon.sock")
PID_PATH = os.path.join(RUNTIME_DIR, "daemon.pid")
LOG_PATH = os.path.join(RUNTIME_DIR, "daemon.log")
IDLE_TIMEOUT = 1800   # seconds before an idle daemon exits
SPAWN_WAIT = 15       # max seconds to wait for a cold-spawned daemon

_idle_since = 0.0
_playback_lock = threading.Lock()


def _runtime_dir() -> None:
    os.makedirs(RUNTIME_DIR, mode=0o700, exist_ok=True)
    try:
        os.chmod(RUNTIME_DIR, 0o700)  # socket and logs are private to this user
    except OSError:
        pass


def log(msg: str) -> None:
    try:
        _runtime_dir()
        with open(LOG_PATH, "a") as f:
            f.write(f"[{time.strftime('%H:%M:%S')}] {msg}\n")
    except OSError:
        pass


# ── client ──

def send(payload: dict, timeout: float = 2.0) -> dict | None:
    """One request/response round trip. None when the daemon is unreachable."""
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(timeout)
            s.connect(SOCK_PATH)
            s.sendall(json.dumps(payload).encode() + b"\n")
            buf = b""
            while b"\n" not in buf and len(buf) < 8192:
                chunk = s.recv(4096)
                if not chunk:
                    break
                buf += chunk
        return json.loads(buf.split(b"\n", 1)[0].decode("utf-8", errors="replace"))
    except (OSError, json.JSONDecodeError):
        return None


def alive() -> bool:
    return os.path.exists(SOCK_PATH) and (send({"op": "ping"}, timeout=0.5) or {}).get("ok") is True


def spawn() -> None:
    """Start the daemon detached; returns immediately."""
    _runtime_dir()
    package_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(
        p for p in (package_root, os.environ.get("PYTHONPATH")) if p))
    with open(LOG_PATH, "a") as logfile:
        subprocess.Popen([sys.executable, "-m", "claude_aloud", "daemon"],
                         stdin=subprocess.DEVNULL, stdout=logfile, stderr=logfile,
                         env=env, start_new_session=True, close_fds=True)


def ensure(wait_seconds: int = SPAWN_WAIT) -> bool:
    """Spawn the daemon if needed; True once it answers."""
    if alive():
        return True
    spawn()
    for _ in range(wait_seconds * 5):
        time.sleep(0.2)
        if alive():
            return True
    return False


def speak_text(text: str, provider: str | None = None, voice: str | None = None,
               tty_path: str = "/dev/tty", render: bool = False) -> dict | None:
    """Hand text to the daemon: its answer (`queued`, `cached`, `provider`), or
    None when the caller should speak in-process.

    When it highlights on the caller's terminal, wait until the reading ends:
    otherwise the shell prompt comes back and draws over the highlight line.
    """
    if not ensure():
        return None
    request = {"op": "speak", "text": text, "provider": provider, "voice": voice,
               "tty_path": tty_path, "render": render, "wait": render}
    try:
        resp = send(request, timeout=None if render else 5.0)
    except KeyboardInterrupt:
        send({"op": "stop"}, timeout=1.0)
        return {"done": True}
    return resp if resp and (resp.get("queued") or resp.get("done")) else None


# ── server ──

def _exit(code: int) -> None:
    """Remove the socket and leave at once: a normal exit runs PortAudio's
    shutdown, which never returns while the audio device is stuck."""
    for path in (SOCK_PATH, PID_PATH):
        try:
            os.unlink(path)
        except OSError:
            pass
    sys.stderr.flush()
    os._exit(code)


def _hung() -> None:
    log(f"audio device hung for {audio.HANG_TIMEOUT}s — exiting; "
        "the next request starts a new daemon")
    _exit(1)


def _shutdown(req: dict) -> dict:
    log("shutdown requested")
    threading.Timer(0.1, os.kill, (os.getpid(), signal.SIGTERM)).start()
    return {"ok": True}


def _stop(req: dict) -> dict:
    speak.stop()
    log("stop requested")
    return {"ok": True}


def _prompt(req: dict) -> dict:
    """The user sent a new prompt: pause whatever is being read."""
    paused = speak.pause_if_playing()
    if paused:
        log("prompt submitted: paused speech")
    return {"ok": True, "paused": paused}


OPS = {
    "ping": lambda req: {"ok": True},
    "status": lambda req: {"ok": True, "pid": os.getpid(),
                           "idle_s": time.monotonic() - _idle_since},
    "stop": _stop,
    "pause": lambda req: speak.pause(),
    "resume": lambda req: {"ok": True, "resumed": speak.resume(req.get("text"))},
    "prompt": _prompt,
    "progress": lambda req: speak.progress(with_words=bool(req.get("words"))),
    "shutdown": _shutdown,
}


def _reply(conn: socket.socket, obj: dict) -> None:
    conn.sendall(json.dumps(obj).encode() + b"\n")


def _speak(req: dict, conn: socket.socket) -> None:
    # Re-read the config: provider, voice or speed may have changed.
    cfg = config.reload()
    text = req.get("text", "")
    if not text.strip():
        _reply(conn, {"error": "empty"})
        return
    provider = req.get("provider") or config.provider(cfg)
    voice = req.get("voice") or config.current_voice(cfg, provider)
    kwargs = {"provider": provider, "voice": voice,
              "tty_path": req.get("tty_path") or "/dev/tty", "render": bool(req.get("render"))}
    # Ack now (or, for a caller that waits, when done), then play under a lock
    # so a new request preempts the old one.
    wait = bool(req.get("wait"))
    if not wait:
        # Say whether the audio is ready, so the caller can warn that an online
        # engine will take a few seconds.
        _reply(conn, {"queued": True, "provider": provider,
                      "cached": speak.is_cached(text, provider, voice)})
        conn.close()
    speak.stop()
    with _playback_lock:
        log(f"speak: {len(text)} chars · {provider}/{voice}")
        try:
            speak.speak(text, **kwargs)
        except Exception as e:
            # The output device (e.g. Bluetooth headphones) likely changed and
            # PortAudio holds a stale handle. Reinitialize and retry once.
            log(f"playback error: {e} — reinitializing audio, retrying")
            try:
                audio.reset()
                speak.speak(text, **kwargs)
            except Exception as e2:
                log(f"retry failed: {e2}")
    if wait:
        try:
            _reply(conn, {"done": True})
        except OSError:
            pass  # the caller gave up (Ctrl+C)


def handle(conn: socket.socket) -> None:
    """One connection's lifecycle, on a worker thread."""
    global _idle_since
    try:
        conn.settimeout(2.0)
        buf = b""
        while b"\n" not in buf and len(buf) < 2_000_000:
            chunk = conn.recv(8192)
            if not chunk:
                break
            buf += chunk
        line = buf.split(b"\n", 1)[0]
        if not line:
            return
        req = json.loads(line.decode("utf-8", errors="replace"))
        _idle_since = time.monotonic()
        op = req.get("op", "speak")
        if op in OPS:
            _reply(conn, OPS[op](req))
        else:
            _speak(req, conn)
    except (json.JSONDecodeError, OSError, ValueError) as e:
        try:
            _reply(conn, {"error": str(e)})
        except OSError:
            pass
    finally:
        try:
            conn.close()
        except OSError:
            pass


def serve() -> None:
    """Run the daemon: warm the active engine, then serve the socket."""
    global _idle_since
    _runtime_dir()
    if alive():
        log("daemon already running, exiting")
        return
    # Two hooks can spawn daemons at once; the socket isn't bound until the
    # model loads, so only this lock keeps the second from unlinking the first.
    lock = open(SOCK_PATH + ".lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        log("another daemon is starting, exiting")
        return
    try:
        os.unlink(SOCK_PATH)  # stale socket from a crashed daemon
    except FileNotFoundError:
        pass
    with open(PID_PATH, "w") as f:
        f.write(str(os.getpid()))

    audio.on_hang = _hung
    cfg = config.load()
    name = config.provider(cfg)
    t0 = time.monotonic()
    try:
        engines.get(name).warm(config.current_voice(cfg, name), config.language(cfg))
        log(f"{name} ready in {time.monotonic() - t0:.2f}s")
    except Exception as e:
        log(f"{name} unavailable ({e}) — serving anyway")

    srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    srv.bind(SOCK_PATH)
    os.chmod(SOCK_PATH, 0o600)
    srv.listen(8)
    srv.settimeout(5.0)
    log(f"listening on {SOCK_PATH}")
    _idle_since = time.monotonic()

    def cleanup(*_args):
        _exit(0)

    signal.signal(signal.SIGTERM, cleanup)
    signal.signal(signal.SIGINT, cleanup)
    while True:
        if time.monotonic() - _idle_since > IDLE_TIMEOUT:
            log("idle timeout, exiting")
            cleanup()
        try:
            conn, _ = srv.accept()
        except socket.timeout:
            continue
        except OSError as e:
            log(f"accept error: {e}")
            continue
        threading.Thread(target=handle, args=(conn,), daemon=True).start()
