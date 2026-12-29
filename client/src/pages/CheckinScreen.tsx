import { useEffect, useRef, useState } from 'react'
import { safeRender, type Lang } from '../localization/renderer'
import { submitFollowup, type FollowupReply, type MessageRef, type Params } from '../api/api_client'
import { HILL_CHOICES, HILLS_DRAWN, type HillChoice } from '../utils/hills'
import { compressImage, PhotoTooLargeError } from '../utils/image'
import { errorRef } from '../utils/reply'
import './QuestionScreen.css'
import './CheckinScreen.css'

const DAY = 7
const ASK_EXPERT = 'fu.action.switch_or_escalate'
const YES_NO = [
  { field: 'treatment_applied', text: 'ui.checkin.q_treatment_applied' },
  { field: 'new_lesions_on_new_leaves', text: 'ui.checkin.q_new_lesions' },
  { field: 'patch_spreading', text: 'ui.checkin.q_patch_spreading' },
] as const
type YesNoField = (typeof YES_NO)[number]['field']

/** Ten rice hills. An affected one droops as well as changing colour, so it does not depend on colour alone. */
function Hills({ affected }: { affected: number }) {
  return (
    <svg className="hills" viewBox="0 0 100 48" aria-hidden="true">
      {Array.from({ length: HILLS_DRAWN }, (_, i) => (
        <path key={i} className={i < affected ? 'hill-affected' : 'hill-healthy'}
          transform={`translate(${(i % 5) * 20} ${Math.floor(i / 5) * 24})`}
          d={i < affected ? 'M10 21V11M10 21Q8 9 3 16M10 21Q12 9 17 16' : 'M10 21V4M10 21Q9 12 4 6M10 21Q11 12 16 6'} />
      ))}
    </svg>
  )
}

type Props = {
  lang: Lang
  caseId: string
  prefer?: string
  onBack: () => void        // to the plan
  onEscalate: (reason: MessageRef) => void    // to the escalation screen
}

