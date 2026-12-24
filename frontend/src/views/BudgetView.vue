<script setup lang="ts">
import axios from 'axios'
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { onBeforeRouteLeave, useRoute, useRouter } from 'vue-router'
import { useAuth } from '../api/auth'
import {
  confirmBudget,
  createBudget,
  readBudget,
  saveBudget,
  type BudgetCategory,
  type BudgetLine,
  type BudgetWorkspace,
  type SavedBudget,
  type VersionSummary,
} from '../api/budgets'
import { errorMessage } from '../api/client'
import { newKey } from '../api/projects'
import {
  ATTRIBUTIONS,
  cellKey,
  centsToInput,
  isLowMargin,
  marginText,
  moneyText,
  monthKey,
  normalizeMoney,
  parseMoney,
  parsePaste,
  periodMonths,
  type Attribution,
} from '../budgetMath'
import AppDialog from '../components/AppDialog.vue'
import './management.css'

interface Row {
  category: BudgetCategory
  attribution: Attribution
}
interface MonthSummary {
  revenue: bigint
  cost: bigint
  gross: bigint
  low: boolean
  zeroIncomeWithCost: boolean
}
interface PendingSave {
  versionId: number
  revision: number
  key: string
  lines: BudgetLine[]
  linesJson: string
  reason: string
  snapshot: Record<string, string>
}
interface ActiveCell {
  rowIndex: number
  month: number
}

const route = useRoute()
const router = useRouter()
const auth = useAuth()
const projectId = computed(() => Number(route.params.id))
const workspace = ref<BudgetWorkspace | null>(null)
const loading = ref(false)
const loadError = ref('')
const selectedVersionId = ref<number | null>(null)
const compareVersionId = ref<number | null>(null)
const selectedYear = ref(new Date().getFullYear())
const serverLines = ref<Record<string, string>>({})
const draft = ref<Record<string, string>>({})
const saveState = ref<'idle' | 'dirty' | 'saving' | 'saved' | 'failed' | 'conflict'>('idle')
const saveError = ref('')
const notice = ref('')
const pasteErrors = ref<string[]>([])
const confirmError = ref('')
const confirming = ref(false)
const confirmMonth = ref('')
const adjustReason = ref('')
const creating = ref(false)
const createError = ref('')
const activeCell = ref<ActiveCell | null>(null)
const gridRef = ref<HTMLDivElement>()
const bulkOpen = ref(false)
const bulkMode = ref<'fill' | 'allocate'>('fill')
const bulkCode = ref('')
const bulkAttr = ref<Attribution>('软件')
const bulkAmount = ref('')
const bulkStart = ref(1)
const bulkEnd = ref(12)
const bulkMonths = ref('')
const bulkError = ref('')
const bulkBusy = ref(false)
let saveTimer: ReturnType<typeof setTimeout> | undefined
let currentSave: Promise<boolean> | null = null
let pendingRequest: PendingSave | null = null

const project = computed(() => workspace.value?.project)
const currentVersion = computed(() => workspace.value?.version ?? null)
const isActiveVersion = computed(
  () => !!workspace.value && selectedVersionId.value === workspace.value.active_version_id,
)
const years = computed(() => [
  ...new Set(
    periodMonths(project.value?.starts_on ?? '', project.value?.ends_on ?? '').map((x) => x.year),
  ),
])
const validMonthSet = computed(
  () =>
    new Set(
      periodMonths(project.value?.starts_on ?? '', project.value?.ends_on ?? '').map((x) =>
        monthKey(x.year, x.month),
      ),
    ),
)
const lockedMonths = computed(
  () => new Set((workspace.value?.baselines ?? []).map((b) => monthKey(b.year, b.month))),
)
const editableVersion = computed(
  () =>
    !!workspace.value &&
    !!currentVersion.value &&
    workspace.value.project.can_edit &&
    isActiveVersion.value &&
    currentVersion.value.open_months.length > 0,
)
const rows = computed<Row[]>(() =>
  (workspace.value?.categories ?? []).flatMap((category) =>
    ATTRIBUTIONS.map((attribution) => ({ category, attribution })),
  ),
)
const openMonthsForYear = computed(() =>
  (currentVersion.value?.open_months ?? [])
    .filter((value) => value.startsWith(`${selectedYear.value}-`))
    .map((value) => Number(value.slice(5)))
    .sort((a, b) => a - b),
)
const openMonthOptions = computed(() => currentVersion.value?.open_months ?? [])
const selectedSummary = computed(
  () =>
    workspace.value?.versions.find((item) => item.id === selectedVersionId.value) ??
    workspace.value?.versions[0],
)
const compareSummary = computed(
  () => workspace.value?.versions.find((item) => item.id === compareVersionId.value) ?? null,
)
const allMonths = computed(() =>
  periodMonths(project.value?.starts_on ?? '', project.value?.ends_on ?? '').map((item) =>
    monthKey(item.year, item.month),
  ),
)

