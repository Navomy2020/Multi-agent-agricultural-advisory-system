import { safeRender, type Lang } from '../localization/renderer'
import type { NextStep } from '../api/api_client'

// Bare end points for the question flow. The full result screens are a later task.

type DiagnosisProps = { lang: Lang; diagnosis: Extract<NextStep, { type: 'diagnosis' }> }

export function DiagnosisScreen({ lang, diagnosis }: DiagnosisProps) {
  const name = safeRender(diagnosis.name.key, diagnosis.name.params, lang)
  // The catalogue has no title for a best guess, so then only the name is shown.
  if (!diagnosis.confirmed) return <section><h2>{name}</h2></section>
  return (
    <section>
      <h2>
        {diagnosis.disease_id === 'normal'
          ? safeRender('dx.result.normal_title', {}, lang)
          : safeRender('dx.result.confirmed_title', { disease: name }, lang)}
      </h2>
    </section>
  )
}

type EscalationProps = { lang: Lang; escalation: Extract<NextStep, { type: 'escalation' }> }

export function EscalationScreen({ lang, escalation }: EscalationProps) {
  const phone = escalation.kcc_number
  return (
    <section>
      <h2>{safeRender('esc.title', {}, lang)}</h2>
      <p>{safeRender(escalation.reason.key, escalation.reason.params, lang)}</p>
      {phone && <p><a href={`tel:${phone}`}>{safeRender('esc.kcc_call_btn', { phone }, lang)}</a></p>}
    </section>
  )
}
