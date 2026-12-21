// The open case, kept on the phone so the app can resume after it is closed.
const STORAGE_KEY = 'krishimitra.open_case'

export type Choice = { questionId: string; optionId: string }
export type SavedCase = { caseId: string; choice?: Choice }

export function loadCase(): SavedCase | null {
  try {
    const saved = JSON.parse(localStorage.getItem(STORAGE_KEY) ?? 'null') as SavedCase | null
    return typeof saved?.caseId === 'string' ? saved : null
  } catch {
    return null                                   // storage blocked or damaged: start fresh
  }
}

export function saveCase(caseId: string, choice?: Choice): void {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify({ caseId, choice }))
  } catch { /* storage blocked or full: the flow still works, it just cannot resume */ }
}

export function clearCase(): void {
  try { localStorage.removeItem(STORAGE_KEY) } catch { /* storage blocked */ }
}

/** The answer the farmer gave to this question, if it never reached the server. */
export function unsentAnswer(caseId: string, questionId: string): string | null {
  const saved = loadCase()
  return saved?.caseId === caseId && saved.choice?.questionId === questionId ? saved.choice.optionId : null
}


// A small picture of the first photo, so "Is this the same problem?" can show the earlier case.
// The server keeps the photos but has no way to give them back, so the phone keeps this one.
const THUMB_KEY = 'krishimitra.thumb.'

export function saveThumb(caseId: string, dataUrl: string): void {
  try { localStorage.setItem(THUMB_KEY + caseId, dataUrl) } catch { /* storage blocked or full: no picture then */ }
}

export function loadThumb(caseId: string): string | null {
  try { return localStorage.getItem(THUMB_KEY + caseId) } catch { return null }
}
