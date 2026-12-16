import { afterEach, describe, expect, it, vi } from 'vitest'
// The mock and the API return this same plan (docs/contracts, Member B).
import plan from '../../../docs/contracts/plan_sample_blast.json'
import { MessageError, render, safeRender, type Lang } from './renderer'

type Ref = { key: string; params?: Record<string, string | number> }
const SAFE = render('err.network.server_error')
const RAW_KEY = /\b[a-z0-9_]+\.[a-z][a-z0-9_]*\b|[{}]/

/** Every text the plan screen shows for the sample. */
const planTexts = (lang: Lang) => {
  const refs: Ref[] = [
    { key: 'plan.header', params: { disease: plan.disease_id } },
    { key: 'plan.area', params: { area_ha: plan.field.area_ha } },
    ...(plan.steps.map((s) => s.text) as unknown as Ref[]),
    ...plan.preventive,
    plan.disclaimer,
    { key: 'disclaimer.kcc', params: { phone: plan.kcc_number } },
  ]
  return refs.map((r) => render(r.key, r.params, lang))
}

afterEach(() => vi.restoreAllMocks())

describe('the whole blast sample plan', () => {
  it('reads correctly in English', () => {
    expect(planTexts('en')).toEqual([
      'Treatment plan for Rice Blast',
      'Field area: 2 hectares',
      'Day 0: spray Isoprothiolane 40 EC - 1500 ml for your whole field. Mix as the product label says.',
      'Check the field again on Fri, 11 Dec (Day 7).',
      'Raise seedlings in a sun-heated (solarised) nursery bed. This can help against leaf blast.',
      'Treat the seed before sowing, as advised in the Package of Practices.',
      'Always read the product label, wear protective gear, and follow the exact dose shown.',
      'If you are not sure, call the Kisan Call Centre: 1800-180-1551.',
    ])
  })

  it.each(['en', 'ml'] as const)('shows no raw key or placeholder (%s)', (lang) => {
    for (const text of planTexts(lang)) expect(text).not.toMatch(RAW_KEY)
  })

  it('has Malayalam for every line, and keeps the product name as printed', () => {
    const ml = planTexts('ml')
    ml.forEach((text, i) => {
      expect(text).toMatch(/[ഀ-ൿ]/)
      expect(text).not.toBe(planTexts('en')[i])
    })
    expect(ml[2]).toContain('Isoprothiolane 40 EC')
  })
})

// Placeholder values: these check the sentence only and are not advice.
describe('templates the sample does not use', () => {
  it('spray with water', () => {
    expect(render('plan.step.spray', { day: 1, product: 'PRODUCT X', qty: 2.5, unit: 'unit.kg', water_l: 11 }))
      .toBe('Day 1: spray PRODUCT X – 2.5 kg in 11 litres of water per field.')
  })
  it('cultural step takes its action from another key', () => {
    expect(render('plan.step.cultural', { day: 3, action_text: 'plan.prev.blast.seed_treatment' }))
      .toBe('Day 3: Treat the seed before sowing, as advised in the Package of Practices.')
  })
  it('repeat and harvest warning', () => {
    expect(render('plan.repeat.interval', { interval_days: 99 })).toBe('Repeat after 99 days.')
    expect(render('plan.phi.warning', { product: 'PRODUCT X', phi_days: 99 }))
      .toBe('Do not spray PRODUCT X within 99 days of harvest.')
  })
  it.each([
    ['unit.ml', 'ml'], ['unit.g', 'g'], ['unit.kg', 'kg'], ['unit.litre', 'litre'],
    ['unit.ml_per_ha', 'ml per hectare'], ['unit.g_per_ha', 'g per hectare'],
    ['unit.kg_per_ha', 'kg per hectare'], ['unit.litre_per_ha', 'litres per hectare'],
  ])('%s', (key, text) => expect(render(key)).toBe(text))
})

describe('params', () => {
  const recheck = (recheck_date: string, lang: Lang = 'en') => render('plan.recheck.notice', { recheck_date, day: 7 }, lang)
  const spray = (over: Record<string, string | number>) =>
    render('plan.step.spray_no_water', { day: 0, product: 'PRODUCT X', qty: 1, unit: 'unit.kg', ...over })

  it('dates are friendly in both languages', () => {
    expect(recheck('2026-12-22')).toContain('Tue, 22 Dec')
    expect(recheck('2027-01-01')).toContain('Fri, 1 Jan')
    expect(recheck('2026-12-22', 'ml')).toContain('ചൊവ്വ, ഡിസംബർ 22')
  })
  it.each(['2026-02-30', '22/12/2026', ''])('rejects the bad date "%s"', (d) => {
    expect(() => recheck(d)).toThrow(MessageError)
  })
  it.each([[1500, '1500'], [2.5, '2.5'], [0.625, '0.63'], [0.004, '0.004'], [100, '100']])('quantity %s shows as %s', (qty, text) => {
    expect(spray({ qty })).toContain(`PRODUCT X - ${text} kg`)
  })
  it('a missing water amount is an error, not 0 litres', () => {
    const params = { day: 0, product: 'PRODUCT X', qty: 1, unit: 'unit.kg', water_l: null as unknown as number }
    expect(() => render('plan.step.spray', params)).toThrow(MessageError)
  })
  it('a product name is never looked up, even if it looks like a key', () => {
    expect(spray({ product: 'unit.ml' })).toContain('spray unit.ml -')
  })
  it('a disease can be an id, a key or a name that is already text', () => {
    for (const disease of ['blast', 'dx.blast', 'Rice Blast']) {
      expect(render('plan.header', { disease })).toBe('Treatment plan for Rice Blast')
    }
  })

  it.each([
    ['unit', 'plan.step.spray_no_water', { day: 0, product: 'PRODUCT X', qty: 1, unit: 'unit.bucket' }],
    ['plain unit word', 'plan.step.spray_no_water', { day: 0, product: 'PRODUCT X', qty: 1, unit: 'ml' }],
    ['action', 'plan.step.cultural', { day: 1, action_text: 'plan.cultural.unknown' }],
    ['disease', 'plan.header', { disease: 'unknown_disease' }],
    ['inherited name', 'plan.header', { disease: 'constructor' }],
  ])('an unknown nested %s shows the safe text', (_, key, params) => {
    vi.spyOn(console, 'error').mockImplementation(() => {})
    expect(safeRender(key, params as Record<string, string | number>)).toBe(SAFE)
    expect(safeRender('constructor')).toBe(SAFE)
  })
})
