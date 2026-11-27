# Roadmap

Spanish text-to-speech for Claude Code. No API keys. Edge (online) by default, falling back to Pocket and then the OS voice.
Reads each response aloud when it finishes, unless turned off (`/aloud` toggles); `/aloud play` reads the latest one on demand.
Built for personal use first; anyone else is welcome to use it.

Scope: macOS and Linux. Windows is out of scope for now.

## Decisions

- **Name:** `claude-aloud`
- **Origin:** code from claude-voice, not a GitHub fork. Keep its MIT license and Null-Phnix's copyright; credit it in the README
- **Language:** Python
- **Platforms:** macOS and Linux
- **Engines:** fallback chain `edge` → `pocket` → `system`, all in the base install. Edge sends the text to Microsoft; `provider pocket` keeps it local `edge` (Microsoft neural voices) is optional: free, online, unofficial, and it sends the text to Microsoft. Its MP3 is decoded with `miniaudio`, so there is no ffmpeg dependency
- **Base install:** `sounddevice`, `numpy`, `edge-tts` + `miniaudio`, `pocket-tts` (pulls PyTorch), `num2words`. No extras
- **Install:** `uv tool install claude-aloud`, then `claude-aloud setup`; also as a Claude Code plugin via `/plugin install`
- **Commands:** everything lives under `/aloud` (no bare `/play`, which could clash with other plugins)

## Done

