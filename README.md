# claude-aloud

Spanish text-to-speech for [Claude Code](https://github.com/anthropics/claude-code).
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
| `/aloud play` | Read the latest response now |
| `/aloud pause` · `/aloud finish` | Pause and resume, or end the reading |
| `/aloud voice [name]` · `/aloud speed <x>` | Pick a voice, set the speed |
| `/aloud status` | Show the settings |

The same commands work in a terminal (`claude-aloud status`), and
`claude-aloud "Hola"` reads any text.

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
