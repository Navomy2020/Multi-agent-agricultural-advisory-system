import type { ApiError, DiagnoseResponse, MessageRef } from '../api/api_client'

export type Route =
  | { screen: 'retake'; caseId: string; reason: MessageRef }
  | { screen: 'question'; caseId: string }
  | { screen: 'diagnosis'; caseId: string }
  | { screen: 'escalation'; caseId: string }

export function routeReply(r: Pick<DiagnoseResponse, 'case_id' | 'next'>): Route {
  switch (r.next.type) {
    case 'retake': return { screen: 'retake', caseId: r.case_id, reason: r.next.reason }
    case 'question': return { screen: 'question', caseId: r.case_id }
    case 'diagnosis': return { screen: 'diagnosis', caseId: r.case_id }
    case 'escalation': return { screen: 'escalation', caseId: r.case_id }
  }
}

export function errorRef(err: unknown): MessageRef {
  const e = err as Partial<ApiError>
  if (e?.message_ref) return e.message_ref
  if (e?.error_code === 'TIMEOUT') return { key: 'err.network.timeout' }
  return { key: 'err.network.server_error' }
}