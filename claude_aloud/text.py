"""Turn a Claude response into speakable text, and time its words."""
import re

MIN_CHARS = 30      # shorter responses aren't worth reading aloud
MAX_CHARS = 8000    # longer ones are cut at a word boundary

# Developer terms the TTS engines mispronounce.
PRONOUNCE = {
    "CLI": "C L I",
    "API": "A P I",
    "GPU": "G P U",
    "CPU": "C P U",
    "TUI": "T U I",
    "MCP": "M C P",
    "LLM": "L L M",
    "TTS": "T T S",
    "STT": "S T T",
    "SSH": "S S H",
    "SQL": "sequel",
    "YAML": "yaml",
    "JSON": "jason",
    "PyPI": "pie pee eye",
    "npm": "N P M",
    "vs.": "versus",
    "kwargs": "keyword args",
    "stdout": "standard out",
    "stderr": "standard error",
    "stdin": "standard in",
    "async": "a-sink",
    "sudo": "sue-doo",
    "nginx": "engine-x",
    "kubectl": "kube-control",
    "wget": "w-get",
}


def is_mostly_code(text: str) -> bool:
    code_blocks = re.findall(r"```[\s\S]*?```", text)
    code_chars = sum(len(b) for b in code_blocks)
    return len(text) > 0 and (code_chars / len(text)) > 0.5


def _speak_inline_code(m: re.Match) -> str:
    # Short inline code is usually a name worth saying (a command, flag, path
    # or file; fix_pronunciation voices the syntax). Long spans are dropped.
    code = m.group(1).strip()
    return code if 0 < len(code) <= 60 else ""


def _speak_table_row(m: re.Match) -> str:
    cells = [c.strip() for c in m.group(1).split("|")]
    return ", ".join(c for c in cells if c) + "."


def clean_for_speech(text: str) -> str:
    text = re.sub(r"```[\s\S]*?```", "", text)
    text = re.sub(r"`([^`\n]+)`", _speak_inline_code, text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"https?://\S+", "", text)
    # Tables: drop the |---| rule, read each row as a comma-separated phrase.
    text = re.sub(r"^[ \t]*\|?([ \t]*:?-{2,}:?[ \t]*\|)+[ \t]*(:?-{2,}:?)?[ \t]*(\n|\Z)", "",
                  text, flags=re.MULTILINE)
    text = re.sub(r"^[ \t]*\|(.*)\|[ \t]*$", _speak_table_row, text, flags=re.MULTILINE)
    # Emphasis underscores disappear; snake_case is kept for the lexicon
    # (x86_64, io_uring) and split into words in fix_pronunciation.
    text = re.sub(r"(?<!\w)_+|_+(?!\w)", "", text)
    text = re.sub(r"^[ \t]*#+[ \t]*", "", text, flags=re.MULTILINE)  # headings, not C#
    text = re.sub(r"^[ \t]*>[ \t]?", "", text, flags=re.MULTILINE)   # quotes, not -> or =>
    text = re.sub(r"[*|]", "", text)
    text = re.sub(r"^\s*\d+\.\s+", "", text, flags=re.MULTILINE)
    text = re.sub(r"^\s*[-•]\s+", "", text, flags=re.MULTILINE)
    text = re.sub(r"\n{2,}", ". ", text)
    text = re.sub(r"\n", " ", text)
    text = re.sub(r"(?<!\S)-{2,}(?!\S)", " ", text)  # "--" as a dash, not --flags
    text = re.sub(r"\s{2,}", " ", text)
    return text.strip()


# Spoken forms for file extensions and domains after a dot ("main.rs" -> "main dot R S").
EXTENSIONS = {
    "py": "pie", "pyi": "pie I", "pyc": "pie C", "ipynb": "I pie N B", "js": "J S", "mjs": "M J S",
    "cjs": "C J S", "ts": "T S", "tsx": "T S X", "jsx": "J S X", "mts": "M T S", "d": "D",
    "rs": "R S", "go": "go", "c": "C", "h": "H", "cc": "C C", "cpp": "C P P", "hpp": "H P P",
    "cs": "C S", "csproj": "C S proj", "java": "java", "kt": "K T", "kts": "K T S", "rb": "R B",
    "php": "P H P", "swift": "swift", "lua": "lua", "zig": "zig", "ex": "E X", "exs": "E X S",
    "sh": "S H", "bash": "bash", "zsh": "Z S H", "fish": "fish", "ps1": "P S one",
    "json": "jason", "jsonl": "jason L", "yaml": "yaml", "yml": "yaml", "toml": "tommel",
    "ini": "ini", "cfg": "config", "conf": "conf", "env": "env", "lock": "lock", "xml": "X M L",
    "md": "M D", "mdx": "M D X", "txt": "text", "rst": "R S T", "csv": "C S V", "tsv": "T S V",
    "log": "log", "sql": "sequel", "db": "D B", "sqlite": "S Q lite", "html": "H T M L",
    "htm": "H T M", "css": "C S S", "scss": "S C S S", "svg": "S V G", "png": "P N G",
    "jpg": "jay peg", "jpeg": "jay peg", "gif": "gif", "webp": "web P", "ico": "icon", "pdf": "P D F",
    "wav": "wave", "mp3": "M P three", "mp4": "M P four", "zip": "zip", "tar": "tar", "gz": "G Z",
    "tgz": "T G Z", "xz": "X Z", "zst": "Z S T", "deb": "deb", "rpm": "R P M", "so": "S O",
    "dll": "D L L", "exe": "exe", "wasm": "wazzum", "service": "service", "timer": "timer",
    "socket": "socket", "desktop": "desktop", "patch": "patch", "diff": "diff", "pem": "pem",
    "key": "key", "crt": "C R T", "pub": "pub", "nix": "nix", "tf": "T F", "proto": "proto",
    "gradle": "gradle", "vue": "view", "svelte": "svelte", "astro": "astro",
    "com": "com", "org": "org", "net": "net", "io": "I O", "dev": "dev", "ai": "A I",
    "app": "app",
}

