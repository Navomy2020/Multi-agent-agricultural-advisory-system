// @vitest-environment jsdom
// The real screens against the real mock server, on its own free port.
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'
// @ts-expect-error -- plain JS module without types
import { createMockServer } from '../../mock/server.mjs'
import { loadCase } from '../utils/savedCase'
import { render as text } from '../localization/renderer'
import PhotoFlow from './PhotoFlow'

vi.mock('../utils/image', () => ({             // jsdom has no canvas
  compressImage: async (f: File) => f,
  makeThumb: async () => 'data:image/jpeg;base64,AAAA',
  PhotoTooLargeError: class extends Error {},
}))

const FIELD = '7b1e2f90-1c3d-4e5f-8a9b-0c1d2e3f4a5b'
const realFetch = globalThis.fetch
const realOpen = XMLHttpRequest.prototype.open
let server: { listen: (p: number, cb: () => void) => void; close: () => void; address: () => { port: number } }
let base = ''
let answers: { question_id: string; option_id: string }[] = []   // every POST /health/answer that was tried
type Fault = (send: () => Promise<Response>) => Promise<Response>
let faults: Record<string, Fault[]> = {}                          // path prefix -> next faults to apply

const offline: Fault = () => Promise.reject(new TypeError('Failed to fetch'))
const replyLost: Fault = async (send) => { await send(); throw new TypeError('Failed to fetch') }
const reply = (status: number, body: unknown): Fault => async () => new Response(JSON.stringify(body), { status })

beforeAll(async () => {
  server = createMockServer()
  await new Promise<void>((r) => server.listen(0, r))
  base = `http://127.0.0.1:${server.address().port}`
  URL.createObjectURL = () => 'blob:test'
  URL.revokeObjectURL = () => {}
  XMLHttpRequest.prototype.open = function (method: string, url: string | URL) {
    realOpen.call(this, method, String(url).replace(/^\/api/, base), true)
  }
})
afterAll(() => { XMLHttpRequest.prototype.open = realOpen; server.close() })

beforeEach(async () => {
  localStorage.clear()
  answers = []
  faults = {}
  await realFetch(`${base}/__mock/reset`, { method: 'POST' })
  vi.stubGlobal('fetch', (url: string, init: RequestInit = {}) => {
    const path = url.replace(/^\/api/, '')
    if (path === '/health/answer') answers.push(JSON.parse(String(init.body)))
    const send = () => realFetch(base + path, { method: init.method, headers: init.headers, body: init.body })
    const fault = Object.entries(faults).find(([p, f]) => path.startsWith(p) && f.length)?.[1].shift()
    return fault ? fault(send) : send()
  })
})
afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.useRealTimers() })

const open = () => render(<PhotoFlow lang="en" fieldId={FIELD} />)
const button = (key: string) => screen.findByRole<HTMLButtonElement>('button', { name: text(key) })
const tap = async (key: string) => { fireEvent.click(await button(key)) }
const heading = (name: string) => screen.findByRole('heading', { name })
const pressed = async (key: string) => (await button(key)).getAttribute('aria-pressed')
const Q1 = text('q.lesion_shape')
const Q2 = text('q.spot_centre')

async function photoToQ1() {
  const view = open()
  await tap('common.next')
  const input = view.container.querySelector('input[type=file]')!
  fireEvent.change(input, { target: { files: [new File(['x'], 'leaf.jpg', { type: 'image/jpeg' })] } })
  await waitFor(async () => expect((await button('ui.capture.analyze_btn')).disabled).toBe(false))
  await tap('ui.capture.analyze_btn')
  await heading(Q1)
  return view
}
const answer = async (key: string) => { await tap(key); await tap('common.next') }
const reopen = () => { cleanup(); open() }

