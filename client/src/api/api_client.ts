// The only address the browser knows. The Vite proxy forwards it to the server chosen in api.config.json.
const BASE = '/api'
export const API_MODE = __API_MODE__

export type Params = Record<string, string | number>
export type MessageRef = { key: string; params?: Params }
export type Option = { option_id: string; label: MessageRef; image_hint_url: string | null }
export type NextStep =
  | { type: 'question'; question_id: string; question_number: number; text: MessageRef; options: Option[] }
  | { type: 'diagnosis'; disease_id: string; posterior: number; confirmed: boolean; name: MessageRef }
  | { type: 'retake'; reason: MessageRef; requested_part: string | null }
  | { type: 'escalation'; reason: MessageRef; kcc_number?: string }
export type DiagnoseResponse = { case_id: string; state: string; top3: { disease_id: string; prob: number }[]; next: NextStep }
export type CaseView = { case_id: string; field_id: string; state: string; top3?: { disease_id: string; prob: number }[]; next: NextStep | null }

// docs/contracts/plan.schema.json
export type Preference = 'organic' | 'chemical' | 'any'
export type PlanStep = {
  day_offset: number
  action: 'spray' | 'cultural' | 'check'
  text: MessageRef
  treatment_id?: string
  product?: string
  quantity?: number
  unit?: string
  water_l?: number | null
  phi_warning?: MessageRef | null
  pop_ref?: string
}
export type Plan = {
  plan_schema_version: string
  case_id: string
  disease_id: string
  field: { area_ha: number; stage_das: number | null; days_to_harvest: number | null }
  preference: Preference
  steps: PlanStep[]
  preventive: MessageRef[]
  next_check_date: string
  disclaimer: MessageRef | MessageRef[]           // the contract has one object; B's generator sends a list
  kcc_number: string
}
/** fromGenerator: the server said so in the header X-Plan-Source. The body has no field for it. */
export type PlanReply = { plan_id: string; plan: Plan; fromGenerator: boolean }
export type PlanAnswers = { preference: Preference; days_to_harvest: number | null }

export type ApiError = Error & { status: number; error_code?: string; message_ref?: MessageRef }

const CALL_TIMEOUT_MS = 20000

type Reply<T> = { body: T; headers: Headers }

const call = async <T>(path: string, init?: RequestInit, prefer?: string): Promise<T> =>
  (await exchange<T>(path, init, prefer)).body

/** fetch that fails like diagnoseUpload: status 0 with code TIMEOUT or NETWORK. */
async function exchange<T>(path: string, init: RequestInit = {}, prefer?: string): Promise<Reply<T>> {
  const abort = new AbortController()
  let timedOut = false
  const timer = setTimeout(() => { timedOut = true; abort.abort() }, CALL_TIMEOUT_MS)
  try {
    return await request<T>(path, { ...init, signal: abort.signal }, prefer)
  } catch (e) {
    if ((e as Partial<ApiError>).status) throw e  // the server answered with an error
    throw apiError(0, timedOut ? 'TIMEOUT' : 'NETWORK')
  } finally {
    clearTimeout(timer)
  }
}

async function request<T>(path: string, init: RequestInit, prefer?: string): Promise<Reply<T>> {
  const headers: Record<string, string> = { ...(init.headers as Record<string, string>) }
  if (prefer) headers['Prefer'] = prefer          // only used with the Prism mock
  const res = await fetch(BASE + path, { ...init, headers })
  if (!res.ok) {
    let body: { error_code?: string; message?: MessageRef } | null = null
    try { body = await res.json() } catch { /* no body */ }
    const err = new Error('http_' + res.status) as ApiError
    err.status = res.status
    err.error_code = body?.error_code
    err.message_ref = body?.message
    throw err
  }
  return { body: await res.json() as T, headers: res.headers }
}

const jsonPost = (data: unknown): RequestInit => ({
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(data),
})

export type Health = { status: string; db?: string }
export const getHealth = () => call<Health>('/healthz')

export const createFarmer = (d: { phone: string; district: string; language: 'ml' | 'en' }, prefer?: string) =>
  call('/farmers', jsonPost(d), prefer)

export const createField = (
  d: { farmer_id: string; lat: number; lon: number; area_ha: number; variety?: string; sowing_date?: string; season?: string },
  prefer?: string
) => call('/fields', jsonPost(d), prefer)

