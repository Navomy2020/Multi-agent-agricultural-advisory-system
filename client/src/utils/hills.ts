// The four pictures of "How many rice hills are affected?" and the number each one sends as pct_hills_affected.
// PROPOSED, for Member C to confirm: the engine treats followup_worsening_pct (50, a placeholder) and above as
// WORSENING, so "many" and "most" are on that side. Each number is the share of affected hills in its picture.
export const HILLS_DRAWN = 10

export const HILL_CHOICES = [
  { id: 'few', drawn: 1, pct: 10 },
  { id: 'some', drawn: 3, pct: 30 },
  { id: 'many', drawn: 6, pct: 60 },
  { id: 'most', drawn: 9, pct: 90 },
] as const
export type HillChoice = (typeof HILL_CHOICES)[number]
