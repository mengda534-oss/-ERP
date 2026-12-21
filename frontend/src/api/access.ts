import { client, type Page } from './client'
export interface Option {
  code: string
  name: string
  scope: string
  enabled: boolean
}
export interface Role {
  code: string
  name: string
  revision: number
  options: Option[]
}
export interface Account {
  id: number
  username: string
  enabled: boolean
  revision: number
  roles: string[]
  position_role: string | null
}
export interface AuditEvent {
  id: number
  actor: string
  actor_id: number
  created_at: string
  action: string
  target_type: string
  target_id: string
  revision: number
  request_id: string
  reason: string
  before: Record<string, string[]>
  after: Record<string, string[]>
}
export async function readPage<T>(path: string, params: Record<string, unknown> = {}) {
  return (await client.get<Page<T>>(path, { params })).data
}
export async function saveAccess(
  target: Role | Account,
  selected: string[],
  reason: string,
  csrf: string,
) {
  const role = 'code' in target
  const path = role
    ? '/roles/' + target.code + '/capabilities'
    : '/accounts/' + target.id + '/roles'
  await client.put(
    path,
    { revision: target.revision, reason, [role ? 'capabilities' : 'roles']: selected },
    { headers: { 'X-CSRF-Token': csrf } },
  )
}
export const scopeNames: Record<string, string> = {
  self: '本人',
  company: '全公司',
  member: '参与或负责项目',
  lead: '负责项目',
  team: '本人、同部门和下属',
  direct: '直属下属',
}
