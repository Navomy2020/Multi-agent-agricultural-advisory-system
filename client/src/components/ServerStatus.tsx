import { useEffect, useState } from 'react'
import { API_MODE, getHealth } from '../api/api_client'
import { safeRender, type Lang } from '../localization/renderer'

type Result = 'checking' | 'ok' | 'db_down' | 'unreachable'

/** One line for the developer: which server the app talks to and whether GET /healthz answers. Not shown in a production build. */
export default function ServerStatus({ lang }: { lang: Lang }) {
  const [result, setResult] = useState<Result>('checking')
  useEffect(() => {
    let active = true
    getHealth().then(
      (h) => active && setResult(h.status === 'ok' && h.db !== 'down' ? 'ok' : h.status === 'ok' ? 'db_down' : 'unreachable'),
      () => active && setResult('unreachable'),
    )
    return () => { active = false }
  }, [])
  if (!import.meta.env.DEV || result === 'checking') return null
  const key = { ok: 'ui.server.ok', db_down: 'ui.server.db_down', unreachable: 'ui.server.unreachable' }[result]
  return <p className={result === 'ok' ? undefined : 'warning'} role="status">{safeRender(key, { mode: API_MODE }, lang)}</p>
}
