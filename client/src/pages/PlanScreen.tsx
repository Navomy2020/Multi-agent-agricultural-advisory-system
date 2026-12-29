import { useEffect, useRef, useState, type ReactNode } from 'react'
import { safeRender, type Lang } from '../localization/renderer'
import { createPlan, getPlan, type ApiError, type MessageRef, type Params, type Plan, type PlanAnswers, type PlanReply, type PlanStep, type Preference } from '../api/api_client'
import { stepDates } from '../utils/planDates'
import { errorRef } from '../utils/reply'
import { loadPlan, savePlan } from '../utils/savedPlan'
import { CallCentre } from './ResultScreens'
import './PlanScreen.css'

// Layout: client/docs/plan_screen.md. The app never works out a dose, a water amount
// or an interval: it shows what the plan says, or nothing.

type Translate = (key: string, params?: Params) => string
const translator = (lang: Lang): Translate => (key, params = {}) => safeRender(key, params, lang)
const isConflict = (e: unknown) => (e as Partial<ApiError>)?.status === 409

type Props = { lang: Lang; caseId: string; prefer?: string; onCheckin?: () => void; onBack?: () => void; onNewScan?: () => void }
type Shown = { plan: Plan; fromGenerator?: boolean; savedOn?: string }     // savedOn: this copy came from the phone

/** The plan of one case. Mount it with key={caseId}. */
export default function PlanScreen({ lang, caseId, prefer, onCheckin, onBack, onNewScan }: Props) {
  const t = translator(lang)
  const [shown, setShown] = useState<Shown | null>(() => loadPlan(caseId))
  const [asking, setAsking] = useState(false)     // no plan yet: the two questions come first
  const [error, setError] = useState<MessageRef | null>(null)
  const [attempt, setAttempt] = useState(0)

  function accept({ plan, fromGenerator }: PlanReply) {
    savePlan(caseId, plan, fromGenerator)
    setShown({ plan, fromGenerator })
  }

  // A saved plan shows at once. The server's copy replaces it when there is internet.
  useEffect(() => {
    let active = true
    getPlan(caseId, prefer).then(
      (r) => { if (active) accept(r) },
      (e) => {
        if (!active) return
        if (isConflict(e)) setAsking(true)
        else setError(errorRef(e))
      },
    )
    return () => { active = false }
    // oxlint-disable-next-line react-hooks/exhaustive-deps -- only on start and on "Try again"
  }, [attempt])

  // The plan opens at the top after the two questions. A later copy from the server does not move the page.
  const hasPlan = shown !== null
  useEffect(() => { document.documentElement.scrollTop = 0 }, [hasPlan])

  const back = (onBack || onNewScan) && (
    <>
      {onBack && <button type="button" onClick={onBack}>{t('common.back')}</button>}
      {onNewScan && <button type="button" onClick={onNewScan}>{t('ui.diagnosis.new_scan_btn')}</button>}
    </>
  )

  if (shown) return (
    <PlanView lang={lang} plan={shown.plan} fromGenerator={shown.fromGenerator} savedOn={shown.savedOn}>
      {/* Always there, also before the check date (whether to wait for that date is still an open question). */}
      {onCheckin && <button type="button" className="button-main" onClick={onCheckin}>{t('ui.checkin.title', { day: 7 })}</button>}
      {back}
    </PlanView>
  )
  if (asking) return <PlanQuestions lang={lang} caseId={caseId} prefer={prefer} onPlan={accept}>{back}</PlanQuestions>
  return (
    <section className="stack" aria-busy={!error}>
      {error
        ? <p role="alert">{t(error.key, error.params)}</p>
        : <div className="spinner" role="status" />}
      <div className="button-row">
        {error && (
          <button type="button" className="button-main" onClick={() => { setError(null); setAttempt((n) => n + 1) }}>
            {t('common.retry')}
          </button>
        )}
        {back}
      </div>
    </section>
  )
}

const PREFERENCES: Preference[] = ['organic', 'chemical', 'any']

type QuestionProps = { lang: Lang; caseId: string; prefer?: string; onPlan: (reply: PlanReply) => void; children: ReactNode }

