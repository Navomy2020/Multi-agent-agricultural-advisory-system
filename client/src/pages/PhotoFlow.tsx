import { useEffect, useRef, useState } from 'react'
import { safeRender, type Lang } from '../localization/renderer'
import { diagnoseUpload, getCase, type MessageRef, type NextStep, type Params } from '../api/api_client'
import { compressImage, makeThumb, PhotoTooLargeError } from '../utils/image'
import { errorRef, routeReply } from '../utils/reply'
import { isCaseGone } from '../utils/questionFlow'
import { clearCase, loadCase, loadThumb, saveCase, saveThumb } from '../utils/savedCase'
import { loadPlan } from '../utils/savedPlan'
import { kvkFor } from '../utils/kvk'
import QuestionScreen, { type GivenAnswer } from './QuestionScreen'
import CheckinScreen from './CheckinScreen'
import PlanScreen from './PlanScreen'
import { DiagnosisScreen, EscalationScreen } from './ResultScreens'
import './PhotoFlow.css'

type Photo = { id: number; file: File; url: string }
type Step = 'resuming' | 'tips' | 'capture' | 'sending' | 'failed' | 'same_problem' | 'retake' | 'question' | 'diagnosis' | 'plan' | 'checkin' | 'escalation'
const MAX_PHOTOS = 3
// docs/design/case_state_machine.md: in these states a plan exists and no step is pending.
const HAS_PLAN = ['PLAN_ISSUED', 'FOLLOW_UP']

