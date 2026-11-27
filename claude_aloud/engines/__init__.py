"""Engine registry: adding an engine means one module plus one line here."""
from .base import Engine, ProviderError
from .edge import EdgeEngine
from .kokoro import KokoroEngine
from .pocket import PocketEngine
from .system import SystemEngine

ENGINES: dict[str, Engine] = {e.name: e for e in (
    PocketEngine(), KokoroEngine(), SystemEngine(), EdgeEngine())}

ALIASES = {"say": "system", "os": "system", "kyutai": "pocket", "microsoft": "edge"}

__all__ = ["ENGINES", "Engine", "ProviderError", "get", "resolve"]


def resolve(name: str) -> str:
    name = ALIASES.get(name.lower().strip(), name.lower().strip())
    if name not in ENGINES:
        raise ProviderError(f"unknown provider '{name}'. Available: {', '.join(ENGINES)}")
    return name


def get(name: str) -> Engine:
    return ENGINES[resolve(name)]
