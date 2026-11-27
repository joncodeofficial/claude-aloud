# Roadmap

Spanish text-to-speech for Claude Code. Local engines by default, no API keys; Edge is the one optional online engine.
Reads each response aloud when it finishes, unless turned off (`/aloud` toggles); `/play` reads the latest one on demand.
Built for personal use first; anyone else is welcome to use it.

Scope: macOS and Linux. Windows is out of scope for now.

## Decisions

- **Name:** `claude-aloud`
- **Origin:** code from claude-voice, not a GitHub fork. Keep its MIT license and Null-Phnix's copyright; credit it in the README
- **Language:** Python
- **Platforms:** macOS and Linux
- **Engines:** local by default (`pocket`, `kokoro`, `system`). `edge` (Microsoft neural voices) is optional: free, online, unofficial, and it sends the text to Microsoft. Its MP3 is decoded with `miniaudio`, so there is no ffmpeg dependency
- **Base install:** light (`sounddevice` + `numpy`), using the OS voice. Extras: `[pocket]`, `[kokoro]`, `[edge]`, `[all]`
- **Install:** `uv tool install claude-aloud`, then `claude-aloud setup`; also as a Claude Code plugin via `/plugin install`

## Done

- [x] Fresh git history; original project credited in `LICENSE`
- [x] Removed the original project's GitHub templates, CODEOWNERS and contributing docs
- [x] `/aloud` slash command instead of `/voice` (avoids clashing with Claude Code's native dictation)
- [x] Kokoro picks its language from the voice prefix (`ef_dora`, `em_alex`, `em_santa` speak Spanish)
- [x] Cloud providers removed (OpenAI, ElevenLabs, Grok, custom); only `kokoro` and `system` remain
- [x] `/play`: read this session's latest response on demand, even when auto-read is off
- [x] Trimmed the CLI to 12 commands: `setup`, `uninstall`, `auto`, `play`, `stop`, `pause`, `status`, `provider`, `voice`, `speed`, `highlight`, `doctor` (`on-prompt`, `daemon`, `slash` are internal)
- [x] Removed per-terminal mute, volume, themes, project announce, demo, benchmark, history/replay, clipboard reading and the Raycast/Hammerspoon integrations
- [x] Removed per-session/per-project rules, multi-terminal routing and rarely-touched settings (now constants)
- [x] Highlighting simplified to one terminal line, `word` or `line` mode (`claude-aloud highlight`, `/aloud highlight`)
- [x] New prompts pause the current reading (`on-prompt` hook)

## Phase 0: Identity

- [x] Name: `claude-aloud` (free on PyPI; note softcane's unrelated "Aloud" project for Claude Code)
- [x] Rename package, module, CLI command and config/cache paths (`~/.config/claude-aloud`, `~/.cache/claude-aloud`)
- [ ] Rename the local repo folder (still `claude-voice`)
- [x] `README.md` with install, usage, engines and credits (Null-Phnix, Kyutai, Kokoro, edge-tts)
- [x] `readme`, project URLs and Alpha status in `pyproject.toml`
- [ ] Initial commit, create the GitHub repo, add `origin`

## Phase 1: Spanish by default

- [x] `_list_system_voices` filters `es` voices instead of `en` (Paulina, Mónica, Jorge)
- [x] Spanish defaults: Kokoro `ef_dora`, system voice Paulina (macOS) / `es` (espeak); English Kokoro voices removed
- [ ] Test Kokoro Spanish with real audio (`brew install espeak-ng`, `pip install -e ".[local]"`)
- [ ] Test `setup` with `provider system` and the `Paulina` voice

## Phase 2: Architecture

- [x] Split the single module into a package: `config`, `text`, `audio`, `terminal`, `speak`, `daemon`, `claude` (Claude Code integration), `cli`, and `engines/` (one file per engine on a shared `Engine` base)
- [x] One implementation per command, shared by the CLI and `/aloud`
- [x] Tests isolated from the real config, Claude Code settings and daemon (`tests/conftest.py`)
- [ ] Spanish pronunciation table (the built-in one is still English)

## Phase 3: Engines

- [x] Pocket TTS (Kyutai) Spanish model, voice `lola` (~12x real time on an M-series CPU; weights CC-BY-4.0)
- [x] Edge neural voices (Álvaro, Elvira, Jorge, Dalia, ...) with exact word timings
- [ ] Pick the default engine after listening to both
- [x] Credit Kyutai (CC-BY-4.0) in the README
- [ ] Maybe Piper (`es_ES` voices: sharvard, davefx), only if it beats Pocket TTS somewhere
- [ ] Exact word highlighting for local engines (Edge is exact; local timings are estimated), e.g. forced alignment

## Phase 4: Distribution

- [x] Optional extras: `claude-aloud[pocket]`, `[kokoro]`, `[edge]`, `[all]`
- [ ] One-line install: `uv tool install claude-aloud`, then `claude-aloud setup`
- [ ] Package as a Claude Code plugin (`plugin.json` + hooks) for `/plugin install`
- [ ] Publish to PyPI
- [ ] CI on GitHub Actions (tests + ruff)

## Optional

Nice-to-haves, not tied to a phase.

### Features

- [ ] Summary mode: read a short summary for long responses
- [ ] Conclusion-only mode: read just the end of the response, skip intermediate steps

### Voice

- [ ] Compare local Spanish voices: Kokoro `ef_dora` / `em_alex`, macOS Paulina / Mónica, newer local TTS models
- [ ] Natural pacing in Spanish: commas, lists, numbers
- [ ] Per-response language detection (Spanish or English)

### Pronunciation

- [ ] Per-language pronunciation tables (current rules are English-only)
- [ ] Tech terms the way a Spanish-speaking dev says them: "guion guion help", "barra", "punto json"

### UX

- [ ] Guided `setup`: pick language, voice and mode (auto or on demand) with an audio test
- [ ] `/aloud` messages in Spanish
- [ ] Clearer "speaking" indicator and how to stop it
