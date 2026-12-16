import { load } from 'js-yaml'
import raw from './message_keys.yaml?raw'
import pendingRaw from './pending_keys.yaml?raw'

export type Lang = 'en' | 'ml'
type Entry = { en: string; ml?: string; params?: Record<string, string> }
type Catalog = Record<string, Entry>

/** The contract always wins. Pending entries only add missing keys and missing Malayalam. */
export function mergeCatalogs(contract: Catalog, pending: Catalog): Catalog {
  const merged = { ...contract }
  for (const [key, entry] of Object.entries(pending)) {
    if (!Object.hasOwn(contract, key)) merged[key] = entry
    else if (!contract[key].ml) merged[key] = { ...contract[key], ml: entry.ml }
  }
  return merged
}

const catalog = mergeCatalogs(load(raw) as Catalog, load(pendingRaw) as Catalog)

const WEEKDAYS = ['sun', 'mon', 'tue', 'wed', 'thu', 'fri', 'sat']
const MONTHS = ['jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec']

export class MessageError extends Error {}

/** A key or a bare id (unit.ml, blast), as opposed to text that is ready to show. */
const isRawId = (value: string) => /^[a-z0-9_]+(\.[a-z0-9_]+)*$/.test(value)

/** "2026-12-22" -> "Tue, 22 Dec". Uses UTC so the day never shifts with the phone's time zone. */
function formatDate(value: string, lang: Lang): string {
  const date = new Date(`${value}T00:00:00Z`)
  if (Number.isNaN(date.getTime()) || date.toISOString().slice(0, 10) !== value) {
    throw new MessageError(`Not a date (YYYY-MM-DD): ${value}`)
  }
  return render('date.short', {
    weekday: `date.weekday.${WEEKDAYS[date.getUTCDay()]}`,
    day: date.getUTCDate(),
    month: `date.month.${MONTHS[date.getUTCMonth()]}`,
  }, lang)
}

/** At most `decimals` places, without trailing zeros. A real quantity is never shown as 0. */
function formatDecimal(value: string | number, decimals: number): string {
  const n = Number(value)
  if (value === '' || !Number.isFinite(n)) throw new MessageError(`Not a number: ${value}`)
  let text = n.toFixed(decimals)
  for (let d = decimals + 1; n !== 0 && Number(text) === 0 && d <= 20; d++) text = n.toFixed(d)
  return text.includes('.') ? text.replace(/\.?0+$/, '') : text
}

function formatInt(value: string | number): string {
  const n = Number(value)
  if (value === '' || !Number.isSafeInteger(n)) throw new MessageError(`Not a whole number: ${value}`)
  return String(n)
}

/** Turns one param into text, using the type declared in message_keys.yaml. */
function formatParam(type: string | undefined, value: string | number, lang: Lang): string {
  const text = String(value)
  const decimals = /^decimal\((\d+)\)$/.exec(type ?? '')
  if (decimals) return formatDecimal(value, Number(decimals[1]))
  switch (type) {
    case 'int': return formatInt(value)
    case 'date': return formatDate(text, lang)
    case 'unit_key': return render(text, {}, lang)
    case 'disease_key': return isRawId(text) ? render(text.startsWith('dx.') ? text : `dx.${text}`, {}, lang) : text
    case 'text_key': return isRawId(text) ? render(text, {}, lang) : text
    default: return text   // phone, and product_name, which is never translated
  }
}

/** Throws MessageError on an unknown key (also a nested one) or a bad param. Screens use safeRender. */
export function render(
  key: string,
  params: Record<string, string | number> = {},
  lang: Lang = 'en'
): string {
  const entry = Object.hasOwn(catalog, key) ? catalog[key] : undefined
  if (!entry) throw new MessageError(`Unknown message key: ${key}`)
  const text = lang === 'ml' && entry.ml ? entry.ml : entry.en
  return text.replace(/\{(\w+)\}/g, (_, name) => {
    const value = params[name]
    if (value === undefined || value === null) throw new MessageError(`Missing parameter {${name}} for key ${key}`)
    return formatParam(entry.params?.[name], value, lang)
  })
}

/** For screens: never throws and never shows a key. The key goes only to the log. */
export function safeRender(
  key: string,
  params: Record<string, string | number> = {},
  lang: Lang = 'en'
): string {
  try {
    return render(key, params, lang)
  } catch (e) {
    console.error(e)
    return render('err.text_unavailable', {}, lang)
  }
}
