// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import sample from '../../../docs/contracts/plan_sample_blast.json'
import type { NextStep, Plan, PlanStep } from '../api/api_client'
import { render as text, type Lang } from '../localization/renderer'
import { stepDates } from '../utils/planDates'
import { loadPlan, savePlan } from '../utils/savedPlan'
import generated from './fixtures/generator_plans.json'
import PlanScreen, { PlanView } from './PlanScreen'
import { DiagnosisScreen } from './ResultScreens'

const plan = sample as unknown as Plan
const RAW_KEY = /\b[a-z0-9_]+\.[a-z][a-z0-9_]*\b|[{}]/
const show = (over: Partial<Plan> = {}, lang: 'en' | 'ml' = 'en') =>
  render(<PlanView lang={lang} plan={{ ...plan, ...over }} />).container
/** Text of each element, so that neighbouring lines do not run together. */
const lines = (c: Element) => Array.from(c.querySelectorAll('h2, h3, p, li, a'), (e) => e.textContent ?? '')
// Placeholder values: these check the screen only and are not advice.
const spray = (over: Partial<PlanStep> = {}): PlanStep => ({ ...plan.steps[0], ...over })

beforeEach(() => localStorage.clear())
afterEach(() => { cleanup(); vi.restoreAllMocks(); vi.unstubAllGlobals(); vi.useRealTimers() })

// ---- every field of the sample ------------------------------------------------
/** Fields that are NOT on the screen, and why. */
const EXCLUDED: Record<string, string> = {
  plan_schema_version: 'internal: version of the JSON format',
  case_id: 'internal id',
  'steps.0.treatment_id': 'internal id, links to knowledge/treatments.csv',
  'steps.0.action': 'internal: the step text already says what to do',
  'steps.1.action': 'internal: the step text already says what to do',
  'steps.0.water_l': 'null in the sample, so nothing to show (shown when present: see below)',
  'steps.0.phi_warning': 'null in the sample, so nothing to show (shown when present: see below)',
}
const SHOWN: Record<string, string> = {
  disease_id: 'Treatment plan for Rice Blast',
  'field.area_ha': 'Field area: 2 hectares',
  'field.stage_das': 'Crop age: 45 days after sowing',
  'field.days_to_harvest': 'Days to harvest: 70',
  preference: 'Treatment type: Chemical',
  'steps.0.day_offset': 'Day 0: Fri, 4 Dec',
  'steps.0.product': 'Isoprothiolane 40 EC',
  'steps.0.quantity': '1500 ml',
  'steps.0.unit': '1500 ml',
  'steps.0.pop_ref': 'Source: KAU-POP p.35',
  'steps.0.text': 'Day 0: spray Isoprothiolane 40 EC - 1500 ml for your whole field. Mix as the product label says.',
  'steps.1.day_offset': 'Day 7: Fri, 11 Dec',
  'steps.1.text': 'Check the field again on Fri, 11 Dec (Day 7).',
  'preventive.0': 'Raise seedlings in a sun-heated (solarised) nursery bed. This can help against leaf blast.',
  'preventive.1': 'Treat the seed before sowing, as advised in the Package of Practices.',
  next_check_date: 'Day 7: Fri, 11 Dec',
  disclaimer: 'Always read the product label, wear protective gear, and follow the exact dose shown.',
  kcc_number: 'Call Kisan Call Centre (1800-180-1551)',
}
/** Path of every value. A message ({key, params}) counts as one field. */
const paths = (value: unknown, path = ''): string[] =>
  value === null || typeof value !== 'object' || 'key' in value
    ? [path]
    : Object.entries(value).flatMap(([k, v]) => paths(v, path ? `${path}.${k}` : k))

describe('every field of the sample plan', () => {
  it('is either shown or on the list of excluded fields', () => {
    expect([...Object.keys(SHOWN), ...Object.keys(EXCLUDED)].sort()).toEqual(paths(sample).sort())
  })
  it.each(Object.entries(SHOWN))('%s is shown as "%s"', (_path, expected) => {
    expect(lines(show())).toContain(expected)
  })
  it('the excluded ids are really not on the screen', () => {
    const html = show().innerHTML
    expect(html).not.toContain(plan.case_id)
    expect(html).not.toContain('tr_blast_01')
  })
})

