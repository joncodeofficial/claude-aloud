"""Commands for the terminal and for /aloud: one implementation each.

Every command takes its arguments and returns the message to print, or
raises UsageError. `claude-aloud <command>` and `/aloud <command>` run the
same functions; /aloud just adds "no argument toggles auto-read".
"""
import argparse
import os
import shutil
import sys

from . import VERSION, audio, claude, config, daemon, engines, speak, terminal, text
from .engines import ProviderError


class UsageError(Exception):
    pass


def _invoker() -> str:
    # Absolute path: hook environments don't always share the shell's PATH.
    exe = shutil.which("claude-aloud")
    if exe and " " not in exe:
        return exe
    return f'"{sys.executable}" -m claude_aloud' if " " in sys.executable \
        else f"{sys.executable} -m claude_aloud"


def _set(key: str, value) -> dict:
    cfg = config.load()
    cfg[key] = value
    config.save(cfg)
    return cfg


# ── commands ──

def cmd_setup(args) -> str:
    cfg = config.load()
    config.save(cfg)
    try:
        written = claude.install(_invoker())
    except claude.SettingsError as e:
        raise UsageError(f"could not read Claude Code settings: {e}. Nothing was changed; "
                         "fix the JSON (or move the file aside) and re-run.")
    provider = config.provider(cfg)
    return (f"✓ claude-aloud {VERSION} installed\n"
            f"  hooks:    Stop (read aloud) + UserPromptSubmit (pause on new prompt)\n"
            f"  commands: {', '.join(written)}\n"
            f"  config:   {config.CONFIG_PATH}\n"
            f"  engine:   {provider} · {config.current_voice(cfg, provider)}\n"
            "Restart Claude Code, then try /aloud status. "
            "Test now with: claude-aloud 'This is a test.'")


def cmd_uninstall(args) -> str:
    try:
        removed, files = claude.uninstall()
    except claude.SettingsError as e:
        raise UsageError(f"could not read Claude Code settings: {e}. Nothing was changed.")
    if daemon.alive():
        daemon.send({"op": "shutdown"}, timeout=1.0)
    return (f"✓ removed {removed} hook(s)" + (f" and {', '.join(files)}" if files else "")
            + f"\n  config kept at {config.CONFIG_PATH}")


def cmd_auto(args) -> str:
    """auto [on|off]: no argument toggles."""
    arg = (args or [""])[0].lower()
    if arg not in ("", "on", "off"):
        raise UsageError("usage: claude-aloud auto [on|off]")
    enabled = (not config.load().get("enabled", True)) if not arg else arg == "on"
    _set("enabled", enabled)
    return f"auto-read is now {'ON' if enabled else 'OFF'}"


def cmd_play(args) -> str:
    """Read this session's latest response, even when auto-read is off
    (/aloud play). If that response is the one paused, continue it instead."""
    path = claude.session_transcript(os.environ.get("CLAUDE_CODE_SESSION_ID"))
    if not path:
        raise UsageError("no transcript found for this session; run /aloud play inside Claude Code")
    spoken = text.truncate(text.clean_for_speech(claude.last_real_response(path)))
    if not spoken.strip():
        return "nothing to read: no previous response in this session"
    if daemon.alive() and (daemon.send({"op": "resume", "text": spoken}, timeout=1.5)
                           or {}).get("resumed"):
        return "resumed"
    resp = daemon.speak_text(spoken, tty_path=terminal.resolve_tty())
    if resp is None:
        speak.speak(spoken, render=False)
    elif resp.get("provider") == "edge" and not resp.get("cached"):
        return "fetching the audio from Edge, playback starts in a few seconds"
    return "reading the latest response aloud"


def cmd_finish(args) -> str:
    """End the reading (unlike pause, it can't be resumed)."""
    if not daemon.alive():
        return "nothing is playing"
    daemon.send({"op": "stop"}, timeout=1.0)
    return "finished"


def cmd_pause(args) -> str:
    """Pause the reading; /aloud play continues it."""
    if not daemon.alive():
        return "nothing is playing"
    resp = daemon.send({"op": "pause"}, timeout=1.5) or {}
    return resp.get("error") or ("already paused" if resp.get("already") else "paused")


def cmd_status(args) -> str:
    cfg = config.load()
    provider = config.provider(cfg)
    pid = (daemon.send({"op": "status"}, timeout=1.0) or {}).get("pid") if daemon.alive() else None
    setup_hint = "not installed — run claude-aloud setup"
    return "\n".join([
        f"claude-aloud {VERSION}",
        f"  auto-read  {'ON' if cfg.get('enabled', True) else 'OFF'}",
        f"  engine     {provider} — {engines.ENGINES[provider].blurb}",
        f"  language   {config.LANGUAGES[config.language(cfg)]}",
        f"  voice      {config.current_voice(cfg, provider)}",
        f"  speed      {cfg.get('speed', 1.0)}x",
        f"  highlight  {cfg.get('highlight', 'word')}",
        f"  daemon     {f'running (pid {pid})' if pid else 'not running (starts on first speak)'}",
        f"  hook       {'installed' if claude.hook_installed() else setup_hint}",
        f"  /aloud     {'installed' if os.path.exists(claude.ALOUD_COMMAND_PATH) else setup_hint}",
    ])


