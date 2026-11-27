"""The user's terminal: colors, tty paths, keypresses and the highlight line."""
import os
import re
import select
import shutil
import termios
import threading
import tty

RESET = "\033[0m"
DIM = "\033[2m"
BOLD = "\033[1m"
UNDERLINE = "\033[4m"
HIDE_CURSOR = "\033[?25l"
SHOW_CURSOR = "\033[?25h"
ACCENT = "\033[38;2;120;200;255m"
HIGHLIGHT = BOLD + ACCENT

_saved = None  # (fd, termios attrs) while a keypress listener has the tty in raw mode


def open_tty(tty_path: str = "/dev/tty"):
    """A writable handle on the terminal to draw in, or None.

    The daemon passes the client's tty path so output lands in the user's
    terminal, not the daemon's detached one.
    """
    try:
        return open(tty_path, "w")
    except OSError:
        return None


def term_width(out) -> int:
    try:
        cols = os.get_terminal_size(out.fileno()).columns
    except (OSError, ValueError):
        cols = shutil.get_terminal_size((100, 24)).columns
    return cols or 100  # some terminals report 0 columns


def clear_line(out) -> None:
    out.write("\r\033[K" + SHOW_CURSOR)
    out.flush()


def restore() -> None:
    """Leave raw mode if a keypress listener put the terminal there."""
    global _saved
    if _saved is not None:
        fd, attrs = _saved
        try:
            termios.tcsetattr(fd, termios.TCSADRAIN, attrs)
        except (termios.error, OSError):
            pass
        _saved = None


def on_keypress(tty_path: str, callback, stop: threading.Event) -> None:
    """Background thread: the first keypress on `tty_path` calls `callback`."""

    def listen():
        global _saved
        fd = None
        try:
            fd = os.open(tty_path, os.O_RDONLY)
            _saved = (fd, termios.tcgetattr(fd))
            tty.setraw(fd)
            while not stop.is_set():
                if select.select([fd], [], [], 0.1)[0]:
                    os.read(fd, 1)
                    callback()
                    break
        except (OSError, termios.error):
            pass
        finally:
            restore()
            if fd is not None:
                try:
                    os.close(fd)
                except OSError:
                    pass

    threading.Thread(target=listen, daemon=True).start()


def resolve_tty() -> str:
    """Best-effort: a stable path to the user's controlling terminal.

    Hooks are launched with stdin/stdout/stderr as pipes, so `ttyname(fd)`
    on those fds raises. We fall back to opening /dev/tty (which always
    refers to the *calling* process's controlling terminal) and ttyname
    that fd — that gives a stable identifier like `/dev/ttys001`.
    """
    for fd in (2, 1, 0):
        try:
            return os.ttyname(fd)
        except OSError:
            continue
    # Claude Code runs hooks without a controlling terminal, so /dev/tty
    # fails there. Walk up to the Claude Code process and use its terminal.
    tty_path = ancestor_tty()
    if tty_path:
        return tty_path
    fd = None
    try:
        fd = os.open("/dev/tty", os.O_RDONLY)
        return os.ttyname(fd)
    except OSError:
        return "/dev/tty"
    finally:
        if fd is not None:
            try:
                os.close(fd)
            except OSError:
                pass


def ancestor_tty() -> str | None:
    """Linux: the terminal of $CLAUDE_PID, or of the nearest ancestor that has one."""
    pids = []
    if os.environ.get("CLAUDE_PID", "").isdigit():
        pids.append(int(os.environ["CLAUDE_PID"]))
    pid = os.getppid()
    for _ in range(12):
        if pid <= 1:
            break
        pids.append(pid)
        try:
            with open(f"/proc/{pid}/stat") as f:
                pid = int(f.read().rsplit(")", 1)[1].split()[1])
        except (OSError, ValueError, IndexError):
            break
    for pid in pids:
        for fd in (0, 1, 2):
            try:
                target = os.readlink(f"/proc/{pid}/fd/{fd}")
            except OSError:
                continue
            if re.match(r"/dev/(pts/\d+|tty\w+)$", target):
                return target
    return None


def wrap_lines(words: list[str], width: int) -> list[tuple[int, int]]:
    """Split words into terminal-width lines as (start, end) index ranges."""
    lines, start, used = [], 0, 0
    for i, word in enumerate(words):
        extra = len(word) + (1 if i > start else 0)
        if i > start and used + extra > width:
            lines.append((start, i))
            start, used = i, len(word)
        else:
            used += extra
    if start < len(words):
        lines.append((start, len(words)))
    return lines


def render_line(words: list[str], idx: int, width: int, mode: str = "word") -> str:
    """The line holding word `idx`: whole line lit ("line") or just the word ("word")."""
    for start, end in wrap_lines(words, max(10, width - 4)):
        if start <= idx < end:
            break
    else:
        return ""
    if mode == "line":
        return f"{HIGHLIGHT}{' '.join(words[start:end])}{RESET}"
    parts = []
    for i in range(start, end):
        if i == idx:
            parts.append(f"{HIGHLIGHT}{UNDERLINE}{words[i]}{RESET}")
        elif i < idx:
            parts.append(words[i])
        else:
            parts.append(f"{DIM}{words[i]}{RESET}")
    return " ".join(parts)
