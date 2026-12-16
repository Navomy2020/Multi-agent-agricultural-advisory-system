// What the renderer must guarantee on a farmer's phone.
import { load } from 'js-yaml'
import { afterEach, describe, expect, it, vi } from 'vitest'
import contractRaw from './message_keys.yaml?raw'
import pendingRaw from './pending_keys.yaml?raw'
import { mergeCatalogs, MessageError, render, safeRender, type Lang } from './renderer'

type Entry = { en: string; ml?: string; ml_status?: string; params?: Record<string, string> }
const contract = load(contractRaw) as Record<string, Entry>
const pending = load(pendingRaw) as Record<string, Entry>

afterEach(() => vi.restoreAllMocks())

const qty = (value: string | number, lang: Lang) =>
  render('plan.step.spray_no_water', { day: 0, product: 'PRODUCT X', qty: value, unit: 'unit.kg' }, lang)

describe.each(['en', 'ml'] as const)('numbers (%s)', (lang) => {
  it.each([
    [2.5, '2.5'], ['2.50', '2.5'], [1500, '1500'], [150000, '150000'], [12345678, '12345678'], [1234567.25, '1234567.25'],
  ])('%s shows as %s, in Western digits', (value, text) => {
    const shown = qty(value, lang)
    expect(shown.match(/\d[\d.,]*/g)).toContain(text)
    expect(shown).not.toMatch(/[൦-൯]/)
  })
  it('area is in hectares: DECISIONS.md does not ask for cents', () => {
    const area = (area_ha: number) => render('plan.area', { area_ha }, lang).match(/\d[\d.]*/)![0]
    expect([2, 0.08, 0.4047, 12.5].map(area)).toEqual(['2', '0.08', '0.4047', '12.5'])
  })
})

it.each([NaN, Infinity, 2.5, '', 'abc'])('a whole-number param rejects %s', (n) => {
  expect(() => render('plan.repeat.interval', { interval_days: n })).toThrow(MessageError)
})

describe('missing text', () => {
  it('missing Malayalam falls back to English', () => {
    expect(render('dx.brown_spot', {}, 'ml')).toBe('Brown Spot')
  })
  it.each(['en', 'ml'] as const)('an unknown key gives the safe message, and only the log has the key (%s)', (lang) => {
    const log = vi.spyOn(console, 'error').mockImplementation(() => {})
    const shown = safeRender('nope.nothing', {}, lang)
    expect(shown).toBe(pending['err.text_unavailable'][lang])
    expect(String(log.mock.calls[0][0])).toContain('nope.nothing')
  })
})

describe('pending_keys.yaml', () => {
  it('the contract wins; pending only fills gaps', () => {
    const merged = mergeCatalogs(
      { a: { en: 'A', ml: 'contract' }, b: { en: 'B', ml: '' } },
      { a: { en: 'X', ml: 'X' }, b: { en: 'X', ml: 'filled' }, c: { en: 'C' } },
    )
    expect(merged).toEqual({ a: { en: 'A', ml: 'contract' }, b: { en: 'B', ml: 'filled' }, c: { en: 'C' } })
  })
  it('has no English that differs from the contract, and only draft Malayalam', () => {
    for (const [key, entry] of Object.entries(pending)) {
      if (contract[key]) expect(entry.en, key).toBe(contract[key].en)
      expect(entry.ml_status, key).toBe(entry.ml ? 'draft' : 'empty')
    }
  })
})