describe('choosing', () => {
  it('shows the frame, the pictures and a separate Not sure button', async () => {
    const { container } = await photoToQ1()
    expect(screen.getByText('Question 1 of 3')).toBeTruthy()
    expect(container.querySelectorAll('.question-grid button')).toHaveLength(3)
    expect((await button('common.not_sure')).closest('.question-grid')).toBeNull()
  })

  it('a tap only highlights, and can be changed before Next', async () => {
    await photoToQ1()
    expect((await button('common.next')).disabled).toBe(true)
    await tap('opt.lesion_shape.oval')
    await tap('opt.lesion_shape.spindle')
    expect(await pressed('opt.lesion_shape.oval')).toBe('false')
    expect(await pressed('opt.lesion_shape.spindle')).toBe('true')
    expect(answers).toHaveLength(0)
    await tap('common.next')
    await heading(Q2)
    expect(answers.map((a) => a.option_id)).toEqual(['spindle'])
  })

  it('while waiting: spinner, everything locked, a double tap sends once', async () => {
    await photoToQ1()
    let release = () => {}
    faults['/health/answer'] = [(send) => new Promise((r) => { release = () => r(send()) })]
    await tap('opt.lesion_shape.spindle')
    const next = await button('common.next')
    act(() => { next.click(); next.click() })
    expect(screen.getByRole('status')).toBeTruthy()
    expect((await button('opt.lesion_shape.oval')).disabled).toBe(true)
    release()
    await heading(Q2)
    expect(answers).toHaveLength(1)
  })
})

describe('each reply type', () => {
  it('photo -> q1 -> q2 -> diagnosis', async () => {
    await photoToQ1()
    await answer('opt.lesion_shape.spindle')
    await heading(Q2)
    expect(screen.getByText('Question 2 of 3')).toBeTruthy()
    expect((await button('common.next')).disabled).toBe(true)
    await answer('common.not_sure')
    await heading('Rice Blast')
    expect(answers.map((a) => [a.question_id, a.option_id])).toEqual([
      ['q_lesion_shape', 'spindle'], ['q_spot_centre', 'not_sure'],
    ])
  })

  it('escalation', async () => {
    await photoToQ1()
    faults['/health/answer'] = [reply(200, {
      type: 'escalation', reason: { key: 'esc.reason.low_confidence' }, kcc_number: '1800-180-1551',
    })]
    await answer('opt.lesion_shape.streak')
    await heading(text('esc.could_not_be_sure'))
    expect(screen.getByText(text('esc.reason.low_confidence'))).toBeTruthy()
    expect(screen.getByRole('link').getAttribute('href')).toBe('tel:18001801551')
    expect(loadCase()).toBeNull()
  })

  it('escalation shows what the officer needs: the photo, the answer given, the top diseases', async () => {
    const { container } = await photoToQ1()
    faults['/health/answer'] = [reply(200, { type: 'escalation', reason: { key: 'esc.reason.no_separating_question' } })]
    await answer('opt.lesion_shape.streak')
    await heading(text('esc.could_not_be_sure'))
    expect(container.querySelectorAll('.result-photos img')).toHaveLength(1)
    expect(screen.getByText(text('esc.summary_answer_line', { question: Q1, answer: text('opt.lesion_shape.streak') }))).toBeTruthy()
    expect([...container.querySelectorAll('.result-summary ul:last-of-type li')].map((li) => li.textContent))
      .toEqual(['Rice Blast', 'Brown Spot', 'Bacterial Leaf Blight'])
    expect(container.textContent).not.toMatch(/%|0\.\d/)
  })

  it('escalation after a restart: answers are not known, so the block is left out', async () => {
    const first = await photoToQ1()
    const id = loadCase()!.caseId
    first.unmount()
    await realFetch(`${base}/health/escalate`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ case_id: id }) })
    open()
    await heading(text('esc.could_not_be_sure'))
    expect(screen.queryByText(text('esc.summary_answers'))).toBeNull()
    expect(screen.getByText(text('esc.summary_possible'))).toBeTruthy()
  })

  it('a diagnosis that is not confirmed is only called possible', async () => {
    await photoToQ1()
    faults['/health/answer'] = [reply(200, {
      type: 'diagnosis', disease_id: 'blast', posterior: 0.5, confirmed: false, name: { key: 'dx.blast' },
    })]
    await answer('opt.lesion_shape.oval')
    await heading('Rice Blast')
    expect(screen.getByText('Possible')).toBeTruthy()
    expect(screen.queryByRole('button', { name: text('ui.diagnosis.view_plan_btn') })).toBeNull()
  })

  it('after an escalation a new photo check on the same field is accepted', async () => {
    const view = render(<PhotoFlow lang="en" fieldId={FIELD} prefer="example=escalate" />)
    const sendPhoto = async () => {
      await tap('common.next')
      expect(view.container.querySelectorAll('img')).toHaveLength(0)   // the old photos are gone
      const input = view.container.querySelector('input[type=file]')!
      fireEvent.change(input, { target: { files: [new File(['x'], 'leaf.jpg', { type: 'image/jpeg' })] } })
      await waitFor(async () => expect((await button('ui.capture.analyze_btn')).disabled).toBe(false))
      await tap('ui.capture.analyze_btn')
    }
    await sendPhoto()
    await tap('ui.diagnosis.new_scan_btn')
    view.rerender(<PhotoFlow lang="en" fieldId={FIELD} />)
    await sendPhoto()
    await heading(Q1)
  })

  it('retake goes back to the camera with the reason', async () => {
    await photoToQ1()
    faults['/health/answer'] = [reply(200, { type: 'retake', reason: { key: 'gate.blurry' }, requested_part: null })]
    await answer('opt.lesion_shape.oval')
    expect((await screen.findByRole('alert')).textContent).toBe(text('gate.blurry'))
    await button('ui.capture.take_photo_btn')
  })
})

