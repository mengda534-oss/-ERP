import { normalizeMoney, parseMoney } from './budgetMath'

export interface SourceDraft {
  amount: string
  source_reference: string
  reason: string
}

export interface LineDraft {
  category_code: string
  category_name: string
  category: '收入' | '成本'
  attribution: string
  budget_amount: string
  sources: SourceDraft[]
  variance_reason: string
}

export interface SourceRecordPayload {
  category_code: string
  attribution: string
  amount: string
  source_type: '人工'
  source_reference: string
  reason: string
}

export interface SettlementPayload {
  income_records: SourceRecordPayload[]
  cost_records: SourceRecordPayload[]
  variance_reasons: { category_code: string; attribution: string; reason: string }[]
}

export function lineLabel(line: Pick<LineDraft, 'category_name' | 'attribution'>) {
  return `${line.category_name} ${line.attribution}`
}

export function lineBudgetCents(line: LineDraft) {
  return parseMoney(line.budget_amount) ?? 0n
}

export function lineActualCents(line: LineDraft) {
  return line.sources.reduce((total, source) => total + (parseMoney(source.amount) ?? 0n), 0n)
}

export function settlementTotals(lines: LineDraft[]) {
  let budgetRevenue = 0n
  let budgetCost = 0n
  let actualRevenue = 0n
  let actualCost = 0n
  for (const line of lines) {
    const budget = lineBudgetCents(line)
    const actual = lineActualCents(line)
    if (line.category === '收入') {
      budgetRevenue += budget
      actualRevenue += actual
    } else {
      budgetCost += budget
      actualCost += actual
    }
  }
  return {
    budgetRevenue,
    budgetCost,
    actualRevenue,
    actualCost,
    budgetGross: budgetRevenue - budgetCost,
    actualGross: actualRevenue - actualCost,
  }
}

export function missingVarianceReasonLabels(lines: LineDraft[]) {
  return lines
    .filter(
      (line) => lineActualCents(line) !== lineBudgetCents(line) && !line.variance_reason.trim(),
    )
    .map((line) => `${line.category_name}（${line.attribution}）`)
}

/** 将人工来源逐行校验并汇总为接口载荷；空行忽略，零金额和缺凭据/原因均拒绝。 */
export function buildSettlementPayload(lines: LineDraft[]): {
  payload: SettlementPayload | null
  error: string
} {
  const payload: SettlementPayload = {
    income_records: [],
    cost_records: [],
    variance_reasons: [],
  }
  for (const line of lines) {
    const label = lineLabel(line)
    for (let index = 0; index < line.sources.length; index += 1) {
      const source = line.sources[index]
      const rawAmount = source.amount.trim()
      const reference = source.source_reference.trim()
      const sourceReason = source.reason.trim()
      if (!rawAmount && !reference && !sourceReason) continue
      const normalized = normalizeMoney(rawAmount)
      if (normalized === null) {
        return { payload: null, error: `${label} 第 ${index + 1} 条来源金额格式无效。` }
      }
      const cents = parseMoney(normalized)
      if (cents === null || cents <= 0n) {
        return { payload: null, error: `${label} 第 ${index + 1} 条来源金额必须大于 0。` }
      }
      if (!reference) {
        return { payload: null, error: `${label} 第 ${index + 1} 条来源须填写凭据标识。` }
      }
      if (!sourceReason) {
        return { payload: null, error: `${label} 第 ${index + 1} 条来源须填写原因。` }
      }
      const record: SourceRecordPayload = {
        category_code: line.category_code,
        attribution: line.attribution,
        amount: normalized,
        source_type: '人工',
        source_reference: reference,
        reason: sourceReason,
      }
      if (line.category === '收入') payload.income_records.push(record)
      else payload.cost_records.push(record)
    }
    const varianceReason = line.variance_reason.trim()
    if (varianceReason) {
      payload.variance_reasons.push({
        category_code: line.category_code,
        attribution: line.attribution,
        reason: varianceReason,
      })
    }
  }
  return { payload, error: '' }
}
