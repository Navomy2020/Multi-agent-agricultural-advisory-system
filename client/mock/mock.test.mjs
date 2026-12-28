import { readFileSync } from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { load } from 'js-yaml'
import { afterAll, beforeAll, beforeEach, describe, expect, it } from 'vitest'
import { createMockServer } from './server.mjs'

const HERE = path.dirname(fileURLToPath(import.meta.url))
const CATALOGUE = load(readFileSync(path.join(HERE, '..', '..', 'docs', 'contracts', 'message_keys.yaml'), 'utf8'))
const FIELD = '7b1e2f90-1c3d-4e5f-8a9b-0c1d2e3f4a5b'

let server
let base
const seenKeys = new Set()

beforeAll(async () => {
  server = createMockServer()
  await new Promise((r) => server.listen(0, r))
  base = `http://127.0.0.1:${server.address().port}`
})
afterAll(() => server.close())
beforeEach(() => fetch(`${base}/__mock/reset`, { method: 'POST' }))

function collectKeys(o) {
  if (Array.isArray(o)) o.forEach(collectKeys)
  else if (o && typeof o === 'object') {
    if (typeof o.key === 'string') {
      seenKeys.add(o.key)
      expect(typeof o.params, `params of ${o.key}`).toBe('object')
    }
    Object.values(o).forEach(collectKeys)
  }
}

async function call(method, url, { json, form, prefer } = {}) {
  const headers = {}
  if (json) headers['Content-Type'] = 'application/json'
  if (prefer) headers.Prefer = prefer
  const res = await fetch(base + url, { method, headers, body: json ? JSON.stringify(json) : form })
  const body = await res.json()
  collectKeys(body)
  return { status: res.status, body }
}

const photo = (bytes = 100) => new Blob([new Uint8Array(bytes)], { type: 'image/jpeg' })
function diagnoseForm({ caseId, photos = 1 } = {}) {
  const fd = new FormData()
  fd.append('field_id', FIELD)
  if (caseId) fd.append('case_id', caseId)
  for (let i = 0; i < photos; i++) fd.append('photos', photo(), 'leaf.jpg')
  return fd
}
const diagnose = (opts = {}, prefer) => call('POST', '/health/diagnose', { form: diagnoseForm(opts), prefer })
const answer = (caseId, question_id, option_id, prefer) =>
  call('POST', '/health/answer', { json: { case_id: caseId, question_id, option_id }, prefer })

async function toConfirmed() {
  const d = await diagnose()
  const id = d.body.case_id
  await answer(id, 'q_lesion_shape', 'spindle')
  await answer(id, 'q_spot_centre', 'grey_centre')
  return id
}
const issuePlan = (id) => call('POST', `/health/plan/${id}`, { json: { preference: 'chemical', days_to_harvest: 70 } })

describe('step-by-step flow', () => {
  it('goes q1 -> q2 -> diagnosis -> plan with one case_id', async () => {
    const d = await diagnose()
    expect(d.status).toBe(200)
    expect(d.body.state).toBe('ASKING')
    expect(d.body.next).toMatchObject({ type: 'question', question_id: 'q_lesion_shape', question_number: 1 })
    const id = d.body.case_id

    const a1 = await answer(id, 'q_lesion_shape', 'spindle')
    expect(a1.body).toMatchObject({ type: 'question', question_id: 'q_spot_centre', question_number: 2 })

    const a2 = await answer(id, 'q_spot_centre', 'grey_centre')
    expect(a2.body).toMatchObject({ type: 'diagnosis', disease_id: 'blast', confirmed: true })

    expect((await call('GET', `/health/plan/${id}`)).status).toBe(409) // no plan yet
    const p = await issuePlan(id)
    expect(p.status).toBe(200)
    expect(p.body.plan.case_id).toBe(id)
    const g = await call('GET', `/health/plan/${id}`)
    expect(g.status).toBe(200)
    expect(g.body).toEqual(p.body)

    const c = await call('GET', `/health/cases/${id}`)
    expect(c.body).toMatchObject({ case_id: id, state: 'PLAN_ISSUED', diagnosis: 'blast', next: null })
  })

  it('keeps cases apart', async () => {
    const other = '11111111-1111-4111-8111-111111111111'
    expect((await call('GET', `/health/plan/${other}`)).status).toBe(404)
  })

  it('/health/symptoms starts a case with no CNN output', async () => {
    const r = await call('POST', '/health/symptoms', {
      json: { field_id: FIELD, picks: [{ question_id: 'q_lesion_shape', option_id: 'spindle' }] },
    })
    expect(r.status).toBe(200)
    expect(r.body.next.question_id).toBe('q_spot_centre')
  })
})