describe('text', () => {
  it.each(['en', 'ml'] as const)('no raw key or placeholder (%s)', (lang) => {
    const log = vi.spyOn(console, 'error').mockImplementation(() => {})
    for (const line of lines(show({}, lang))) expect(line).not.toMatch(RAW_KEY)
    expect(log).not.toHaveBeenCalled()
  })
  it('Malayalam view: the product name is as printed, and a browser may not translate it', () => {
    const c = show({}, 'ml')
    const named = Array.from(c.querySelectorAll('p')).filter((p) => p.textContent?.includes('Isoprothiolane 40 EC'))
    expect(named.map((p) => p.getAttribute('translate'))).toEqual(['no', 'no'])
    expect(named[0].textContent).toBe('Isoprothiolane 40 EC')
    expect(screen.getByRole('heading', { level: 2 }).textContent).toContain('Rice Blast')
  })
  it('a step with an unknown key shows the safe text, and the other steps stay', () => {
    vi.spyOn(console, 'error').mockImplementation(() => {})
    const shown = lines(show({ steps: [spray({ text: { key: 'plan.step.nope' } }), plan.steps[1]] }))
    expect(shown).toContain(text('err.text_unavailable'))
    expect(shown).toContain(SHOWN['steps.1.text'])
  })
})

describe('only when present', () => {
  it('harvest warning', () => {
    expect(show().querySelector('.plan-phi')).toBeNull()
    cleanup()
    const phi_warning = { key: 'plan.phi.warning', params: { product: 'PRODUCT X', phi_days: 99 } }
    const c = show({ steps: [spray({ phi_warning }), plan.steps[1]] })
    expect(c.querySelector('.plan-phi')!.textContent).toContain('Do not spray PRODUCT X within 99 days of harvest.')
  })
  it('water amount', () => {
    expect(show().querySelector('.plan-water')).toBeNull()
    cleanup()
    expect(show({ steps: [spray({ water_l: 11 }), plan.steps[1]] }).querySelector('.plan-water')!.textContent)
      .toBe('Water: 11 litres')
  })
  it('crop age, days to harvest and preventive tips', () => {
    const shown = lines(show({ field: { area_ha: 2, stage_das: null, days_to_harvest: null }, preventive: [] })).join('\n')
    expect(shown).not.toMatch(/Crop age|Days to harvest|null/)
    expect(shown).not.toContain(text('plan.prevention.title'))
  })
  it('saved on', () => {
    expect(show().querySelector('.plan-saved')).toBeNull()
    cleanup()
    const { container } = render(<PlanView lang="en" plan={plan} savedOn="2026-12-18" />)
    expect(container.querySelector('.plan-saved')!.textContent).toBe('Saved on Fri, 18 Dec')
  })
})

describe('dates', () => {
  it('are counted from next_check_date, whatever day it is today', () => {
    vi.useFakeTimers()
    for (const now of ['2026-12-04', '2031-06-15']) {
      vi.setSystemTime(new Date(now))
      expect(stepDates(plan)).toEqual(['2026-12-04', '2026-12-11'])
    }
  })
  it('cross a year end', () => {
    const check = { ...plan.steps[1], text: { key: 'plan.recheck.notice', params: { recheck_date: '2027-01-03', day: 7 } } }
    expect(stepDates({ ...plan, next_check_date: '2027-01-03', steps: [plan.steps[0], check] })).toEqual(['2026-12-27', '2027-01-03'])
  })
  it.each([
    ['there is no check step', { steps: [plan.steps[0]] }],
    ['next_check_date and the check step disagree', { next_check_date: '2026-12-12' }],
  ])('are left out when %s', (_why, over) => {
    expect(stepDates({ ...plan, ...over })).not.toContain('2026-12-04')
    expect(lines(show(over)).filter((l) => /^Day \d+: \w{3}, /.test(l))).toEqual([])
  })
  it('steps are shown in day order, then what to do if the problem stays', () => {
    const items = Array.from(show({ steps: [...plan.steps].reverse() }).querySelectorAll('.plan-step'), (e) => e.textContent)
    expect(items).toHaveLength(3)
    expect(items[0]).toContain('Day 0: Fri, 4 Dec')
    expect(items[1]).toContain('Day 7: Fri, 11 Dec')
    expect(items[2]).toBe(text('plan.repeat.ask'))
  })
})

