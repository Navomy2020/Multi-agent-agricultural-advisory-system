// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { load } from 'js-yaml'
import { afterEach, describe, expect, it, vi } from 'vitest'
import classNames from '../../../disease_classifier_v1/class_names.json'
import bRaw from '../../../docs/contracts/message_keys_b.yaml?raw'
import { render as text } from '../localization/renderer'
import { DiagnosisScreen, EscalationScreen } from './ResultScreens'

const bKeys = load(bRaw) as Record<string, { en: string }>
const diagnosis = (over = {}) => ({
  type: 'diagnosis' as const, disease_id: 'blast', posterior: 0.87, confirmed: true, name: { key: 'dx.blast' }, ...over,
})
const planButton = (lang: 'en' | 'ml' = 'en') =>
  screen.queryByRole('button', { name: text('ui.diagnosis.view_plan_btn', {}, lang) })

afterEach(() => { cleanup(); vi.restoreAllMocks() })

describe('confirmed result', () => {
  it.each(['en', 'ml'] as const)('shows the name, the word, the generic line and the plan button (%s)', (lang) => {
    const onSeePlan = vi.fn()
    render(<DiagnosisScreen lang={lang} diagnosis={diagnosis()} onSeePlan={onSeePlan} />)
    expect(screen.getByRole('heading').textContent).toBe(text('dx.blast', {}, lang))
    expect(screen.getByText(text('dx.confidence.very_likely', {}, lang))).toBeTruthy()
    expect(screen.getByText(text('dx.details_unavailable', {}, lang))).toBeTruthy()
    fireEvent.click(planButton(lang)!)
    expect(onSeePlan).toHaveBeenCalledOnce()
  })

  it.each(['en', 'ml'] as const)('never shows the probability (%s)', (lang) => {
    for (const posterior of [0.87, 0.6, 0.123]) {
      const { container } = render(<DiagnosisScreen lang={lang} diagnosis={diagnosis({ posterior })} onSeePlan={() => {}} />)
      expect(container.innerHTML).not.toMatch(/%|0\.\d|\b(87|60|12)\b/)
      cleanup()
    }
  })

  it.each(classNames)('%s: the name is exactly Member B\'s text', (id) => {
    render(<DiagnosisScreen lang="en" diagnosis={diagnosis({ disease_id: id, name: { key: `dx.${id}` } })} onSeePlan={() => {}} />)
    expect(screen.getByRole('heading').textContent).toBe(bKeys[`dx.${id}`].en)
    expect(planButton() === null).toBe(id === 'normal')
  })

  it('an unknown disease key shows the safe text', () => {
    vi.spyOn(console, 'error').mockImplementation(() => {})
    const { container } = render(<DiagnosisScreen lang="en" diagnosis={diagnosis({ name: { key: 'disease.blast' } })} onSeePlan={() => {}} />)
    expect(screen.getByRole('heading').textContent).toBe(text('err.text_unavailable'))
    expect(container.innerHTML).not.toContain('disease.blast')
  })
})

