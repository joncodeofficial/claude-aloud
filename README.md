# claude-aloud

Text-to-speech for [Claude Code](https://github.com/anthropics/claude-code), Spanish by default.
Claude finishes a response, claude-aloud reads it aloud.

## Install

```sh
uv tool install git+https://github.com/joncodeofficial/claude-aloud
claude-aloud setup
```

Restart Claude Code. Works on macOS and Linux. On Linux, first run `sudo apt install libportaudio2`,
and add `--index https://download.pytorch.org/whl/cpu` to skip the large CUDA build of PyTorch.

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

An optional Claude Code plugin highlights the word being read inside Claude's reply
(bold, in the code color; tables are left as they are), pauses the reading while you type
or dictate, and suggests `/aloud` options as you type. With claude-aloud installed as above,
at the Claude Code prompt:

```
/plugin install aloud --marketplace joncodeofficial/claude-aloud
```

Turn it on or off with `/aloud highlight on` / `/aloud highlight off`, or light the whole
sentence with `/aloud highlight line`. It needs Claude Code's fullscreen layout (the default;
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

```sh
claude-aloud uninstall && uv tool uninstall claude-aloud
```

## Credits

Based on [claude-voice](https://github.com/Null-Phnix/claude-voice) by Null-Phnix.
Uses [Pocket TTS](https://github.com/kyutai-labs/pocket-tts) by Kyutai (weights CC-BY-4.0)
and [edge-tts](https://github.com/rany2/edge-tts). Not affiliated with Anthropic.

MIT license.