describe('errors', () => {
  it('network error: the answer stays chosen and locked, and retry sends the same one', async () => {
    await photoToQ1()
    faults['/health/answer'] = [offline, offline]
    await answer('opt.lesion_shape.oval')
    await tap('common.retry')
    await waitFor(() => expect(answers).toHaveLength(2))
    expect((await screen.findByRole('alert')).textContent).toBe(text('err.network.server_error'))
    expect(await pressed('opt.lesion_shape.oval')).toBe('true')
    expect((await button('opt.lesion_shape.spindle')).disabled).toBe(true)
    await tap('common.retry')
    await heading(Q2)
    expect(answers.map((a) => a.option_id)).toEqual(['oval', 'oval', 'oval'])
  })

  it('no reply at all: times out with the timeout text', async () => {
    await photoToQ1()
    await tap('opt.lesion_shape.oval')
    const next = await button('common.next')
    vi.stubGlobal('fetch', (_: string, init: RequestInit) => new Promise((_r, reject) => {
      init.signal!.addEventListener('abort', () => reject(new Error('aborted')))
    }))
    vi.useFakeTimers()
    fireEvent.click(next)
    await act(() => vi.advanceTimersByTimeAsync(20000))
    expect(screen.getByRole('alert').textContent).toBe(text('err.network.timeout'))
  })

  it.each([
    ['q1, continues with q2', false],
    ['the last question, continues with the diagnosis', true],
  ])('answer arrived but the reply was lost on %s', async (_name, last) => {
    await photoToQ1()
    if (last) { await answer('opt.lesion_shape.spindle'); await heading(Q2) }
    faults['/health/answer'] = [replyLost]
    await answer(last ? 'opt.spot_centre.grey_centre' : 'opt.lesion_shape.spindle')
    await tap('common.retry')
    await heading(last ? 'Rice Blast' : Q2)
  })

  it('answer refused by the server: shows why and lets the farmer choose again', async () => {
    await photoToQ1()
    faults['/health/answer'] = [reply(422, { error_code: 'VALIDATION_ERROR', message: { key: 'err.validation' } })]
    await answer('opt.lesion_shape.oval')
    expect((await screen.findByRole('alert')).textContent).toBe(text('err.validation'))
    await answer('opt.lesion_shape.spindle')
    await heading(Q2)
  })
})

