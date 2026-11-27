import { atom, read, update } from 'claude-code'
import type { EngineInterface, Register } from 'claude-code'

import type { Reading } from '../types'

const reading = atom({ plugin: 'aloud', key: 'reading' } as const, null as Reading | null)

/** Lower-case letters and digits only, so "**Hola,**" and "Hola," compare equal. */
const norm = (word: string) =>
  word.toLowerCase().normalize('NFD').replace(/[^\p{L}\p{N}]/gu, '')

/**
 * Find the word being read inside one block of Claude's reply (Markdown).
 *
 * The reading's words come from the reply with its Markdown stripped, so the
 * block's whitespace-separated parts are matched to them by the word itself
 * plus its neighbours. Returns the index into `parts` (the block split on
 * whitespace, separators kept), or -1 when this block doesn't hold it.
 */
export function locate(parts: string[], words: string[], index: number): number {
  const keys = words.map(norm)
  const key = keys[index]
  if (!key) return -1
  const tokens = parts.map((part, i) => (i % 2 === 0 ? norm(part) : ''))
  const neighbours = (at: number, dir: 1 | -1) => {
    const found: string[] = []
    for (let i = at + dir * 2; found.length < 2 && i >= 0 && i < tokens.length; i += dir * 2) {
      const token = tokens[i]
      if (token) found.push(token)
    }
    return found
  }
  const context = (dir: 1 | -1) => {
    const found: string[] = []
    for (let i = index + dir; found.length < 2 && i >= 0 && i < keys.length; i += dir) {
      const k = keys[i]
      if (k) found.push(k)
    }
    return found
  }
  const before = context(-1)
  const after = context(1)
  let best = -1
  let bestScore = 0
  for (let i = 0; i < parts.length; i += 2) {
    if (tokens[i] !== key) continue
    const score = 1
      + neighbours(i, -1).filter((t, n) => t === before[n]).length
      + neighbours(i, 1).filter((t, n) => t === after[n]).length
    if (score > bestScore) [best, bestScore] = [i, score]
  }
  // A lone match of a common word ("de", "la") is too weak to trust.
  return bestScore >= Math.min(2, before.length + after.length + 1) ? best : -1
}