export function diagnose(fieldId: string, photos: File[], prefer?: string) {
  const fd = new FormData()                       // do NOT set Content-Type; the browser adds the boundary
  fd.append('field_id', fieldId)
  photos.slice(0, 3).forEach(p => fd.append('photos', p))
  return call<DiagnoseResponse>('/health/diagnose', { method: 'POST', body: fd }, prefer)
}

export const answerQuestion = (d: { case_id: string; question_id: string; option_id: string }, prefer?: string) =>
  call<NextStep>('/health/answer', jsonPost(d), prefer)

async function planCall(caseId: string, init?: RequestInit, prefer?: string): Promise<PlanReply> {
  const { body, headers } = await exchange<Omit<PlanReply, 'fromGenerator'>>(`/health/plan/${caseId}`, init, prefer)
  return { ...body, fromGenerator: headers.get('X-Plan-Source') === 'generator' }   // no header: treated as a sample
}

/** Issues the plan. 409 if it was already issued: then use getPlan. */
export const createPlan = (caseId: string, answers: PlanAnswers, prefer?: string) =>
  planCall(caseId, jsonPost(answers), prefer)

export const getPlan = (caseId: string, prefer?: string) =>
  planCall(caseId, {}, prefer)

export const getCase = (caseId: string, prefer?: string) =>
  call<CaseView>(`/health/cases/${caseId}`, {}, prefer)

export type FollowupAnswers = {
  treatment_applied: boolean
  new_lesions_on_new_leaves: boolean
  patch_spreading: boolean
  pct_hills_affected: number                      // whole number, 0 to 100
}
export type FollowupReply = { status: 'improving' | 'stable' | 'worsening' | 'not_treated'; next_action: MessageRef }

export function submitFollowup(caseId: string, day: 7 | 14, answers: FollowupAnswers, photo?: File, prefer?: string) {
  const fd = new FormData()
  fd.append('case_id', caseId)
  fd.append('day', String(day))
  fd.append('answers', JSON.stringify(answers))
  if (photo) fd.append('photo', photo)
  return call<FollowupReply>('/health/followup', { method: 'POST', body: fd }, prefer)
}

export const escalate = (caseId: string, prefer?: string) =>
  call('/health/escalate', jsonPost({ case_id: caseId }), prefer)
export type UploadOpts = {
  fieldId: string
  photos: Blob[]
  caseId?: string
  /** After 409 OPEN_CASE_EXISTS: the open case and the farmer's answer. Never sent together with caseId. */
  sameProblem?: { existingCaseId: string; answer: boolean }
  prefer?: string
  onProgress?: (pct: number) => void
  timeoutMs?: number
}

function apiError(status: number, code?: string, ref?: MessageRef): ApiError {
  const err = new Error('http_' + status) as ApiError
  err.status = status
  err.error_code = code
  err.message_ref = ref
  return err
}

export function diagnoseUpload(o: UploadOpts): Promise<DiagnoseResponse> {
  return new Promise((resolve, reject) => {
    const fd = new FormData()
    fd.append('field_id', o.fieldId)
    if (o.caseId) fd.append('case_id', o.caseId)
    else if (o.sameProblem) {
      fd.append('existing_case_id', o.sameProblem.existingCaseId)
      fd.append('same_problem', String(o.sameProblem.answer))
    }
    o.photos.slice(0, 3).forEach((p, i) => fd.append('photos', p, `photo${i + 1}.jpg`))

    const xhr = new XMLHttpRequest()
    xhr.open('POST', BASE + '/health/diagnose')
    if (o.prefer) xhr.setRequestHeader('Prefer', o.prefer)
    xhr.timeout = o.timeoutMs ?? 60000   // the real server runs the model on a CPU
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable) o.onProgress?.(Math.round((e.loaded / e.total) * 100))
    }
    xhr.onload = () => {
      let body: { error_code?: string; message?: MessageRef } | null = null
      try { body = JSON.parse(xhr.responseText) } catch { /* no body */ }
      if (xhr.status >= 200 && xhr.status < 300) resolve(body as unknown as DiagnoseResponse)
      else reject(apiError(xhr.status, body?.error_code, body?.message))
    }
    xhr.onerror = () => reject(apiError(0, 'NETWORK'))
    xhr.ontimeout = () => reject(apiError(0, 'TIMEOUT'))
    xhr.send(fd)
  })
}