/** The API issues a plan only after these two answers (POST /health/plan/{case_id}). */
function PlanQuestions({ lang, caseId, prefer, onPlan, children }: QuestionProps) {
  const t = translator(lang)
  const [preference, setPreference] = useState<Preference | null>(null)
  const [days, setDays] = useState('')
  const [unknown, setUnknown] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<MessageRef | null>(null)
  const sending = useRef(false)                   // stops a double tap from sending twice
  const ready = preference !== null && (unknown || /^\d{1,3}$/.test(days))

  async function send() {
    if (!preference || !ready || sending.current) return
    sending.current = true
    setBusy(true)
    setError(null)
    const answers: PlanAnswers = { preference, days_to_harvest: unknown ? null : Number(days) }
    try {
      // 409: an earlier try may have arrived although its reply was lost. Then the plan already exists.
      const reply = await createPlan(caseId, answers, prefer).catch((e) => {
        if (!isConflict(e)) throw e
        return getPlan(caseId, prefer)
      })
      onPlan(reply)
    } catch (e) {
      setError(errorRef(e))
      setBusy(false)
    } finally {
      sending.current = false
    }
  }

  return (
    <section className="stack" aria-busy={busy}>
      <div className="stack-tight">
        <h2>{t('ui.plan.preference_title')}</h2>
        {PREFERENCES.map((p) => (
          <button key={p} type="button" className="choice" disabled={busy} aria-pressed={preference === p}
            onClick={() => setPreference(p)}>{t(`ui.plan.preference_${p}`)}</button>
        ))}
      </div>
      <div className="stack-tight">
        <h2><label htmlFor="plan-days">{t('ui.plan.days_to_harvest_label')}</label></h2>
        <input id="plan-days" className="plan-days" inputMode="numeric" maxLength={3} autoComplete="off" disabled={busy}
          value={days} onChange={(e) => { setDays(e.target.value.trim()); setUnknown(false) }} />
        <button type="button" className="choice" disabled={busy} aria-pressed={unknown}
          onClick={() => { setUnknown(true); setDays('') }}>{t('ui.plan.harvest_unknown')}</button>
      </div>
      {error && <p role="alert">{t(error.key, error.params)}</p>}
      {busy && <div className="spinner" role="status" />}
      <div className="button-row">
        <button type="button" className="button-main" disabled={!ready || busy} onClick={send}>
          {t('ui.diagnosis.view_plan_btn')}
        </button>
        {children}
      </div>
    </section>
  )
}

function StepCard({ step, date, t }: { step: PlanStep; date: string | null; t: Translate }) {
  return (
    <li className="plan-step card stack-tight">
      {date && <h3>{t('plan.step.date', { day: step.day_offset, date })}</h3>}
      {step.product && <p className="plan-product" translate="no">{step.product}</p>}
      {step.quantity != null && step.unit && (
        <p className="plan-quantity">{t('plan.step.quantity', { qty: step.quantity, unit: step.unit })}</p>
      )}
      {step.water_l != null && <p className="plan-water">{t('plan.step.water', { water_l: step.water_l })}</p>}
      {/* translate="no": a browser must not translate the product name inside the sentence. */}
      <p translate="no">{t(step.text.key, step.text.params)}</p>
      {step.phi_warning && (
        <p className="plan-phi" translate="no">
          <span aria-hidden="true">⚠️ </span>{t(step.phi_warning.key, step.phi_warning.params)}
        </p>
      )}
      {step.pop_ref && <p><small>{t('plan.source', { ref: step.pop_ref })}</small></p>}
    </li>
  )
}

/** fromGenerator: only then is the "Sample plan" label left out. If the server did not say, it is a sample. */
type ViewProps = { lang: Lang; plan: Plan; fromGenerator?: boolean; savedOn?: string; children?: ReactNode }

export function PlanView({ lang, plan, fromGenerator = false, savedOn, children }: ViewProps) {
  const t = translator(lang)
  const dates = stepDates(plan)
  const timeline = plan.steps
    .map((step, i) => ({ step, date: dates[i] }))
    .sort((a, b) => a.step.day_offset - b.step.day_offset)
  const canRepeat = ['spray', 'check'].every((a) => plan.steps.some((s) => s.action === a))
  const disclaimers = Array.isArray(plan.disclaimer) ? plan.disclaimer : [plan.disclaimer]
  const { area_ha, stage_das, days_to_harvest } = plan.field
  return (
    <section className="stack">
      {/* Disease names stay in English, also in the Malayalam view (the contract has some in Malayalam). */}
      <h2>{t('plan.header', { disease: safeRender(`dx.${plan.disease_id}`, {}, 'en') })}</h2>
      {!fromGenerator && <p className="plan-sample card" role="note">{t('ui.plan.sample_label')}</p>}
      {savedOn && <p className="plan-saved">{t('plan.saved_on', { date: savedOn })}</p>}
      <div>
        <p>{t('plan.area', { area_ha })}</p>
        {stage_das !== null && <p>{t('plan.stage', { days: stage_das })}</p>}
        {days_to_harvest !== null && <p>{t('plan.harvest', { days: days_to_harvest })}</p>}
        <p>{t('plan.preference', { preference: `ui.plan.preference_${plan.preference}` })}</p>
      </div>
      <ol className="plan-timeline stack">
        {timeline.map(({ step, date }, i) => <StepCard key={i} step={step} date={date} t={t} />)}
        {canRepeat && <li className="plan-step card"><p>{t('plan.repeat.ask')}</p></li>}
      </ol>
      {plan.preventive.length > 0 && (
        <div className="stack-tight">
          <h3>{t('plan.prevention.title')}</h3>
          <ul className="list">
            {plan.preventive.map((m, i) => <li key={i}>{t(m.key, m.params)}</li>)}
          </ul>
        </div>
      )}
      {disclaimers.map((m) => <p key={m.key} className="plan-disclaimer">{t(m.key, m.params)}</p>)}
      <p>{t('disclaimer.kcc', { phone: plan.kcc_number })}</p>
      <CallCentre lang={lang} phone={plan.kcc_number} />
      <p><small>{t('disclaimer.advisory_notice')}</small></p>
      {children && <div className="button-row">{children}</div>}
    </section>
  )
}