function cellKeyFor(row: Row, month: number, year = selectedYear.value) {
  return cellKey(year, month, row.category.code, row.attribution)
}
function isValidMonth(month: number) {
  return validMonthSet.value.has(monthKey(selectedYear.value, month))
}
function isLockedMonth(month: number) {
  return lockedMonths.value.has(monthKey(selectedYear.value, month))
}
function isCellEditable(row: Row, month: number) {
  return editableVersion.value && isValidMonth(month) && !isLockedMonth(month)
}
function serverCents(key: string) {
  return parseMoney(serverLines.value[key] ?? '') ?? 0n
}
function cellCents(year: number, month: number, categoryCode: string, attribution: string) {
  const key = cellKey(year, month, categoryCode, attribution)
  const value = key in draft.value ? draft.value[key] : (serverLines.value[key] ?? '')
  return parseMoney(value ?? '') ?? 0n
}
function cellInput(rowIndex: number, month: number) {
  const row = rows.value[rowIndex]
  if (!row) return ''
  const key = cellKeyFor(row, month)
  if (key in draft.value) return draft.value[key]
  const cents = serverCents(key)
  return cents === 0n ? '' : centsToInput(cents)
}
function staticCell(rowIndex: number, month: number) {
  const row = rows.value[rowIndex]
  if (!row) return ''
  return moneyText(cellCents(selectedYear.value, month, row.category.code, row.attribution))
}
function cellClass(rowIndex: number, month: number) {
  return {
    locked: isLockedMonth(month),
    outside: !isValidMonth(month),
    invalid: !!draftErrors.value[cellKeyFor(rows.value[rowIndex], month)],
  }
}
function rowTotal(row: Row) {
  let total = 0n
  for (let month = 1; month <= 12; month += 1) {
    total += cellCents(selectedYear.value, month, row.category.code, row.attribution)
  }
  return total
}
function summarize(revenue: bigint, cost: bigint, low: boolean): MonthSummary {
  return {
    revenue,
    cost,
    gross: revenue - cost,
    low,
    zeroIncomeWithCost: revenue === 0n && cost > 0n,
  }
}
function monthSummary(year: number, month: number): MonthSummary {
  const baseline = isActiveVersion.value
    ? workspace.value?.baselines.find((item) => item.year === year && item.month === month)
    : undefined
  if (baseline) {
    const revenue = parseMoney(baseline.revenue) ?? 0n
    const cost = parseMoney(baseline.cost) ?? 0n
    const gross = parseMoney(baseline.gross) ?? revenue - cost
    return {
      revenue,
      cost,
      gross,
      low: baseline.low_margin,
      zeroIncomeWithCost: baseline.zero_income_with_cost,
    }
  }
  let revenue = 0n
  let cost = 0n
  for (const category of workspace.value?.categories ?? []) {
    for (const attribution of ATTRIBUTIONS) {
      const amount = cellCents(year, month, category.code, attribution)
      if (category.category === '收入') revenue += amount
      else cost += amount
    }
  }
  const threshold = currentVersion.value?.threshold ?? project.value?.threshold ?? '20.00'
  return summarize(revenue, cost, isLowMargin(revenue - cost, revenue, threshold))
}
function warningText(summary: MonthSummary) {
  const flags: string[] = []
  if (summary.gross < 0n) flags.push('负毛利')
  if (summary.zeroIncomeWithCost) flags.push('零收入有投入')
  else if (summary.low) flags.push('低毛利')
  return flags.join('、')
}
const monthSummaries = computed(() =>
  Array.from({ length: 12 }, (_, index) => monthSummary(selectedYear.value, index + 1)),
)
const yearTotals = computed(() => {
  let revenue = 0n
  let cost = 0n
  for (const item of monthSummaries.value) {
    revenue += item.revenue
    cost += item.cost
  }
  return { revenue, cost, gross: revenue - cost, margin: marginText(revenue - cost, revenue) }
})
const yearWarning = computed(() =>
  warningText(
    summarize(
      yearTotals.value.revenue,
      yearTotals.value.cost,
      isLowMargin(
        yearTotals.value.gross,
        yearTotals.value.revenue,
        currentVersion.value?.threshold ?? '20.00',
      ),
    ),
  ),
)
const allTotals = computed(() => {
  let revenue = 0n
  let cost = 0n
  for (const key of allMonths.value) {
    const [year, month] = key.split('-').map(Number)
    const item = monthSummary(year, month)
    revenue += item.revenue
    cost += item.cost
  }
  return { revenue, cost, gross: revenue - cost, margin: marginText(revenue - cost, revenue) }
})
const compareDelta = computed(() => {
  const selected = selectedSummary.value
  const other = compareSummary.value
  if (!selected || !other) return null
  const value = (item: VersionSummary, key: 'total_revenue' | 'total_cost' | 'gross') =>
    parseMoney(item[key]) ?? 0n
  return {
    revenue: value(selected, 'total_revenue') - value(other, 'total_revenue'),
    cost: value(selected, 'total_cost') - value(other, 'total_cost'),
    gross: value(selected, 'gross') - value(other, 'gross'),
  }
})
const draftErrors = computed(() => {
  const result: Record<string, string> = {}
  for (const [key, value] of Object.entries(draft.value)) {
    if (normalizeMoney(value) === null) result[key] = '金额不能为负，最多两位小数。'
  }
  return result
})
const hasUnsaved = computed(() =>
  Object.keys(draft.value).some((key) => {
    const normalized = normalizeMoney(draft.value[key] ?? '')
    if (normalized === null) return true
    const saved = normalizeMoney(serverLines.value[key] ?? '') ?? ''
    return normalized !== saved
  }),
)
const saveLabel = computed(() => {
  if (saveState.value === 'saving') return '保存中…'
  if (saveState.value === 'failed') return '保存失败'
  if (saveState.value === 'conflict') return '保存冲突'
  if (saveState.value === 'dirty') return '待保存…'
  if (saveState.value === 'saved' && !hasUnsaved.value) return '已保存'
  return '—'
})
const canConfirmActive = computed(
  () =>
    !!workspace.value &&
    !!currentVersion.value &&
    workspace.value.project.can_confirm &&
    isActiveVersion.value &&
    currentVersion.value.open_months.length > 0,
)

function formatTime(value: string) {
  return new Date(value).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai' })
}
function monthLabel(value: string) {
  const [year, month] = value.split('-')
  return `${year} 年 ${Number(month)} 月`
}
function deltaText(value: bigint) {
  return (value > 0n ? '+' : '') + moneyText(value)
}
function businessError(cause: unknown) {
  if (axios.isAxiosError(cause)) {
    const status = cause.response?.status ?? 0
    const body = cause.response?.data as
      { message?: string; request_id?: string; fields?: Record<string, string> } | undefined
    if ([409, 422].includes(status) && body?.message) {
      return (
        body.message +
        (body.fields ? ' ' + Object.values(body.fields).join('；') : '') +
        (body.request_id ? ' 请求编号 ' + body.request_id : '')
      )
    }
  }
  return errorMessage(cause, true)
}

async function openWorkspace(versionId?: number, preserve?: { snapshot: Record<string, string> }) {
  if (!projectId.value) return
  loading.value = true
  loadError.value = ''
  try {
    const data = await readBudget(projectId.value, versionId)
    const oldDraft = preserve ? { ...draft.value } : {}
    workspace.value = data
    selectedVersionId.value = data.version?.id ?? null
    serverLines.value = {}
    draft.value = {}
    pasteErrors.value = []
    saveError.value = ''
    confirmError.value = ''
    if (data.version) {
      for (const line of data.version.lines) {
        const cents = parseMoney(line.amount) ?? 0n
        if (cents !== 0n) {
          const normalized = normalizeMoney(line.amount) ?? ''
          serverLines.value[cellKey(line.year, line.month, line.category_code, line.attribution)] =
            normalized
        }
      }
    }
    const list = [
      ...new Set(periodMonths(data.project.starts_on, data.project.ends_on).map((x) => x.year)),
    ]
    if (!list.includes(selectedYear.value)) selectedYear.value = list[0] ?? new Date().getFullYear()
    selectedYear.value = Math.min(
      Math.max(selectedYear.value, list[0] ?? 1900),
      list.at(-1) ?? 9999,
    )
    if (
      !data.versions.some((item) => item.id === compareVersionId.value) ||
      compareVersionId.value === selectedVersionId.value
    ) {
      compareVersionId.value =
        data.versions.find((item) => item.id !== selectedVersionId.value)?.id ??
        selectedVersionId.value
    }
    const open = data.version?.open_months ?? []
    if (!open.includes(confirmMonth.value)) confirmMonth.value = open[0] ?? ''
    if (preserve) {
      for (const [key, value] of Object.entries(oldDraft)) {
        if (value !== (preserve.snapshot[key] ?? '')) draft.value[key] = value
      }
    }
    saveState.value = hasUnsaved.value ? 'dirty' : 'saved'
    if (hasUnsaved.value) scheduleSave()
  } catch (cause) {
    loadError.value = errorMessage(cause)
    if (hasUnsaved.value) saveState.value = 'failed'
  } finally {
    loading.value = false
  }
}

