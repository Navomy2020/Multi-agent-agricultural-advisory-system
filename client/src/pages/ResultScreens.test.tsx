// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { load } from 'js-yaml'
import { afterEach, describe, expect, it, vi } from 'vitest'
import classNames from '../../../disease_classifier_v1/class_names.json'
import bRaw from '../../../docs/contracts/message_keys_b.yaml?raw'
import { render as text } from '../localization/renderer'
import { DiagnosisScreen, EscalationScreen, PlanPlaceholder } from './ResultScreens'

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

describe('not sure', () => {
  it.each(['low_confidence', 'no_separating_question', 'ood'])('%s: reason, what to do, and the call button', (reason) => {
    const onNewScan = vi.fn()
    render(<EscalationScreen lang="ml" onNewScan={onNewScan}
      escalation={{ type: 'escalation', reason: { key: `esc.reason.${reason}` } }} />)   // the API may omit kcc_number
    expect(screen.getByRole('heading').textContent).toBe(text('esc.not_sure_title', {}, 'ml'))
    expect(screen.getByText(text(`esc.reason.${reason}`, {}, 'ml'))).toBeTruthy()
    expect(screen.getByText(text('esc.next_step', {}, 'ml'))).toBeTruthy()
    expect(screen.getByText(text('esc.kcc_hours', {}, 'ml'))).toBeTruthy()
    const call = screen.getByRole('link')
    expect(call.getAttribute('href')).toBe('tel:18001801551')
    expect(call.textContent).toContain('1800-180-1551')
    fireEvent.click(screen.getByRole('button'))
    expect(onNewScan).toHaveBeenCalledOnce()
  })
})

it('no screen shows advice that has no source', () => {
  render(<>
    <DiagnosisScreen lang="en" diagnosis={diagnosis()} onSeePlan={() => {}} />
    <DiagnosisScreen lang="en" diagnosis={diagnosis({ disease_id: 'normal', name: { key: 'dx.normal' } })} onSeePlan={() => {}} />
    <EscalationScreen lang="en" onNewScan={() => {}} escalation={{ type: 'escalation', reason: { key: 'esc.reason.ood' } }} />
    <PlanPlaceholder lang="en" onBack={() => {}} />
  </>)
  for (const key of ['dx.result.normal_title', 'dx.result.normal_body', 'dx.result.confirmed_body', 'esc.subtitle']) {
    expect(screen.queryByText(text(key)), key).toBeNull()
  }
})
