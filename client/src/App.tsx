import { useEffect, useState } from 'react'
import { safeRender, type Lang } from './localization/renderer'
import ServerStatus from './components/ServerStatus'
import PhotoFlow from './pages/PhotoFlow'

const query = new URLSearchParams(window.location.search)
// The mock accepts any field id. The real server needs a field that is in its database: ?field=<id>.
const FIELD = query.get('field') ?? '7b1e2f90-1c3d-4e5f-8a9b-0c1d2e3f4a5b'
const prefer = query.get('prefer') ?? undefined
// Stopgap until the register screen stores the farmer's district: ?district=Kollam picks the KVK.
const district = query.get('district') ?? undefined

/** The leaf mark, drawn for this app. The same shape is in public/favicon.svg. */
function Leaf() {
  return (
    <svg className="app-leaf" viewBox="0 0 32 32" aria-hidden="true">
      <path stroke="none" d="M4 28C2 13 11 4 28 4c1 16-8 25-24 24Z" />
      <path fill="none" strokeWidth="2" strokeLinecap="round" d="M4 28 21 11M11 21v-7M11 21h7M16 16v-5M16 16h5" />
    </svg>
  )
}

export default function App() {
  const [lang, setLang] = useState<Lang>('ml')
  const [online, setOnline] = useState(navigator.onLine)

  useEffect(() => {
    const on = () => setOnline(true)
    const off = () => setOnline(false)
    window.addEventListener('online', on)
    window.addEventListener('offline', off)
    return () => { window.removeEventListener('online', on); window.removeEventListener('offline', off) }
  }, [])

  return (
    <>
      <header className="app-header">
        <div className="page row">
          <div className="app-brand row"><Leaf />{safeRender('ui.app.name', {}, lang)}</div>
          <button onClick={() => setLang(lang === 'ml' ? 'en' : 'ml')}>
            {safeRender(lang === 'ml' ? 'ui.language.option_en' : 'ui.language.option_ml', {}, lang)}
          </button>
          <h1>{safeRender('ui.language.title', {}, lang)}</h1>
        </div>
      </header>
      <div className="page">
        <main className="panel stack">
          {!online && <div className="warning">{safeRender('err.offline.banner', {}, lang)}</div>}
          <ServerStatus lang={lang} />
          <PhotoFlow lang={lang} fieldId={FIELD} district={district} prefer={prefer} />
        </main>
      </div>
    </>
  )
}