function scheduleSave(delay = 900) {
  if (saveTimer) clearTimeout(saveTimer)
  saveTimer = setTimeout(() => {
    saveTimer = undefined
    void flushSave()
  }, delay)
}

function buildChangedLines(): BudgetLine[] {
  const lines: BudgetLine[] = []
  for (const [key, raw] of Object.entries(draft.value)) {
    const normalized = normalizeMoney(raw)
    if (normalized === null) continue
    const saved = normalizeMoney(serverLines.value[key] ?? '') ?? ''
    if (normalized === saved) continue
    const [year, month, categoryCode, attribution] = key.split(':')
    lines.push({
      year: Number(year),
      month: Number(month),
      category_code: categoryCode,
      attribution,
      amount: normalized === '' ? '0.00' : normalized,
    })
  }
  return lines
}

async function flushSave(): Promise<boolean> {
  if (saveTimer) {
    clearTimeout(saveTimer)
    saveTimer = undefined
  }
  if (currentSave) {
    const ok = await currentSave
    if (ok && hasUnsaved.value && saveState.value === 'dirty') return flushSave()
    return ok
  }
  if (!workspace.value?.version) return true
  if (Object.keys(draftErrors.value).length) {
    saveState.value = 'failed'
    saveError.value = '请修正标红金额后再保存：金额不能为负，最多两位小数。'
    return false
  }
  const version = workspace.value.version
  const lines = buildChangedLines()
  if (!lines.length) {
    saveState.value = 'saved'
    saveError.value = ''
    pendingRequest = null
    return true
  }
  const linesJson = JSON.stringify(lines)
  let request = pendingRequest
  if (
    !request ||
    request.versionId !== version.id ||
    request.revision !== version.revision ||
    request.linesJson !== linesJson
  ) {
    request = {
      versionId: version.id,
      revision: version.revision,
      key: newKey(),
      lines,
      linesJson,
      reason: adjustReason.value.trim(),
      snapshot: { ...draft.value },
    }
    pendingRequest = request
  }
  const sent = request
  saveState.value = 'saving'
  saveError.value = ''
  const run = (async () => {
    try {
      const result: SavedBudget = await saveBudget(
        sent.versionId,
        {
          revision: sent.revision,
          idempotency_key: sent.key,
          reason: sent.reason || undefined,
          lines: sent.lines,
        },
        auth.user!.csrf_token,
      )
      pendingRequest = null
      if (result.forked || result.id !== sent.versionId) {
        await openWorkspace(result.id, { snapshot: sent.snapshot })
        notice.value =
          '已生成调整版本 V' + result.version_no + '，原月度基准保持不变，已确认月份请勿覆盖。'
        return true
      }
      for (const line of sent.lines) {
        const key = cellKey(line.year, line.month, line.category_code, line.attribution)
        const savedNormalized = normalizeMoney(line.amount) ?? ''
        if ((draft.value[key] ?? '') === (sent.snapshot[key] ?? '')) {
          if (savedNormalized === '' || savedNormalized === '0.00') delete serverLines.value[key]
          else serverLines.value[key] = savedNormalized
          delete draft.value[key]
        } else if (savedNormalized === '' || savedNormalized === '0.00') {
          delete serverLines.value[key]
        } else {
          serverLines.value[key] = savedNormalized
        }
      }
      if (workspace.value?.version) {
        workspace.value.version.revision = result.revision
        workspace.value.version.status = result.status
        const meta = workspace.value.versions.find((item) => item.id === result.id)
        if (meta) {
          meta.revision = result.revision
          meta.status = result.status
        }
      }
      saveState.value = hasUnsaved.value ? 'dirty' : 'saved'
      notice.value = '草稿已保存。'
      if (hasUnsaved.value) scheduleSave()
      return true
    } catch (cause) {
      const status = axios.isAxiosError(cause) ? cause.response?.status : 0
      if (status === 409) {
        saveState.value = 'conflict'
        saveError.value = businessError(cause)
      } else {
        saveState.value = 'failed'
        saveError.value = businessError(cause)
      }
      return false
    } finally {
      currentSave = null
    }
  })()
  currentSave = run
  return run
}

