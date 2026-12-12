import { answerQuestion, getCase, type ApiError, type NextStep } from '../api/api_client'

// The API has no "total questions" field, so the total shown to the farmer is
// fixed here. 3 is the engine's cap (max_questions in docs/contracts/ENGINE.md);
// a case can finish earlier. Replace this if the API starts sending a total.
export const TOTAL_QUESTIONS = 3

export const NOT_SURE = 'not_sure'

export type AnswerResult =
  | { type: 'moved_on'; next: NextStep | null }   // null: nothing is pending on this case
  | { type: 'rejected'; error: unknown }          // the server still waits for this question

export const isCaseGone = (err: unknown) => (err as Partial<ApiError>)?.status === 404

/**
 * Send one answer. Throws when it may not have arrived (offline, timeout, 5xx),
 * so the caller can retry with the same answer.
 *
 * If an earlier try did arrive but its reply was lost, the retry is refused
 * because the case has moved on. The case itself then says what comes next.
 */
export async function sendAnswer(
  a: { caseId: string; questionId: string; optionId: string },
  prefer?: string,
): Promise<AnswerResult> {
  try {
    const next = await answerQuestion(
      { case_id: a.caseId, question_id: a.questionId, option_id: a.optionId }, prefer)
    return { type: 'moved_on', next }
  } catch (error) {
    if (![400, 409, 422].includes((error as Partial<ApiError>).status ?? 0)) throw error
    const { next } = await getCase(a.caseId, prefer)
    if (next?.type === 'question' && next.question_id === a.questionId) return { type: 'rejected', error }
    return { type: 'moved_on', next }
  }
}