describe('saved plan', () => {
  it('opens only for its own case', () => {
    savePlan('a', plan)
    expect(loadPlan('a')?.plan).toEqual(plan)
    expect(loadPlan('b')).toBeNull()
    expect(loadPlan(undefined)).toBeNull()
  })
  it.each(['not json', 'null', '{"caseId":"a"}'])('damaged storage (%s) is ignored', (raw) => {
    localStorage.setItem('krishimitra.plan', raw)
    expect(loadPlan('a')).toBeNull()
  })
})

// ---- plans made by Member B's generator -----------------------------------------
// fixtures/generator_plans.json is the real output of knowledge/plan/generator.py (field 0.4 ha, today = 2026-12-28).
const PLANS = generated as unknown as Record<string, Plan>
const planOf = (name: keyof typeof generated) => PLANS[name]
const linesOf = (name: keyof typeof generated, lang: Lang = 'en') => lines(show(planOf(name), lang))

describe('plans from the generator', () => {
  it.each(Object.keys(PLANS).flatMap((n) => (['en', 'ml'] as const).map((l) => [n, l] as const)))(
    '%s (%s): every step, tip and disclaimer shows, with no raw key', (name, lang) => {
      const log = vi.spyOn(console, 'error').mockImplementation(() => {})
      const p = PLANS[name]
      const shown = lines(show(p, lang))
      const messages = [...p.steps.map((s) => s.text), ...p.steps.flatMap((s) => s.phi_warning ?? []), ...p.preventive, ...[p.disclaimer].flat()]
      for (const m of messages) expect(shown.some((l) => l.includes(text(m.key, m.params, lang))), m.key).toBe(true)
      for (const line of shown) expect(line).not.toMatch(RAW_KEY)
      expect(shown).not.toContain(text('err.text_unavailable', {}, lang))
      expect(log).not.toHaveBeenCalled()
    })

  it('dates, quantity, unit and water', () => {
    const shown = linesOf('blast_organic')
    expect(shown).toContain('Day 0: Mon, 28 Dec')
    expect(shown).toContain('Day 7: Mon, 4 Jan')
    expect(shown).toContain('Pseudomonas fluorescens')
    expect(shown).toContain('2000 g')
    expect(shown).toContain('Water: 200 litres')
    cleanup()
    expect(linesOf('blast_chemical')).toContain('300 ml')
    cleanup()
    expect(linesOf('brown_spot_any')).toContain('0.8 kg')
  })
  it('the harvest warning (PHI) keeps the product name in Malayalam', () => {
    const warning = show(planOf('tungro_phi'), 'ml').querySelector('.plan-phi')!
    expect(warning.textContent).toContain('Quinalphos 25 EC/AF')
    expect(warning.getAttribute('translate')).toBe('no')
  })
  it('"check your harvest date" comes before the spray on Day 0', () => {
    const steps = Array.from(show(planOf('blast_harvest_unknown')).querySelectorAll('.plan-step'), (e) => e.textContent)
    expect(steps[0]).toContain(text('plan.step.check_harvest_date'))
    expect(steps[1]).toContain('Isoprothiolane 40 EC')
  })
  it('contact KVK with preventive tips: no dose, no safety text for a spray, no "repeat"', () => {
    for (const name of ['tungro_all_dropped', 'hispa_no_treatment'] as const) {
      const c = show(planOf(name))
      expect(lines(c)).toContain(text('plan.step.contact_kvk'))
      expect(lines(c)).toContain(text('plan.prevention.title'))
      expect(lines(c)).not.toContain(text('disclaimer.chemical_safety'))
      expect(lines(c)).not.toContain(text('plan.repeat.ask'))
      expect(c.querySelector('.plan-product, .plan-quantity, .plan-water')).toBeNull()
      cleanup()
    }
  })
  it('downy mildew: contact KVK only, and no empty tips heading', () => {
    const shown = linesOf('downy_mildew')
    expect(shown).toContain('Treatment plan for Downy Mildew')
    expect(shown).toContain(text('plan.step.contact_kvk'))
    expect(shown).not.toContain(text('plan.prevention.title'))
    cleanup()
    expect(linesOf('downy_mildew_organic')).toContain(text('plan.step.no_organic_option'))
  })
})