function onCellInput(rowIndex: number, month: number, value: string) {
  const row = rows.value[rowIndex]
  if (!row) return
  const key = cellKeyFor(row, month)
  draft.value = { ...draft.value, [key]: value }
  if (saveState.value === 'failed') pendingRequest = null
  if (saveState.value !== 'conflict') saveState.value = 'dirty'
  scheduleSave()
}
function onCellFocus(rowIndex: number, month: number) {
  activeCell.value = { rowIndex, month }
}
function onCellBlur(rowIndex: number, month: number) {
  const row = rows.value[rowIndex]
  if (!row) return
  const key = cellKeyFor(row, month)
  const raw = draft.value[key]
  if (raw === undefined) return
  const normalized = normalizeMoney(raw)
  if (normalized === null) return
  if (normalized === (normalizeMoney(serverLines.value[key] ?? '') ?? '')) delete draft.value[key]
  else draft.value[key] = normalized
  scheduleSave()
}
function focusCell(key: string) {
  const input = gridRef.value?.querySelector<HTMLInputElement>(`input[data-key="${key}"]`)
  if (input) {
    input.focus()
    input.select()
  }
}
function moveVertical(rowIndex: number, month: number, step: number) {
  for (let index = rowIndex + step; index >= 0 && index < rows.value.length; index += step) {
    const candidate = rows.value[index]
    if (candidate && isCellEditable(candidate, month)) {
      focusCell(cellKeyFor(candidate, month))
      return
    }
  }
}
function moveHorizontal(rowIndex: number, month: number, step: number) {
  const row = rows.value[rowIndex]
  if (!row) return
  for (let index = month + step; index >= 1 && index <= 12; index += step) {
    if (isCellEditable(row, index)) {
      focusCell(cellKeyFor(row, index))
      return
    }
  }
}
function onCellKeydown(event: KeyboardEvent, rowIndex: number, month: number) {
  if (event.isComposing) return
  const input = event.target as HTMLInputElement
  if (event.key === 'ArrowUp') {
    event.preventDefault()
    moveVertical(rowIndex, month, -1)
  } else if (event.key === 'ArrowDown') {
    event.preventDefault()
    moveVertical(rowIndex, month, 1)
  } else if (event.key === 'Enter') {
    event.preventDefault()
    moveVertical(rowIndex, month, event.shiftKey ? -1 : 1)
  } else if (event.key === 'ArrowLeft' && input.selectionStart === 0) {
    event.preventDefault()
    moveHorizontal(rowIndex, month, -1)
  } else if (event.key === 'ArrowRight' && input.selectionStart === input.value.length) {
    event.preventDefault()
    moveHorizontal(rowIndex, month, 1)
  }
}
function onCellPaste(event: ClipboardEvent, rowIndex: number, month: number) {
  const text = event.clipboardData?.getData('text/plain') ?? ''
  event.preventDefault()
  const row = rows.value[rowIndex]
  if (!row) return
  if (!editableVersion.value) {
    pasteErrors.value = ['当前版本或角色为只读，不能粘贴预算金额。']
    return
  }
  if (!isValidMonth(month)) {
    pasteErrors.value = [`${selectedYear.value} 年 ${month} 月不在项目周期内，不能粘贴到该单元格。`]
    return
  }
  const matrix = parsePaste(text)
  const errors: string[] = []
  const updates: Record<string, string> = {}
  for (let rowOffset = 0; rowOffset < matrix.length; rowOffset += 1) {
    for (let columnOffset = 0; columnOffset < matrix[rowOffset].length; columnOffset += 1) {
      const targetRow = rows.value[rowIndex + rowOffset]
      const targetMonth = month + columnOffset
      const position = `第 ${rowOffset + 1} 行第 ${columnOffset + 1} 列`
      if (!targetRow) {
        errors.push(`${position}：超出科目范围，未粘贴任何数据。`)
        continue
      }
      const label = `${selectedYear.value} 年 ${targetMonth} 月 · ${targetRow.category.name}（${targetRow.attribution}归属）`
      if (targetMonth > 12) {
        errors.push(`${position}（${label}）：超出 12 月，未粘贴任何数据。`)
        continue
      }
      const value = matrix[rowOffset][columnOffset].trim()
      const normalized = normalizeMoney(value)
      if (normalized === null) {
        errors.push(`${position}（${label}）：金额“${value}”非法，不能为负且最多两位小数。`)
        continue
      }
      if (!isValidMonth(targetMonth)) {
        errors.push(`${position}（${label}）：该月不在项目周期内，不能覆盖。`)
        continue
      }
      if (isLockedMonth(targetMonth)) {
        errors.push(`${position}（${label}）：该月已确认，基准不可覆盖。`)
        continue
      }
      if (!isCellEditable(targetRow, targetMonth)) {
        errors.push(`${position}（${label}）：该单元格只读。`)
        continue
      }
      updates[cellKeyFor(targetRow, targetMonth)] = normalized
    }
  }
  if (errors.length) {
    pasteErrors.value = errors
    return
  }
  pasteErrors.value = []
  if (Object.keys(updates).length) {
    draft.value = { ...draft.value, ...updates }
    if (saveState.value !== 'conflict') saveState.value = 'dirty'
    notice.value = ''
    scheduleSave()
  }
}
async function retrySave() {
  await flushSave()
}
async function reloadAfterConflict() {
  pendingRequest = null
  saveError.value = ''
  notice.value = ''
  await openWorkspace()
  notice.value = '已重新加载最新预算。'
}
async function changeVersion(next: number, select?: HTMLSelectElement) {
  if (next === selectedVersionId.value) return
  if (hasUnsaved.value || currentSave) {
    const ok = await flushSave()
    if (!ok) {
      if (select) select.value = String(selectedVersionId.value ?? '')
      return
    }
  }
  await openWorkspace(next)
  const target = workspace.value?.version?.id ?? selectedVersionId.value
  selectedVersionId.value = target ?? next
  if (select) select.value = String(selectedVersionId.value ?? '')
}
function onVersionSelect(event: Event) {
  void changeVersion(
    Number((event.target as HTMLSelectElement).value),
    event.target as HTMLSelectElement,
  )
}
function selectVersion(id: number) {
  void changeVersion(id)
}
function onYearChange() {
  const months = openMonthsForYear.value
  if (months.length) confirmMonth.value = monthKey(selectedYear.value, months[0])
  if (hasUnsaved.value) void flushSave()
}
function onCompareSelect(event: Event) {
  compareVersionId.value = Number((event.target as HTMLSelectElement).value)
}
async function createInitial() {
  if (creating.value) return
  creating.value = true
  createError.value = ''
  try {
    const result = await createBudget(
      projectId.value,
      { submission: newKey(), kind: '初始', reason: '初始预算' },
      auth.user!.csrf_token,
    )
    await openWorkspace(result.id)
    notice.value = '已创建初始预算草稿 V1，可开始填写。'
  } catch (cause) {
    createError.value = businessError(cause)
  } finally {
    creating.value = false
  }
}
async function confirmSelected(all: boolean) {
  if (!workspace.value?.version || confirming.value) return
  if (hasUnsaved.value || currentSave) {
    const ok = await flushSave()
    if (!ok) return
  }
  const version = workspace.value.version
  if (!version || version.id !== workspace.value.active_version_id) {
    confirmError.value = '历史版本不能确认，请切换到最新版本。'
    return
  }
  const payload: { revision: number; idempotency_key: string; year?: number; month?: number } = {
    revision: version.revision,
    idempotency_key: newKey(),
  }
  if (!all) {
    if (!confirmMonth.value) {
      confirmError.value = '请选择要确认的月份。'
      return
    }
    const [year, month] = confirmMonth.value.split('-').map(Number)
    payload.year = year
    payload.month = month
  }
  confirming.value = true
  confirmError.value = ''
  try {
    await confirmBudget(version.id, payload, auth.user!.csrf_token)
    notice.value = all
      ? '已确认全部开放月份的预算基准，月度基准已冻结。'
      : `已确认 ${monthLabel(confirmMonth.value)}预算基准，该月已冻结。`
    await openWorkspace(version.id)
  } catch (cause) {
    confirmError.value = businessError(cause)
  } finally {
    confirming.value = false
  }
}
function openBulk(mode: 'fill' | 'allocate') {
  if (!editableVersion.value) return
  bulkMode.value = mode
  const active = activeCell.value
  const activeRow = active ? rows.value[active.rowIndex] : undefined
  const fallback = rows.value.find((row) => row.category.category === '收入') ?? rows.value[0]
  const chosen = activeRow ?? fallback
  bulkCode.value = chosen?.category.code ?? ''
  bulkAttr.value = chosen?.attribution ?? '软件'
  bulkAmount.value = ''
  const months = openMonthsForYear.value
  bulkStart.value = months[0] ?? 1
  bulkEnd.value = months.at(-1) ?? 12
  bulkMonths.value = months.join(',')
  bulkError.value = ''
  bulkOpen.value = true
}
function parseMonthList(text: string) {
  const values = text
    .split(/[,，\s]+/)
    .filter(Boolean)
    .map(Number)
  return values
}
async function applyBulk() {
  if (bulkBusy.value || !workspace.value?.version) return
  bulkError.value = ''
  if (!editableVersion.value) {
    bulkError.value = '当前版本或角色为只读，不能修改预算。'
    return
  }
  const normalized = normalizeMoney(bulkAmount.value)
  if (normalized === null) {
    bulkError.value = '金额不能为负，最多两位小数。'
    return
  }
  let months: number[] = []
  if (bulkMode.value === 'fill') {
    if (bulkStart.value > bulkEnd.value) {
      bulkError.value = '起始月份不能晚于结束月份。'
      return
    }
    for (let month = bulkStart.value; month <= bulkEnd.value; month += 1) {
      if (!isValidMonth(month)) {
        bulkError.value = `${selectedYear.value} 年 ${month} 月不在项目周期内，请缩小填充范围。`
        return
      }
      if (isLockedMonth(month)) {
        bulkError.value = `${selectedYear.value} 年 ${month} 月已确认，请缩小填充范围。`
        return
      }
      months.push(month)
    }
  } else {
    months = parseMonthList(bulkMonths.value)
    if (
      !months.length ||
      months.some((month) => !Number.isInteger(month) || month < 1 || month > 12) ||
      new Set(months).size !== months.length
    ) {
      bulkError.value = '请用逗号填写不重复的月份编号（1 至 12）。'
      return
    }
    for (const month of months) {
      if (!isValidMonth(month)) {
        bulkError.value = `${selectedYear.value} 年 ${month} 月不在项目周期内。`
        return
      }
      if (isLockedMonth(month)) {
        bulkError.value = `${selectedYear.value} 年 ${month} 月已确认，不能均摊到已确认月份。`
        return
      }
    }
    months = [...months].sort((a, b) => a - b)
  }
  if (!bulkCode.value) {
    bulkError.value = '请选择预算科目。'
    return
  }
  if (hasUnsaved.value || currentSave) {
    const ok = await flushSave()
    if (!ok) {
      bulkError.value = saveError.value || '请先处理尚未保存的修改。'
      return
    }
  }
  const version = workspace.value.version
  if (!version || version.id !== workspace.value.active_version_id) {
    bulkError.value = '预算版本已变化，请重新打开后再操作。'
    return
  }
  bulkBusy.value = true
  try {
    const base = {
      revision: version.revision,
      idempotency_key: newKey(),
      reason: adjustReason.value.trim() || undefined,
    }
    const result =
      bulkMode.value === 'fill'
        ? await saveBudget(
            version.id,
            {
              ...base,
              lines: months.map((month) => ({
                year: selectedYear.value,
                month,
                category_code: bulkCode.value,
                attribution: bulkAttr.value,
                amount: normalized === '' ? '0.00' : normalized,
              })),
            },
            auth.user!.csrf_token,
          )
        : await saveBudget(
            version.id,
            {
              ...base,
              allocations: [
                {
                  year: selectedYear.value,
                  category_code: bulkCode.value,
                  attribution: bulkAttr.value,
                  total: normalized === '' ? '0.00' : normalized,
                  months,
                },
              ],
            },
            auth.user!.csrf_token,
          )
    bulkOpen.value = false
    notice.value =
      bulkMode.value === 'fill'
        ? `已批量填充 ${months.length} 个月。`
        : `已按整数分均摊到 ${months.length} 个月${result.forked ? '，并生成调整版本 V' + result.version_no : ''}。`
    await openWorkspace(result.id)
  } catch (cause) {
    bulkError.value = businessError(cause)
  } finally {
    bulkBusy.value = false
  }
}

