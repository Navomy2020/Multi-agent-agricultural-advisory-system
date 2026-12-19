import { describe, expect, it } from 'vitest'
import data from '../../data/kvk_contacts.json'
import { kvkFor, type KvkEntry } from './kvk'

const entry = (over: Partial<KvkEntry> = {}): KvkEntry =>
  ({ district: 'Kollam', name: 'KVK Test', phone: '0474 000 0000', source: 'https://example.org/', note: '', ...over })

describe('kvk_contacts.json', () => {
  it('every entry has a source URL', () => {
    for (const e of data.entries) expect(e.source, e.district).toMatch(/^https?:\/\/\S+$/)
  })
  it('has the 14 Kerala districts once each', () => {
    expect(new Set(data.entries.map((e) => e.district)).size).toBe(14)
    expect(data.entries).toHaveLength(14)
  })
  it('an entry is either empty with a TODO, or complete without one: no guessed numbers', () => {
    for (const e of data.entries) {
      if (e.phone === '' && e.name === '') expect(e.note, e.district).toMatch(/^TODO: verify from official KVK page/)
      else {
        expect(e.name, e.district).not.toBe('')
        expect(e.phone, e.district).toMatch(/^[\d+][\d\s-]{5,}$/)
        expect(e.note, e.district).not.toMatch(/TODO/)
      }
    }
  })
})

describe('kvkFor', () => {
  it('finds a complete entry, ignoring case and spaces', () => {
    expect(kvkFor(' kollam ', [entry()])).toEqual({ name: 'KVK Test', phone: '0474 000 0000' })
  })
  it.each([
    ['unknown district', 'Nowhere', [entry()]],
    ['no district', undefined, [entry()]],
    ['empty phone', 'Kollam', [entry({ phone: '' })]],
    ['empty name', 'Kollam', [entry({ name: '' })]],
  ])('%s: null', (_, district, entries) => {
    expect(kvkFor(district, entries)).toBeNull()
  })
  it('the shipped list gives nothing until an entry is verified', () => {
    for (const e of data.entries) if (!e.phone) expect(kvkFor(e.district)).toBeNull()
  })
})
