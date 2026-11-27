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
LEGACY_PLAY_PATH = os.path.join(COMMANDS_DIR, "play.md")  # older installs had a /play
TRANSCRIPTS_DIR = os.path.expanduser("~/.claude/projects")
SLASH_COMMANDS = ("aloud", "play")  # "play" only appears in older transcripts

ALOUD_TEMPLATE = """---
description: "Read-aloud: no argument toggles auto-read; play, pause, finish, on, off, status, provider [name], voice [name or language], speed <x>, highlight on|off|word|line, pronounce <term> <spoken>"
argument-hint: "[play|pause|finish|on|off|status|provider|voice|speed|highlight|pronounce]"
allowed-tools: "Bash({invoker} slash:*)"
---

## Read-aloud result

!`{invoker} slash $ARGUMENTS`

Reply with only the result above, exactly as written, in English. Add nothing
else and run no commands. If it is an error, add one short English sentence on
how to fix it.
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
    """Add the Stop and UserPromptSubmit hooks and write the /aloud command.

    Returns the slash command file written. Raises SettingsError, leaving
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
    with open(ALOUD_COMMAND_PATH, "w") as f:
        f.write(ALOUD_TEMPLATE.format(invoker=invoker))
    _remove_legacy_play()
    return [ALOUD_COMMAND_PATH]


def _remove_legacy_play() -> list[str]:
    """Delete the /play command older versions wrote, but only if it is ours."""
    try:
        with open(LEGACY_PLAY_PATH) as f:
            ours = is_our_hook(f.read())
    except OSError:
        return []
    if ours:
        os.unlink(LEGACY_PLAY_PATH)
        return [LEGACY_PLAY_PATH]
    return []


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
    files = [ALOUD_COMMAND_PATH] if os.path.exists(ALOUD_COMMAND_PATH) else []
    for path in files:
        os.unlink(path)
    return removed, files + _remove_legacy_play()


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


def _assistant_text(entry: dict) -> str:
    message = entry.get("message") or {}
    if message.get("model") == "<synthetic>":
        return ""  # Claude Code's own filler, e.g. "No response requested." after an interrupt
    content = message.get("content") or []
    return "\n".join(b.get("text", "") for b in content
                     if isinstance(b, dict) and b.get("type") == "text")


def _prompt_text(entry: dict) -> str | None:
    """The text of a user prompt entry; None for tool results and meta entries."""
    if entry.get("type") != "user" or entry.get("isMeta"):
        return None
    content = (entry.get("message") or {}).get("content")
    if isinstance(content, list):
        if any(isinstance(b, dict) and b.get("type") == "tool_result" for b in content):
            return None
        content = " ".join(b.get("text", "") for b in content if isinstance(b, dict))
    return content or ""


def _is_our_command(prompt: str) -> bool:
    return any(f"<command-name>/{name}</command-name>" in prompt for name in SLASH_COMMANDS)


def last_assistant_text(data: dict) -> str:
    """The latest assistant message in a Stop-hook payload or its transcript."""
    if data.get("last_assistant_message"):
        return data["last_assistant_message"]
    for entry in _transcript_lines(data.get("transcript_path")):
        if entry.get("type") == "assistant" and _assistant_text(entry):
            return _assistant_text(entry)
    return ""


def _is_tool_activity(entry: dict) -> bool:
    content = (entry.get("message") or {}).get("content")
    return isinstance(content, list) and any(
        isinstance(b, dict) and b.get("type") in ("tool_use", "tool_result") for b in content)


def last_real_response(path: str) -> str:
    """The latest assistant text that answered a real prompt, for /aloud play.

    A reply that came straight after one of our commands only relays its
    result ("finished"), so it is skipped. A command typed while Claude was
    still working lands mid-turn, before the turn's final text with tool
    calls in between; that final text is a real answer and is kept.
    """
    reply, relay_only = "", False
    for entry in _transcript_lines(path):
        if entry.get("type") == "assistant" and not reply:
            reply = _assistant_text(entry)
            relay_only = bool(reply)  # until tool activity shows it's a real turn
            continue
        if _is_tool_activity(entry):
            relay_only = False
            continue
        prompt = _prompt_text(entry)
        if prompt is None:
            continue
        if _is_our_command(prompt):
            if relay_only:
                reply, relay_only = "", False  # that text only answered the command
        elif reply:
            return reply
    return reply


def answered_slash_command(data: dict) -> bool:
    """True when the turn that just ended answered /aloud.

    That reply only relays the command's result ("paused"), so reading it
    would undo a pause or read the same response twice.
    """
    for entry in _transcript_lines(data.get("transcript_path"), last=200):
        prompt = _prompt_text(entry)
        if prompt is not None:
            return _is_our_command(prompt)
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