- [x] Fresh git history; original project credited in `LICENSE`
- [x] Removed the original project's GitHub templates, CODEOWNERS and contributing docs
- [x] `/aloud` slash command instead of `/voice` (avoids clashing with Claude Code's native dictation)
- [x] Cloud providers removed (OpenAI, ElevenLabs, Grok, custom); then Kokoro removed too; `pocket`, `system` and the optional `edge` remain
- [x] `/aloud play`: read this session's latest response on demand, even when auto-read is off
- [x] Trimmed the CLI to 12 commands: `setup`, `uninstall`, `auto`, `play`, `stop`, `pause`, `status`, `provider`, `voice`, `speed`, `highlight`, `doctor` (`on-prompt`, `daemon`, `slash` are internal)
- [x] Removed per-terminal mute, volume, themes, project announce, demo, benchmark, history/replay, clipboard reading and the Raycast/Hammerspoon integrations
- [x] Removed per-session/per-project rules, multi-terminal routing and rarely-touched settings (now constants)
- [x] Highlighting simplified to one terminal line, `word` or `line` mode (`claude-aloud highlight`, `/aloud highlight`)
- [x] New prompts pause the current reading (`on-prompt` hook)
- [x] Pocket reads numbers as Spanish words (`num2words`): integers, years, decimals, thousands, percentages, versions
- [x] `/aloud finish` replaces `stop`, so it isn't confused with `pause`
- [x] `/aloud play` skips replies to `/aloud` and Claude Code's synthetic messages
- [x] A highlighting terminal run waits for the reading, so the shell prompt can't draw over it
- [x] `/aloud pause` only pauses; `/aloud play` continues it when the paused reading is the latest response, else reads the latest response
- [x] Languages es, en, fr, de, it, pt, nl through `/aloud voice <language>` (or a voice of that language): Pocket model, default voices and spelled-out numbers follow it
- [x] Edge's Spanish default is Latin American (`es-MX-JorgeNeural`)
- [x] Replaying the same reading reuses its audio (first sound in ~0.2 s instead of ~2 s)
- [x] `claude-aloud watch` streams the word being read, for the highlight mod

## Phase 0: Identity

- [x] Name: `claude-aloud` (free on PyPI; note softcane's unrelated "Aloud" project for Claude Code)
- [x] Rename package, module, CLI command and config/cache paths (`~/.config/claude-aloud`, `~/.cache/claude-aloud`)
- [ ] Rename the local repo folder (still `claude-voice`)
- [x] `README.md` with install, usage, engines and credits (Null-Phnix, Kyutai, edge-tts)
- [x] `readme`, project URLs and Alpha status in `pyproject.toml`
- [x] Initial commit, public repo at github.com/joncodeofficial/claude-aloud

## Phase 1: Spanish by default

- [x] `_list_system_voices` filters `es` voices instead of `en` (Paulina, Mónica, Jorge)
- [x] Spanish defaults: Pocket `lola`, system voice Paulina (macOS) / `es` (espeak)
- [ ] Test `setup` with `provider system` and the `Paulina` voice

## Phase 2: Architecture

- [x] Split the single module into a package: `config`, `text`, `audio`, `terminal`, `speak`, `daemon`, `claude` (Claude Code integration), `cli`, and `engines/` (one file per engine on a shared `Engine` base)
- [x] One implementation per command, shared by the CLI and `/aloud`
- [x] Tests isolated from the real config, Claude Code settings and daemon (`tests/conftest.py`)
- [ ] Spanish pronunciation table (the built-in one is still English)

## Phase 3: Engines

- [x] Pocket TTS (Kyutai) Spanish model, voice `lola` (~12x real time on an M-series CPU; weights CC-BY-4.0)
- [x] Edge neural voices (Álvaro, Elvira, Jorge, Dalia, ...) with exact word timings
- [x] Default engine: Edge (`es-ES-AlvaroNeural`), then Pocket (`lola`), then the OS voice
- [x] Credit Kyutai (CC-BY-4.0) in the README
- [ ] Daemon socket path too long on macOS (104-char limit for Unix sockets) when `$HOME` is very long: the daemon fails to bind and speech falls back to the hook process, so pause/stop don't work. Fall back to a short path (e.g. under `/tmp`, private to the user) when needed
- [ ] Maybe Piper (`es_ES` voices: sharvard, davefx), only if it beats Pocket TTS somewhere
- [ ] Exact word highlighting for local engines (Edge is exact; local timings are estimated), e.g. forced alignment

## Phase 4: Distribution

- [x] Edge and Pocket TTS in the base install; no extras
- [ ] Make Pocket TTS optional again (`claude-aloud[pocket]`): the base download drops PyTorch and the model, defaults to the OS voice, and `setup` or `doctor` suggests installing Pocket
- [x] Install from GitHub: `uv tool install git+https://github.com/joncodeofficial/claude-aloud` plus `/plugin install aloud --marketplace joncodeofficial/claude-aloud` (tested clean with uv)
- [ ] Once on PyPI, switch the README to `uv tool install claude-aloud` (the package is built and passes `twine check`)
- [x] Package as a Claude Code plugin for `/plugin install`
- [ ] Publish to PyPI (later)
- [x] CI on GitHub Actions (tests + ruff, Python 3.11–3.14)

## Highlight mod

- [x] Claude Code mod: inside the reply being read, the current word in bold code color (only a Markdown rewrite, so the layout never moves; tables are skipped, since marking a cell resizes the columns); pauses the reading when you type or dictate
- [x] Tried and dropped: drawing the paragraph ourselves for a reverse-video word and a dimmed reply. Claude Code's own drawing is opaque to mods, so redrawing broke tables and line breaks and made the text jump
- [x] `/aloud` autocomplete (subcommands and their values) and the options shown in the hint line under the prompt
- [x] `/aloud` replies are only the result, in English; `argument-hint` lists the subcommands
- [x] Mod in this repo as plugin `aloud` (`plugin/`), installable with `/plugin install aloud --marketplace joncodeofficial/claude-aloud` (plugin names can't start with `claude-`)
- [x] The plugin reads each answer (`turn.complete`), pauses on a new prompt (`prompt.submit`) and answers `/aloud` itself (`command.register`, no model turn, works mid-turn), so `setup` is only for people without the plugin
- [x] Status line: fetching audio from Edge / reading / paused
- [ ] Find `claude-aloud` without the `~/.local/bin` link (plugin option or PATH)
- [ ] Check it on the main-screen layout (tmux, `CLAUDE_CODE_NO_FLICKER=0`), where drawn rows may not redraw
- [x] `/aloud highlight on|off|word|line`; `line` lights the whole sentence

## Optional

Nice-to-haves, not tied to a phase.

### Features

- [ ] Summary mode: read a short summary for long responses
- [ ] Conclusion-only mode: read just the end of the response, skip intermediate steps

### Voice

- [ ] Compare local Spanish voices: Pocket `lola`, macOS Paulina / Mónica, newer local TTS models
- [ ] Natural pacing in Spanish: commas, lists, numbers
- [ ] Per-response language detection (Spanish or English)

### Pronunciation

- [ ] Per-language pronunciation tables (current rules are English-only)
- [ ] Tech terms the way a Spanish-speaking dev says them: "guion guion help", "barra", "punto json"

### UX

- [ ] Guided `setup`: pick language, voice and mode (auto or on demand) with an audio test
- [x] Clearer "speaking" indicator (the plugin's status line)
