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
| `/play` | Read the latest response now |
| `/aloud stop` · `/aloud pause` | Stop, or pause and resume |
| `/aloud voice [name]` · `/aloud speed <x>` | Pick a voice, set the speed |
| `/aloud status` | Show the settings |

The same commands work in a terminal (`claude-aloud status`), and
`claude-aloud "Hola"` reads any text.

## Voices

| Engine | Install | Notes |
|---|---|---|
| `pocket` | included | Local [Pocket TTS](https://github.com/kyutai-labs/pocket-tts). Default |
| `system` | included | Your OS voice (Paulina on macOS). No model download |
| `edge` | `[edge]` | Microsoft neural voices. Online: the text is sent to Microsoft |

Switch with `claude-aloud provider <name>`.

## Uninstall

```sh
claude-aloud uninstall && uv tool uninstall claude-aloud
```

## Credits

Based on [claude-voice](https://github.com/Null-Phnix/claude-voice) by Null-Phnix.
Uses [Pocket TTS](https://github.com/kyutai-labs/pocket-tts) by Kyutai (weights CC-BY-4.0)
and [edge-tts](https://github.com/rany2/edge-tts). Not affiliated with Anthropic.

MIT license.