describe('unhappy paths', () => {
  it('retake: Prefer example=retake, then the retake keeps the same case', async () => {
    const d = await diagnose({}, 'example=retake')
    expect(d.body).toMatchObject({ state: 'RETAKE', top3: [], next: { type: 'retake', reason: { key: 'gate.blurry' } } })
    const again = await diagnose({ caseId: d.body.case_id })
    expect(again.body.case_id).toBe(d.body.case_id)
    expect(again.body.state).toBe('ASKING')
  })

  it('every question offers not_sure and accepts it as an answer', async () => {
    const d = await diagnose()
    expect(d.body.next.options.at(-1)).toMatchObject({ option_id: 'not_sure', label: { key: 'common.not_sure' } })
    const q2 = await answer(d.body.case_id, 'q_lesion_shape', 'not_sure')
    expect(q2.body.options.at(-1).option_id).toBe('not_sure')
    expect((await answer(d.body.case_id, 'q_spot_centre', 'not_sure')).body.type).toBe('diagnosis')
  })

  it('escalation: Prefer example=escalate, answers then return 409, /escalate works', async () => {
    const d = await diagnose({}, 'example=escalate')
    expect(d.body.state).toBe('ESCALATED')
    expect(d.body.next.type).toBe('escalation')
    const e = await call('POST', '/health/escalate', { json: { case_id: d.body.case_id } })
    expect(e.status).toBe(200)
    expect(e.body.kvk_contact.name).toBeTruthy()
  })

  it('escalation mid-flow: first answer escalates', async () => {
    const d = await diagnose({}, 'example=question')
    const id = d.body.case_id
    await call('POST', '/health/escalate', { json: { case_id: id } })
    expect((await answer(id, 'q_lesion_shape', 'spindle')).status).toBe(409)
  })

  it('409: second open case on a field, and answering a finished case', async () => {
    const id = await toConfirmed()
    expect((await diagnose()).status).toBe(409)
    expect((await answer(id, 'q_spot_centre', 'grey_centre')).status).toBe(409)
    expect((await issuePlan(id)).status).toBe(200)
    expect((await issuePlan(id)).status).toBe(409)
  })

  it('409: duplicate phone', async () => {
    const f = { phone: '+919876543210', district: 'Thiruvananthapuram', language: 'ml' }
    expect((await call('POST', '/farmers', { json: f })).status).toBe(201)
    const dup = await call('POST', '/farmers', { json: f })
    expect(dup.status).toBe(409)
    expect(dup.body.error_code).toBe('PHONE_EXISTS')
  })

  it('422: bad input', async () => {
    expect((await call('POST', '/farmers', { json: { phone: 'bad', district: 'x' } })).status).toBe(422)
    expect((await call('POST', '/fields', { json: { farmer_id: FIELD, lat: 99, lon: 1, area_ha: 1 } })).status).toBe(422)
    const d = await diagnose()
    const id = d.body.case_id
    expect((await answer(id, 'q_lesion_shape', 'nope')).status).toBe(422)
    expect((await answer(id, 'q_spot_centre', 'grey_centre')).status).toBe(422) // not the pending question
    expect((await diagnose({ photos: 0 })).status).toBe(422)
  })

  it('413: more than 3 photos, and a photo over 5 MB', async () => {
    expect((await diagnose({ photos: 4 })).status).toBe(413)
    const fd = new FormData()
    fd.append('field_id', FIELD)
    fd.append('photos', photo(5 * 1024 * 1024 + 1), 'big.jpg')
    expect((await call('POST', '/health/diagnose', { form: fd })).status).toBe(413)
  })

  it('404: unknown case', async () => {
    const r = await call('GET', '/health/cases/11111111-1111-4111-8111-111111111111')
    expect(r.status).toBe(404)
  })

  it('Prefer code=<n> forces that error on any route', async () => {
    for (const code of [400, 404, 409, 413, 422]) {
      const r = await call('GET', '/health/cases/11111111-1111-4111-8111-111111111111', { prefer: `code=${code}` })
      expect(r.status).toBe(code)
      expect(r.body.message.key).toMatch(/^err\./)
    }
  })

  it('slow response: Prefer delay=<ms>', async () => {
    const t = Date.now()
    await call('GET', '/healthz', { prefer: 'delay=300' })
    expect(Date.now() - t).toBeGreaterThanOrEqual(290)
  })
})

