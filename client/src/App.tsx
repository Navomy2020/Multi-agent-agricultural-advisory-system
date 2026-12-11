import { useEffect, useState } from 'react'
import { safeRender, type Lang } from './localization/renderer'
import PhotoFlow from './pages/PhotoFlow'

const DEV_FIELD = '7b1e2f90-1c3d-4e5f-8a9b-0c1d2e3f4a5b'
const prefer = new URLSearchParams(window.location.search).get('prefer') ?? undefined

export default function App() {
  const [lang, setLang] = useState<Lang>('ml')
  const [online, setOnline] = useState(navigator.onLine)
  const [status, setStatus] = useState('loading...')

  useEffect(() => {
    fetch('/api/healthz')
      .then(r => setStatus(r.ok ? 'mock server OK' : 'mock server not reachable'))
      .catch(() => setStatus('mock server not reachable'))
    const on = () => setOnline(true)
    const off = () => setOnline(false)
    window.addEventListener('online', on)
    window.addEventListener('offline', off)
    return () => { window.removeEventListener('online', on); window.removeEventListener('offline', off) }
  }, [])

  return (
    <div style={{ padding: 16, fontFamily: "'Noto Sans Malayalam', sans-serif" }}>
      {!online && <div>{safeRender('err.offline.banner', {}, lang)}</div>}
      <button onClick={() => setLang(lang === 'ml' ? 'en' : 'ml')}>
        {safeRender(lang === 'ml' ? 'ui.language.option_en' : 'ui.language.option_ml', {}, lang)}
      </button>
      <h1>{safeRender('ui.language.title', {}, lang)}</h1>
      <p>{status}</p>

      <PhotoFlow lang={lang} fieldId={DEV_FIELD} prefer={prefer} />
    </div>
  )
}