SPOKEN_SYMBOLS = [
    (r"(?<!\w)e\.g\.", "for example"), (r"(?<!\w)i\.e\.", "that is"),
    (r"\s&&\s", " and "), (r"\s->\s", " to "), (r"\s=>\s", " arrow "),
    (r"\s!==?\s", " not equal "), (r"\s===?\s", " equals "), (r"\s<=\s", " less or equal "),
    (r"\s>=\s", " greater or equal "), (r"(?<!\w)#(\d+)", r"number \1"),
    (r"(?<![\w$])\$\{?([A-Za-z_]\w*)\}?", r"dollar \1"), (r"(?<![\w.])@(?=[A-Za-z])", "at "),
    (r"(?<=[\w\x00])::(?=[\w\x00])", " "),
    (r"(?<=[\w\x00)\]])\?\.(?=[\w\x00])", " optional "), (r"\s\?\?\s", " or "),
]

_lexicon_cache: tuple = (None, None)


def _lexicon_regex(table: dict):
    global _lexicon_cache
    key = hash(frozenset(table.items()))
    if _lexicon_cache[0] != key:
        pattern = "|".join(re.escape(t) for t in sorted(table, key=len, reverse=True))
        _lexicon_cache = (key, re.compile(rf"(?<!\w)(?:{pattern})(?!\w)", re.IGNORECASE))
    return _lexicon_cache[1]


def _speak_flag(m: re.Match) -> str:
    dashes, name, eq = m.group(1), m.group(2), m.group(3)
    if dashes == "-" and len(name) <= 3 and "\x00" not in name:
        name = " ".join(name.upper())  # -rf -> R F
    spoken = ("dash dash " if dashes == "--" else "dash ") + name.replace("-", " ")
    return spoken + (" equals " if eq else "")


def _speak_path(m: re.Match) -> str:
    token = m.group(0)
    trail = re.search(r"[.,;:!?)]*$", token).group(0)
    token = token[:len(token) - len(trail)]
    if "/" not in token:
        return m.group(0)
    rooted = token.startswith(("/", "~", "./", "../", "@"))
    if not rooted and token.count("/") < 2 and not re.search(r"\.[A-Za-z]", token):
        return m.group(0)  # and/or, I/O, client/server, 24/7
    parts = token.rstrip("/").split("/")
    lead = []
    if parts and parts[0] == "":
        parts = parts[1:]
        lead = ["slash"]
    if len(parts) > 4:
        parts, lead = parts[-3:], []  # long paths: just the tail
    words = {"~": "home", ".": "dot", "..": "dot dot"}
    spoken = [words.get(p, p) for p in parts if p]
    return " ".join(lead + [" slash ".join(spoken)]) + trail


def _speak_dots(text: str) -> str:
    def ext(m):
        spoken = EXTENSIONS.get(m.group(1).lower())
        return f" dot {spoken}" if spoken else m.group(0)
    text = re.sub(r"(?<=[\w\x00])\.([A-Za-z][A-Za-z0-9]{0,6})(?!\w)", ext, text)
    # dotfiles: .env, .gitignore, .config
    return re.sub(r"(?<![\w.\x00])\.([a-z][\w-]*)", r"dot \1", text)


def _split_camel(m: re.Match) -> str:
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z]{2})(?=[A-Z][a-z]{2})", " ", m.group(0))


