import { expect, test } from 'claude-code/testing'

import { coverage, split } from './register'

const REPLY = 'Leí las **321 páginas** y comparé el libro.\n\n- La estrategia de `ASO` cambió de 2023 a 2026.\n\nFin.'
// What claude-aloud reads: the same reply with its Markdown stripped.
const WORDS = 'Leí las 321 páginas y comparé el libro. La estrategia de ASO cambió de 2023 a 2026. Fin.'.split(' ')

test('the paragraph being read is cut out, the current word marked', async () => {
  const s = split(REPLY, WORDS, 5)
  expect(s?.before).toBe('')
  expect(s?.paragraph[s.at]).toBe('comparé')
  expect(s?.after.startsWith('- La estrategia')).toBe(true)
})

test('a repeated common word is placed by its neighbours', async () => {
  // "de" appears twice in the second paragraph; index 13 is the one before "2023".
  const s = split(REPLY, WORDS, 13)
  expect(s?.paragraph.slice(s.at, s.at + 3).join('')).toBe('de 2023')
  expect(s?.before).toBe('Leí las **321 páginas** y comparé el libro.')
  expect(s?.after).toBe('Fin.')
})

test('styled words are found too', async () => {
  const s = split(REPLY, WORDS, 11)
  expect(s?.paragraph[s.at]).toBe('`ASO`')
})

test('a block that does not hold the current word is untouched', async () => {
  expect(split('Otro bloque distinto.', WORDS, 5)).toBeNull()
})

test('only the message being read is chosen, not a short reply sharing words', async () => {
  const reading = 'Leyendo la última respuesta en voz alta para ver el resaltado nuevo en tu terminal.'.split(' ')
  const real = 'Leyendo la **última** respuesta en voz alta para ver el resaltado nuevo en tu terminal.'
  expect(coverage(real, reading)).toBeGreaterThan(0.9)
  expect(coverage('Leyendo la última respuesta en voz alta.', reading)).toBeLessThan(0.5)
})

test('line mode lights the whole sentence holding the word', async () => {
  const s = split('Primera frase aquí. Segunda frase con la palabra. Tercera.', 'Primera frase aquí. Segunda frase con la palabra. Tercera.'.split(' '), 5)
  const [from, to] = s?.sentence ?? [0, 0]
  expect(s?.paragraph.slice(from, to + 1).join('')).toBe('Segunda frase con la palabra.')
})
