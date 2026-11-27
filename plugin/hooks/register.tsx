import { atom, read, update } from 'claude-code'
import type { EngineInterface, Register } from 'claude-code'

import type { Reading } from '../types'

const reading = atom({ plugin: 'aloud', key: 'reading' } as const, null as Reading | null)
// The prompt box's text, so the hint line under it can show what /aloud takes next.
const draft = atom({ plugin: 'aloud', key: 'draft' } as const, '')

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

/** The sentence around part `at`: from after the last . ! ? : before it to the next. */
function sentenceAround(parts: string[], at: number): [number, number] {
  const ends = (i: number) => i % 2 === 0 && /[.!?:]["')\]*_]*$/.test(parts[i] ?? '')
  let start = at
  while (start >= 2 && !ends(start - 2)) start -= 2
  let end = at
  while (end < parts.length - 1 && !ends(end)) end += 2
  return [start, Math.min(end, parts.length - 1)]
}

/**
 * Mark one word bold and as inline code, keeping the Markdown around it:
 * "Edge," becomes "**`Edge`**,". Claude Code still draws the whole block, at
 * the same width, so lists and line breaks stay exactly where they were.
 */
function mark(part: string, isEmphasized: boolean): string {
  if (part.includes('`') || !norm(part)) return part // already code, or no letters
  const m = /^([*_~[(>#-]*)(.*?)([*_~\])|.,;:!?"'»…]*)$/.exec(part)
  if (!m || !m[2]) return part
  // Inside bold or italic, more ** would close the outer span early and leave
  // stray asterisks on screen: there the word is marked as code alone.
  const plainCode = isEmphasized || /[*_]/.test(`${m[1]}${m[3]}`)
  return plainCode ? `${m[1]}\`${m[2]}\`${m[3]}` : `${m[1]}**\`${m[2]}\`**${m[3]}`
}

/**
 * Whether part `i` sits inside an open bold or italic span: an odd number of
 * emphasis asterisks before it on its paragraph (list bullets and \* aside).
 */
function inEmphasis(parts: string[], i: number): boolean {
  let start = i
  while (start > 0 && !/\n[ \t]*\n/.test(parts[start - 1] ?? '')) start -= 1
  const before = parts.slice(start, i).join('')
    .replace(/^[ \t]*[*+-][ \t]/gm, '') // list bullets
    .replace(/\\\*/g, '') // escaped asterisks
  const odd = (re: RegExp, text: string) => (text.match(re) ?? []).length % 2 === 1
  // ** opens and closes bold; a lone * italic; __ bold the other way.
  return odd(/\*\*/g, before) || odd(/\*/g, before.replace(/\*\*/g, '')) || odd(/__/g, before)
}

/** Whether part `i` sits on a table row: marking it would resize the columns. */
function inTable(parts: string[], i: number): boolean {
  let start = i
  while (start > 0 && !/\n/.test(parts[start - 1] ?? '')) start -= 1
  return (parts[start] ?? '').startsWith('|')
}

/**
 * The block's Markdown with the word being read (or, in line mode, every word
 * of its sentence) marked, or null when this block doesn't hold it.
 */
export function highlight(markdown: string, words: string[], index: number,
  mode: string = 'word'): string | null {
  const parts = markdown.split(/(\s+)/)
  const at = locate(parts, words, index)
  if (at < 0) return null
  const [from, to] = mode === 'line' ? sentenceAround(parts, at) : [at, at]
  for (let i = from; i <= to; i += 2) {
    if (!inTable(parts, i)) parts[i] = mark(parts[i] ?? '', inEmphasis(parts, i))
  }
  const marked = parts.join('')
  return marked === markdown ? null : marked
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
  // No limit on the gap: a code block, which claude-aloud doesn't read, can
  // put dozens of tokens between two words it does read.
  for (const key of keys) {
    const found = tokens.indexOf(key, at)
    if (found >= 0) {
      matched += 1
      at = found + 1
    }
  }
  return matched / keys.length
}

/** What `/aloud` takes, and the values each subcommand takes, for the typeahead. */
const SUBCOMMANDS: Record<string, string> = {
  play: 'Read the latest response, or continue it',
  pause: 'Pause the reading',
  finish: 'End the reading',
  on: 'Turn auto-read on',
  off: 'Turn auto-read off',
  status: 'Show the settings',
  provider: 'Pick the engine: edge, pocket, system',
  voice: 'Pick a voice, or a language',
  speed: 'Reading speed',
  highlight: 'Highlight: on, off, word, line',
  pronounce: 'Teach it how to say a term',
}
const VALUES: Record<string, Record<string, string>> = {
  provider: { edge: 'Microsoft neural voices, online', pocket: 'Pocket TTS, local', system: 'Your OS voice' },
  highlight: { on: 'Highlight the word being read', off: 'No highlight', word: 'The word', line: 'The whole sentence' },
  speed: { '0.8': 'Slower', '1.0': 'Normal', '1.2': 'Faster', '1.5': 'Much faster' },
  voice: {
    es: 'Spanish', en: 'English', fr: 'French', de: 'German', it: 'Italian', pt: 'Portuguese', nl: 'Dutch',
    'es-MX-JorgeNeural': 'Edge · Mexico, male', 'es-MX-DaliaNeural': 'Edge · Mexico, female',
    'es-ES-AlvaroNeural': 'Edge · Spain, male', 'es-ES-ElviraNeural': 'Edge · Spain, female',
    'es-AR-TomasNeural': 'Edge · Argentina, male', 'es-CO-SalomeNeural': 'Edge · Colombia, female',
  },
}

/** The dim options shown under the prompt while typing `/aloud …`. */
export function hintFor(text: string): string | undefined {
  if (!/^\/aloud\s/.test(text)) return undefined
  const options = complete(text).map(row => row.text)
  return options.length ? `/aloud ${text.split(/\s+/).length === 2 ? '' : '… '}→ ${options.join(' · ')}` : undefined
}

/** Typeahead rows for `/aloud <sub> <value>`, given the draft up to the cursor. */
export function complete(draft: string): { text: string; description: string }[] {
  const words = draft.split(/\s+/)
  if (words[0] !== '/aloud' || words.length < 2) return []
  const typed = words[words.length - 1] ?? ''
  const options = words.length === 2 ? SUBCOMMANDS : words.length === 3 ? VALUES[words[1] ?? ''] : undefined
  return Object.entries(options ?? {})
    .filter(([name]) => name.toLowerCase().startsWith(typed.toLowerCase()) && name !== typed)
    .map(([text, description]) => ({ text, description }))
}

let bin = 'claude-aloud'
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

/** The status-line entry for what claude-aloud is doing, or undefined for none. */
export function statusFor(now: Reading | null): string | undefined {
  if (!now) return undefined
  // Claude Code already shows the plugin's name before the entry.
  if (now.state === 'loading') {
    return now.provider === 'edge' ? 'fetching audio from Edge…' : `preparing ${now.provider ?? 'audio'}…`
  }
  if (now.state === 'playing') return 'reading'
  if (now.state === 'paused') return 'paused · /aloud play continues'
  return undefined
}

/** Run claude-aloud with the session's variables (its transcript, for /aloud play). */
async function aloud($: EngineInterface, args: string[], stdin?: string) {
  return $.process.run([bin, ...args], { env: await $.process.hookEnv(), stdin, timeoutMs: 60000 })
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
    try {
      $.command.register({
        name: 'aloud',
        description: 'Read-aloud: play, pause, finish, on, off, status, provider, voice, speed, highlight',
        argumentHint: '[play|pause|finish|on|off|status|provider|voice|speed|highlight|pronounce]',
        immediate: true, // /aloud pause works while Claude is still answering
      })
    } catch (error) {
      $.ui.log(`aloud: /aloud is taken (run claude-aloud uninstall to drop the old one): ${error}`)
    }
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
            provider: message.provider ?? null,
          }))
          $.ui.status(statusFor(await read($, reading)))
        }
      }
    })()
    return started
  })

  // /aloud answers here, without a model turn: no reply to skip, nothing sent to Claude.
  on('command.run', { command: 'aloud' }, async ($, e) => {
    const { stdout, stderr } = await aloud($, ['slash', ...e.args.split(/\s+/).filter(Boolean)])
    return { text: (stdout || stderr).trim() || 'done', isTextDisplayOnly: true }
  })

  // Each finished answer is read aloud (claude-aloud skips it when auto-read is off).
  on('turn.complete', async ($, e, next) => {
    const answer = await next(e)
    if (!e.agentId && answer.text) {
      void aloud($, [], JSON.stringify({ last_assistant_message: answer.text })).catch(() => undefined)
    }
    return answer
  })

  // A new prompt pauses the reading and warms a cold daemon while Claude works.
  on('prompt.submit', async ($, e, next) => {
    if (!e.text.trimStart().startsWith('/aloud')) {
      void aloud($, ['on-prompt'], JSON.stringify({ prompt: e.text })).catch(() => undefined)
    }
    return next(e)
  })

  on('prompt.edit', async ($, e, next) => {
    await pauseWhileWriting($)
    const box = await next(e)
    await update($, draft, () => box.text)
    return box
  })
  on('prompt.change', async ($, e, next) => {
    await pauseWhileWriting($)
    await update($, draft, () => e.text)
    return next(e)
  })

  on('ui.render', { component: 'PromptHint' }, async ($, e, next) => {
    const tail = hintFor(await read($, draft))
    return tail ? next({ ...e, props: { ...e.props, tail } }) : next(e)
  })

  on('prompt.autocomplete', async ($, e, next) => {
    const mine = complete(e.text.slice(0, e.cursor))
    return mine.length ? { suggestions: [...(await next(e)).suggestions, ...mine] } : next(e)
  })

  on('ui.render', { component: 'AssistantMessage' }, async ($, e, next) => {
    blocks.set(e.requestId, e.props.text)
    const now = await read($, reading)
    if (!now || now.mode === 'off' || (now.state !== 'playing' && now.state !== 'paused')
      || now.index < 0) {
      return next(e)
    }
    if (targetBlock(now) !== e.requestId) return next(e)
    // Rewrite the Markdown and let Claude Code draw it: the layout never moves.
    const text = highlight(e.props.text, now.words, now.index, now.mode)
    return text === null ? next(e) : next({ ...e, props: { ...e.props, text } })
  })
}
