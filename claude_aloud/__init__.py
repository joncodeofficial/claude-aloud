"""claude-aloud: Spanish text-to-speech for Claude Code."""
import os
import warnings

VERSION = "0.1.0"

warnings.filterwarnings("ignore")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
