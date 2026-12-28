// The five pictures of "How many rice hills are affected?" and the number each one sends as pct_hills_affected.
// Agreed with Member C (engine/docs/followup_rules.md): "many" and "most" are above the engine's limit of 50
// (a project rule, not POP). Each number is the share of affected hills in its picture.
export const HILLS_DRAWN = 10

export const HILL_CHOICES = [
  { id: 'none', drawn: 0, pct: 0 },
  { id: 'few', drawn: 1, pct: 10 },
  { id: 'some', drawn: 3, pct: 30 },
  { id: 'many', drawn: 6, pct: 60 },
  { id: 'most', drawn: 9, pct: 90 },
] as const
export type HillChoice = (typeof HILL_CHOICES)[number]
