import { client } from './client'

export const kinds = { companies: '公司', branches: '分支', departments: '部门', positions: '岗位' }
export type Kind = keyof typeof kinds
export interface Unit {
  id: number
  name: string
  revision: number
  branch_id: number | null
  role: string | null
}
interface Choice {
  id: number
  label: string
}
export type Organization = Record<Kind, Unit[]> & { accounts: Choice[]; managers: Choice[] }
export interface Assignment {
  department: string
  position: string
  manager: string | null
  created_at: string
  actor_id: number
  revision: number
}
export interface Employee {
  id: number
  number: string
  name: string
  department: string
  position: string
  manager: string | null
  revision: number
  department_id?: number
  position_id?: number
  manager_id?: number | null
  account_id?: number | null
  username?: string | null
  enabled?: boolean
  account_revision?: number
}
export async function save(path: string, data: object, csrf: string, patch = false) {
  const response = await client.request<{ id: number; revision: number; number?: string }>({
    url: path,
    method: patch ? 'PATCH' : 'POST',
    data,
    headers: { 'X-CSRF-Token': csrf },
  })
  return response.data
}
