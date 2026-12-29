import { safeRender, type Lang } from '../localization/renderer'
import type { MessageRef, NextStep, Params } from '../api/api_client'
import type { KvkContact } from '../utils/kvk'
import { confidenceKey } from '../utils/confidence'
import { KCC_NUMBER, telHref } from '../utils/kcc'
import './ResultScreens.css'

const MAX_POSSIBLE = 3

// Disease names come only from Member B's keys. B has no description for farmers yet,
// so the screen shows a generic line there. Do not write one here.

export function CallCentre({ lang, phone = KCC_NUMBER }: { lang: Lang; phone?: string }) {
  return (
    <div className="stack-tight">
      <a className="button button-main" href={telHref(phone)}>{safeRender('esc.kcc_call_btn', { phone }, lang)}</a>
      <p>{safeRender('esc.kcc_hours', {}, lang)}</p>
    </div>
  )
}

type DiagnosisProps = {
  lang: Lang
  diagnosis: Extract<NextStep, { type: 'diagnosis' }>
  onSeePlan: () => void
  onNewScan?: () => void
}

export function DiagnosisScreen({ lang, diagnosis, onSeePlan, onNewScan }: DiagnosisProps) {
  const confidence = confidenceKey(diagnosis.posterior, diagnosis.confirmed)
  // The API issues a plan only for a confirmed disease, and never for a healthy leaf.
  // The real server sends name.key "disease.<id>"; the contract's disease names are "dx.<id>". Use the contract key.
  const name = diagnosis.name.key.startsWith('dx.') ? diagnosis.name : { key: `dx.${diagnosis.disease_id}`, params: {} }
  const hasPlan = diagnosis.confirmed && diagnosis.disease_id !== 'normal'
  return (
    <section className="stack">
      <p>{safeRender('dx.result.title', {}, lang)}</p>
      <h2>{safeRender(name.key, name.params, lang)}</h2>
      {confidence && <p className="result-confidence">{safeRender(confidence, {}, lang)}</p>}
      <p>{safeRender('dx.details_unavailable', {}, lang)}</p>
      <CallCentre lang={lang} />
      <p><small>{safeRender('disclaimer.advisory_notice', {}, lang)}</small></p>
      <div className="button-row">
        {hasPlan && (
          <button type="button" className="button-main" onClick={onSeePlan}>
            {safeRender('ui.diagnosis.view_plan_btn', {}, lang)}
          </button>
        )}
        {onNewScan && (
          <button type="button" onClick={onNewScan}>{safeRender('ui.diagnosis.new_scan_btn', {}, lang)}</button>
        )}
      </div>
    </section>
  )
}

/** What the farmer shows the officer. All of it was already on the phone: nothing is computed here. */
export type EscalationSummary = {
  photos: string[]                                   // thumbnail URLs
  answers?: { question: MessageRef; answer: MessageRef }[]   // undefined: not known (the app was restarted mid-case)
  possible: string[]                                 // disease ids, best first
}
const NO_SUMMARY: EscalationSummary = { photos: [], answers: [], possible: [] }

type EscalationProps = {
  lang: Lang
  escalation: Extract<NextStep, { type: 'escalation' }>
  summary?: EscalationSummary
  kvk?: KvkContact | null                            // from kvkFor(district); null while the list entry is empty
  onNewScan: () => void
}

/** Shown when the engine escalates, and later when a follow-up says the crop is getting worse. No treatment advice here. */
export function EscalationScreen({ lang, escalation, summary = NO_SUMMARY, kvk = null, onNewScan }: EscalationProps) {
  const t = (key: string, params: Params = {}) => safeRender(key, params, lang)
  const possible = summary.possible.filter((id) => id !== 'normal').slice(0, MAX_POSSIBLE)
  return (
    <section className="stack">
      <h2>{t('esc.could_not_be_sure')}</h2>
      <p>{t(escalation.reason.key, escalation.reason.params)}</p>

      <div className="stack-tight">
        <h3>{t('esc.kcc_heading')}</h3>
        <CallCentre lang={lang} phone={escalation.kcc_number} />
      </div>

      <div className="stack-tight">
        <h3>{t('esc.kvk_heading')}</h3>
        {kvk
          ? <a className="button button-main" href={telHref(kvk.phone)}>{t('esc.kvk_call_btn', { kvk_name: kvk.name, phone: kvk.phone })}</a>
          : <p>{t('esc.kvk_unavailable')}</p>}
      </div>

      <section className="result-summary card stack-tight">
        <h3>{t('esc.summary_heading')}</h3>
        {summary.photos.length > 0 && (
          <>
            <h4>{t('esc.summary_photos')}</h4>
            <div className="result-photos">
              {summary.photos.map((url) => <img key={url} className="thumb" src={url} alt="" />)}
            </div>
          </>
        )}
        {summary.answers && (
          <>
            <h4>{t('esc.summary_answers')}</h4>
            {summary.answers.length === 0
              ? <p>{t('esc.summary_no_answers')}</p>
              : <ul className="list">
                  {summary.answers.map((a) => (
                    <li key={a.question.key}>
                      {t('esc.summary_answer_line', { question: t(a.question.key, a.question.params), answer: t(a.answer.key, a.answer.params) })}
                    </li>
                  ))}
                </ul>}
          </>
        )}
        {possible.length > 0 && (
          <>
            <h4>{t('esc.summary_possible')}</h4>
            <ul className="list">{possible.map((id) => <li key={id}>{t(`dx.${id}`)}</li>)}</ul>
          </>
        )}
      </section>

      <div className="button-row">
        <button type="button" onClick={onNewScan}>{t('ui.diagnosis.new_scan_btn')}</button>
      </div>
    </section>
  )
}
