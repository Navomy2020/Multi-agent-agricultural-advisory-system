import { afterEach, expect, it, vi } from 'vitest'
import { confidenceKey } from './confidence'

afterEach(() => vi.restoreAllMocks())

it.each([
  [1, 'very_likely'], [0.85, 'very_likely'],
  [0.8499, 'likely'], [0.849999, 'likely'], [0.6, 'likely'],
  [0.5999, 'possible'], [0, 'possible'],
])('confirmed, %s -> %s', (p, word) => {
  expect(confidenceKey(p, true)).toBe(`dx.confidence.${word}`)
})

it.each([
  [0.99, 'likely'], [0.85, 'likely'], [0.6, 'likely'], [0.5999, 'possible'],
])('not confirmed, %s -> %s, never very likely', (p, word) => {
  expect(confidenceKey(p, false)).toBe(`dx.confidence.${word}`)
})

it.each([NaN, -0.1, 1.01, undefined, null, '0.9'])('%s gives no word and a log line', (p) => {
  const log = vi.spyOn(console, 'error').mockImplementation(() => {})
  expect(confidenceKey(p as number, true)).toBeNull()
  expect(log).toHaveBeenCalledOnce()
})