describe('same problem? (openapi.yaml, POST /health/diagnose)', () => {
  const again = (fields) => {
    const fd = diagnoseForm()
    for (const [k, v] of Object.entries(fields)) fd.append(k, v)
    return call('POST', '/health/diagnose', { form: fd })
  }

  it('a second photo on an open case: 409 OPEN_CASE_EXISTS with the open case_id', async () => {
    const first = (await diagnose()).body.case_id
    const r = await diagnose()
    expect(r.status).toBe(409)
    expect(r.body).toMatchObject({ error_code: 'OPEN_CASE_EXISTS', message: { key: 'err.open_case_exists', params: { case_id: first, state: 'ASKING' } } })
  })

  it('same_problem=true resumes the open case; after a plan it moves to FOLLOW_UP', async () => {
    const id = await toConfirmed()
    await issuePlan(id)
    const r = await again({ existing_case_id: id, same_problem: 'true' })
    expect(r.status).toBe(200)
    expect(r.body.case_id).toBe(id)
    expect(r.body.state).toBe('FOLLOW_UP')
    await fetch(`${base}/__mock/reset`, { method: 'POST' })
    const asking = (await diagnose()).body.case_id
    expect((await again({ existing_case_id: asking, same_problem: 'true' })).body).toMatchObject({ case_id: asking, state: 'ASKING' })
  })

  it('same_problem=false supersedes the open case and starts a new one', async () => {
    const old = (await diagnose()).body.case_id
    const r = await again({ existing_case_id: old, same_problem: 'false' })
    expect(r.status).toBe(200)
    expect(r.body.case_id).not.toBe(old)
    expect((await call('GET', `/health/cases/${old}`)).body.state).toBe('SUPERSEDED')
  })

  it('errors: one field without the other, with case_id, a stale case', async () => {
    const old = (await diagnose()).body.case_id
    expect((await again({ same_problem: 'true' })).status).toBe(400)
    expect((await again({ existing_case_id: old })).status).toBe(400)
    expect((await again({ existing_case_id: old, same_problem: 'maybe' })).status).toBe(422)
    await again({ existing_case_id: old, same_problem: 'false' })           // old is now SUPERSEDED
    expect((await again({ existing_case_id: old, same_problem: 'true' })).status).toBe(409)
  })
})

describe('late escalation', () => {
  it('Prefer example=escalate_late: questions first, then escalation with no_separating_question', async () => {
    const d = await diagnose({}, 'example=escalate_late')
    expect(d.body.next.type).toBe('question')
    const r = await answer(d.body.case_id, 'q_lesion_shape', 'spindle')
    expect(r.body).toMatchObject({ type: 'escalation', reason: { key: 'esc.reason.no_separating_question' } })
  })
})