onMounted(() => {
  void openWorkspace()
})
onUnmounted(() => {
  if (saveTimer) clearTimeout(saveTimer)
})
onBeforeRouteLeave(async () => {
  if (hasUnsaved.value || currentSave) {
    const ok = await flushSave()
    if (!ok) {
      loadError.value = '请先处理尚未保存的预算修改（可修正或重新加载后再离开）。'
      return false
    }
  }
  return true
})
</script>

<template>
  <section class="management budget-page">
    <div class="row">
      <el-button @click="router.push({ path: '/projects', query: { id: projectId } })"
        >返回项目概览</el-button
      >
    </div>
    <p v-if="notice" class="success" role="status">{{ notice }}</p>
    <p v-if="loadError" role="alert">
      {{ loadError }}
      <el-button v-if="workspace" @click="reloadAfterConflict">重新加载</el-button>
    </p>
    <p v-if="loading" role="status">正在加载预算数据…</p>

    <template v-if="workspace && project">
      <section class="panel management">
        <div class="row">
          <h2>{{ project.number }} · {{ project.name }} · 预算管理</h2>
          <span class="status-pill">{{ project.status }}</span>
        </div>
        <dl class="project-facts">
          <div>
            <dt>客户</dt>
            <dd>{{ project.customer }}</dd>
          </div>
          <div>
            <dt>合同</dt>
            <dd>{{ project.contract_number }} · 第 {{ project.contract_revision }} 版</dd>
          </div>
          <div>
            <dt>合同金额</dt>
            <dd v-if="project.contract">
              {{ project.contract.currency }}
              {{ moneyText(parseMoney(project.contract.gross) ?? 0n) }}（含税）
            </dd>
            <dd v-else>按商务权限不展示</dd>
          </div>
          <div>
            <dt>币种 / 金额单位</dt>
            <dd>{{ project.currency }} / 元（精确到分）</dd>
          </div>
          <div>
            <dt>项目经理</dt>
            <dd>{{ project.lead }}</dd>
          </div>
          <div>
            <dt>项目类型</dt>
            <dd>{{ project.kind }}</dd>
          </div>
          <div>
            <dt>项目周期</dt>
            <dd>{{ project.starts_on }} 至 {{ project.ends_on }}</dd>
          </div>
          <div>
            <dt>计划工时</dt>
            <dd>{{ project.hours }} 小时</dd>
          </div>
          <div>
            <dt>毛利警戒线</dt>
            <dd>{{ project.threshold }}%（项目配置优先）</dd>
          </div>
        </dl>
        <p>
          <strong>合同差额：{{ project.comparison_status }}</strong> ·
          {{ project.comparison_message }}
        </p>
        <p>{{ project.income_basis }}</p>
        <p>{{ project.approval_basis }}</p>
      </section>

      <section v-if="!currentVersion" class="panel management empty-budget">
        <h2>尚未创建预算</h2>
        <p>
          从初始预算开始，系统自动生成版本号
          V1。确认后的月份会冻结为月度基准；后续调整另存版本，只影响开放月份。
        </p>
        <el-button
          v-if="project.can_edit"
          type="primary"
          :disabled="creating"
          @click="createInitial"
          >开始编制预算</el-button
        >
        <p v-else>当前角色可查看，但没有预算编制权限。</p>
        <p v-if="createError" role="alert">{{ createError }}</p>
      </section>

      <template v-else>
        <section class="panel management toolbar">
          <div class="row toolbar-row">
            <label
              >预算年度
              <select v-model.number="selectedYear" aria-label="预算年度" @change="onYearChange">
                <option v-for="year in years" :key="year" :value="year">{{ year }} 年</option>
              </select>
            </label>
            <label
              >预算版本
              <select
                :value="selectedVersionId ?? ''"
                aria-label="预算版本"
                @change="onVersionSelect"
              >
                <option v-for="version in workspace.versions" :key="version.id" :value="version.id">
                  {{ version.label }} · {{ version.kind }} · {{ version.status }} ·
                  {{ version.currency }}
                </option>
              </select>
            </label>
            <span class="save-state" :class="saveState" role="status" aria-live="polite"
              >保存状态：{{ saveLabel }}</span
            >
            <el-button v-if="saveState === 'failed'" @click="retrySave">重试保存</el-button>
            <el-button v-if="saveState === 'conflict'" @click="reloadAfterConflict"
              >重新加载</el-button
            >
          </div>
          <p v-if="saveError" role="alert">{{ saveError }}</p>
          <div class="row toolbar-row">
            <label
              >调整原因 / 说明
              <input
                v-model.trim="adjustReason"
                aria-label="调整原因或说明"
                maxlength="120"
                placeholder="调整已确认预算时请填写原因"
              />
            </label>
            <el-button @click="openBulk('fill')" :disabled="!editableVersion">批量填充</el-button>
            <el-button @click="openBulk('allocate')" :disabled="!editableVersion"
              >按月均摊</el-button
            >
            <span v-if="editableVersion && lockedMonths.size" class="hint"
              >编辑开放月份保存时会自动生成调整版本。</span
            >
            <span v-if="!isActiveVersion" class="hint">历史版本只读。</span>
          </div>

          <div class="summary-grid">
            <article class="summary-card">
              <small>{{ selectedYear }} 年 · 预算收入（计划）</small>
              <strong>{{ moneyText(yearTotals.revenue) }}</strong>
            </article>
            <article class="summary-card">
              <small>{{ selectedYear }} 年 · 预算成本</small>
              <strong>{{ moneyText(yearTotals.cost) }}</strong>
            </article>
            <article class="summary-card">
              <small>{{ selectedYear }} 年 · 预计毛利</small>
              <strong :class="{ danger: yearTotals.gross < 0n }">{{
                moneyText(yearTotals.gross)
              }}</strong>
            </article>
            <article class="summary-card">
              <small>{{ selectedYear }} 年 · 预计毛利率</small>
              <strong>{{ yearTotals.margin }}</strong>
              <span v-if="yearWarning" class="danger small">{{ yearWarning }}</span>
            </article>
            <article class="summary-card">
              <small>全周期 · 预算收入（计划）</small>
              <strong>{{ moneyText(allTotals.revenue) }}</strong>
            </article>
            <article class="summary-card">
              <small>全周期 · 预算成本</small>
              <strong>{{ moneyText(allTotals.cost) }}</strong>
            </article>
            <article class="summary-card">
              <small>全周期 · 预计毛利</small>
              <strong :class="{ danger: allTotals.gross < 0n }">{{
                moneyText(allTotals.gross)
              }}</strong>
            </article>
            <article class="summary-card">
              <small>全周期 · 预计毛利率</small>
              <strong>{{ allTotals.margin }}</strong>
            </article>
          </div>
          <p class="hint">
            金额单位：{{ project.currency }} 元；毛利率按汇总毛利 ÷
            汇总收入重算，收入为零显示“—”；低于 {{ currentVersion.threshold }}%
            为低毛利（未舍入结果严格比较）。
          </p>
        </section>

        <section class="panel management matrix-panel">
          <div class="row matrix-heading">
            <h2>{{ selectedYear }} 年预算矩阵</h2>
            <span class="hint"
              >可编辑月份：{{
                openMonthsForYear.map((m) => m + '月').join('、') || '无'
              }}（项目周期外和已确认月份只读）</span
            >
          </div>
          <p v-if="pasteErrors.length" role="alert" class="paste-errors">
            <strong>Excel 粘贴未应用：</strong>
            <span v-for="(message, index) in pasteErrors" :key="index">{{ message }}</span>
          </p>
          <div ref="gridRef" class="grid-wrap" role="region" aria-label="年度预算矩阵" tabindex="0">
            <table class="budget-table">
              <thead>
                <tr>
                  <th scope="col" class="subject">科目 · 归属</th>
                  <th v-for="month in 12" :key="month" scope="col">{{ month }}月</th>
                  <th scope="col" class="total">合计</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="(row, rowIndex) in rows" :key="row.category.code + row.attribution">
                  <th scope="row" class="subject">
                    <span>{{ row.category.name }}</span>
                    <small>{{ row.attribution }}归属</small>
                  </th>
                  <td v-for="month in 12" :key="month" :class="cellClass(rowIndex, month)">
                    <input
                      v-if="isCellEditable(row, month)"
                      class="amount-input"
                      type="text"
                      inputmode="decimal"
                      autocomplete="off"
                      :data-key="cellKeyFor(row, month)"
                      :aria-label="`${selectedYear}年${month}月 ${row.category.name} ${row.attribution}`"
                      :aria-invalid="!!draftErrors[cellKeyFor(row, month)]"
                      :title="draftErrors[cellKeyFor(row, month)] || ''"
                      :value="cellInput(rowIndex, month)"
                      placeholder="0.00"
                      @input="
                        onCellInput(rowIndex, month, ($event.target as HTMLInputElement).value)
                      "
                      @focus="onCellFocus(rowIndex, month)"
                      @blur="onCellBlur(rowIndex, month)"
                      @keydown="onCellKeydown($event, rowIndex, month)"
                      @paste="onCellPaste($event, rowIndex, month)"
                    />
                    <span
                      v-else
                      class="static-amount"
                      :title="
                        isLockedMonth(month) && isActiveVersion
                          ? '已确认基准，只读'
                          : !isValidMonth(month)
                            ? '项目周期外，不可编辑'
                            : '当前版本或角色只读'
                      "
                      >{{ staticCell(rowIndex, month) }}</span
                    >
                  </td>
                  <td class="total">{{ moneyText(rowTotal(row)) }}</td>
                </tr>
              </tbody>
              <tfoot>
                <tr>
                  <th scope="row" class="subject">收入合计</th>
                  <td v-for="(item, index) in monthSummaries" :key="index">
                    {{ moneyText(item.revenue) }}
                  </td>
                  <td class="total">{{ moneyText(yearTotals.revenue) }}</td>
                </tr>
                <tr>
                  <th scope="row" class="subject">成本合计</th>
                  <td v-for="(item, index) in monthSummaries" :key="index">
                    {{ moneyText(item.cost) }}
                  </td>
                  <td class="total">{{ moneyText(yearTotals.cost) }}</td>
                </tr>
                <tr>
                  <th scope="row" class="subject">预计毛利</th>
                  <td
                    v-for="(item, index) in monthSummaries"
                    :key="index"
                    :class="{ danger: item.gross < 0n }"
                  >
                    {{ moneyText(item.gross) }}
                  </td>
                  <td class="total" :class="{ danger: yearTotals.gross < 0n }">
                    {{ moneyText(yearTotals.gross) }}
                  </td>
                </tr>
                <tr>
                  <th scope="row" class="subject">预计毛利率</th>
                  <td
                    v-for="(item, index) in monthSummaries"
                    :key="index"
                    :class="{ warn: !!warningText(item) }"
                  >
                    <span>{{ marginText(item.gross, item.revenue) }}</span>
                    <small v-if="warningText(item)" class="warning-text">
                      {{ warningText(item) }}
                    </small>
                  </td>
                  <td class="total" :class="{ warn: !!yearWarning }">
                    <span>{{ yearTotals.margin }}</span>
                    <small v-if="yearWarning" class="warning-text">{{ yearWarning }}</small>
                  </td>
                </tr>
              </tfoot>
            </table>
          </div>
          <p class="hint">
            键盘：Tab 切换单元格，Enter 下移，方向键移动（左右键在文本首尾处移动），Shift+Enter
            上移；支持从 Excel
            复制多行多列后粘贴到当前单元格起始区域。灰色单元格为项目周期外；锁定单元格展示已确认基准。
          </p>
        </section>

        <section class="panel management">
          <h2>确认与冻结月度基准</h2>
          <p>
            确认会把所选月份的收入、成本、毛利和版本写入月度基准并冻结。已确认月份不能覆盖，后续调整只影响开放月份。
          </p>
          <div class="row">
            <label
              >确认月份
              <select v-model="confirmMonth" aria-label="确认月份" :disabled="!canConfirmActive">
                <option v-if="!openMonthOptions.length" value="">暂无开放月份</option>
                <option v-for="value in openMonthOptions" :key="value" :value="value">
                  {{ monthLabel(value) }}
                </option>
              </select>
            </label>
            <el-button
              type="primary"
              :disabled="!canConfirmActive || !confirmMonth || confirming"
              @click="confirmSelected(false)"
              >确认本月预算</el-button
            >
            <el-button :disabled="!canConfirmActive || confirming" @click="confirmSelected(true)"
              >确认全部开放月份</el-button
            >
          </div>
          <p v-if="!project.can_confirm" class="hint">
            当前角色没有预算确认权限；确认按项目负责人和 budget.confirm 能力范围判断。
          </p>
          <p v-if="!isActiveVersion" class="hint">历史版本不能确认，请切换到最新版本。</p>
          <p v-if="confirmError" role="alert">{{ confirmError }}</p>
          <div v-if="workspace.baselines.length" class="baseline-list">
            <h3>已确认月度基准（{{ workspace.baselines.length }} 个）</h3>
            <div class="baseline-grid">
              <article v-for="item in workspace.baselines" :key="item.id" class="baseline-card">
                <strong
                  >{{ item.year }} 年 {{ item.month }} 月 · 来自 V{{ item.version_no }}</strong
                >
                <p>
                  收入 {{ item.revenue }} · 成本 {{ item.cost }} · 毛利 {{ item.gross }} · 毛利率
                  {{ item.margin ?? '—' }}
                </p>
                <small v-if="item.low_margin" class="danger">低毛利</small>
                <small v-if="item.zero_income_with_cost" class="danger">零收入有投入</small>
                <small>{{ item.actor }} · {{ formatTime(item.confirmed_at) }}</small>
              </article>
            </div>
          </div>
        </section>

        <section class="panel management">
          <h2>版本历史与比较</h2>
          <div v-if="workspace.versions.length > 1" class="row">
            <label
              >对比版本
              <select
                :value="compareVersionId ?? ''"
                aria-label="对比版本"
                @change="onCompareSelect"
              >
                <option v-for="version in workspace.versions" :key="version.id" :value="version.id">
                  {{ version.label }} · {{ version.kind }} · {{ version.status }}
                </option>
              </select>
            </label>
          </div>
          <div v-if="compareDelta && selectedSummary && compareSummary" class="compare-card">
            <p>
              对比：<strong>{{ selectedSummary.label }}</strong> 减
              <strong>{{ compareSummary.label }}</strong>（所选版本 − 对比版本）
            </p>
            <p>
              收入差 {{ deltaText(compareDelta.revenue) }} · 成本差
              {{ deltaText(compareDelta.cost) }} · 毛利差 {{ deltaText(compareDelta.gross) }}
            </p>
          </div>
          <article v-for="version in workspace.versions" :key="version.id" class="version-card">
            <div>
              <strong>{{ version.label }} · {{ version.kind }} · {{ version.status }}</strong>
              <p>
                收入 {{ moneyText(parseMoney(version.total_revenue) ?? 0n) }} · 成本
                {{ moneyText(parseMoney(version.total_cost) ?? 0n) }} · 毛利
                {{ moneyText(parseMoney(version.gross) ?? 0n) }}
              </p>
              <p>
                修订 {{ version.revision }} · {{ version.actor }} ·
                {{ formatTime(version.created_at) }} · {{ version.reason || '未填写原因' }} ·
                {{ version.currency }} / 警戒线 {{ version.threshold }}% / 合同第
                {{ version.contract_revision }} 版
              </p>
              <p v-if="version.kind === '调整'">
                影响月份：{{
                  version.affected_months?.length
                    ? version.affected_months.join('、')
                    : '暂无金额变化'
                }}
              </p>
              <p v-if="version.kind === '调整' && version.before_revenue !== null">
                调整前收入 {{ moneyText(parseMoney(version.before_revenue ?? '0') ?? 0n) }} →
                调整后收入
                {{ moneyText(parseMoney(version.after_revenue ?? '0') ?? 0n) }}；调整前成本
                {{ moneyText(parseMoney(version.before_cost ?? '0') ?? 0n) }} → 调整后成本
                {{ moneyText(parseMoney(version.after_cost ?? '0') ?? 0n) }}
              </p>
            </div>
            <el-button
              :disabled="version.id === selectedVersionId"
              @click="selectVersion(version.id)"
              >{{ version.id === selectedVersionId ? '当前查看' : '查看该版本' }}</el-button
            >
          </article>
        </section>
      </template>
    </template>

    <AppDialog
      v-model="bulkOpen"
      :title="bulkMode === 'fill' ? '批量填充' : '按月均摊'"
      :busy="bulkBusy"
    >
      <form class="management" @submit.prevent="applyBulk">
        <p>
          {{
            bulkMode === 'fill'
              ? '把同一金额填入所选科目、归属和月份范围，范围外的月份不会填写。'
              : '均摊按整数分计算，余分从最早有效月依次分配；合计与输入总额严格相等。'
          }}
        </p>
        <label
          >预算科目
          <select v-model="bulkCode" required>
            <option
              v-for="category in workspace?.categories ?? []"
              :key="category.code"
              :value="category.code"
            >
              {{ category.name }}（{{ category.category }}）
            </option>
          </select>
        </label>
        <label
          >成本 / 收入归属
          <select v-model="bulkAttr">
            <option v-for="attribution in ATTRIBUTIONS" :key="attribution">
              {{ attribution }}
            </option>
          </select>
        </label>
        <label
          >{{ bulkMode === 'fill' ? '填充金额（元）' : '均摊总额（元）' }}
          <input v-model.trim="bulkAmount" inputmode="decimal" required aria-label="批填金额" />
        </label>
        <template v-if="bulkMode === 'fill'">
          <label
            >起始月份
            <select v-model.number="bulkStart" aria-label="起始月份">
              <option v-for="month in 12" :key="month" :value="month">
                {{ selectedYear }} 年 {{ month }} 月
              </option>
            </select>
          </label>
          <label
            >结束月份
            <select v-model.number="bulkEnd" aria-label="结束月份">
              <option v-for="month in 12" :key="month" :value="month">
                {{ selectedYear }} 年 {{ month }} 月
              </option>
            </select>
          </label>
        </template>
        <label v-else
          >均摊月份（逗号分隔）
          <input v-model.trim="bulkMonths" aria-label="均摊月份" placeholder="1,2,3" />
        </label>
        <p v-if="bulkError" role="alert">{{ bulkError }}</p>
        <el-button native-type="submit" type="primary" :disabled="bulkBusy">{{
          bulkMode === 'fill' ? '应用填充' : '应用均摊'
        }}</el-button>
      </form>
    </AppDialog>
  </section>