export default function PhotoFlow({ lang, fieldId, district, prefer }: { lang: Lang; fieldId: string; district?: string; prefer?: string }) {
  const [resumeId] = useState(() => loadCase()?.caseId)
  const [resumeTry, setResumeTry] = useState(0)
  // A saved plan opens at once, also without internet.
  const [step, setStep] = useState<Step>(() => (loadPlan(resumeId) ? 'plan' : resumeId ? 'resuming' : 'tips'))
  const [photos, setPhotos] = useState<Photo[]>([])
  const [pct, setPct] = useState(0)
  const [caseId, setCaseId] = useState<string | undefined>(resumeId)
  const [message, setMessage] = useState<MessageRef | null>(null)
  const [next, setNext] = useState<NextStep | null>(null)
  const [busy, setBusy] = useState(false)
  // For "Show this to the officer". answers is undefined when the app was restarted mid-case: we do not know them.
  const [top3, setTop3] = useState<{ disease_id: string }[]>([])
  const [answers, setAnswers] = useState<GivenAnswer[] | undefined>(() => (resumeId ? undefined : []))
  // 409 OPEN_CASE_EXISTS: the earlier case the farmer is asked about. The photos stay in `photos`.
  const [openCase, setOpenCase] = useState<{ id: string; thumb: string | null } | null>(null)
  const sameAnswer = useRef<boolean | undefined>(undefined)   // kept so "Try again" repeats the same answer
  const nextId = useRef(1)
  const t = (key: string, params: Params = {}) => safeRender(key, params, lang)
  const show = (m: MessageRef | null) => (m ? t(m.key, m.params) : null)

  // The app was closed with a case open: ask the server where that case is now.
  useEffect(() => {
    if (!resumeId) return
    let active = true
    getCase(resumeId, prefer).then(
      (c) => {
        if (!active) return
        setTop3(c.top3 ?? [])
        if (!c.next && HAS_PLAN.includes(c.state)) setStep((s) => (s === 'checkin' ? s : 'plan'))   // a late reply must not close the check-in
        else goTo(c.case_id, c.next)
      },
      (e) => {
        if (!active) return
        if (isCaseGone(e)) startOver(errorRef(e))
        else setMessage(errorRef(e))
      },
    )
    return () => { active = false }
    // oxlint-disable-next-line react-hooks/exhaustive-deps -- only on start and on "Try again"
  }, [resumeTry])

  // A new page opens at the top. `next` is there for one question after another.
  useEffect(() => { document.documentElement.scrollTop = 0 }, [step, next])

  function startOver(reason: MessageRef | null) {
    clearCase()
    setCaseId(undefined)
    setNext(null)
    setTop3([])
    setAnswers([])
    setMessage(reason)
    setStep('tips')
  }

  function goTo(id: string, step: NextStep | null) {
    if (!step) return startOver(null)
    const route = routeReply({ case_id: id, next: step })
    setCaseId(id)
    setNext(step)
    setMessage(route.screen === 'retake' ? route.reason : null)
    if (route.screen === 'retake') clearPhotos()
    if (route.screen === 'escalation') clearCase()      // closed for the app: a new check can start
    else if (loadCase()?.caseId !== id) saveCase(id)    // keep an unsent answer that is already saved
    setStep(route.screen)
  }

  async function addFiles(list: FileList | null) {
    if (!list) return
    const room = MAX_PHOTOS - photos.length
    if (room <= 0) { setMessage({ key: 'ui.capture.max_photos', params: { max: MAX_PHOTOS } }); return }
    setBusy(true)
    setMessage({ key: 'ui.uploading.compressing' })
    try {
      const added: Photo[] = []
      for (const f of Array.from(list).slice(0, room)) {
        const file = await compressImage(f)
        added.push({ id: nextId.current++, file, url: URL.createObjectURL(file) })
      }
      setPhotos((p) => [...p, ...added])
      setMessage(null)
    } catch (e) {
      setMessage(e instanceof PhotoTooLargeError
        ? { key: 'err.image_too_large', params: { max_mb: 5 } }
        : { key: 'err.upload.invalid_image' })
    } finally {
      setBusy(false)
    }
  }

  function remove(id: number) {
    setPhotos((p) => {
      p.filter((x) => x.id === id).forEach((x) => URL.revokeObjectURL(x.url))
      return p.filter((x) => x.id !== id)
    })
  }

  function clearPhotos() {
    photos.forEach((x) => URL.revokeObjectURL(x.url))
    setPhotos([])
  }

  async function send() {
    const answer = sameAnswer.current
    setStep('sending'); setPct(0); setMessage(null)
    try {
      const res = await diagnoseUpload({
        fieldId, photos: photos.map((p) => p.file), caseId, prefer, onProgress: setPct,
        sameProblem: answer === undefined || !openCase ? undefined : { existingCaseId: openCase.id, answer },
      })
      setTop3(res.top3)
      // A retake keeps its case; "same problem: yes" continues the earlier case, whose answers this phone may not know.
      if (answer === true) setAnswers(undefined)
      else if (!caseId) setAnswers([])
      if (!caseId && answer !== true && photos[0]) {
        makeThumb(photos[0].file).then((t) => { if (t) saveThumb(res.case_id, t) })
      }
      sameAnswer.current = undefined
      setOpenCase(null)
      if (!res.next && HAS_PLAN.includes(res.state)) {   // resumed a case that already has its plan
        setCaseId(res.case_id); saveCase(res.case_id); setStep('plan')
      } else goTo(res.case_id, res.next)
    } catch (e) {
      const err = e as { error_code?: string; message_ref?: MessageRef }
      if (answer === undefined && err.error_code === 'OPEN_CASE_EXISTS' && typeof err.message_ref?.params?.case_id === 'string') {
        const id = err.message_ref.params.case_id
        setOpenCase({ id, thumb: loadThumb(id) })
        setStep('same_problem')
      } else if (answer !== undefined && err.error_code === 'CASE_WRONG_STATE') {
        // The earlier case closed in the meantime: back to the photos, the farmer can send them again.
        sameAnswer.current = undefined
        setOpenCase(null)
        clearCase()
        setMessage(errorRef(e))
        setStep('capture')
      } else {
        setMessage(errorRef(e))
        setStep('failed')
      }
    }
  }

  function answerSame(answer: boolean) {
    sameAnswer.current = answer
    send()
  }

  const msg = show(message)

  // The keys below make each step a new page, so that it fades in (App.css).

  if (step === 'resuming') return (
    <section key="resuming" className="stack" aria-busy={!msg}>
      {msg
        ? <>
            <p role="alert">{msg}</p>
            <div className="button-row">
              <button className="button-main" onClick={() => { setMessage(null); setResumeTry((n) => n + 1) }}>{t('common.retry')}</button>
            </div>
          </>
        : <div className="spinner" role="status" />}
    </section>
  )

  if (step === 'tips') return (
    <section key="tips" className="stack">
      {msg && <p role="alert">{msg}</p>}
      <h2>{t('ui.capture.title')}</h2>
      <ul className="photo-tips card stack">
        <li className="row"><span aria-hidden="true">🍃 </span>{t('ui.capture.tip_single_leaf')}</li>
        <li className="row"><span aria-hidden="true">☀️ </span>{t('ui.capture.tip_good_light')}</li>
        <li className="row"><span aria-hidden="true">✋ </span>{t('ui.capture.tip_steady_focus')}</li>
      </ul>
      <p>{t('ui.capture.camera_why')}</p>
      <div className="button-row">
        <button className="button-main" onClick={() => { setMessage(null); setStep('capture') }}>{t('common.next')}</button>
      </div>
    </section>
  )

  if (step === 'capture' || step === 'retake') return (
    <section key="capture" className="stack">
      <h2>{t('ui.capture.title')}</h2>
      {step === 'retake' && msg && <p role="alert">{msg}</p>}
      <p>{t('ui.capture.photo_count', { n: photos.length, max: MAX_PHOTOS })}</p>
      <div className="photo-list">
        {photos.map((p) => (
          <figure key={p.id} className="stack-tight">
            <img src={p.url} alt="" />
            <button onClick={() => remove(p.id)}>{t('ui.capture.remove_photo')}</button>
          </figure>
        ))}
      </div>
      <div className="stack-tight">
        <label>
          <input type="file" accept="image/*" capture="environment" hidden disabled={busy}
            onChange={(e) => { addFiles(e.target.files); e.target.value = '' }} />
          <span role="button" className="button">{t('ui.capture.take_photo_btn')}</span>
        </label>
        <label>
          <input type="file" accept="image/*" multiple hidden disabled={busy}
            onChange={(e) => { addFiles(e.target.files); e.target.value = '' }} />
          <span role="button" className="button">{t('ui.capture.gallery_btn')}</span>
        </label>
      </div>
      {step === 'capture' && msg && <p role="alert" className={busy ? 'notice' : undefined}>{msg}</p>}
      <div className="button-row">
        <button className="button-main" disabled={busy || photos.length === 0} onClick={() => send()}>{t('ui.capture.analyze_btn')}</button>
      </div>
    </section>
  )

  if (step === 'sending') return (
    <section key="sending" className="stack">
      {/* Upload done, the server is still checking the photo (the real server can take several seconds). */}
      <p role="status">{pct >= 100 ? t('ui.uploading.title') : t('ui.uploading.progress', { pct })}</p>
      {pct >= 100 ? <div className="spinner" /> : <progress value={pct} max={100} />}
    </section>
  )

  if (step === 'failed') return (
    <section key="failed" className="stack">
      <p role="alert">{msg}</p>
      <div className="button-row">
        <button className="button-main" onClick={() => send()}>{t('common.retry')}</button>
        <button onClick={() => { sameAnswer.current = undefined; setOpenCase(null); setStep('capture') }}>{t('common.back')}</button>
      </div>
    </section>
  )

  if (step === 'same_problem' && openCase) return (
    <section key="same_problem" className="stack same-problem">
      {openCase.thumb && <img className="thumb" src={openCase.thumb} alt="" />}
      <h2>{t('ui.same_problem.title')}</h2>
      <div className="button-row">
        <button className="button-main" onClick={() => answerSame(true)}>{t('ui.same_problem.yes_btn')}</button>
        <button className="button-main" onClick={() => answerSame(false)}>{t('ui.same_problem.no_btn')}</button>
        <button onClick={() => { setOpenCase(null); setStep('capture') }}>{t('common.back')}</button>
      </div>
    </section>
  )

  if (step === 'question' && caseId && next?.type === 'question') return (
    <QuestionScreen key={next.question_id} lang={lang} caseId={caseId} question={next} prefer={prefer}
      onNext={(n, given) => { setAnswers((a) => a && [...a, given]); goTo(caseId, n) }} onCaseGone={(e) => startOver(errorRef(e))} />
  )

  if (step === 'diagnosis' && next?.type === 'diagnosis') return (
    <DiagnosisScreen lang={lang} diagnosis={next} onSeePlan={() => setStep('plan')}
      onNewScan={() => { clearPhotos(); startOver(null) }} />
  )
  if (step === 'plan' && caseId) return (
    <PlanScreen key={caseId} lang={lang} caseId={caseId} prefer={prefer} onCheckin={() => setStep('checkin')}
      onNewScan={() => { clearPhotos(); startOver(null) }}
      onBack={next?.type === 'diagnosis' ? () => setStep('diagnosis') : undefined} />
  )
  if (step === 'checkin' && caseId) return (
    <CheckinScreen key={caseId} lang={lang} caseId={caseId} prefer={prefer} onBack={() => setStep('plan')}
      // No POST /health/escalate: the server escalates the case itself when the follow-up says so (rule T19).
      onEscalate={(reason) => goTo(caseId, { type: 'escalation', reason })} />
  )
  if (step === 'escalation' && next?.type === 'escalation') return (
    <EscalationScreen lang={lang} escalation={next} kvk={kvkFor(district)}
      summary={{ photos: photos.map((p) => p.url), answers, possible: top3.map((x) => x.disease_id) }}
      onNewScan={() => { clearPhotos(); startOver(null) }} />
  )

  return null
}
