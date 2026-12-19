import data from '../../data/kvk_contacts.json'

export type KvkEntry = { district: string; name: string; phone: string; source: string; note: string }
export type KvkContact = { name: string; phone: string }

/** The nearest KVK for a district, or null. An entry still waiting to be verified (no name or no phone) is null. */
export function kvkFor(district: string | undefined, entries: KvkEntry[] = data.entries): KvkContact | null {
  if (!district) return null
  const hit = entries.find((e) => e.district.toLowerCase() === district.trim().toLowerCase())
  return hit?.name.trim() && hit.phone.trim() ? { name: hit.name.trim(), phone: hit.phone.trim() } : null
}