/** Markdown markers off one word, for the paragraph drawn as plain text. */
const plain = (part: string) => part.replace(/\*\*|__|`/g, '').replace(/^#+$/, '').replace(/^[-*+]$/, '•')

export type Split = {
  before: string
  paragraph: string[]
  /** Where the current word sits in `paragraph`. */
  at: number
  /** The sentence holding it, as a range of `paragraph`, for line mode. */
  sentence: [number, number]
  after: string
}

/** The sentence around part `at`: from after the last . ! ? before it to the next. */
function sentenceAround(parts: string[], at: number): [number, number] {
  const ends = (i: number) => i % 2 === 0 && /[.!?:]["')\]]*$/.test(parts[i] ?? '')
  let start = at
  while (start >= 2 && !ends(start - 2)) start -= 2
  let end = at
  while (end < parts.length - 1 && !ends(end)) end += 2
  return [start, Math.min(end, parts.length - 1)]
}

/**
 * Split a block around the paragraph holding the word being read: the text
 * before and after it (drawn dim, as Markdown) and that paragraph's parts,
 * with `at` the current word's position among them.
 */
export function split(markdown: string, words: string[], index: number): Split | null {
  const parts = markdown.split(/(\s+)/)
  const best = locate(parts, words, index)
  if (best < 0) return null
  const isBreak = (i: number) => i % 2 === 1 && /\n\s*\n/.test(parts[i] ?? '')
  let start = best
  while (start > 0 && !isBreak(start - 1)) start -= 1
  let end = best
  while (end < parts.length - 1 && !isBreak(end + 1)) end += 1
  const paragraph = parts.slice(start, end + 1)
  return {
    before: parts.slice(0, start).join('').trimEnd(),
    paragraph,
    at: best - start,
    sentence: sentenceAround(paragraph, best - start),
    after: parts.slice(end + 1).join('').trimStart(),
  }
}

/**
 * How much of the reading a block holds, 0 to 1: its words matched in order.
 * The message being read scores near 1; a short reply that merely shares a
 * few words ("reading the latest response") scores near 0.
 */
export function coverage(markdown: string, words: string[]): number {
  const keys = words.map(norm).filter(Boolean)
  const tokens = markdown.split(/\s+/).map(norm).filter(Boolean)
  if (!keys.length || !tokens.length) return 0
  let matched = 0
  let at = 0
  for (const key of keys) {
    const found = tokens.indexOf(key, at)
    if (found >= 0 && found - at <= 6) {
      matched += 1
      at = found + 1
    }
  }
  return matched / keys.length
}

let bin = 'aloud'
let pausedFor: number | null = null
// Every reply block drawn so far, by its id, to tell which one is being read.
const blocks = new Map<string, string>()
let target: { reading: number | null; block: string | null } = { reading: null, block: null }

/** The block being read: the drawn block that holds most of the reading. */
function targetBlock(now: Reading): string | null {
  if (target.reading === now.id && target.block !== null) return target.block
  let best: string | null = null
  let bestScore = 0.5 // below half the reading, it is not this message
  for (const [id, text] of blocks) {
    const score = coverage(text, now.words)
    if (score > bestScore) [best, bestScore] = [id, score]
  }
  if (best !== null) target = { reading: now.id, block: best }  // else look again next draw
  return best
}

/** Typing or dictating into the prompt pauses the reading, once per reading. */
async function pauseWhileWriting($: EngineInterface): Promise<void> {
  const now = await read($, reading)
  if (now?.state === 'playing' && now.id !== pausedFor) {
    pausedFor = now.id
    void $.process.run([bin, 'pause']).catch(() => undefined)
  }
}

export const register: Register = on => {

  on('session.start', async ($, e, next) => {
    const started = await next(e)
    const home = await $.env.get('HOME')
    if (home) bin = `${home}/.local/bin/claude-aloud`
    void (async () => {
      let buffer = ''
      for await (const piece of $.process.spawn({ argv: [bin, 'watch'] })) {
        if (!('stream' in piece) || piece.stream !== 'stdout') continue
        buffer += piece.text
        let newline = buffer.indexOf('\n')
        while (newline >= 0) {
          const line = buffer.slice(0, newline)
          buffer = buffer.slice(newline + 1)
          newline = buffer.indexOf('\n')
          let message: Partial<Reading>
          try {
            message = JSON.parse(line)
          } catch {
            continue
          }
          await update($, reading, prev => ({
            id: message.id ?? null,
            words: message.words ?? (prev && prev.id === message.id ? prev.words : []),
            index: message.index ?? -1,
            state: message.state ?? 'idle',
            mode: message.mode ?? prev?.mode ?? 'word',
          }))
        }
      }
    })()
    return started
  })

  on('prompt.edit', async ($, e, next) => {
    await pauseWhileWriting($)
    return next(e)
  })
  on('prompt.change', async ($, e, next) => {
    await pauseWhileWriting($)
    return next(e)
  })

  on('ui.render', { component: 'AssistantMessage' }, async ($, e, next) => {
    blocks.set(e.requestId, e.props.text)
    const now = await read($, reading)
    if (!now || now.mode === 'off' || (now.state !== 'playing' && now.state !== 'paused')
      || now.index < 0) {
      return next(e)
    }
    if (targetBlock(now) !== e.requestId) return next(e)
    const parts = split(e.props.text, now.words, now.index)
    if (!parts) return next(e)
    const { Box, Markdown, Text } = $.ui.resolve(e)
    // The paragraph being read stands out: its current word (or sentence, in
    // line mode) in reverse video, the rest of the reply dimmed. It turns back
    // to Markdown when the reading ends.
    const [from, to] = now.mode === 'line' ? parts.sentence : [parts.at, parts.at]
    const lit = parts.paragraph.slice(from, to + 1).map(plain).join('')
    return (
      <Box flexDirection="column">
        {parts.before ? <Markdown text={parts.before} dimColor /> : null}
        <Text>
          {parts.paragraph.slice(0, from).map(plain).join('')}
          <Text key="current" inverse bold>{lit}</Text>
          {parts.paragraph.slice(to + 1).map(plain).join('')}
        </Text>
        {parts.after ? <Markdown text={parts.after} dimColor /> : null}
      </Box>
    )
  })
}
