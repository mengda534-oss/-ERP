import { describe, expect, it } from 'vitest'
import {
  allocate,
  centsToInput,
  isLowMargin,
  marginText,
  moneyText,
  parseMoney,
  parsePaste,
  periodMonths,
} from './budgetMath'

describe('预算金额与精度', () => {
  it('金额按分解析并拒绝非法输入', () => {
    expect(parseMoney('100')).toBe(10000n)
    expect(parseMoney('0.01')).toBe(1n)
    expect(parseMoney('')).toBe(0n)
    expect(parseMoney('-1')).toBeNull()
    expect(parseMoney('1.001')).toBeNull()
    expect(parseMoney('abc')).toBeNull()
    expect(centsToInput(10000n)).toBe('100.00')
    expect(moneyText(120000000n)).toBe('1,200,000.00')
  })

  it('均摊整数分并把余分从最早月份分配', () => {
    expect([
      ...allocate(
        84000000n,
        Array.from({ length: 12 }, (_, i) => i + 1),
      ).values(),
    ]).toEqual(Array(12).fill(7000000n))
    const share = allocate(10000n, [1, 2, 3])
    expect(share.get(1)).toBe(3334n)
    expect(share.get(2)).toBe(3333n)
    expect(share.get(3)).toBe(3333n)
    expect([...share.values()].reduce((a, b) => a + b, 0n)).toBe(10000n)
    expect([...allocate(100n, [3, 1, 2]).keys()]).toEqual([1, 2, 3])
  })

  it('毛利率按汇总重算，零收入显示破折号', () => {
    expect(marginText(36000000n, 120000000n)).toBe('30.00%')
    expect(marginText(1999900n, 10000000n)).toBe('20.00%')
    expect(marginText(-100n, 10000n)).toBe('-1.00%')
    expect(marginText(0n, 0n)).toBe('—')
  })

  it('严格低于警戒线触发，舍入后恰好 20% 仍触发', () => {
    expect(isLowMargin(2000n, 10000n, '20.00')).toBe(false)
    expect(isLowMargin(1999n, 10000n, '20.00')).toBe(true)
    expect(isLowMargin(1999900n, 10000000n, '20.00')).toBe(true)
    expect(marginText(1999900n, 10000000n)).toBe('20.00%')
    expect(isLowMargin(-1n, 10000n, '20.00')).toBe(true)
    expect(isLowMargin(100n, 0n, '20.00')).toBe(false)
    expect(isLowMargin(1000n, 10000n, '10.00')).toBe(false)
  })

  it('识别 Excel 粘贴并生成跨年月份', () => {
    expect(parsePaste('1\t2\r\n3\t4\r\n')).toEqual([
      ['1', '2'],
      ['3', '4'],
    ])
    expect(parsePaste('1,2\n3,4')).toEqual([
      ['1', '2'],
      ['3', '4'],
    ])
    const months = periodMonths('2026-10-01', '2027-06-30')
    expect(months.length).toBe(9)
    expect(months[0]).toEqual({ year: 2026, month: 10 })
    expect(months.at(-1)).toEqual({ year: 2027, month: 6 })
  })
})