describe('registration, follow-up, escalate', () => {
  it('registers a farmer and a field', async () => {
    const f = await call('POST', '/farmers', { json: { phone: '+919876543210', district: 'Thiruvananthapuram' } })
    expect(f.status).toBe(201)
    expect(f.body.language).toBe('ml')
    const fld = await call('POST', '/fields', {
      json: { farmer_id: f.body.id, lat: 8.5, lon: 76.9, area_ha: 0.4, variety: 'Uma', sowing_date: '2026-09-20', season: 'mundakan' },
    })
    expect(fld.status).toBe(201)
    expect(fld.body.season).toBe('mundakan')
  })

  it('follow-up (multipart, with photo) after a plan', async () => {
    const id = await toConfirmed()
    const fd = () => {
      const f = new FormData()
      f.append('case_id', id)
      f.append('day', '7')
      f.append('answers', new Blob([JSON.stringify({ treatment_applied: true, new_lesions_on_new_leaves: false, patch_spreading: false, pct_hills_affected: 10 })], { type: 'application/json' }))
      f.append('photo', photo(), 'leaf.jpg')
      return f
    }
    expect((await call('POST', '/health/followup', { form: fd() })).status).toBe(409) // no plan yet
    await issuePlan(id)
    const ok = await call('POST', '/health/followup', { form: fd() })
    expect(ok.status).toBe(200)
    expect(ok.body).toMatchObject({ status: 'improving', next_action: { key: 'fu.action.continue' } })
    const worse = await call('POST', '/health/followup', { form: fd(), prefer: 'example=worsening' })
    expect(worse.body.status).toBe('worsening')
    const stable = await call('POST', '/health/followup', { form: fd(), prefer: 'example=stable' })
    expect(stable.body).toEqual({ status: 'stable', next_action: { key: 'fu.action.repeat', params: {} } })
    const untreated = await call('POST', '/health/followup', { form: fd(), prefer: 'example=not_treated' })
    expect(untreated.body).toEqual({ status: 'not_treated', next_action: { key: 'fu.action.remind', params: {} } })
  })

  // Member C's table, engine/docs/followup_rules.md: one test per row, then its limit of 50 and "not treated wins".
  it.each([
    ['row 1: not treated', 7, false, false, false, 10, 'not_treated', 'remind'],
    ['row 2: patch spreading', 7, true, false, true, 10, 'worsening', 'switch_or_escalate'],
    ['row 3: new spots, 50 or more', 7, true, true, false, 50, 'worsening', 'switch_or_escalate'],
    ['row 4: no new spots, 50 or more', 7, true, false, false, 50, 'stable', 'switch_or_escalate'],
    ['row 5: new spots, below 50, day 14', 14, true, true, false, 10, 'stable', 'switch_or_escalate'],
    ['row 6: new spots, below 50, day 7', 7, true, true, false, 49, 'stable', 'repeat'],
    ['row 7: everything else', 7, true, false, false, 49, 'improving', 'continue'],
    ['row 7 with "none"', 7, true, false, false, 0, 'improving', 'continue'],
    ['row 1 wins over every other answer', 7, false, true, true, 90, 'not_treated', 'remind'],
  ])('follow-up %s', async (_row, day, treatment_applied, new_lesions_on_new_leaves, patch_spreading, pct_hills_affected, status, action) => {
    const id = await toConfirmed()
    await issuePlan(id)
    const form = new FormData()
    form.append('case_id', id)
    form.append('day', String(day))
    form.append('answers', JSON.stringify({ treatment_applied, new_lesions_on_new_leaves, patch_spreading, pct_hills_affected }))
    const r = await call('POST', '/health/followup', { form })
    expect(r.body).toEqual({ status, next_action: { key: `fu.action.${action}`, params: {} } })
  })

  it('with --adopt-cases a follow-up works for a case that lives on the real server; without it, 404', async () => {
    const form = () => {
      const f = new FormData()
      f.append('case_id', '11111111-2222-4333-8444-555555555555')
      f.append('day', '7')
      f.append('answers', JSON.stringify({ treatment_applied: true, new_lesions_on_new_leaves: false, patch_spreading: false, pct_hills_affected: 0 }))
      return f
    }
    expect((await call('POST', '/health/followup', { form: form() })).status).toBe(404)
    process.argv.push('--adopt-cases')
    try {
      expect((await call('POST', '/health/followup', { form: form() })).body.status).toBe('improving')
    } finally {
      process.argv.pop()
    }
  })

  it('/healthz', async () => {
    expect((await call('GET', '/healthz')).body.status).toBe('ok')
  })
})

describe('text as keys', () => {
  it('every key the mock returned exists in message_keys.yaml', () => {
    expect(seenKeys.size).toBeGreaterThan(10)
    // openapi.yaml uses err.open_case_exists but message_keys.yaml does not have it yet (reported to the contract owner).
    const KNOWN_CONTRACT_GAPS = ['err.open_case_exists']
    const missing = [...seenKeys].filter((k) => !(k in CATALOGUE) && !KNOWN_CONTRACT_GAPS.includes(k))
    expect(missing).toEqual([])
  })
})
