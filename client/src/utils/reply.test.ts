import { describe, it, expect } from 'vitest'
import { errorRef, routeReply } from './reply'
import type { DiagnoseResponse } from '../api/api_client'

const base = { case_id: 'c1', state: 'X', top3: [] }

describe('routeReply', () => {
  it('goes back to the camera on a retake and keeps the reason', () => {
    const r = { ...base, next: { type: 'retake', reason: { key: 'gate.blurry' }, requested_part: 'leaf' } } as DiagnoseResponse
    expect(routeReply(r)).toEqual({ screen: 'retake', caseId: 'c1', reason: { key: 'gate.blurry' } })
  })
  it('goes to the question screen', () => {
    const r = { ...base, next: { type: 'question' } } as unknown as DiagnoseResponse
    expect(routeReply(r).screen).toBe('question')
  })
  it('handles diagnosis and escalation', () => {
    expect(routeReply({ ...base, next: { type: 'diagnosis' } } as unknown as DiagnoseResponse).screen).toBe('diagnosis')
    expect(routeReply({ ...base, next: { type: 'escalation' } } as unknown as DiagnoseResponse).screen).toBe('escalation')
  })
})

describe('errorRef', () => {
  it('uses the key the server sent', () => {
    expect(errorRef({ message_ref: { key: 'err.case_wrong_state' } })).toEqual({ key: 'err.case_wrong_state' })
  })
  it('maps a timeout', () => {
    expect(errorRef({ error_code: 'TIMEOUT' })).toEqual({ key: 'err.network.timeout' })
  })
  it('falls back to the generic server error', () => {
    expect(errorRef(new Error('x'))).toEqual({ key: 'err.network.server_error' })
  })
})