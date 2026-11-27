"""Claude Code integration: hooks, slash commands, settings and transcripts."""
import glob
import json
import os
import re
import sys

from . import text

SETTINGS_PATH = os.path.expanduser("~/.claude/settings.json")
COMMANDS_DIR = os.path.expanduser("~/.claude/commands")
ALOUD_COMMAND_PATH = os.path.join(COMMANDS_DIR, "aloud.md")
PLAY_COMMAND_PATH = os.path.join(COMMANDS_DIR, "play.md")
TRANSCRIPTS_DIR = os.path.expanduser("~/.claude/projects")
SLASH_COMMANDS = ("aloud", "play")

ALOUD_TEMPLATE = """---
description: "Read-aloud control: no argument toggles auto-read; on, off, stop, pause, status, provider [name], voice [name], speed <x>, highlight word|line, pronounce <term> <spoken>"
allowed-tools: "Bash({invoker} slash:*)"
---

## Read-aloud result

!`{invoker} slash $ARGUMENTS`

Relay the result above to the user in one short line. It already reflects the
outcome. Do not run any other commands. If it shows an error, briefly say how
to fix it.
"""

PLAY_TEMPLATE = """---
description: "Read Claude's latest response aloud, even when auto-read is off"
allowed-tools: "Bash({invoker} play:*)"
---

## Read-aloud result

!`{invoker} play`

Relay the result above to the user in one short line. Do not run any other
commands. If it shows an error, briefly say how to fix it.
"""


# ── settings.json ──

class SettingsError(Exception):
    """~/.claude/settings.json exists but cannot be read or parsed."""


def load_settings() -> dict:
    """Claude Code's settings, or {} when the file doesn't exist yet.

    An unparseable file raises instead of returning {}: setup and uninstall
    write the result back, and writing {} over a hand-edited settings.json
    would destroy every other setting in it.
    """
    if not os.path.exists(SETTINGS_PATH):
        return {}
    try:
        with open(SETTINGS_PATH) as f:
            settings = json.load(f)
    except (json.JSONDecodeError, OSError) as e:
        raise SettingsError(f"{SETTINGS_PATH}: {e}") from e
    if not isinstance(settings, dict):
        raise SettingsError(f"{SETTINGS_PATH}: expected a JSON object at the top level")
    return settings


def save_settings(settings: dict) -> None:
    # Atomic replace so an interrupted write can't leave a truncated file.
    os.makedirs(os.path.dirname(SETTINGS_PATH), exist_ok=True)
    tmp = SETTINGS_PATH + ".claude-aloud.tmp"
    with open(tmp, "w") as f:
        json.dump(settings, f, indent=2)
        f.write("\n")
    os.replace(tmp, SETTINGS_PATH)


def is_our_hook(entry: dict) -> bool:
    s = str(entry)
    return "claude-aloud" in s or "claude_aloud" in s


def hook_installed() -> bool:
    try:
        stop_hooks = load_settings().get("hooks", {}).get("Stop", [])
    except SettingsError:
        return False  # read-only check: an unreadable file reads as "not installed"
    return any(is_our_hook(h) for h in stop_hooks)


def _hook(command: str, timeout: int) -> dict:
    return {"matcher": "", "hooks": [{"type": "command", "command": command,
                                      "timeout": timeout, "async": True}]}


def install(invoker: str) -> list[str]:
    """Add the Stop and UserPromptSubmit hooks and write /aloud and /play.

    Returns the slash command files written. Raises SettingsError, leaving
    everything untouched, if settings.json can't be parsed.
    """
    settings = load_settings()
    hooks = settings.get("hooks", {})
    for event, entry in (("Stop", _hook(invoker, 120)),
                         ("UserPromptSubmit", _hook(f"{invoker} on-prompt", 5))):
        hooks[event] = [h for h in hooks.get(event, []) if not is_our_hook(h)] + [entry]
    settings["hooks"] = hooks
    save_settings(settings)
    os.makedirs(COMMANDS_DIR, exist_ok=True)
    for path, template in ((ALOUD_COMMAND_PATH, ALOUD_TEMPLATE), (PLAY_COMMAND_PATH, PLAY_TEMPLATE)):
        with open(path, "w") as f:
            f.write(template.format(invoker=invoker))
    return [ALOUD_COMMAND_PATH, PLAY_COMMAND_PATH]


