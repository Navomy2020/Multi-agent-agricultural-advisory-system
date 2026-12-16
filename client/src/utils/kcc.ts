// Kisan Call Centre number, from docs/contracts/DECISIONS.md. Used when a reply has no kcc_number.
export const KCC_NUMBER = '1800-180-1551'

/** "1800-180-1551" -> "tel:18001801551" */
export const telHref = (phone: string) => `tel:${phone.replace(/[^\d+]/g, '')}`
