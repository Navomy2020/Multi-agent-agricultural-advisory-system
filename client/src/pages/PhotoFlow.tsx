import { useRef, useState } from 'react'
import { safeRender, type Lang } from '../localization/renderer'
import { diagnoseUpload, type MessageRef, type NextStep, type Params } from '../api/api_client'
import { compressImage, PhotoTooLargeError } from '../utils/image'
import { errorRef, routeReply } from '../utils/reply'

type Photo = { id: number; file: File; url: string }
type Step = 'tips' | 'capture' | 'sending' | 'failed' | 'retake' | 'question' | 'done'
const MAX_PHOTOS = 3

export default function PhotoFlow({ lang, fieldId, prefer }: { lang: Lang; fieldId: string; prefer?: string }) {
  const [step, setStep] = useState<Step>('tips')
  const [photos, setPhotos] = useState<Photo[]>([])
  const [pct, setPct] = useState(0)
  const [caseId, setCaseId] = useState<string | undefined>()
  const [message, setMessage] = useState<MessageRef | null>(null)
  const [question, setQuestion] = useState<NextStep | null>(null)
  const [busy, setBusy] = useState(false)
  const nextId = useRef(1)
  const t = (key: string, params: Params = {}) => safeRender(key, params, lang)
  const show = (m: MessageRef | null) => (m ? t(m.key, m.params) : null)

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
    setStep('sending'); setPct(0); setMessage(null)
    try {
      const res = await diagnoseUpload({ fieldId, photos: photos.map((p) => p.file), caseId, prefer, onProgress: setPct })
      const route = routeReply(res)
      setCaseId(res.case_id)
      if (route.screen === 'retake') { setMessage(route.reason); clearPhotos(); setStep('retake') }
      else if (route.screen === 'question') { setQuestion(res.next); setStep('question') }
      else setStep('done')
    } catch (e) {
      setMessage(errorRef(e))
      setStep('failed')
    }
  }

  const msg = show(message)

  if (step === 'tips') return (
    <section>
      <h2>{t('ui.capture.title')}</h2>
      <ul>
        <li><span aria-hidden="true">🍃 </span>{t('ui.capture.tip_single_leaf')}</li>
        <li><span aria-hidden="true">☀️ </span>{t('ui.capture.tip_good_light')}</li>
        <li><span aria-hidden="true">✋ </span>{t('ui.capture.tip_steady_focus')}</li>
      </ul>
      <p>{t('ui.capture.camera_why')}</p>
      <button onClick={() => setStep('capture')}>{t('common.next')}</button>
    </section>
  )

  if (step === 'capture' || step === 'retake') return (
    <section>
      <h2>{t('ui.capture.title')}</h2>
      {step === 'retake' && msg && <p role="alert">{msg}</p>}
      <p>{t('ui.capture.photo_count', { n: photos.length, max: MAX_PHOTOS })}</p>
      <div style={{ display: 'flex', gap: 8 }}>
        {photos.map((p) => (
          <figure key={p.id} style={{ margin: 0 }}>
            <img src={p.url} alt="" width={96} height={96} style={{ objectFit: 'cover' }} />
            <button onClick={() => remove(p.id)}>{t('ui.capture.remove_photo')}</button>
          </figure>
        ))}
      </div>
      <label>
        <input type="file" accept="image/*" capture="environment" hidden disabled={busy}
          onChange={(e) => { addFiles(e.target.files); e.target.value = '' }} />
        <span role="button">{t('ui.capture.take_photo_btn')}</span>
      </label>{' '}
      <label>
        <input type="file" accept="image/*" multiple hidden disabled={busy}
          onChange={(e) => { addFiles(e.target.files); e.target.value = '' }} />
        <span role="button">{t('ui.capture.gallery_btn')}</span>
      </label>
      {step === 'capture' && msg && <p role="alert">{msg}</p>}
      <p>
        <button disabled={busy || photos.length === 0} onClick={send}>{t('ui.capture.analyze_btn')}</button>
      </p>
    </section>
  )

  if (step === 'sending') return (
    <section>
      <p>{t('ui.uploading.progress', { pct })}</p>
      <progress value={pct} max={100} />
    </section>
  )

  if (step === 'failed') return (
    <section>
      <p role="alert">{msg}</p>
      <button onClick={send}>{t('common.retry')}</button>{' '}
      <button onClick={() => setStep('capture')}>{t('common.back')}</button>
    </section>
  )

  if (step === 'question' && question?.type === 'question') return (
    <section>
      <p>{t('ui.question.frame', { n: question.question_number, total: 3 })}</p>
      <h2>{t(question.text.key, question.text.params)}</h2>
      <ul>{question.options.map((o) => <li key={o.option_id}>{t(o.label.key, o.label.params)}</li>)}</ul>
    </section>
  )

  return <section><p>{t('common.done')}</p></section>
}