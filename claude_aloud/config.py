"""The user's settings in ~/.config/claude-aloud/config.json."""
import json
import os

from .engines import ENGINES

CONFIG_PATH = os.path.expanduser("~/.config/claude-aloud/config.json")
HIGHLIGHT_MODES = ("word", "line", "off")
# Languages every engine can speak (Pocket TTS ships a model for each).
LANGUAGES = {"es": "Español", "en": "English", "fr": "Français", "de": "Deutsch",
             "it": "Italiano", "pt": "Português", "nl": "Nederlands"}
DEFAULT_LANGUAGE = "es"
# Default engine first; if one can't speak (offline, missing package), the next one does.
FALLBACK_ORDER = ("edge", "pocket", "system")
DEFAULT_PROVIDER = FALLBACK_ORDER[0]

_cache: dict | None = None


def default_config() -> dict:
    return {
        "enabled": True,  # auto-read each response
        "provider": DEFAULT_PROVIDER,
        "language": DEFAULT_LANGUAGE,
        "voices": {},  # engine -> chosen voice; unset means the language's default
        "speed": 1.0,
        "highlight": "word",  # while speaking, in Claude Code (the mod) and the terminal: word, line or off
        # term -> spoken form, merged over the built-in pronunciation table.
        "pronunciations": {},
    }


def load() -> dict:
    global _cache
    if _cache is not None:
        return _cache
    cfg = default_config()
    try:
        with open(CONFIG_PATH) as f:
            user = json.load(f)
        for k, v in user.items():
            if isinstance(v, dict) and isinstance(cfg.get(k), dict):
                cfg[k].update(v)
            else:
                cfg[k] = v
    except (FileNotFoundError, json.JSONDecodeError, OSError, AttributeError):
        pass
    _cache = cfg
    return cfg


def reload() -> dict:
    """Fresh read: the daemon picks up edits made after it started."""
    global _cache
    _cache = None
    return load()


def save(cfg: dict) -> None:
    global _cache
    os.makedirs(os.path.dirname(CONFIG_PATH), exist_ok=True)
    with open(CONFIG_PATH, "w") as f:
        json.dump(cfg, f, indent=2)
    _cache = cfg


def provider(cfg: dict) -> str:
    """The configured engine, falling back to the default if it's gone."""
    name = cfg.get("provider")
    return name if name in ENGINES else DEFAULT_PROVIDER


def fallback_chain(name: str) -> list[str]:
    """`name`, then the engines after it in FALLBACK_ORDER."""
    if name not in FALLBACK_ORDER:
        return [name]
    return list(FALLBACK_ORDER[FALLBACK_ORDER.index(name):])


def language(cfg: dict) -> str:
    lang = cfg.get("language")
    return lang if lang in LANGUAGES else DEFAULT_LANGUAGE


def current_voice(cfg: dict, provider: str) -> str:
    return (cfg.get("voices") or {}).get(provider) or ENGINES[provider].default_voice(language(cfg))
