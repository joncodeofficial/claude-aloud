import { expect, test } from 'claude-code/testing'

import { complete, coverage, highlight, hintFor, statusFor } from './register'

const REPLY = 'Leí las **321 páginas** y comparé el libro.\n\n| Motor | Voz |\n|---|---|\n| edge | Jorge |\n\nFin de la respuesta.'
// What claude-aloud reads: the same reply with its Markdown stripped (tables read as rows).
const WORDS = 'Leí las 321 páginas y comparé el libro. Motor, Voz. edge, Jorge. Fin de la respuesta.'.split(' ')

test('the word being read becomes inline code; nothing else in the Markdown moves', async () => {
  expect(highlight(REPLY, WORDS, 5)).toBe(REPLY.replace('comparé', '**`comparé`**'))
})

test('a styled word keeps its styling around the mark', async () => {
  expect(highlight(REPLY, WORDS, 2)).toBe(REPLY.replace('**321', '**`321`'))
})

test('a word inside a table is not marked, so the columns never resize', async () => {
  expect(highlight(REPLY, WORDS, 11)).toBeNull()
})

test('a list keeps its lines; only the word changes', async () => {
  const list = '- uno dos\n- tres cuatro'
  expect(highlight(list, 'uno dos tres cuatro'.split(' '), 2)).toBe('- uno dos\n- **`tres`** cuatro')
})

test('line mode marks every word of the sentence', async () => {
  expect(highlight(REPLY, WORDS, 14, 'line')).toContain('**`Fin`** **`de`** **`la`** **`respuesta`**.')
})

test('a block that does not hold the current word is untouched', async () => {
  expect(highlight('Otro bloque distinto.', WORDS, 5)).toBeNull()
})

test('only the message being read is chosen, not a short reply sharing words', async () => {
  const reading = 'Leyendo la última respuesta en voz alta para ver el resaltado nuevo en tu terminal.'.split(' ')
  const real = 'Leyendo la **última** respuesta en voz alta para ver el resaltado nuevo en tu terminal.'
  expect(coverage(real, reading)).toBeGreaterThan(0.9)
  expect(coverage('Leyendo la última respuesta en voz alta.', reading)).toBeLessThan(0.5)
})

test('/aloud suggests its subcommands and their values', async () => {
  expect(complete('/aloud p').map(r => r.text)).toEqual(['play', 'pause', 'provider', 'pronounce'])
  expect(complete('/aloud provider ').map(r => r.text)).toEqual(['edge', 'pocket', 'system'])
  expect(complete('/aloud provider po').map(r => r.text)).toEqual(['pocket'])
  expect(complete('/aloud highlight o').map(r => r.text)).toEqual(['on', 'off'])
  expect(complete('/aloud voice es-MX').map(r => r.text)).toEqual(['es-MX-JorgeNeural', 'es-MX-DaliaNeural'])
  expect(complete('hola /aloud p')).toEqual([])
  expect(complete('/aloud status x')).toEqual([])
})

test('the hint under the prompt shows what /aloud takes next', async () => {
  expect(hintFor('/aloud ')).toContain('→ play · pause · finish')
  expect(hintFor('/aloud provider ')).toBe('/aloud … → edge · pocket · system')
  expect(hintFor('/aloud provider p')).toBe('/aloud … → pocket')
  expect(hintFor('/aloud')).toBeUndefined()
  expect(hintFor('hola')).toBeUndefined()
})



test('a reply with a code block is still recognized as the one being read', async () => {
  const reply = 'Hice los dos commits:\n\n```\n5ba3b0b Plugin: autocomplete and hints; highlight by Markdown only\n5d948a6 Terse English replies and an argument hint\n```\n\nAntes de los commits actualicé el README y el roadmap.'
  const reading = 'Hice los dos commits: Antes de los commits actualicé el README y el roadmap.'.split(' ')
  expect(coverage(reply, reading)).toBeGreaterThan(0.9)
  expect(highlight(reply, reading, 8)).toContain('**`actualicé`**')
})

test('the status line says when Edge is still fetching, and what the reading is doing', async () => {
  const at = (state: string, provider: string | null = 'edge') =>
    statusFor({ id: 1, words: [], index: -1, state, mode: 'word', provider })
  expect(at('loading')).toBe('aloud: fetching audio from Edge…')
  expect(at('loading', 'pocket')).toBe('aloud: preparing pocket…')
  expect(at('playing')).toBe('aloud: reading')
  expect(at('paused')).toContain('paused')
  expect(at('done')).toBeUndefined()
  expect(statusFor(null)).toBeUndefined()
})

test('a word inside bold or italic is marked as code alone, so no asterisks show', async () => {
  const reply = '**Edge es el motor** por defecto y *suena muy natural* siempre.'
  const words = 'Edge es el motor por defecto y suena muy natural siempre.'.split(' ')
  expect(highlight(reply, words, 1)).toBe('**Edge `es` el motor** por defecto y *suena muy natural* siempre.')
  expect(highlight(reply, words, 3)).toBe('**Edge es el `motor`** por defecto y *suena muy natural* siempre.')
  expect(highlight(reply, words, 8)).toBe('**Edge es el motor** por defecto y *suena `muy` natural* siempre.')
  expect(highlight(reply, words, 10)).toBe('**Edge es el motor** por defecto y *suena muy natural* **`siempre`**.')
})

test('a list bullet is not taken for an open italic', async () => {
  expect(highlight('* uno dos tres', ['uno', 'dos', 'tres'], 1)).toBe('* uno **`dos`** tres')
})