def fix_pronunciation(text: str, extra: dict | None = None) -> str:
    """Rewrite one sentence the way a developer would say it (spoken text only).

    1. Lexicon terms (PRONOUNCE + user `extra`, longest first; a lowercase
       key also matches its Capitalized form) become placeholders, so later
       rules can't break keys like "Next.js" or "CI/CD" or re-substitute.
    2. Syntax: symbols, --flags, -x flags, /paths and /slash-commands,
       .ext and .dotfiles, snake_case and camelCase.
    3. Lexicon again on words the syntax rules exposed, then placeholders
       are filled in.
    """
    table = {**PRONOUNCE, **(extra or {})}
    regex = _lexicon_regex(table)
    filled: list[str] = []

    def lookup(m: re.Match) -> str:
        term = m.group(0)
        if term in table:
            spoken = table[term]
        elif term[:1].isupper() and term[1:].islower() and term.lower() in table:
            spoken = table[term.lower()]
        else:
            return term
        filled.append(spoken)
        return f"\x00{len(filled) - 1}\x00"

    text = regex.sub(lookup, text)
    text = re.sub(r"(?<![\w-])(--?)((?:[A-Za-z]|\x00\d+\x00)[\w\x00-]*)(=?)", _speak_flag, text)
    text = re.sub(r"(?<!\S)[\w.~@\x00/-]*/[\w.~@\x00/-]*[.,;:!?)]*(?!\S)", _speak_path, text)
    for pattern, spoken in SPOKEN_SYMBOLS:
        text = re.sub(pattern, spoken, text)
    text = _speak_dots(text)
    text = re.sub(r"(?<=[^\W_])_+(?=[^\W_])", " ", text)  # snake_case
    text = re.sub(r"\b[A-Za-z]+(?:[a-z0-9][A-Z]|[A-Z]{2}[a-z]{2})[A-Za-z0-9]*\b", _split_camel, text)
    text = regex.sub(lookup, text)
    text = re.sub(r"\x00(\d+)\x00", lambda m: filled[int(m.group(1))], text)
    return re.sub(r"\s{2,}", " ", text)


def split_sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    return [p.strip() for p in parts if p.strip()]


def estimate_word_timings(words: list[str], duration: float) -> list[tuple[float, float]]:
    total_chars = sum(len(w) for w in words)
    if total_chars == 0:
        return [(0.0, duration)] * len(words)
    timings = []
    cursor = 0.0
    for w in words:
        word_dur = (len(w) / total_chars) * duration
        timings.append((cursor, cursor + word_dur))
        cursor += word_dur
    return timings


def remap_timings(timings: list[tuple[float, float]], n: int) -> list[tuple[float, float]]:
    """Stretch/compress m word timings onto n display words (monotonic)."""
    m = len(timings)
    if m == n or m == 0 or n == 0:
        return timings
    out = []
    for i in range(n):
        a = min(int(i * m / n), m - 1)
        b = min(max(a, int((i + 1) * m / n) - 1), m - 1)
        out.append((timings[a][0], timings[b][1]))
    return out


_DIGITS = r"(?<![\w.,])"  # a number starts at a word boundary, not mid-token
_NUMBER_END = r"(?![\w]|[.,]\d)"


# Words around spelled numbers: (decimal separator, version separator, percent).
NUMBER_WORDS = {
    "es": ("coma", "punto", "por ciento"), "en": ("point", "dot", "percent"),
    "fr": ("virgule", "point", "pour cent"), "de": ("Komma", "Punkt", "Prozent"),
    "it": ("virgola", "punto", "per cento"), "pt": ("vírgula", "ponto", "por cento"),
    "nl": ("komma", "punt", "procent"),
}


def spell_numbers(text: str, lang: str = "es") -> str:
    """Write numbers out as words, for engines that misread digits.

    Handles versions (2.1.287), thousands (3.970 / 3,970), decimals (2,5),
    percentages and plain integers. Digits inside words (mp3, x86) stay.
    """
    from num2words import num2words
    comma, dot, percent = NUMBER_WORDS.get(lang, NUMBER_WORDS["es"])

    def _word(n: int) -> str:
        return num2words(n, lang=lang)

    def version(m):
        return f" {dot} ".join(_word(int(p)) for p in m.group(0).lstrip("v").split("."))

    def thousands(m):
        return _word(int(re.sub(r"[.,]", "", m.group(0))))

    def decimal(m):
        whole, frac = re.split(r"[.,]", m.group(0))
        return f"{_word(int(whole))} {comma} " + " ".join(_word(int(d)) for d in frac) \
            if frac.startswith("0") else f"{_word(int(whole))} {comma} {_word(int(frac))}"

    text = re.sub(rf"{_DIGITS}(\d+(?:[.,]\d+)?)\s?%", lambda m: f"{m.group(1)} {percent}", text)
    text = re.sub(rf"(?<![\w.,])v?\d+(?:\.\d+){{2,}}{_NUMBER_END}", version, text)
    text = re.sub(rf"{_DIGITS}\d{{1,3}}(?:[.,]\d{{3}})+{_NUMBER_END}", thousands, text)
    text = re.sub(rf"{_DIGITS}\d+[.,]\d+{_NUMBER_END}", decimal, text)
    return re.sub(rf"{_DIGITS}\d+{_NUMBER_END}", lambda m: _word(int(m.group(0))), text)


def truncate(text: str, limit: int = MAX_CHARS) -> str:
    """Cut long text at a word boundary."""
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(" ", 1)[0] + "..."
