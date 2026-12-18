import type { Plan } from '../api/api_client'

const DAY_MS = 86_400_000

/**
 * The real date of each step, in the order of plan.steps. The plan has no start date, so
 * every date is counted from next_check_date, which is the date of the "check" step:
 *   date of a step = next_check_date - (check step's day_offset) + (that step's day_offset)
 * Without a check step that carries the same date, there are no dates (null). Today's date is never used.
 */
export function stepDates(plan: Plan): (string | null)[] {
  const check = plan.steps.find((s) => s.action === 'check' && s.text.params?.recheck_date === plan.next_check_date)
  const checkDay = Date.parse(`${plan.next_check_date}T00:00:00Z`)
  if (!check || Number.isNaN(checkDay)) return plan.steps.map(() => null)
  return plan.steps.map((s) =>
    new Date(checkDay + (s.day_offset - check.day_offset) * DAY_MS).toISOString().slice(0, 10))
}