describe('resume', () => {
  it('reopens on the same question, then finishes', async () => {
    await photoToQ1()
    await answer('opt.lesion_shape.spindle')
    await heading(Q2)
    reopen()
    await heading(Q2)
    expect(screen.getByText('Question 2 of 3')).toBeTruthy()
    await answer('opt.spot_centre.grey_centre')
    await heading('Rice Blast')
  })

  it('an unsent answer is still chosen after reopening, but is not sent by itself', async () => {
    await photoToQ1()
    faults['/health/answer'] = [offline]
    await answer('opt.lesion_shape.oval')
    await button('common.retry')
    reopen()
    await heading(Q1)
    expect(await pressed('opt.lesion_shape.oval')).toBe('true')
    expect(answers).toHaveLength(1)
    await tap('common.next')
    await heading(Q2)
    expect(answers[1].option_id).toBe('oval')
  })

  it('offline: offers retry and keeps the case', async () => {
    await photoToQ1()
    faults['/health/cases/'] = [offline]
    reopen()
    await tap('common.retry')
    await heading(Q1)
  })

  it('case no longer exists: says so and starts from the photo screen', async () => {
    await photoToQ1()
    await realFetch(`${base}/__mock/reset`, { method: 'POST' })
    reopen()
    expect((await screen.findByRole('alert')).textContent).toBe(text('err.not_found'))
    await heading(text('ui.capture.title'))
    expect(loadCase()).toBeNull()
  })
})

describe('treatment plan', () => {
  const PLAN = text('plan.header', { disease: 'blast' })
  const savedLine = () => screen.queryByText(/^Saved on /)
  async function toResult() {
    await photoToQ1()
    await answer('opt.lesion_shape.spindle')
    await heading(Q2)
    await answer('opt.spot_centre.grey_centre')
    await heading('Rice Blast')
  }
  async function toPlanQuestions() {
    await toResult()
    await tap('ui.diagnosis.view_plan_btn')
    await heading(text('ui.plan.preference_title'))
  }
  async function toPlan() {
    await toPlanQuestions()
    await tap('ui.plan.preference_chemical')
    await tap('ui.plan.harvest_unknown')
    await tap('ui.diagnosis.view_plan_btn')
    await heading(PLAN)
  }
  const serverPlan = async () =>
    (await realFetch(`${base}/health/plan/${loadCase()!.caseId}`)).json() as Promise<{ plan: { preference: string; field: { days_to_harvest: number | null } } }>

  it('result -> two questions -> plan -> back -> plan, without asking again', async () => {
    await toPlanQuestions()
    const go = await button('ui.diagnosis.view_plan_btn')
    expect(go.disabled).toBe(true)
    await tap('ui.plan.preference_organic')
    const days = screen.getByLabelText(text('ui.plan.days_to_harvest_label'))
    for (const bad of ['', '-1', '2.5', 'abc']) {
      fireEvent.change(days, { target: { value: bad } })
      expect(go.disabled, bad).toBe(true)
    }
    fireEvent.change(days, { target: { value: '30' } })
    await tap('ui.diagnosis.view_plan_btn')
    await heading(PLAN)
    expect(savedLine()).toBeNull()
    const { plan } = await serverPlan()
    expect([plan.preference, plan.field.days_to_harvest]).toEqual(['organic', 30])
    await tap('common.back')
    await heading('Rice Blast')
    await tap('ui.diagnosis.view_plan_btn')
    await heading(PLAN)
  })

  it('"I do not know" sends null', async () => {
    await toPlan()
    expect((await serverPlan()).plan.field.days_to_harvest).toBeNull()
  })

  it('the plan was issued but the reply was lost: retry shows it', async () => {
    await toPlanQuestions()
    faults['/health/plan/'] = [replyLost]
    await tap('ui.plan.preference_any')
    await tap('ui.plan.harvest_unknown')
    await tap('ui.diagnosis.view_plan_btn')
    expect((await screen.findByRole('alert')).textContent).toBe(text('err.network.server_error'))
    await tap('ui.diagnosis.view_plan_btn')
    await heading(PLAN)
  })

  it('reopened with no internet: the saved plan opens, with the date it was saved', async () => {
    await toPlan()
    cleanup()
    vi.stubGlobal('fetch', vi.fn(() => Promise.reject(new TypeError('Failed to fetch'))))
    await act(async () => { open() })
    expect(screen.getByRole('heading', { name: PLAN })).toBeTruthy()
    expect(savedLine()).toBeTruthy()
    expect(screen.getByText('1500 ml')).toBeTruthy()
    expect(screen.queryByRole('alert')).toBeNull()
  })

  it('reopened with internet: the server copy replaces the saved one', async () => {
    await toPlan()
    reopen()
    expect(savedLine()).toBeTruthy()
    await waitFor(() => expect(savedLine()).toBeNull())
    await heading(PLAN)
  })

  it('reopened with internet but nothing saved: the plan comes from the server', async () => {
    await toPlan()
    localStorage.removeItem('krishimitra.plan')
    reopen()
    await heading(PLAN)
  })

  it('no internet and nothing saved: says so, and retry works', async () => {
    await toResult()
    faults['/health/plan/'] = [offline]
    await tap('ui.diagnosis.view_plan_btn')
    await screen.findByRole('alert')
    await tap('common.retry')
    await heading(text('ui.plan.preference_title'))
  })

  it('a healthy leaf has no way to the plan', async () => {
    await photoToQ1()
    faults['/health/answer'] = [reply(200, {
      type: 'diagnosis', disease_id: 'normal', posterior: 0.95, confirmed: true, name: { key: 'dx.normal' },
    })]
    await answer('opt.lesion_shape.oval')
    await heading(text('dx.normal'))
    // The only button is the way back to a new scan.
    expect(screen.queryAllByRole('button').map((b) => b.textContent)).toEqual([text('ui.diagnosis.new_scan_btn')])
    expect(screen.queryByText(text('ui.diagnosis.view_plan_btn'))).toBeNull()
  })
})

