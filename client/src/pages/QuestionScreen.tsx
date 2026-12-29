import { useRef, useState } from 'react'
import { safeRender, type Lang } from '../localization/renderer'
import type { MessageRef, NextStep, Option } from '../api/api_client'
import { errorRef } from '../utils/reply'
import { isCaseGone, NOT_SURE, sendAnswer, TOTAL_QUESTIONS } from '../utils/questionFlow'
import { saveCase, unsentAnswer } from '../utils/savedCase'
import './QuestionScreen.css'

export type Question = Extract<NextStep, { type: 'question' }>
export type GivenAnswer = { question: MessageRef; answer: MessageRef }

type Props = {
  lang: Lang
  caseId: string
  question: Question
  prefer?: string
  onNext: (next: NextStep | null, given: GivenAnswer) => void
  onCaseGone: (err: unknown) => void
}

/** One question. Mount it with key={question_id} so each question starts clean. */
export default function QuestionScreen({ lang, caseId, question, prefer, onNext, onCaseGone }: Props) {
  const [chosen, setChosen] = useState<string | null>(() => {
    const id = unsentAnswer(caseId, question.question_id)
    return question.options.some((o) => o.option_id === id) ? id : null
  })
  // 'failed' keeps the answer locked: it may already have reached the server.
  const [status, setStatus] = useState<'choosing' | 'sending' | 'failed'>('choosing')
  const [error, setError] = useState<MessageRef | null>(null)
  const sending = useRef(false)                   // stops a double tap from sending twice
  const show = (m: MessageRef) => safeRender(m.key, m.params, lang)

  const pictures = question.options.filter((o) => o.option_id !== NOT_SURE)
  const notSure = question.options.find((o) => o.option_id === NOT_SURE)

  async function send() {
    if (!chosen || sending.current) return
    sending.current = true
    setStatus('sending')
    setError(null)
    saveCase(caseId, { questionId: question.question_id, optionId: chosen })
    try {
      const result = await sendAnswer({ caseId, questionId: question.question_id, optionId: chosen }, prefer)
      const picked = question.options.find((o) => o.option_id === chosen)
      if (result.type === 'moved_on') return onNext(result.next, { question: question.text, answer: picked!.label })
      setError(errorRef(result.error))
      setStatus('choosing')
    } catch (e) {
      if (isCaseGone(e)) return onCaseGone(e)
      setError(errorRef(e))
      setStatus('failed')
    } finally {
      sending.current = false
    }
  }

  const optionButton = (o: Option, className: string) => (
    <button key={o.option_id} type="button" className={className} disabled={status !== 'choosing'}
      aria-pressed={chosen === o.option_id} onClick={() => setChosen(o.option_id)}>
      {show(o.label)}
    </button>
  )

  return (
    <section className="stack" aria-busy={status === 'sending'}>
      <p>{safeRender('ui.question.frame', { n: question.question_number, total: TOTAL_QUESTIONS }, lang)}</p>
      <h2>{show(question.text)}</h2>
      {/* Grey placeholder boxes until the team has its own photos. */}
      <div className="question-grid">{pictures.map((o) => optionButton(o, 'choice question-picture'))}</div>
      {notSure && (
        <>
          <p>{safeRender('ui.question.not_sure_hint', {}, lang)}</p>
          {optionButton(notSure, 'choice')}
        </>
      )}
      {error && <p role="alert">{show(error)}</p>}
      {status === 'sending' && <div className="spinner" role="status" />}
      <div className="button-row">
        {status === 'failed'
          ? <button type="button" className="button-main" onClick={send}>{safeRender('common.retry', {}, lang)}</button>
          : <button type="button" className="button-main" onClick={send} disabled={!chosen || status === 'sending'}>
              {safeRender('common.next', {}, lang)}
            </button>}
      </div>
    </section>
  )
}