def cmd_provider(args) -> str:
    cfg = config.load()
    if not args:
        current = config.provider(cfg)
        return "\n".join(f"{'▸' if name == current else ' '} {name:8s} {e.blurb}"
                         for name, e in engines.ENGINES.items())
    name = engines.resolve(args[0])
    _set("provider", name)
    return f"engine → {name} (voice: {config.current_voice(cfg, name)})"


def cmd_voice(args) -> str:
    """voice: list voices; voice <name>: pick one; voice <language>: switch language.

    A voice of another language (es-MX-..., en-US-...) switches the language
    too, so numbers and the fallback engines follow it.
    """
    cfg = config.load()
    provider = config.provider(cfg)
    lang = config.language(cfg)
    if not args:
        current = config.current_voice(cfg, provider)
        rows = [f"{'▸' if vid.lower() == current.lower() else ' '} {vid:20s} {desc}"
                for vid, desc in engines.ENGINES[provider].voices(lang).items()]
        return "\n".join(rows + [f"language: {lang} · other languages: " + ", ".join(
            code for code in config.LANGUAGES if code != lang)])
    choice = args[0]
    new_lang = choice.lower() if choice.lower() in config.LANGUAGES else \
        engines.ENGINES[provider].language_of(choice)
    if new_lang and new_lang != lang:
        cfg["language"] = new_lang
        cfg["voices"] = {}  # the other engines take the new language's default voice
    if choice.lower() not in config.LANGUAGES:
        cfg.setdefault("voices", {})[provider] = choice
    config.save(cfg)
    voice = config.current_voice(cfg, provider)
    if new_lang and new_lang != lang:
        return f"language → {config.LANGUAGES[new_lang]} ({provider} voice: {voice})"
    return f"{provider} voice → {voice}"


def cmd_speed(args) -> str:
    if not args:
        return f"speed: {config.load().get('speed', 1.0)}x"
    try:
        value = float(args[0].rstrip("x×"))
    except ValueError:
        value = 0.0
    if not 0.25 <= value <= 4.0:
        raise UsageError("speed must be a number between 0.25 and 4.0")
    _set("speed", value)
    return f"speed → {value}x"


def cmd_highlight(args) -> str:
    """highlight on|off|word|line: how the text being read is highlighted, in
    Claude Code (the highlight mod) and in a terminal run. `on` means word."""
    if not args:
        return f"highlight: {config.load().get('highlight', 'word')} (on | off | word | line)"
    mode = {"on": "word"}.get(args[0].lower(), args[0].lower())
    if mode not in config.HIGHLIGHT_MODES:
        raise UsageError("usage: claude-aloud highlight on|off|word|line")
    _set("highlight", mode)
    return "highlight → off" if mode == "off" else f"highlight → on ({mode})"


def cmd_pronounce(args) -> str:
    """pronounce <term> <spoken form> adds a rule; pronounce <term> removes it."""
    cfg = config.load()
    table = cfg.setdefault("pronunciations", {})
    if len(args) >= 2:
        table[args[0]] = " ".join(args[1:])
        config.save(cfg)
        return f"'{args[0]}' will be spoken as '{table[args[0]]}'"
    if len(args) == 1 and args[0] in table:
        del table[args[0]]
        config.save(cfg)
        return f"removed pronunciation for '{args[0]}'"
    raise UsageError(f"{len(table)} custom pronunciations. "
                     "usage: pronounce <term> <spoken form> | pronounce <term> to remove")


def cmd_doctor(args) -> str:
    cfg = config.load()
    provider = config.provider(cfg)
    rows = [(f"python {sys.version.split()[0]}", sys.version_info >= (3, 11), ""),
            ("numpy + sounddevice", audio.np is not None and audio.sd is not None,
             "pip install sounddevice numpy")]
    rows += engines.ENGINES[provider].checks()
    if audio.sd is not None:
        try:
            has_output = audio.sd.query_devices(kind="output") is not None
        except Exception:
            has_output = False
        rows.append(("audio output device", has_output, "no output device found"))
    lines = [f"{'✓' if ok else '✗'} {label}" + (f"  ({hint})" if hint and not ok else "")
             for label, ok, hint in rows]
    # The plugin reads, pauses and answers /aloud itself; setup's hooks are the
    # alternative for people without it, so their absence is no fault.
    lines.append("✓ Claude Code hooks (setup)" if claude.hook_installed() else
                 "· Claude Code hooks (setup): not installed — fine with the aloud plugin")
    lines.append(f"{'✓' if daemon.alive() else '·'} daemon "
                 + ("running" if daemon.alive() else "not running — fine, starts on first speak"))
    lines.append(f"config: {config.CONFIG_PATH}")
    return "\n".join(lines)