describe('disclaimer', () => {
  const DRAFT = { key: 'disclaimer.draft_pop_2016' }
  const SAFETY = { key: 'disclaimer.chemical_safety' }
  const disclaimers = (d: Plan['disclaimer']) =>
    Array.from(show({ disclaimer: d }).querySelectorAll('.plan-disclaimer'), (e) => e.textContent)
  it('one object: it is shown', () => expect(disclaimers(SAFETY)).toEqual([text(SAFETY.key)]))
  it('an array: all items are shown, in order', () =>
    expect(disclaimers([DRAFT, SAFETY])).toEqual([text(DRAFT.key), text(SAFETY.key)]))
})

describe('"Sample plan" label', () => {
  const SAMPLE = text('ui.plan.sample_label')
  const reply = (source: string | null, p: Plan) =>
    new Response(JSON.stringify({ plan_id: 'p', plan: p }), { headers: source ? { 'X-Plan-Source': source } : {} })
  const generatorPlan = planOf('blast_chemical')

  it.each([['generator', false], ['stub', true], [null, true]] as const)('X-Plan-Source %s: label %s', async (source, label) => {
    const fetchMock = vi.fn(async (_url: string) => reply(source, generatorPlan))
    vi.stubGlobal('fetch', fetchMock)
    render(<PlanScreen lang="en" caseId="a" />)
    await screen.findByRole('heading', { level: 2 })
    expect(fetchMock.mock.calls[0][0]).toBe('/api/health/plan/a')
    expect(screen.queryByText(SAMPLE) !== null).toBe(label)
  })
  it('POST: a plan just issued by the generator has no label', async () => {
    vi.stubGlobal('fetch', vi.fn(async (_url: string, init?: RequestInit) => init?.method === 'POST'
      ? reply('generator', generatorPlan)
      : new Response(JSON.stringify({ error_code: 'CASE_WRONG_STATE' }), { status: 409 })))
    render(<PlanScreen lang="en" caseId="a" />)
    fireEvent.click(await screen.findByRole('button', { name: text('ui.plan.preference_chemical') }))
    fireEvent.click(screen.getByRole('button', { name: text('ui.plan.harvest_unknown') }))
    fireEvent.click(screen.getByRole('button', { name: text('ui.diagnosis.view_plan_btn') }))
    await screen.findByText('Treatment plan for Rice Blast')
    expect(screen.queryByText(SAMPLE)).toBeNull()
  })
  it.each([[true, false], [false, true], [undefined, true]] as const)(
    'offline copy, saved with fromGenerator %s: opens, label %s', async (fromGenerator, label) => {
      vi.stubGlobal('fetch', vi.fn(async () => { throw new TypeError('Failed to fetch') }))
      savePlan('a', generatorPlan, fromGenerator)
      const { container } = render(<PlanScreen lang="en" caseId="a" />)
      await new Promise((r) => setTimeout(r, 0))
      expect(container.querySelector('.plan-saved')).not.toBeNull()
      expect(screen.getByText('300 ml')).toBeTruthy()
      expect(screen.queryByText(SAMPLE) !== null).toBe(label)
    })
})

it('a healthy crop has no way to the plan screen', () => {
  const healthy: Extract<NextStep, { type: 'diagnosis' }> =
    { type: 'diagnosis', disease_id: 'normal', posterior: 0.99, confirmed: true, name: { key: 'dx.normal' } }
  render(<DiagnosisScreen lang="en" diagnosis={healthy} onSeePlan={() => {}} />)
  expect(screen.queryByRole('button', { name: text('ui.diagnosis.view_plan_btn') })).toBeNull()
})
