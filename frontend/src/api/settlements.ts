import type { BudgetCategory, BudgetProject } from './budgets'
import { client } from './client'

export interface SettlementProject extends BudgetProject {
  can_correct: boolean
}

export interface EffectiveTotals {
  confirmed_months: number
  revenue: string
  cost: string
  gross: string
  margin: string | null
}

export interface SettlementMonth {
  year: number
  month: number
  key: string
  label: string
  has_baseline: boolean
  baseline_id: number | null
  baseline_version_no: number | null
  baseline_revenue: string | null
  baseline_cost: string | null
  baseline_gross: string | null
  baseline_margin: string | null
  active_settlement_id: number | null
  draft_settlement_id: number | null
  settlement_status: string
}

export interface SettlementSummary {
  id: number
  project_id: number
  year: number
  month: number
  version_no: number
  label: string
  kind: string
  status: string
  revision: number
  reason: string
  baseline_id: number | null
  budget_version_id: number | null
  budget_version_no: number | null
  budget_revenue: string
  budget_cost: string
  budget_gross: string
  budget_margin: string | null
  threshold: string
  currency: string
  actual_revenue: string
  actual_cost: string
  actual_gross: string
  revenue_variance: string
  cost_variance: string
  gross_variance: string
  actual_margin: string | null
  margin_variance: string | null
  income_record_count: number
  cost_record_count: number
  created_by: number
  actor: string
  created_at: string
  updated_at: string
  confirmed_by: number | null
  confirmed_by_name: string | null
  confirmed_at: string | null
  base_settlement_id: number | null
  superseded_by_id: number | null
}

export interface SettlementSourceRecord {
  id: number
  category_code: string
  attribution: string
  amount: string
  source_type: string
  source_line_no: number
  source_reference: string
  reason: string
}

export interface SettlementLine {
  id: number
  category_code: string
  category_name: string
  category: '收入' | '成本'
  attribution: string
  budget_amount: string
  actual_amount: string
  variance_amount: string
  variance_reason: string
  source_type: string
  source_snapshot: {
    source_type: string
    source_line_no: number
    source_reference: string
    amount: string
    reason: string
  }[]
}

export interface SettlementDetail extends SettlementSummary {
  lines: SettlementLine[]
  income_records: SettlementSourceRecord[]
  cost_records: SettlementSourceRecord[]
}

export interface SettlementWorkspace {
  project: SettlementProject
  categories: BudgetCategory[]
  months: SettlementMonth[]
  settlements: SettlementSummary[]
  selected: SettlementDetail | null
  effective: EffectiveTotals
  notices: string[]
}

export interface SourceRecordInput {
  category_code: string
  attribution: string
  amount: string
  source_type: '人工'
  source_reference: string
  reason: string
}

export interface VarianceReasonInput {
  category_code: string
  attribution: string
  reason: string
}

export interface SettlementPayloadInput {
  income_records: SourceRecordInput[]
  cost_records: SourceRecordInput[]
  variance_reasons: VarianceReasonInput[]
}

export interface CreatedSettlement {
  id: number
  project_id: number
  year: number
  month: number
  version_no: number
  label: string
  status: string
  revision: number
  baseline_id: number | null
  idempotent: boolean
}

export interface SavedSettlement {
  id: number
  project_id: number
  year: number
  month: number
  version_no: number
  label: string
  status: string
  revision: number
  baseline_id: number | null
  idempotent: boolean
}

export interface SettlementAction {
  settlement: SettlementDetail
  idempotent: boolean
}

function csrfHeaders(csrf: string) {
  return { 'X-CSRF-Token': csrf }
}

export async function readSettlements(
  projectId: number,
  params: { year?: number; month?: number; settlement_id?: number } = {},
) {
  const response = await client.get<SettlementWorkspace>(`/projects/${projectId}/settlements`, {
    params,
  })
  return response.data
}

export async function createSettlement(
  projectId: number,
  data: { submission: string; year: number; month: number; reason?: string },
  csrf: string,
) {
  const response = await client.post<CreatedSettlement>(
    `/projects/${projectId}/settlements`,
    data,
    { headers: csrfHeaders(csrf) },
  )
  return response.data
}

export async function saveSettlement(
  settlementId: number,
  data: {
    revision: number
    idempotency_key: string
    reason?: string
    income_records: SourceRecordInput[]
    cost_records: SourceRecordInput[]
    variance_reasons: VarianceReasonInput[]
  },
  csrf: string,
) {
  const response = await client.patch<SavedSettlement>(`/settlements/${settlementId}`, data, {
    headers: csrfHeaders(csrf),
  })
  return response.data
}

export async function confirmSettlement(
  settlementId: number,
  data: { revision: number; idempotency_key: string },
  csrf: string,
) {
  const response = await client.post<SettlementAction>(
    `/settlements/${settlementId}/confirm`,
    data,
    { headers: csrfHeaders(csrf) },
  )
  return response.data
}

export async function correctSettlement(
  settlementId: number,
  data: SettlementPayloadInput & {
    revision: number
    idempotency_key: string
    reason: string
  },
  csrf: string,
) {
  const response = await client.post<SettlementAction>(
    `/settlements/${settlementId}/correct`,
    data,
    { headers: csrfHeaders(csrf) },
  )
  return response.data
}