def cmd_on_prompt(args) -> str:
    """UserPromptSubmit hook: pause speech when the user sends a new prompt.

    A cold daemon is spawned without waiting, so the model loads while
    Claude works on the reply instead of after it.
    """
    prompt = (claude.read_hook_json().get("prompt") or "").lstrip()
    if prompt.startswith("/aloud"):
        return ""  # /aloud controls playback itself; don't pause under it
    if daemon.alive():
        daemon.send({"op": "prompt"}, timeout=1.0)
    elif config.load().get("enabled", True):
        daemon.spawn()
    return ""


def cmd_watch(args) -> str:
    """Stream what is being read as JSON lines, for the highlight mod.

    One line per change: {"id", "index", "state", "count", "mode"}, plus
    "words" when a reading starts or its word list grows; "mode" is the
    highlight setting. Runs until the pipe closes.
    """
    import json
    import time

    last, last_words = None, None
    try:
        while True:
            now = daemon.send({"op": "progress"}, timeout=1.0) if daemon.alive() else None
            now = now or {"id": None, "index": -1, "state": "idle", "count": 0}
            now["mode"] = config.reload().get("highlight", "word")
            if now.get("id") is not None and (now["id"], now.get("count")) != last_words:
                now = daemon.send({"op": "progress", "words": True}, timeout=1.0) or now
                last_words = (now.get("id"), now.get("count"))
            if now != last:
                print(json.dumps(now, ensure_ascii=False), flush=True)
                last = {k: v for k, v in now.items() if k != "words"}
                now = last
            time.sleep(0.1 if now.get("state") == "playing" else 0.5)
    except (BrokenPipeError, KeyboardInterrupt):
        return ""


def cmd_daemon(args) -> str:
    daemon.serve()
    return ""


def cmd_slash(args) -> str:
    """/aloud [command]: no argument toggles auto-read; on/off set it."""
    if not args or args[0].lower() in ("on", "off"):
        return cmd_auto(args)
    name = args[0].lower()
    if name not in SLASH:
        raise UsageError("usage: /aloud [on|off|" + "|".join(sorted(SLASH)) + "]")
    return COMMANDS[name](args[1:])


COMMANDS = {
    "setup": cmd_setup,
    "uninstall": cmd_uninstall,
    "auto": cmd_auto,
    "play": cmd_play,
    "finish": cmd_finish,
    "pause": cmd_pause,
    "status": cmd_status,
    "provider": cmd_provider,
    "voice": cmd_voice,
    "speed": cmd_speed,
    "highlight": cmd_highlight,
    "pronounce": cmd_pronounce,
    "doctor": cmd_doctor,
    # Internal: run by the hooks and the slash commands.
    "on-prompt": cmd_on_prompt,
    "daemon": cmd_daemon,
    "watch": cmd_watch,
    "slash": cmd_slash,
}
HIDDEN = {"on-prompt", "daemon", "slash", "watch"}
SLASH = {"auto", "play", "finish", "pause", "status", "provider", "voice", "speed",
         "highlight", "pronounce"}


def _run(command, args) -> int:
    try:
        message = command(args)
    except (UsageError, ProviderError) as e:
        print(f"error: {e}")
        return 1
    if message:
        print(message)
    return 0


def _speak_from_cli(argv: list[str]) -> int:
    """`claude-aloud "text"` or the Stop hook (response JSON on stdin)."""
    parser = argparse.ArgumentParser(
        prog="claude-aloud", description="Spanish text-to-speech for Claude Code",
        usage="claude-aloud <command> | claude-aloud [options] [text]   commands: "
              + ", ".join(c for c in COMMANDS if c not in HIDDEN))
    parser.add_argument("text", nargs="*", help="text to speak")
    parser.add_argument("--provider", "-p", help="engine for this run")
    parser.add_argument("--voice", "-v", help="voice for this run")
    parser.add_argument("--no-daemon", action="store_true", help="speak in this process")
    parser.add_argument("--version", action="version", version=f"claude-aloud {VERSION}")
    args = parser.parse_args(argv)
    provider = engines.resolve(args.provider) if args.provider else None

    if args.text:
        spoken = text.clean_for_speech(" ".join(args.text))
    elif sys.stdin.isatty():
        parser.print_help()
        return 0
    else:  # Stop hook
        if not config.load().get("enabled", True):
            return 0
        spoken = claude.stop_hook_text(sys.stdin.read().strip())
    if not spoken:
        return 0

    tty_path = terminal.resolve_tty()
    # Highlight only on a terminal this process owns. The Stop hook never
    # draws: it would write over Claude Code's own screen.
    render = bool(args.text) and any(os.isatty(fd) for fd in (0, 1, 2)) \
        and config.load().get("highlight") != "off"
    if not args.no_daemon and daemon.speak_text(spoken, provider, args.voice, tty_path, render):
        return 0
    speak.install_signal_handlers()
    try:
        result = speak.speak(spoken, provider, args.voice, tty_path, render)
    except Exception as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    return 1 if "error" in result and args.text else 0


def main(argv: list[str] | None = None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] in COMMANDS:
        sys.exit(_run(COMMANDS[argv[0]], argv[1:]))
    sys.exit(_speak_from_cli(argv))
