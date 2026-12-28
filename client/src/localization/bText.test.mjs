// Member B's texts in pending_keys.yaml must be B's own words. This file reads docs/ with node:fs
// (as mock/mock.test.mjs does), because Vite does not serve files outside client/.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { load } from 'js-yaml'
import { expect, it } from 'vitest'

const read = (relative) => load(readFileSync(fileURLToPath(new URL(relative, import.meta.url)), 'utf8'))
const b = read('../../../docs/contracts/message_keys_b.yaml')
const pending = read('./pending_keys.yaml')

const GENERATOR_KEYS = [
  'disclaimer.draft_pop_2016', 'plan.step.contact_kvk', 'plan.step.no_organic_option', 'plan.step.spray_vector_no_water',
  'plan.step.check_harvest_date', 'plan.prev.hispa.check_threshold', 'plan.prev.tungro.resistant_variety',
  'plan.prev.tungro.check_threshold',
]

it.each(GENERATOR_KEYS)('%s: English and params are exactly Member B\'s', (key) => {
  expect(pending[key].en).toBe(b[key].en)
  expect(pending[key].params).toEqual(b[key].params)
})

it('texts that name a disease, a pest or a product have no Malayalam yet', () => {
  const named = GENERATOR_KEYS.filter((k) => k.startsWith('plan.prev.') || k === 'plan.step.spray_vector_no_water')
  expect(named.map((k) => pending[k].ml)).toEqual(['', '', '', ''])
})
