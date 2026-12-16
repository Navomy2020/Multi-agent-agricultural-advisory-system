import { safeRender, type Lang } from '../localization/renderer'
import type { NextStep } from '../api/api_client'
import { confidenceKey } from '../utils/confidence'
import { KCC_NUMBER, telHref } from '../utils/kcc'
import './ResultScreens.css'

// Disease names come only from Member B's keys. B has no description for farmers yet,
// so the screen shows a generic line there. Do not write one here.

function CallCentre({ lang, phone = KCC_NUMBER }: { lang: Lang; phone?: string }) {
  return (
    <div>
      <a className="result-call" href={telHref(phone)}>{safeRender('esc.kcc_call_btn', { phone }, lang)}</a>
      <p>{safeRender('esc.kcc_hours', {}, lang)}</p>
    </div>
  )
}

type DiagnosisProps = {
  lang: Lang
  diagnosis: Extract<NextStep, { type: 'diagnosis' }>
  onSeePlan: () => void
}

export function DiagnosisScreen({ lang, diagnosis, onSeePlan }: DiagnosisProps) {
  const confidence = confidenceKey(diagnosis.posterior, diagnosis.confirmed)
  // The API issues a plan only for a confirmed disease, and never for a healthy leaf.
  const hasPlan = diagnosis.confirmed && diagnosis.disease_id !== 'normal'
  return (
    <section className="result">
      <p>{safeRender('dx.result.title', {}, lang)}</p>
      <h2>{safeRender(diagnosis.name.key, diagnosis.name.params, lang)}</h2>
      {confidence && <p className="result-confidence">{safeRender(confidence, {}, lang)}</p>}
      <p>{safeRender('dx.details_unavailable', {}, lang)}</p>
      {hasPlan && (
        <button type="button" className="result-main" onClick={onSeePlan}>
          {safeRender('ui.diagnosis.view_plan_btn', {}, lang)}
        </button>
      )}
      <CallCentre lang={lang} />
      <p><small>{safeRender('disclaimer.advisory_notice', {}, lang)}</small></p>
    </section>
  )
}

type EscalationProps = {
  lang: Lang
  escalation: Extract<NextStep, { type: 'escalation' }>
  onNewScan: () => void
}

export function EscalationScreen({ lang, escalation, onNewScan }: EscalationProps) {
  return (
    <section className="result">
      <h2>{safeRender('esc.not_sure_title', {}, lang)}</h2>
      <p>{safeRender(escalation.reason.key, escalation.reason.params, lang)}</p>
      <p>{safeRender('esc.next_step', {}, lang)}</p>
      <CallCentre lang={lang} phone={escalation.kcc_number} />
      <button type="button" onClick={onNewScan}>{safeRender('ui.diagnosis.new_scan_btn', {}, lang)}</button>
    </section>
  )
}

/** Stands in until the real plan screen is built. It calls no API and gives no advice. */
export function PlanPlaceholder({ lang, onBack }: { lang: Lang; onBack: () => void }) {
  return (
    <section className="result">
      <h2>{safeRender('plan.placeholder.title', {}, lang)}</h2>
      <p>{safeRender('plan.placeholder.body', { phone: KCC_NUMBER }, lang)}</p>
      <button type="button" onClick={onBack}>{safeRender('common.back', {}, lang)}</button>
    </section>
  )
}
