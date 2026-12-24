import type { Contract } from './customers'
import { client } from './client'
export interface Person {
  id: number
  name: string
  number: string
}
export interface Candidate extends Person {
  lead: boolean
  member: boolean
  self_account: boolean
  can_threshold: boolean
}
export interface Template {
  id: number
  name: string
  stages: string[]
}
export interface Summary {
  id: number
  revision: number
  number: string
  name: string
  kind: string
  lead: string
  lead_id: number
  customer: string
  customer_id: number
  contract_number: string
  contract_revision: number
  status: string
  hours: string
  threshold: string
  starts_on: string
  ends_on: string
}
interface Task {
  id: number
  name: string
  done: boolean
  owner_id: number
  owner: string
}
export interface Stage extends Task {
  starts_on: string
  ends_on: string
}
export interface Milestone extends Task {
  stage_id: number
  due_on: string
}
interface Snapshot extends Summary {
  members: Person[]
  stages: Stage[]
  milestones: Milestone[]
}
export interface Project extends Snapshot {
  contract: Contract | null
  can_edit: boolean
  can_threshold: boolean
  employee_id: number | null
  history: {
    revision: number
    actor_id: number
    created_at: string
    reason: string
    transferred: number | null
    keep_previous: boolean | null
    snapshot: Snapshot
  }[]
}
export const kinds = ['软件定制', '开发服务', '系统集成']
export async function read<T>(path: string) {
  return (await client.get<T>(path)).data
}
export function initialPlan(deal: Contract, customer: string) {
  return {
    name: (customer + '软件定制项目').slice(0, 80),
    starts_on: deal.starts_on,
    ends_on: deal.ends_on,
    kind: kinds[0],
    hours: '',
    threshold: '20',
    customer_id: deal.customer_id,
    contract_id: deal.id,
    contract_revision: deal.revision,
  }
}
export function matches(person: Person, search: string) {
  return (person.name + person.number).toLowerCase().includes(search.trim().toLowerCase())
}
export function newKey() {
  // On an HTTP intranet randomUUID may be unavailable.
  const bytes = crypto.getRandomValues(new Uint8Array(16))
  bytes[6] = (bytes[6] & 15) | 64
  bytes[8] = (bytes[8] & 63) | 128
  return Array.from(
    bytes,
    (b, i) => ([4, 6, 8, 10].includes(i) ? '-' : '') + b.toString(16).padStart(2, '0'),
  ).join('')
}
