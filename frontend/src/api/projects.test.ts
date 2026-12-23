import { it, expect } from 'vitest'
import { initialPlan, matches, newKey } from './projects'
it('立项沿用合同版本和跨年周期，金额由服务端关联', () => {
  const plan = initialPlan(
    {
      id: 4,
      number: 'HT-9',
      customer_id: 2,
      revision: 3,
      starts_on: '2026-10-01',
      ends_on: '2027-06-30',
      currency: 'USD',
      gross: '1060',
      tax_rate: '0.06',
      tax: '60',
    },
    '伍德',
  )
  expect(plan).toMatchObject({
    customer_id: 2,
    contract_id: 4,
    contract_revision: 3,
    threshold: '20',
    ends_on: '2027-06-30',
  })
  expect(plan).not.toHaveProperty('gross')
  expect(newKey()).not.toEqual(newKey())
})
it('按姓名或工号检索跨部门候选人', () => {
  const person = { id: 2, number: 'WD-9', name: '小吴' }
  expect(matches(person, 'wd-9')).toBe(true)
  expect(matches(person, '吴')).toBe(true)
  expect(matches(person, '李')).toBe(false)
})
