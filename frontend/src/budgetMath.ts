export type Attribution = '软件' | '硬件' | '公共'
export const ATTRIBUTIONS: Attribution[] = ['软件', '硬件', '公共']

export function cellKey(year: number, month: number, code: string, attribution: string) {
  return `${year}:${month}:${code}:${attribution}`
}

export function monthKey(year: number, month: number) {
  return `${year}-${String(month).padStart(2, '0')}`
}

/** 将金额文本转换为整数分；空值按零处理，非法值返回 null。 */
export function parseMoney(value: string): bigint | null {
  const text = value.trim()
  if (!text) return 0n
  const match = /^(\d{1,16})(?:\.(\d{1,2}))?$/.exec(text)
  if (!match) return null
  return BigInt(match[1]) * 100n + BigInt((match[2] || '').padEnd(2, '0') || '0')
}

export function normalizeMoney(value: string): string | null {
  const cents = parseMoney(value)
  if (cents === null) return null
  if (cents === 0n && !value.trim()) return ''
  return centsToInput(cents)
}

export function centsToInput(cents: bigint): string {
  const sign = cents < 0n ? '-' : ''
  const abs = cents < 0n ? -cents : cents
  const whole = abs / 100n
  const fraction = abs % 100n
  return sign + whole.toString() + '.' + fraction.toString().padStart(2, '0')
}

export function moneyText(cents: bigint): string {
  const sign = cents < 0n ? '-' : ''
  const abs = cents < 0n ? -cents : cents
  const whole = (abs / 100n).toString().replace(/\B(?=(\d{3})+(?!\d))/g, ',')
  return sign + whole + '.' + (abs % 100n).toString().padStart(2, '0')
}

/** 以整数分均摊，余分从最早月份依次分配。 */
export function allocate(totalCents: bigint, months: number[]): Map<number, bigint> {
  const ordered = [...new Set(months)].sort((a, b) => a - b)
  const result = new Map<number, bigint>()
  if (!ordered.length) return result
  const quotient = totalCents / BigInt(ordered.length)
  const remainder = totalCents % BigInt(ordered.length)
  ordered.forEach((month, index) => {
    result.set(month, quotient + (BigInt(index) < remainder ? 1n : 0n))
  })
  return result
}

function abs(value: bigint) {
  return value < 0n ? -value : value
}

/** 毛利率按汇总毛利除以汇总收入重算，四舍五入到百分比两位小数。 */
export function marginText(grossCents: bigint, revenueCents: bigint): string {
  if (revenueCents === 0n) return '—'
  const negative = grossCents < 0n
  const basisPoints = (abs(grossCents) * 10000n * 2n + abs(revenueCents)) / (2n * abs(revenueCents))
  const whole = basisPoints / 100n
  const fraction = (basisPoints % 100n).toString().padStart(2, '0')
  return (negative && basisPoints !== 0n ? '-' : '') + whole.toString() + '.' + fraction + '%'
}

export function thresholdBasisPoints(threshold: string): bigint {
  return parseMoney(threshold) ?? 2000n
}

/** 严格低于警戒线才触发；使用未舍入的毛利与收入比较。 */
export function isLowMargin(grossCents: bigint, revenueCents: bigint, threshold: string) {
  if (revenueCents <= 0n) return false
  return grossCents * 10000n < revenueCents * thresholdBasisPoints(threshold)
}

export function parsePaste(text: string): string[][] {
  const rows = text.replace(/\r\n/g, '\n').replace(/\r/g, '\n').split('\n')
  if (rows.length && rows[rows.length - 1] === '') rows.pop()
  return rows.map((row) => (row.includes('\t') ? row.split('\t') : row.split(',')))
}

export function periodMonths(startsOn: string, endsOn: string): { year: number; month: number }[] {
  const [startYear, startMonth] = startsOn.split('-').map(Number)
  const [endYear, endMonth] = endsOn.split('-').map(Number)
  const result: { year: number; month: number }[] = []
  let year = startYear
  let month = startMonth
  while (year < endYear || (year === endYear && month <= endMonth)) {
    result.push({ year, month })
    month += 1
    if (month > 12) {
      year += 1
      month = 1
    }
  }
  return result
}