def uninstall() -> tuple[int, list[str]]:
    """Remove our hooks and slash commands; returns (hooks removed, files removed)."""
    settings = load_settings()
    hooks = settings.get("hooks", {})
    removed = 0
    for event in list(hooks):
        kept = [h for h in hooks[event] if not is_our_hook(h)]
        removed += len(hooks[event]) - len(kept)
        if kept:
            hooks[event] = kept
        else:
            del hooks[event]
    settings["hooks"] = hooks
    save_settings(settings)
    files = [p for p in (ALOUD_COMMAND_PATH, PLAY_COMMAND_PATH) if os.path.exists(p)]
    for path in files:
        os.unlink(path)
    return removed, files


# ── hook input and transcripts ──

def read_hook_json() -> dict:
    """Parse hook stdin JSON; {} when run by hand from a terminal."""
    try:
        if sys.stdin is None or sys.stdin.isatty():
            return {}
        data = json.loads(sys.stdin.read() or "{}")
        return data if isinstance(data, dict) else {}
    except (json.JSONDecodeError, OSError, ValueError):
        return {}


def _transcript_lines(path: str | None, last: int | None = None) -> list[dict]:
    """Parsed JSONL entries of a session transcript, newest first."""
    if not path or not os.path.exists(path):
        return []
    try:
        with open(path) as f:
            lines = f.readlines()
    except OSError:
        return []
    entries = []
    for line in reversed(lines[-last:] if last else lines):
        try:
            entries.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return entries


def last_assistant_text(data: dict) -> str:
    """The latest assistant message in a Stop-hook payload or its transcript."""
    if data.get("last_assistant_message"):
        return data["last_assistant_message"]
    for entry in _transcript_lines(data.get("transcript_path")):
        if entry.get("type") != "assistant":
            continue
        content = (entry.get("message") or {}).get("content") or []
        texts = [b.get("text", "") for b in content
                 if isinstance(b, dict) and b.get("type") == "text"]
        if texts:
            return "\n".join(texts)
    return ""


def answered_slash_command(data: dict) -> bool:
    """True when the turn that just ended answered /aloud or /play.

    That reply only relays the command's result ("paused"), so reading it
    would undo a pause or read the same response twice.
    """
    for entry in _transcript_lines(data.get("transcript_path"), last=200):
        if entry.get("type") != "user" or entry.get("isMeta"):
            continue
        content = (entry.get("message") or {}).get("content")
        if isinstance(content, list):
            if any(isinstance(b, dict) and b.get("type") == "tool_result" for b in content):
                continue
            content = " ".join(b.get("text", "") for b in content if isinstance(b, dict))
        return any(f"<command-name>/{name}</command-name>" in (content or "")
                   for name in SLASH_COMMANDS)
    return False


def stop_hook_text(raw: str) -> str | None:
    """What the Stop hook should read aloud, or None to stay quiet."""
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        data = None
    if not isinstance(data, dict):
        reply = raw
    elif answered_slash_command(data):
        return None
    else:
        reply = last_assistant_text(data)
    if not reply or text.is_mostly_code(reply):
        return None
    spoken = text.clean_for_speech(reply)
    return text.truncate(spoken) if len(spoken) >= text.MIN_CHARS else None


def session_transcript(session_id: str | None) -> str | None:
    """Locate the JSONL transcript Claude Code keeps for a session."""
    if not session_id or not re.fullmatch(r"[A-Za-z0-9_-]+", session_id):
        return None
    matches = glob.glob(os.path.join(TRANSCRIPTS_DIR, "*", f"{session_id}.jsonl"))
    return max(matches, key=os.path.getmtime) if matches else None
