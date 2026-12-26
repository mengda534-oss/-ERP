import { describe, expect, it } from 'vitest'
import {
  buildSettlementPayload,
  lineActualCents,
  missingVarianceReasonLabels,
  settlementTotals,
  type LineDraft,
} from './settlementMath'

function line(overrides: Partial<LineDraft> = {}): LineDraft {
  return {
    category_code: 'software_revenue',
    category_name: '软件收入',
    category: '收入',
    attribution: '软件',
    budget_amount: '100000.00',
    sources: [],
    variance_reason: '',
    ...overrides,
  }
}

describe('月度决算来源与差异', () => {
  it('多条人工来源按分汇总，预算与实际毛利不混用', () => {
    const lines = [
      line({
        sources: [
          { amount: '100000', source_reference: '收入确认单-001', reason: '基础交付' },
          { amount: '50000.00', source_reference: '增补确认单-001', reason: '客户增补' },
        ],
        variance_reason: '客户增补 5 万',
      }),
      line({
        category_code: 'labor',
        category_name: '人力成本',
        category: '成本',
        budget_amount: '60000.00',
        sources: [{ amount: '60000.00', source_reference: '成本分摊单', reason: '项目投入' }],
      }),
    ]
    expect(lineActualCents(lines[0])).toBe(15000000n)
    const totals = settlementTotals(lines)
    expect(totals.budgetRevenue).toBe(10000000n)
    expect(totals.budgetCost).toBe(6000000n)
    expect(totals.budgetGross).toBe(4000000n)
    expect(totals.actualRevenue).toBe(15000000n)
    expect(totals.actualCost).toBe(6000000n)
    expect(totals.actualGross).toBe(9000000n)
    expect(missingVarianceReasonLabels(lines)).toEqual([])
  })

  it('生成人工来源载荷并拒绝缺凭据、缺原因、零值或非法金额', () => {
    const valid = buildSettlementPayload([
      line({
        sources: [{ amount: '150000', source_reference: ' 增补单 ', reason: ' 客户增补 ' }],
        variance_reason: ' 增补 5 万 ',
      }),
      line({ sources: [{ amount: '', source_reference: '', reason: '' }] }),
    ])
    expect(valid.error).toBe('')
    expect(valid.payload?.income_records).toEqual([
      {
        category_code: 'software_revenue',
        attribution: '软件',
        amount: '150000.00',
        source_type: '人工',
        source_reference: '增补单',
        reason: '客户增补',
      },
    ])
    expect(valid.payload?.variance_reasons).toEqual([
      { category_code: 'software_revenue', attribution: '软件', reason: '增补 5 万' },
    ])
    const failures = [
      [{ amount: '100', source_reference: ' ', reason: '原因' }, '凭据标识'],
      [{ amount: '100', source_reference: '凭据', reason: ' ' }, '原因'],
      [{ amount: '0', source_reference: '凭据', reason: '原因' }, '必须大于 0'],
      [{ amount: '-1', source_reference: '凭据', reason: '原因' }, '格式无效'],
      [{ amount: '1.001', source_reference: '凭据', reason: '原因' }, '格式无效'],
    ] as const
    for (const [source, message] of failures) {
      const result = buildSettlementPayload([line({ sources: [{ ...source }] })])
      expect(result.payload).toBeNull()
      expect(result.error).toContain(message)
    }
  })

  it('有差异的行必须填写差异原因后才能确认或更正', () => {
    const missing = line({
      sources: [{ amount: '150000', source_reference: '增补单', reason: '客户增补' }],
    })
    expect(missingVarianceReasonLabels([missing])).toEqual(['软件收入（软件）'])
    const same = line({
      sources: [{ amount: '100000', source_reference: '确认单', reason: '基础交付' }],
    })
    expect(missingVarianceReasonLabels([same])).toEqual([])
  })
})