describe('escalation screen', () => {
  const summary = {
    photos: ['blob:one', 'blob:two'],
    answers: [
      { question: { key: 'q.lesion_shape' }, answer: { key: 'opt.lesion_shape.spindle' } },
      { question: { key: 'q.spot_centre' }, answer: { key: 'common.not_sure' } },
    ],
    possible: ['blast', 'brown_spot', 'bacterial_leaf_blight', 'tungro'],
  }
  const show = (lang: 'en' | 'ml', reason: string, props = {}) => render(
    <EscalationScreen lang={lang} onNewScan={() => {}} summary={summary}
      escalation={{ type: 'escalation', reason: { key: `esc.reason.${reason}` } }} {...props} />)   // the API may omit kcc_number

  it.each(['en', 'ml'] as const)('says it could not be sure and offers the Kisan Call Centre (%s)', (lang) => {
    show(lang, 'low_confidence')
    expect(screen.getByRole('heading', { level: 2 }).textContent).toBe(text('esc.could_not_be_sure', {}, lang))
    const call = screen.getByRole('link', { name: text('esc.kcc_call_btn', { phone: '1800-180-1551' }, lang) })
    expect(call.getAttribute('href')).toBe('tel:18001801551')
    expect(screen.getByText(text('esc.kcc_hours', {}, lang))).toBeTruthy()
  })
  it('English wording is the one the team asked for', () => {
    expect(text('esc.could_not_be_sure')).toBe('We could not be sure. Please get expert help.')
  })

  it.each(['low_confidence', 'no_separating_question', 'worsening'])('reason %s renders its own text, not a key', (reason) => {
    const { container } = show('en', reason)
    expect(screen.getByText(text(`esc.reason.${reason}`))).toBeTruthy()
    expect(container.textContent).not.toMatch(/\b(esc|dx|q|opt|ui)\.[a-z_]+/)
  })

  it('a KVK entry without a verified number shows no KVK call button', () => {
    show('en', 'low_confidence', { kvk: null })
    expect(screen.getAllByRole('link')).toHaveLength(1)
    expect(screen.getByText(text('esc.kvk_unavailable'))).toBeTruthy()
  })
  it('a verified KVK entry gets its own call button', () => {
    show('en', 'low_confidence', { kvk: { name: 'KVK Test', phone: '0471 000 0000' } })
    const links = screen.getAllByRole('link')
    expect(links).toHaveLength(2)
    expect(links[1].getAttribute('href')).toBe('tel:04710000000')
    expect(links[1].textContent).toBe('Call KVK Test (0471 000 0000)')
  })

  it.each(['en', 'ml'] as const)('"Show this to the officer": photos, answers and the top 3 names (%s)', (lang) => {
    const { container } = show(lang, 'no_separating_question')
    expect(screen.getByText(text('esc.summary_heading', {}, lang))).toBeTruthy()
    expect(container.querySelectorAll('.result-photos img')).toHaveLength(2)
    expect(screen.getByText(text('esc.summary_answer_line', { question: text('q.lesion_shape', {}, lang), answer: text('opt.lesion_shape.spindle', {}, lang) }, lang))).toBeTruthy()
    expect(screen.getByText(text('esc.summary_answer_line', { question: text('q.spot_centre', {}, lang), answer: text('common.not_sure', {}, lang) }, lang))).toBeTruthy()
    const names = [...container.querySelectorAll('.result-summary ul:last-of-type li')].map((li) => li.textContent)
    expect(names).toEqual(['blast', 'brown_spot', 'bacterial_leaf_blight'].map((id) => text(`dx.${id}`, {}, lang)))
  })
  it('the summary has no percentages and no probabilities', () => {
    const { container } = show('en', 'low_confidence')
    expect(container.innerHTML).not.toMatch(/%|\b0\.\d/)
  })
  it('no photos, no answers: says so instead of leaving a blank', () => {
    const { container } = show('en', 'low_confidence', { summary: { photos: [], answers: [], possible: [] } })
    expect(container.querySelector('.result-photos')).toBeNull()
    expect(screen.getByText(text('esc.summary_no_answers'))).toBeTruthy()
  })
  it('answers not known (app restarted mid-case): the answers block is left out, not shown as empty', () => {
    show('en', 'low_confidence', { summary: { photos: [], possible: ['blast'] } })
    expect(screen.queryByText(text('esc.summary_answers'))).toBeNull()
    expect(screen.queryByText(text('esc.summary_no_answers'))).toBeNull()
  })
  it('"healthy" is not listed as a possible disease', () => {
    show('en', 'low_confidence', { summary: { photos: [], answers: [], possible: ['normal', 'blast'] } })
    expect(screen.queryByText(text('dx.normal'))).toBeNull()
    expect(screen.getByText(text('dx.blast'))).toBeTruthy()
  })
  it('new check button calls onNewScan', () => {
    const onNewScan = vi.fn()
    show('en', 'low_confidence', { onNewScan })
    fireEvent.click(screen.getByRole('button', { name: text('ui.diagnosis.new_scan_btn') }))
    expect(onNewScan).toHaveBeenCalledOnce()
  })
  it('gives no treatment advice', () => {
    const { container } = show('en', 'low_confidence')
    expect(container.textContent).not.toMatch(/spray|dose|fungicide|\bml\b|treat/i)
  })
})

it('no screen shows advice that has no source', () => {
  render(<>
    <DiagnosisScreen lang="en" diagnosis={diagnosis()} onSeePlan={() => {}} />
    <DiagnosisScreen lang="en" diagnosis={diagnosis({ disease_id: 'normal', name: { key: 'dx.normal' } })} onSeePlan={() => {}} />
    <EscalationScreen lang="en" onNewScan={() => {}} escalation={{ type: 'escalation', reason: { key: 'esc.reason.ood' } }} />
  </>)
  for (const key of ['dx.result.normal_title', 'dx.result.normal_body', 'dx.result.confirmed_body', 'esc.subtitle']) {
    expect(screen.queryByText(text(key)), key).toBeNull()
  }
})
