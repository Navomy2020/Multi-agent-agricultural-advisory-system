// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import sample from '../../../docs/contracts/plan_sample_blast.json'
import type { Plan } from '../api/api_client'
import { render as text, type Lang } from '../localization/renderer'
import { HILL_CHOICES } from '../utils/hills'
import { saveCase } from '../utils/savedCase'
import { savePlan } from '../utils/savedPlan'
import CheckinScreen from './CheckinScreen'
import PhotoFlow from './PhotoFlow'

vi.mock('../utils/image', () => ({             // jsdom has no canvas
  compressImage: async (f: File) => f,
  makeThumb: async () => null,
  PhotoTooLargeError: class extends Error {},
}))

const CASE = 'c0a8b7d6-5e4f-4321-9abc-def012345678'
type Status = 'improving' | 'stable' | 'worsening' | 'not_treated'
/** The pairs in Member C's table (engine/docs/followup_rules.md). */
const RESULTS: [Status, string][] = [
  ['improving', 'continue'], ['stable', 'repeat'], ['stable', 'switch_or_escalate'],
  ['worsening', 'switch_or_escalate'], ['not_treated', 'remind'],
]
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status })
const result = (status: Status, action = RESULTS.find(([s]) => s === status)![1]) =>
  json({ status, next_action: { key: `fu.action.${action}`, params: {} } })
const fetchMock = vi.fn<(url: string, init?: RequestInit) => Promise<Response>>()
const onBack = vi.fn()
const onEscalate = vi.fn()

beforeEach(() => {
  localStorage.clear()
  vi.resetAllMocks()
  vi.stubGlobal('fetch', fetchMock)
  vi.stubGlobal('scrollTo', () => Promise.resolve())   // as in Chrome: it must not become an effect's cleanup
  URL.createObjectURL = () => 'blob:test'
  URL.revokeObjectURL = () => {}
})
afterEach(() => { cleanup(); vi.unstubAllGlobals() })

const show = (lang: Lang = 'en') => render(<CheckinScreen lang={lang} caseId={CASE} onBack={onBack} onEscalate={onEscalate} />)
const button = (key: string, params = {}) => screen.getByRole<HTMLButtonElement>('button', { name: text(key, params) })
const choose = (question: string, answer: string) =>
  fireEvent.click(within(screen.getByRole('group', { name: text(question) })).getByRole('button', { name: text(answer) }))
function answerAll(hills = 'few') {
  choose('ui.checkin.q_treatment_applied', 'common.yes')
  choose('ui.checkin.q_new_lesions', 'common.no')
  choose('ui.checkin.q_patch_spreading', 'common.no')
  choose('ui.checkin.q_hills_picture', `ui.checkin.hills.${hills}`)
}
const sent = (call = 0) => fetchMock.mock.calls[call][1]!.body as FormData

describe('the questions', () => {
  it('nothing is chosen at the start, and all four answers are needed', () => {
    show()
    expect(screen.queryAllByRole('button', { pressed: true })).toEqual([])
    choose('ui.checkin.q_treatment_applied', 'common.yes')
    choose('ui.checkin.q_new_lesions', 'common.no')
    choose('ui.checkin.q_patch_spreading', 'common.no')
    expect(button('common.done').disabled).toBe(true)
    choose('ui.checkin.q_hills_picture', 'ui.checkin.hills.few')
    expect(button('common.done').disabled).toBe(false)
  })

  it('the hills question is five pictures, from none to most, with no number box', () => {
    const { container } = show()
    expect([...container.querySelectorAll('.hills')].map((h) => h.querySelectorAll('.hill-affected').length)).toEqual([0, 1, 3, 6, 9])
    expect(container.querySelector('input:not([type=file])')).toBeNull()
  })

  it.each(HILL_CHOICES)('$id sends $pct, with exactly the four contract fields', async ({ id, pct }) => {
    fetchMock.mockResolvedValue(result('improving'))
    show()
    answerAll(id)
    fireEvent.click(button('common.done'))
    await screen.findByText(text('fu.status.improving'))
    expect(fetchMock.mock.calls[0][0]).toBe('/api/health/followup')
    expect(sent().get('case_id')).toBe(CASE)
    expect(sent().get('day')).toBe('7')
    expect(sent().has('photo')).toBe(false)
    expect(JSON.parse(String(sent().get('answers')))).toEqual({
      treatment_applied: true, new_lesions_on_new_leaves: false, patch_spreading: false, pct_hills_affected: pct,
    })
  })

  it('sends the optional photo', async () => {
    fetchMock.mockResolvedValue(result('improving'))
    const { container } = show()
    answerAll()
    fireEvent.change(container.querySelector('input[type=file]')!, { target: { files: [new File(['x'], 'leaf.jpg', { type: 'image/jpeg' })] } })
    await screen.findByRole('button', { name: text('ui.capture.remove_photo') })
    fireEvent.click(button('common.done'))
    await screen.findByText(text('fu.status.improving'))
    expect(sent().get('photo')).toBeInstanceOf(File)
  })
})

