// PROPOSED words and ranges, for Member C to agree. Lower bounds are inclusive.
// 0.85 is confirm_threshold in docs/contracts/ENGINE.md. No document defines 0.60.
export const VERY_LIKELY_MIN = 0.85
export const LIKELY_MIN = 0.6

/**
 * The message key of the confidence word, or null (and a log line) if the number is unusable.
 * The number is never rounded first, and never shown.
 * An unconfirmed best guess is at most "likely", whatever its number.
 */
export function confidenceKey(posterior: number, confirmed: boolean): string | null {
  if (typeof posterior !== 'number' || !(posterior >= 0 && posterior <= 1)) {
    console.error('Diagnosis without a usable posterior:', posterior)
    return null
  }
  if (posterior >= VERY_LIKELY_MIN && confirmed) return 'dx.confidence.very_likely'
  return posterior >= LIKELY_MIN ? 'dx.confidence.likely' : 'dx.confidence.possible'
}
