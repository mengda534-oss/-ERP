import { client } from './client'

export interface BudgetContract {
  id: number
  number: string
  revision: number
  currency: string
  gross: string
  tax: string
  tax_rate: string
  starts_on: string
  ends_on: string
}

export interface BudgetProject {
  id: number
  number: string
  name: string
  customer: string
  contract_id: number
  contract_number: string
  contract_revision: number
  currency: string
  lead_id: number
  lead: string
  kind: string
  starts_on: string
  ends_on: string
  hours: string
  threshold: string
  status: string
  contract: BudgetContract | null
  can_edit: boolean
  can_confirm: boolean
  comparison_status: string
  comparison_message: string
  income_basis: string
  approval_basis: string
}

export interface BudgetCategory {
  code: string
  name: string
  category: '收入' | '成本'
  sort_order: number
}

export interface BudgetLine {
  year: number
  month: number
  category_code: string
  attribution: string
  amount: string
}

export interface VersionSummary {
  id: number
  budget_id: number
  project_id: number
  version_no: number
  label: string
  kind: string
  status: string
  revision: number
  reason: string
  base_version_id: number | null
  fork_from_id: number | null
  actor_id: number
  actor: string
  creator_id: number
  created_at: string
  updated_at: string
  confirmed_at: string | null
  contract_id: number
  contract_revision: number
  currency: string
  threshold: string
  affected_months: string[] | null
  before_revenue: string | null
  after_revenue: string | null
  before_cost: string | null
  after_cost: string | null
  total_revenue: string
  total_cost: string
  gross: string
  open_months: string[]
}

export interface VersionDetail extends VersionSummary {
  lines: BudgetLine[]
}

export interface BudgetBaseline {
  id: number
  project_id: number
  version_id: number
  version_no: number
  year: number
  month: number
  revenue: string
  cost: string
  gross: string
  margin: string | null
  low_margin: boolean
  zero_income_with_cost: boolean
  actor_id: number
  actor: string
  confirmed_at: string
  current: boolean
}

export interface BudgetWorkspace {
  project: BudgetProject
  categories: BudgetCategory[]
  versions: VersionSummary[]
  version: VersionDetail | null
  baselines: BudgetBaseline[]
  active_version_id: number | null
}

export interface SavedBudget {
  id: number
  budget_id: number
  project_id: number
  version_no: number
  revision: number
  status: string
  forked: boolean
  idempotent: boolean
}

export interface ConfirmedBudget {
  version_id: number
  version_status: string
  revision: number
  baselines: BudgetBaseline[]
  idempotent: boolean
}

function headers(csrf: string) {
  return { 'X-CSRF-Token': csrf }
}

export async function readBudget(projectId: number, versionId?: number) {
  const response = await client.get<BudgetWorkspace>(`/projects/${projectId}/budgets`, {
    params: versionId ? { version_id: versionId } : {},
  })
  return response.data
}

export async function createBudget(
  projectId: number,
  data: { submission: string; kind: '初始' | '调整'; reason?: string; base_version_id?: number },
  csrf: string,
) {
  const response = await client.post<{
    id: number
    budget_id: number
    project_id: number
    version_no: number
    revision: number
    status: string
    idempotent: boolean
  }>(`/projects/${projectId}/budgets`, data, { headers: headers(csrf) })
  return response.data
}

export interface SaveBudgetInput {
  revision: number
  idempotency_key: string
  reason?: string
  lines?: {
    year: number
    month: number
    category_code: string
    attribution: string
    amount: string
  }[]
  allocations?: {
    year: number
    category_code: string
    attribution: string
    total: string
    months?: number[]
  }[]
}

export async function saveBudget(versionId: number, data: SaveBudgetInput, csrf: string) {
  const response = await client.patch<SavedBudget>(`/budgets/${versionId}`, data, {
    headers: headers(csrf),
  })
  return response.data
}

export async function confirmBudget(
  versionId: number,
  data: {
    revision: number
    idempotency_key: string
    year?: number
    month?: number
  },
  csrf: string,
) {
  const response = await client.post<ConfirmedBudget>(`/budgets/${versionId}/confirm`, data, {
    headers: headers(csrf),
  })
  return response.data
}
