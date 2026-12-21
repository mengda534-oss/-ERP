import { expect, it } from 'vitest'
import { breakdown } from './customers'

it('按分拆税，保留半分进位与最大合同精度', () => {
  expect(breakdown('1060', '0.06')).toEqual({ tax: '60.00', net: '1000.00' })
  expect(breakdown('0.03', '1')).toEqual({ tax: '0.02', net: '0.01' })
  expect(breakdown('9999999999999999.99', '0')).toEqual({ tax: '0.00', net: '9999999999999999.99' })
  for (const value of ['0', '1.002', '-1', '1e6', ''])
    expect(breakdown(value, '0.06')).toBeUndefined()
  expect(breakdown('1', '1.1')).toBeUndefined()
})
