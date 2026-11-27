# claude-aloud

Spanish text-to-speech for [Claude Code](https://github.com/anthropics/claude-code).
When Claude finishes a response, claude-aloud reads it aloud. Turn it off when you
don't need it, and ask for a reading on demand with `/play`.

- Local voice engines by default: no internet, no API keys
- Spanish voices out of the box
- Pauses the reading when you send a new prompt
- macOS and Linux

## Install

With [uv](https://docs.astral.sh/uv/):

```sh
uv tool install 'claude-aloud[pocket]'
claude-aloud setup
```

Then restart Claude Code. Until the package is on PyPI, install from GitHub:

```sh
uv tool install 'claude-aloud[pocket] @ git+https://github.com/joncodeofficial/claude-aloud'
```

If `claude-aloud` isn't found afterwards, run `uv tool update-shell` and open a new terminal.

`setup` adds two hooks to `~/.claude/settings.json` (read each response, pause on a new
prompt) and two slash commands to `~/.claude/commands/`. `claude-aloud uninstall`
removes them and leaves your other settings untouched.

**Linux:** install PortAudio first (`sudo apt install libportaudio2`). Pocket TTS pulls
in PyTorch; to avoid the large CUDA build, install with
`--index https://download.pytorch.org/whl/cpu`.

## Use

Inside Claude Code:

| Command | What it does |
|---|---|
| `/aloud` | Turn auto-read on or off |
| `/aloud on`, `/aloud off` | Set it explicitly |
| `/play` | Read the latest response now, even when auto-read is off |
| `/aloud stop` | Stop reading |
| `/aloud pause` | Pause, or resume where it stopped |
| `/aloud status` | Show the current settings |
| `/aloud voice [name]` | List voices, or pick one |
| `/aloud speed <x>` | Reading speed, e.g. `1.2` |
| `/aloud provider [name]` | List engines, or switch |
| `/aloud pronounce <term> <spoken>` | Teach it how to say a term |

The same commands work in a terminal: `claude-aloud status`, `claude-aloud voice`, and so on.
`claude-aloud "Hola, esto es una prueba."` reads any text and highlights it word by word
(`claude-aloud highlight line` highlights the whole line instead). `claude-aloud doctor`
checks the install.

## Engines

| Engine | Install extra | Runs | Notes |
|---|---|---|---|
| `pocket` | `[pocket]` | Locally | [Pocket TTS](https://github.com/kyutai-labs/pocket-tts) Spanish model. Best local quality; about 12x real time on an Apple Silicon CPU |
| `kokoro` | `[kokoro]` | Locally | [Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M). Needs `espeak-ng` |
| `system` | none | Locally | macOS `say` (Paulina, Mónica) or espeak-ng on Linux. Nothing to install |
| `edge` | `[edge]` | **Online** | Microsoft Edge neural voices (Álvaro, Elvira, Jorge, Dalia…). Free and unofficial: it sends the text of each response to Microsoft, and Microsoft can change the service at any time |

Pick one with `claude-aloud provider pocket`. Install several extras at once with
`claude-aloud[all]`.

## How it works

A Claude Code `Stop` hook passes each finished response to claude-aloud. It skips
code-heavy replies, cleans up Markdown, rewrites developer syntax so it can be spoken
(`--flags`, paths, file extensions), and hands the text to a small background daemon.
The daemon keeps the voice model loaded, so speech starts in well under a second. It
exits after 30 minutes without use.

Settings live in `~/.config/claude-aloud/config.json`.

## Development

```sh
uv venv && uv pip install -e '.[all]' pytest ruff
.venv/bin/pytest -q && uvx ruff check .
```

The roadmap is in [ROADMAP.md](ROADMAP.md).

## Credits

- Based on [claude-voice](https://github.com/Null-Phnix/claude-voice) by Null-Phnix (MIT).
- [Pocket TTS](https://github.com/kyutai-labs/pocket-tts) by Kyutai; model weights under CC-BY-4.0.
- [Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M) by hexgrad.
- [edge-tts](https://github.com/rany2/edge-tts) for the Edge voices.

claude-aloud is a community project and is not affiliated with Anthropic.

## License

[MIT](LICENSE)