</template>

<style scoped>
.budget-page {
  gap: 18px;
}
.project-facts {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 210px), 1fr));
  gap: 12px 20px;
  margin: 0;
}
.project-facts div {
  min-width: 0;
}
.project-facts dt {
  color: var(--muted);
  font-size: 13px;
}
.project-facts dd {
  margin: 3px 0 0;
  font-weight: 600;
  overflow-wrap: anywhere;
}
.status-pill {
  background: #e7f4ef;
  color: var(--success);
  border-radius: 999px;
  padding: 3px 12px;
  font-weight: 600;
  font-size: 13px;
}
.toolbar-row {
  align-items: flex-end;
}
.toolbar-row label {
  min-width: min(100%, 180px);
  flex: 1;
}
.save-state {
  font-weight: 600;
  white-space: nowrap;
  padding-bottom: 8px;
}
.save-state.saved {
  color: var(--success);
}
.save-state.failed,
.save-state.conflict {
  color: var(--danger);
}
.hint {
  color: var(--muted);
  font-size: 13px;
}
.summary-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 190px), 1fr));
  gap: 12px;
}
.summary-card {
  border: 1px solid var(--line);
  border-radius: 10px;
  padding: 14px 16px;
  display: grid;
  gap: 4px;
  background: #fbfdfc;
}
.summary-card small {
  color: var(--muted);
}
.summary-card strong {
  font-size: 22px;
  font-variant-numeric: tabular-nums;
}
.danger {
  color: var(--danger) !important;
}
.small {
  font-size: 13px;
  font-weight: 500;
}
.matrix-heading {
  justify-content: space-between;
  align-items: baseline;
}
.paste-errors {
  border: 1px solid #e9b8b3;
  background: #fff6f5;
  border-radius: 8px;
  padding: 10px 14px;
  display: grid;
  gap: 4px;
}
.grid-wrap {
  overflow: auto;
  max-height: 68vh;
  border: 1px solid var(--line);
  border-radius: 10px;
  overscroll-behavior: contain;
  -webkit-overflow-scrolling: touch;
}
.budget-table {
  border-collapse: separate;
  border-spacing: 0;
  width: max-content;
  min-width: 100%;
  font-variant-numeric: tabular-nums;
}
.budget-table th,
.budget-table td {
  border-bottom: 1px solid var(--line);
  border-right: 1px solid var(--line);
  padding: 6px 8px;
  background: #fff;
  vertical-align: middle;
}
.budget-table thead th {
  position: sticky;
  top: 0;
  z-index: 2;
  background: #eef5f4;
  white-space: nowrap;
  text-align: center;
  font-size: 13px;
}
.budget-table .subject {
  position: sticky;
  left: 0;
  z-index: 1;
  background: #f8fbfa;
  text-align: left;
  white-space: nowrap;
  min-width: 170px;
  max-width: 210px;
  font-weight: 600;
}
.budget-table thead .subject {
  z-index: 3;
  background: #eef5f4;
}
.budget-table .subject small {
  display: block;
  color: var(--muted);
  font-weight: 400;
  font-size: 12px;
}
.budget-table td {
  padding: 4px;
  text-align: right;
}
.budget-table td.locked {
  background: #f1f4f4;
}
.budget-table td.outside {
  background: #fafafa;
  color: #9aa8ab;
}
.budget-table td.invalid {
  box-shadow: inset 0 0 0 2px var(--danger);
}
.amount-input {
  width: 104px;
  height: 34px;
  padding: 0 6px;
  text-align: right;
  font-size: 14px;
  font-variant-numeric: tabular-nums;
  background: #fff;
}
.static-amount {
  display: inline-block;
  min-width: 104px;
  text-align: right;
  padding: 0 4px;
  color: var(--muted);
  white-space: nowrap;
}
.budget-table .total {
  background: #f6f9f8;
  font-weight: 600;
  white-space: nowrap;
  text-align: right;
  min-width: 110px;
}
.budget-table tfoot th,
.budget-table tfoot td {
  font-weight: 600;
  background: #f6f9f8;
  white-space: nowrap;
  text-align: right;
}
.budget-table tfoot th.subject {
  background: #edf4f2;
  text-align: left;
}
.budget-table tfoot td.warn {
  background: #fff4f1;
}
.warning-text {
  display: block;
  color: var(--danger);
  font-size: 12px;
  font-weight: 500;
  white-space: nowrap;
}
.baseline-list h3 {
  font-size: 15px;
  margin: 4px 0 10px;
}
.baseline-grid {
  display: grid;
  gap: 10px;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 250px), 1fr));
}
.baseline-card {
  border: 1px solid var(--line);
  border-radius: 8px;
  padding: 10px 12px;
  display: grid;
  gap: 4px;
  background: #fbfdfc;
}
.baseline-card small {
  color: var(--muted);
  display: block;
}
.compare-card {
  border: 1px solid var(--line);
  background: #f6faf9;
  border-radius: 8px;
  padding: 10px 14px;
}
.version-card h3 {
  margin: 0 0 8px;
  font-size: 15px;
}
.budget-page article {
  flex-wrap: wrap;
}
@media (max-width: 600px) {
  .toolbar-row label {
    flex-basis: 100%;
  }
  .summary-card strong {
    font-size: 20px;
  }
  .grid-wrap {
    max-height: 62vh;
  }
  .amount-input {
    width: 96px;
    height: 42px;
    font-size: 16px;
  }
}
</style>