describe('"Is this the same problem?"', () => {
  // An open case on the server, but this phone has forgotten it (new install, cleared data).
  async function forgottenCase() {
    await photoToQ1()
    const oldId = loadCase()!.caseId
    cleanup()
    localStorage.clear()
    const view = open()
    await tap('common.next')
    const input = view.container.querySelector('input[type=file]')!
    fireEvent.change(input, { target: { files: [new File(['y'], 'leaf2.jpg', { type: 'image/jpeg' })] } })
    await waitFor(async () => expect((await button('ui.capture.analyze_btn')).disabled).toBe(false))
    await tap('ui.capture.analyze_btn')
    await heading(text('ui.same_problem.title'))
    return oldId
  }
  const stateOf = async (id: string) => (await (await realFetch(`${base}/health/cases/${id}`)).json()).state

  it('Yes: the open case goes on and no new case starts', async () => {
    const oldId = await forgottenCase()
    await tap('ui.same_problem.yes_btn')
    await heading(Q1)
    expect(loadCase()!.caseId).toBe(oldId)
    expect(await stateOf(oldId)).toBe('ASKING')
  })

  it('No: the open case is superseded and a new case starts', async () => {
    const oldId = await forgottenCase()
    await tap('ui.same_problem.no_btn')
    await heading(Q1)
    expect(loadCase()!.caseId).not.toBe(oldId)
    expect(await stateOf(oldId)).toBe('SUPERSEDED')
  })

  it('shows the earlier photo when the phone still has it', async () => {
    await photoToQ1()
    const oldId = loadCase()!.caseId
    await waitFor(() => expect(localStorage.getItem('krishimitra.thumb.' + oldId)).toBeTruthy())
    cleanup()
    localStorage.removeItem('krishimitra.open_case')
    const view = open()
    await tap('common.next')
    fireEvent.change(view.container.querySelector('input[type=file]')!, { target: { files: [new File(['y'], 'l.jpg', { type: 'image/jpeg' })] } })
    await waitFor(async () => expect((await button('ui.capture.analyze_btn')).disabled).toBe(false))
    await tap('ui.capture.analyze_btn')
    await heading(text('ui.same_problem.title'))
    expect(view.container.querySelector('.same-problem img')).toBeTruthy()
  })

  it('the case closed meanwhile: back to the photos with a message, photos kept', async () => {
    const oldId = await forgottenCase()
    await realFetch(`${base}/health/escalate`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ case_id: oldId }),
    })
    await tap('ui.same_problem.yes_btn')
    await screen.findByText(text('err.case_wrong_state'))
    expect((await button('ui.capture.analyze_btn')).disabled).toBe(false)
  })

  it('Back sends nothing and keeps the photos', async () => {
    await forgottenCase()
    await tap('common.back')
    expect((await button('ui.capture.analyze_btn')).disabled).toBe(false)
  })
})