describe('sending', () => {
  it('without internet the answers stay, nothing promises automatic sending, and "Try again" sends them', async () => {
    fetchMock.mockRejectedValueOnce(new TypeError('Failed to fetch')).mockResolvedValueOnce(result('improving'))
    show()
    answerAll('some')
    fireEvent.click(button('common.done'))
    expect((await screen.findByRole('alert')).textContent).toBe(text('err.network.server_error'))
    expect(screen.queryByText(text('err.offline.queued'))).toBeNull()
    expect(screen.getAllByRole('button', { pressed: true })).toHaveLength(4)
    fireEvent.click(button('common.retry'))
    await screen.findByText(text('fu.status.improving'))
    expect(sent(1).get('answers')).toBe(sent(0).get('answers'))
  })

  it('a double tap sends once', async () => {
    fetchMock.mockResolvedValue(result('improving'))
    show()
    answerAll()
    const done = button('common.done')
    fireEvent.click(done)
    fireEvent.click(done)
    await screen.findByText(text('fu.status.improving'))
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })
})

describe('the result', () => {
  it.each(RESULTS.flatMap(([s, a]) => (['en', 'ml'] as const).map((lang) => [s, a, lang] as const)))('%s + %s in %s', async (status, action, lang) => {
    fetchMock.mockResolvedValue(result(status, action))
    const { rerender } = show()
    answerAll()
    fireEvent.click(button('common.done'))
    await screen.findByText(text(`fu.status.${status}`))
    rerender(<CheckinScreen lang={lang} caseId={CASE} onBack={onBack} onEscalate={onEscalate} />)
    expect(screen.getByText(text(`fu.status.${status}`, {}, lang))).toBeTruthy()
    expect(screen.getByText(text(`fu.action.${action}`, {}, lang))).toBeTruthy()
    const officer = screen.queryByRole('button', { name: text('ui.followup_result.escalate_btn', {}, lang) })
    expect(officer !== null).toBe(action === 'switch_or_escalate')
  })
})

describe('from the plan screen', () => {
  const PLAN = sample as unknown as Plan
  const open = () => { saveCase(CASE); savePlan(CASE, PLAN); return render(<PhotoFlow lang="en" fieldId="f" district="Kollam" />) }

  it('the button is there; worsening leads to the escalation screen without calling /health/escalate', async () => {
    fetchMock.mockImplementation(async (url) =>
      url.endsWith('/followup') ? result('worsening')
        : url.includes('/plan/') ? json({ plan_id: 'p', plan: PLAN })
          : json({ case_id: CASE, field_id: 'f', state: 'PLAN_ISSUED', top3: [], next: null }))
    const { container } = open()
    fireEvent.click(button('ui.checkin.title', { day: 7 }))
    answerAll('most')
    fireEvent.click(button('common.done'))
    fireEvent.click(await screen.findByRole('button', { name: text('ui.followup_result.escalate_btn') }))
    expect(screen.getByText(text('esc.reason.worsening'))).toBeTruthy()
    expect(screen.getByText(text('esc.kvk_unavailable'))).toBeTruthy()
    expect(container.innerHTML).not.toContain('0471')
    expect(fetchMock.mock.calls.some(([url]) => url.includes('/escalate'))).toBe(false)
  })

  it('stable + switch_or_escalate: the expert screen does not say that the disease is spreading', async () => {
    fetchMock.mockImplementation(async (url) =>
      url.endsWith('/followup') ? result('stable', 'switch_or_escalate')
        : url.includes('/plan/') ? json({ plan_id: 'p', plan: PLAN })
          : json({ case_id: CASE, field_id: 'f', state: 'PLAN_ISSUED', top3: [], next: null }))
    open()
    fireEvent.click(button('ui.checkin.title', { day: 7 }))
    answerAll('most')
    fireEvent.click(button('common.done'))
    fireEvent.click(await screen.findByRole('button', { name: text('ui.followup_result.escalate_btn') }))
    expect(screen.getByText(text('esc.could_not_be_sure'))).toBeTruthy()
    expect(screen.getByText(text('fu.action.switch_or_escalate'))).toBeTruthy()
    expect(screen.queryByText(text('esc.reason.worsening'))).toBeNull()
  })

  it('a late reply about the case does not close the check-in', async () => {
    let answerCase: (r: Response) => void = () => {}
    fetchMock.mockImplementation((url) =>
      url.includes('/cases/') ? new Promise((r) => { answerCase = r }) : Promise.resolve(json({ plan_id: 'p', plan: PLAN })))
    open()
    fireEvent.click(button('ui.checkin.title', { day: 7 }))
    answerCase(json({ case_id: CASE, field_id: 'f', state: 'PLAN_ISSUED', top3: [], next: null }))
    await waitFor(() => expect(fetchMock).toHaveBeenCalled())
    await new Promise((r) => setTimeout(r, 20))
    expect(screen.getByText(text('ui.checkin.subtitle'))).toBeTruthy()
  })
})
