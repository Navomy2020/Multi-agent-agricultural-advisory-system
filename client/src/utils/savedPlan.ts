// The last plan the app loaded, kept on the phone so it opens without internet.
// The page itself opens offline through the service worker (vite.config.ts).
import type { Plan } from '../api/api_client'

const STORAGE_KEY = 'krishimitra.plan'

/** fromGenerator is missing in copies saved by an older version of the app: those were samples. */
export type SavedPlan = { caseId: string; savedOn: string; plan: Plan; fromGenerator?: boolean }

/** The phone's own calendar day, YYYY-MM-DD. Only for "Saved on": plan dates come from the plan. */
const localDay = (d: Date) =>
  [d.getFullYear(), String(d.getMonth() + 1).padStart(2, '0'), String(d.getDate()).padStart(2, '0')].join('-')

export function savePlan(caseId: string, plan: Plan, fromGenerator = false): void {
  try {
    const saved: SavedPlan = { caseId, savedOn: localDay(new Date()), plan, fromGenerator }
    localStorage.setItem(STORAGE_KEY, JSON.stringify(saved))
  } catch { /* storage blocked or full: the plan still shows, it just cannot reopen offline */ }
}

/** The saved plan, only if it belongs to this case. */
export function loadPlan(caseId: string | undefined): SavedPlan | null {
  try {
    const saved = JSON.parse(localStorage.getItem(STORAGE_KEY) ?? 'null') as SavedPlan | null
    return caseId && saved?.caseId === caseId && Array.isArray(saved.plan?.steps) ? saved : null
  } catch {
    return null                                   // storage blocked or damaged
  }
}
