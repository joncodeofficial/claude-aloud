# claude-aloud

**Hear Claude Code's answers.** When Claude finishes a response, claude-aloud reads it aloud
and highlights the word being read, right inside the reply.

https://github.com/user-attachments/assets/89870dd6-2bec-4f7f-9869-4ae3082d9ec8

- Free neural voices (Microsoft Edge), with a local fallback: no API keys
- Seven languages: Spanish (default), English, French, German, Italian, Portuguese, Dutch
- `/aloud pause`, `/aloud play` and friends, with autocomplete; pauses when you type or dictate
- macOS and Linux

## Install

1. Install the CLI with [uv](https://docs.astral.sh/uv/):

   ```sh
   uv tool install git+https://github.com/joncodeofficial/claude-aloud
   ```

2. Add the Claude Code plugin. At the Claude Code prompt:

   ```
   /plugin install aloud --marketplace joncodeofficial/claude-aloud
   ```

That's it: each answer is read aloud as it finishes. Works on macOS and Linux. On Linux, first
run `sudo apt install libportaudio2`, and add `--index https://download.pytorch.org/whl/cpu`
to the uv line to skip the large CUDA build of PyTorch.

Without the plugin, `claude-aloud setup` adds the same reading and `/aloud` as Claude Code hooks
instead (no highlight). Use one or the other: with both, each answer is read twice.

## Use

| In Claude Code | |
|---|---|
| `/aloud` | Turn auto-read on or off |
| `/aloud play` | Continue a paused reading, or read the latest response |
| `/aloud pause` · `/aloud finish` | Pause, or end the reading |
| `/aloud voice [name]` · `/aloud speed <x>` | Pick a voice, set the speed |
| `/aloud voice <language>` | Switch language: es, en, fr, de, it, pt, nl |
| `/aloud highlight on` · `off` · `line` | Highlight the word (or line) being read |
| `/aloud status` | Show the settings |

The same commands work in a terminal (`claude-aloud status`), and
`claude-aloud "Hola"` reads any text.

## Highlight in Claude Code

The plugin highlights the word being read inside Claude's reply (bold, in the code color;
tables are left as they are), shows what it is doing in the status line (fetching audio,
reading, paused), pauses the reading while you type or dictate, and suggests `/aloud`
options as you type. `/aloud highlight off` turns the highlight off, `/aloud highlight line`
lights the whole sentence. The highlight needs Claude Code's fullscreen layout (the default;
not inside tmux).

## Voices

| Engine | Runs | Notes |
|---|---|---|
| `edge` | Online | Microsoft neural voices (Álvaro, Elvira, Jorge…). **Default** |
| `pocket` | Locally | [Pocket TTS](https://github.com/kyutai-labs/pocket-tts). Used when Edge can't speak |
| `system` | Locally | Your OS voice (Paulina on macOS). Last resort |

If an engine can't start (no internet, missing model), the next one in the list reads instead.

**Privacy:** with `edge`, the text of each response is sent to Microsoft's free, unofficial
Edge read-aloud service. To keep everything on your machine: `claude-aloud provider pocket`.

## Uninstall

In Claude Code, `/plugin uninstall aloud`; then `uv tool uninstall claude-aloud`. If you used
`claude-aloud setup` instead of the plugin, run `claude-aloud uninstall` first.

## Development

```sh
uv venv && uv pip install -e . pytest ruff
.venv/bin/pytest -q && uvx ruff check .
git config core.hooksPath .githooks   # lint commit messages
```

Commits follow [Conventional Commits](https://www.conventionalcommits.org) (`feat:`, `fix:`,
`docs:`…). The `commit-msg` hook checks them with commitlint (needs Node), and so does CI.

## Credits

Based on [claude-voice](https://github.com/Null-Phnix/claude-voice) by Null-Phnix.
Uses [Pocket TTS](https://github.com/kyutai-labs/pocket-tts) by Kyutai (weights CC-BY-4.0)
and [edge-tts](https://github.com/rany2/edge-tts). Not affiliated with Anthropic.

MIT license.