/** The Day-7 check-in and its result. The server decides the status and the next action: nothing is worked out here. */
export default function CheckinScreen({ lang, caseId, prefer, onBack, onEscalate }: Props) {
  const t = (key: string, params: Params = {}) => safeRender(key, params, lang)
  const [yesNo, setYesNo] = useState<Partial<Record<YesNoField, boolean>>>({})
  const [hills, setHills] = useState<HillChoice | null>(null)
  const [photo, setPhoto] = useState<{ file: File; url: string } | null>(null)
  const [preparing, setPreparing] = useState(false)
  const [status, setStatus] = useState<'answering' | 'sending' | 'failed'>('answering')
  const [error, setError] = useState<MessageRef | null>(null)
  const [reply, setReply] = useState<FollowupReply | null>(null)
  const sending = useRef(false)                   // stops a double tap from sending twice

  useEffect(() => { window.scrollTo(0, 0) }, [reply])   // braces: Chrome returns a Promise here. The button that opens this is at the end of a long plan
  useEffect(() => () => { if (photo) URL.revokeObjectURL(photo.url) }, [photo])

  const { treatment_applied, new_lesions_on_new_leaves, patch_spreading } = yesNo
  const answers = treatment_applied !== undefined && new_lesions_on_new_leaves !== undefined
    && patch_spreading !== undefined && hills
    ? { treatment_applied, new_lesions_on_new_leaves, patch_spreading, pct_hills_affected: hills.pct }
    : null
  const busy = status === 'sending' || preparing

  async function addPhoto(file: File | undefined) {
    if (!file) return
    setPreparing(true)
    setError(null)
    try {
      const small = await compressImage(file)
      setPhoto({ file: small, url: URL.createObjectURL(small) })
    } catch (e) {
      setError(e instanceof PhotoTooLargeError
        ? { key: 'err.image_too_large', params: { max_mb: 5 } }
        : { key: 'err.upload.invalid_image' })
    } finally {
      setPreparing(false)
    }
  }

  // There is no offline queue in the app: after a failure the answers stay here and the farmer taps "Try again".
  async function send() {
    if (!answers || sending.current) return
    sending.current = true
    setStatus('sending')
    setError(null)
    try {
      setReply(await submitFollowup(caseId, DAY, answers, photo?.file, prefer))
    } catch (e) {
      setError(errorRef(e))
      setStatus('failed')
    } finally {
      sending.current = false
    }
  }

  if (reply) return (
    <section key="result" className="stack">
      <h2>{t('ui.followup_result.title')}</h2>
      <p className="checkin-status" role="status">{t(`fu.status.${reply.status}`)}</p>
      <p>{t(reply.next_action.key, reply.next_action.params)}</p>
      <p><small>{t('disclaimer.advisory_notice')}</small></p>
      <div className="button-row">
        {/* The action decides, not the status: an unchanged crop can need the expert too (engine/docs/followup_rules.md). */}
        {reply.next_action.key === ASK_EXPERT && (
          <button type="button" className="button-main" onClick={() => onEscalate(reply.status === 'worsening' ? { key: 'esc.reason.worsening' } : reply.next_action)}>{t('ui.followup_result.escalate_btn')}</button>
        )}
        <button type="button" onClick={onBack}>{t('ui.diagnosis.view_plan_btn')}</button>
      </div>
    </section>
  )

  return (
    <section className="stack" aria-busy={busy}>
      <h2>{t('ui.checkin.title', { day: DAY })}</h2>
      <p>{t('ui.checkin.subtitle')}</p>
      {YES_NO.map(({ field, text }) => (
        <div key={field} className="stack-tight" role="group" aria-labelledby={`checkin-${field}`}>
          <h3 id={`checkin-${field}`}>{t(text)}</h3>
          <div className="question-grid">
            {[true, false].map((value) => (
              <button key={String(value)} type="button" className="choice" disabled={busy}
                aria-pressed={yesNo[field] === value} onClick={() => setYesNo((a) => ({ ...a, [field]: value }))}>
                {t(value ? 'common.yes' : 'common.no')}
              </button>
            ))}
          </div>
        </div>
      ))}
      <div className="stack-tight" role="group" aria-labelledby="checkin-hills">
        <h3 id="checkin-hills">{t('ui.checkin.q_hills_picture')}</h3>
        <div className="question-grid">
          {HILL_CHOICES.map((choice) => (
            <button key={choice.id} type="button" className="choice question-picture" disabled={busy}
              aria-pressed={hills === choice} onClick={() => setHills(choice)}>
              <Hills affected={choice.drawn} />
              {t(`ui.checkin.hills.${choice.id}`)}
            </button>
          ))}
        </div>
      </div>
      <div className="stack-tight" role="group" aria-labelledby="checkin-photo">
        <h3 id="checkin-photo">{t('ui.checkin.photo_optional_label')}</h3>
        {photo
          ? <>
              <img className="thumb" src={photo.url} alt="" />
              <button type="button" disabled={busy} onClick={() => setPhoto(null)}>{t('ui.capture.remove_photo')}</button>
            </>
          : (['take_photo_btn', 'gallery_btn'] as const).map((source) => (
              <label key={source}>
                <input type="file" accept="image/*" capture={source === 'take_photo_btn' ? 'environment' : undefined} hidden
                  disabled={busy} onChange={(e) => { addPhoto(e.target.files?.[0]); e.target.value = '' }} />
                <span role="button" className="button">{t(`ui.capture.${source}`)}</span>
              </label>
            ))}
      </div>
      {error && <p role="alert">{t(error.key, error.params)}</p>}
      {busy && <div className="spinner" role="status" />}
      <div className="button-row">
        <button type="button" className="button-main" disabled={!answers || busy} onClick={send}>
          {t(status === 'failed' ? 'common.retry' : 'common.done')}
        </button>
        <button type="button" disabled={busy} onClick={onBack}>{t('common.back')}</button>
      </div>
    </section>
  )
}
