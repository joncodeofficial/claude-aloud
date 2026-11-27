/** What claude-aloud is reading now, as `claude-aloud watch` reports it. */
export type Reading = {
  id: number | null
  /** The reading's display words (Markdown already stripped). */
  words: string[]
  /** Index into `words` of the word sounding now; -1 before the first. */
  index: number
  /** "loading" (waiting for audio), "playing", "paused", "done" or "idle". */
  state: string
  /** The highlight setting: "word", "line" or "off". */
  mode: string
  /** The engine reading it: "edge", "pocket" or "system". */
  provider: string | null
}

declare module 'claude-code' {
  interface PluginState {
    'aloud': { reading: Reading | null; draft: string }
  }
}
