import { client } from './client'
import { readPage } from './access'

interface RecordId {
  id: number
  revision: number
}
export interface Customer extends RecordId {
  name: string
  owner_id: number
  owner: string
}
export interface Contact extends RecordId {
  customer_id: number
  name: string
  channel: string
}
export interface Contract extends RecordId {
  customer_id: number
  number: string
  starts_on: string
  ends_on: string
  currency: string
  gross: string
  tax_rate: string
  tax: string
}
interface Stamp {
  created_at: string
  actor_id: number
}
export interface Version extends Stamp {
  snapshot: Contract
}
interface Transfer extends Stamp {
  revision: number
  previous: string
  previous_id: number
  owner: string
  owner_id: number
}
interface Owner {
  id: number
  name: string
  number: string
}

export async function workspace(id: number, page: number, q: string) {
  const owners = (await client.get<Owner[]>('/customer-owners')).data
  if (!id) return { owners, list: await readPage<Customer>('/customers', { page, q }) }
  const path = '/customers/' + id
  const [customer, contacts, contracts, transfers] = await Promise.all([
    client.get<Customer>(path),
    client.get<Contact[]>('/contacts', { params: { customer_id: id } }),
    readPage<Contract>('/contracts', { customer_id: id, page }),
    client.get<Transfer[]>(path + '/handovers'),
  ])
  return {
    owners,
    detail: {
      customer: customer.data,
      contacts: contacts.data,
      contracts,
      transfers: transfers.data,
    },
  }
}

// Keep money in cents and rates in millionths, including at the numeric(18,2) limit.
function units(value: string, places: number) {
  const [whole, fraction = ''] = value.split('.')
  return BigInt(whole + fraction.padEnd(places, '0'))
}
export function rateRatio(percent: string) {
  if (!/^[0-9]{1,3}([.][0-9]{1,4})?$/.test(percent)) return ''
  const millionths = units(percent, 4)
  if (millionths > 1000000n) return ''
  return millionths === 1000000n ? '1' : '0.' + String(millionths).padStart(6, '0')
}
export function ratePercent(ratio: string) {
  return String(Number((Number(ratio) * 100).toFixed(4)))
}
function money(cents: bigint) {
  return String(cents / 100n) + '.' + String(cents % 100n).padStart(2, '0')
}
export function breakdown(gross: string, rate: string) {
  if (!/^[0-9]{1,16}([.][0-9]{1,2})?$/.test(gross) || !/^[01]([.][0-9]{1,6})?$/.test(rate)) return
  const cents = units(gross, 2),
    ratio = units(rate, 6)
  if (ratio > 1000000n || cents === 0n) return
  const divisor = 1000000n + ratio
  const tax = (cents * ratio + divisor / 2n) / divisor
  if (tax >= cents) return
  return { tax: money(tax), net: money(cents - tax) }
}
