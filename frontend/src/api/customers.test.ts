import { expect, it } from 'vitest'
import { breakdown, rateRatio, ratePercent } from './customers'

it('常用和自定义税率按百分比回显，接口保留六位比例精度', () => {
  for (const value of ['0', '6', '13', '0.0001', '2.55', '99.9999', '100'])
    expect(ratePercent(rateRatio(value))).toBe(value)
  expect(rateRatio('6')).toBe('0.060000')
  for (const value of ['', '100.0001', '0.00001', '-1', '1e2']) expect(rateRatio(value)).toBe('')
})

it('按分拆税，保留半分进位与最大合同精度', () => {
  expect(breakdown('1060', '0.06')).toEqual({ tax: '60.00', net: '1000.00' })
  expect(breakdown('0.03', '1')).toEqual({ tax: '0.02', net: '0.01' })
  expect(breakdown('9999999999999999.99', '0')).toEqual({ tax: '0.00', net: '9999999999999999.99' })
  for (const value of ['0', '1.002', '-1', '1e6', ''])
    expect(breakdown(value, '0.06')).toBeUndefined()
  expect(breakdown('1', '1.1')).toBeUndefined()
})
