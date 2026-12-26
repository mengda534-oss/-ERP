<script setup lang="ts">
import axios from 'axios'
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuth } from '../api/auth'
import { errorMessage } from '../api/client'
import { newKey } from '../api/projects'
import {
  confirmSettlement,
  correctSettlement,
  createSettlement,
  readSettlements,
  saveSettlement,
  type SavedSettlement,
  type SettlementDetail,
  type SettlementPayloadInput,
  type SettlementWorkspace,
} from '../api/settlements'
import { ATTRIBUTIONS, marginText, moneyText, normalizeMoney, parseMoney } from '../budgetMath'
import AppDialog from '../components/AppDialog.vue'
import {
  buildSettlementPayload,
  lineActualCents,
  lineBudgetCents,
  lineLabel,
  missingVarianceReasonLabels,
  settlementTotals,
  type LineDraft,
  type SourceDraft,
} from '../settlementMath'
import './management.css'

interface PendingKey {
  key: string
  signature: string
}
interface PendingConfirm extends PendingKey {
  id: number
  revision: number
}

const route = useRoute()
const router = useRouter()
const auth = useAuth()
const projectId = computed(() => Number(route.params.id))
const workspace = ref<SettlementWorkspace | null>(null)
const editorLines = ref<LineDraft[]>([])
const loading = ref(false)
const loadError = ref('')
const actionError = ref('')
const notice = ref('')
const selectedMonthKey = ref('')
const creating = ref(false)
const saving = ref(false)
const correctMode = ref(false)
const correctionReason = ref('')
const savedSignature = ref('')
const sourceDialogOpen = ref(false)
const sourceLineIndex = ref<number | null>(null)
let lastMonthKey = ''
let pendingCreate: { key: string; month: string } | null = null
let pendingSave: PendingKey | null = null
let pendingConfirm: PendingConfirm | null = null
let pendingCorrect: PendingKey | null = null

const project = computed(() => workspace.value?.project ?? null)
const selected = computed(() => workspace.value?.selected ?? null)
const selectedMonth = computed(
  () => workspace.value?.months.find((item) => item.key === selectedMonthKey.value) ?? null,
)
const monthVersions = computed(() =>
  (workspace.value?.settlements ?? [])
    .filter(
      (item) =>
        item.year === selectedMonth.value?.year && item.month === selectedMonth.value?.month,
    )
    .sort((a, b) => b.version_no - a.version_no),
)
const draftEditable = computed(
  () =>
    !!project.value?.can_edit &&
    !!selected.value &&
    selected.value.status === '草稿' &&
    !correctMode.value,
)
const tableEditable = computed(
  () =>
    draftEditable.value ||
    (correctMode.value && !!project.value?.can_correct && selected.value?.status === '已确认'),
)
const isConfirmed = computed(() => selected.value?.status === '已确认')
const canCreate = computed(
  () => !!project.value?.can_edit && !!selectedMonth.value && !selected.value && !correctMode.value,
)
const totals = computed(() => settlementTotals(editorLines.value))
const displayTotals = computed(() => {
  if (selected.value) return totals.value
  const month = selectedMonth.value
  if (!month) return totals.value
  const budgetRevenue = parseMoney(month.baseline_revenue ?? '') ?? 0n
  const budgetCost = parseMoney(month.baseline_cost ?? '') ?? 0n
  return {
    budgetRevenue,
    budgetCost,
    actualRevenue: 0n,
    actualCost: 0n,
    budgetGross: budgetRevenue - budgetCost,
    actualGross: 0n,
  }
})
const missingReasons = computed(() => missingVarianceReasonLabels(editorLines.value))
const actualMargin = computed(() =>
  marginText(displayTotals.value.actualGross, displayTotals.value.actualRevenue),
)
const budgetMargin = computed(() =>
  marginText(displayTotals.value.budgetGross, displayTotals.value.budgetRevenue),
)
const dirty = computed(() => snapshotOf(editorLines.value) !== savedSignature.value)
const sourceEditorLine = computed(() =>
  sourceLineIndex.value === null ? null : (editorLines.value[sourceLineIndex.value] ?? null),
)
const sourceDialogTitle = computed(() =>
  sourceEditorLine.value ? `${lineLabel(sourceEditorLine.value)} · 人工来源` : '人工来源',
)

function snapshotOf(lines: LineDraft[]) {
  return JSON.stringify(
    lines.map((line) => ({
      code: line.category_code,
      attribution: line.attribution,
      sources: line.sources.map((source) => ({ ...source })),
      reason: line.variance_reason,
    })),
  )
}

function buildEditorLines(settlement: SettlementDetail | null): LineDraft[] {
  const categories = workspace.value?.categories ?? []
  return categories.flatMap((category) =>
    ATTRIBUTIONS.map((attribution) => {
      const detail = settlement?.lines.find(
        (line) => line.category_code === category.code && line.attribution === attribution,
      )
      const records =
        (category.category === '收入' ? settlement?.income_records : settlement?.cost_records) ?? []
      const sources: SourceDraft[] = records
        .filter(
          (record) => record.category_code === category.code && record.attribution === attribution,
        )
        .map((record) => ({
          amount: record.amount,
          source_reference: record.source_reference,
          reason: record.reason,
        }))
      return {
        category_code: category.code,
        category_name: category.name,
        category: category.category,
        attribution,
        budget_amount: detail?.budget_amount ?? '0.00',
        sources,
        variance_reason: detail?.variance_reason ?? '',
      }
    }),
  )
}

function hydrate(settlement: SettlementDetail | null) {
  editorLines.value = settlement ? buildEditorLines(settlement) : []
  savedSignature.value = snapshotOf(editorLines.value)
  correctMode.value = false
  correctionReason.value = ''
  sourceDialogOpen.value = false
  sourceLineIndex.value = null
  pendingCreate = null
  pendingSave = null
  pendingConfirm = null
  pendingCorrect = null
  actionError.value = ''
}

function formatTime(value: string | null) {
  return value ? new Date(value).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai' }) : '—'
}
function deltaText(value: bigint) {
  return (value > 0n ? '+' : '') + moneyText(value)
}
function varianceOf(line: LineDraft) {
  return lineActualCents(line) - lineBudgetCents(line)
}
function isNegative(value: bigint) {
  return value < 0n
}
function isNegativeMoney(value: string) {
  return isNegative(parseMoney(value) ?? 0n)
}
function sourceAmountText(source: SourceDraft) {
  return moneyText(parseMoney(source.amount) ?? 0n)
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

async function openWorkspace(
  params: { year?: number; month?: number; settlement_id?: number } = {},
) {
  if (!projectId.value) return
  loading.value = true
  loadError.value = ''
  try {
    const data = await readSettlements(projectId.value, params)
    workspace.value = data
    const chosen = data.selected
    if (params.settlement_id && chosen) {
      selectedMonthKey.value = `${chosen.year}-${String(chosen.month).padStart(2, '0')}`
    } else if (params.year !== undefined && params.month !== undefined) {
      selectedMonthKey.value = `${params.year}-${String(params.month).padStart(2, '0')}`
    } else if (chosen) {
      selectedMonthKey.value = `${chosen.year}-${String(chosen.month).padStart(2, '0')}`
    } else if (!data.months.some((item) => item.key === selectedMonthKey.value)) {
      selectedMonthKey.value = data.months[0]?.key ?? ''
    }
    lastMonthKey = selectedMonthKey.value
    hydrate(chosen)
  } catch (cause) {
    loadError.value = errorMessage(cause)
  } finally {
    loading.value = false
  }
}

function confirmDiscard() {
  return !dirty.value || globalThis.confirm('当前修改尚未保存，切换后将丢失，是否继续？')
}
async function onMonthChange() {
  if (!confirmDiscard()) {
    selectedMonthKey.value = lastMonthKey
    return
  }
  const [year, month] = selectedMonthKey.value.split('-').map(Number)
  notice.value = ''
  await openWorkspace({ year, month })
}
async function onVersionSelect(event: Event) {
  const target = event.target as HTMLSelectElement
  const id = Number(target.value)
  if (!id) return
  if (!confirmDiscard()) {
    target.value = String(selected.value?.id ?? '')
    return
  }
  notice.value = ''
  await openWorkspace({ settlement_id: id })
}
async function reloadSelected() {
  notice.value = ''
  if (selected.value) await openWorkspace({ settlement_id: selected.value.id })
  else if (selectedMonthKey.value) {
    const [year, month] = selectedMonthKey.value.split('-').map(Number)
    await openWorkspace({ year, month })
  }
}

async function createDraft() {
  const month = selectedMonth.value
  if (!month || !project.value?.can_edit || creating.value) return
  creating.value = true
  actionError.value = ''
  notice.value = ''
  if (!pendingCreate || pendingCreate.month !== month.key) {
    pendingCreate = { key: newKey(), month: month.key }
  }
  try {
    await createSettlement(
      projectId.value,
      {
        submission: pendingCreate.key,
        year: month.year,
        month: month.month,
        reason: '月度决算草稿',
      },
      auth.user!.csrf_token,
    )
    await openWorkspace({ year: month.year, month: month.month })
    notice.value = `已创建 ${month.label} 决算草稿，实际收入和成本请按人工来源录入。`
  } catch (cause) {
    actionError.value = businessError(cause)
  } finally {
    creating.value = false
  }
}

function validatePayload() {
  const result = buildSettlementPayload(editorLines.value)
  if (!result.payload) {
    actionError.value = result.error
    return null
  }
  return result.payload
}
function payloadSignature(id: number, payload: SettlementPayloadInput) {
  return JSON.stringify({ id, payload })
}

async function persistDraft(
  settlementId: number,
  revision: number,
  payload: SettlementPayloadInput,
): Promise<SavedSettlement> {
  const signature = payloadSignature(settlementId, payload)
  if (!pendingSave || pendingSave.signature !== signature) {
    pendingSave = { key: newKey(), signature }
  }
  const saved = await saveSettlement(
    settlementId,
    {
      revision,
      idempotency_key: pendingSave.key,
      reason: '',
      ...payload,
    },
    auth.user!.csrf_token,
  )
  pendingSave = null
  return saved
}

async function saveDraft() {
  if (!selected.value || !draftEditable.value || saving.value) return
  const payload = validatePayload()
  if (!payload) return
  saving.value = true
  actionError.value = ''
  notice.value = ''
  const current = selected.value
  try {
    await persistDraft(current.id, current.revision, payload)
    await openWorkspace({ year: current.year, month: current.month })
    notice.value = '草稿已保存，来源凭据和差异原因已留存。'
  } catch (cause) {
    actionError.value = businessError(cause)
  } finally {
    saving.value = false
  }
}

async function confirmDraft() {
  if (!selected.value || !draftEditable.value || !project.value?.can_confirm || saving.value) return
  const payload = validatePayload()
  if (!payload) return
  if (missingReasons.value.length) {
    actionError.value = `以下科目实际数与预算基准不同，请填写差异原因后再确认：${missingReasons.value.join('、')}。`
    return
  }
  const current = selected.value
  saving.value = true
  actionError.value = ''
  notice.value = ''
  try {
    if (
      pendingConfirm &&
      pendingConfirm.id === current.id &&
      pendingConfirm.signature === payloadSignature(current.id, payload) &&
      dirty.value === false
    ) {
      try {
        await confirmSettlement(
          current.id,
          { revision: pendingConfirm.revision, idempotency_key: pendingConfirm.key },
          auth.user!.csrf_token,
        )
        pendingConfirm = null
        await openWorkspace({ year: current.year, month: current.month })
        notice.value = '决算已确认并锁定，实际经营结果按有效版本累计。'
        return
      } finally {
        saving.value = false
      }
    }
    const saved = await persistDraft(current.id, current.revision, payload)
    const signature = payloadSignature(current.id, payload)
    pendingConfirm = {
      id: current.id,
      revision: saved.revision,
      key: newKey(),
      signature,
    }
    await confirmSettlement(
      current.id,
      { revision: saved.revision, idempotency_key: pendingConfirm.key },
      auth.user!.csrf_token,
    )
    pendingConfirm = null
    await openWorkspace({ year: current.year, month: current.month })
    notice.value = '决算已确认并锁定，实际经营结果按有效版本累计。'
  } catch (cause) {
    actionError.value = businessError(cause)
  } finally {
    saving.value = false
  }
}

function startCorrection() {
  if (!selected.value || selected.value.status !== '已确认' || !project.value?.can_correct) return
  correctMode.value = true
  correctionReason.value = ''
  actionError.value = ''
  notice.value = ''
  pendingCorrect = null
}
function cancelCorrection() {
  if (selected.value) hydrate(selected.value)
  actionError.value = ''
  notice.value = ''
}
async function submitCorrection() {
  if (!selected.value || !correctMode.value || !project.value?.can_correct || saving.value) return
  const payload = validatePayload()
  if (!payload) return
  if (missingReasons.value.length) {
    actionError.value = `以下科目实际数与预算基准不同，请填写差异原因后再更正：${missingReasons.value.join('、')}。`
    return
  }
  const reasonText = correctionReason.value.trim()
  if (!reasonText) {
    actionError.value = '更正决算须填写更正原因。'
    return
  }
  const current = selected.value
  const signature = JSON.stringify({
    id: current.id,
    revision: current.revision,
    reason: reasonText,
    payload,
  })
  if (!pendingCorrect || pendingCorrect.signature !== signature) {
    pendingCorrect = { key: newKey(), signature }
  }
  saving.value = true
  actionError.value = ''
  notice.value = ''
  try {
    const response = await correctSettlement(
      current.id,
      {
        revision: current.revision,
        idempotency_key: pendingCorrect.key,
        reason: reasonText,
        ...payload,
      },
      auth.user!.csrf_token,
    )
    pendingCorrect = null
    await openWorkspace({ settlement_id: response.settlement.id })
    notice.value = `已生成有效更正版本 ${response.settlement.label}，原版本保留可查。`
  } catch (cause) {
    actionError.value = businessError(cause)
  } finally {
    saving.value = false
  }
}

function setPrimaryAmount(index: number, value: string) {
  const line = editorLines.value[index]
  if (!line) return
  if (!line.sources.length) {
    line.sources.push({ amount: value, source_reference: '', reason: '' })
  } else {
    line.sources[0].amount = normalizeMoney(value) === '' ? '' : value
  }
}
function openSourceDialog(index: number) {
  sourceLineIndex.value = index
  sourceDialogOpen.value = true
}
function addSourceRow() {
  sourceEditorLine.value?.sources.push({ amount: '', source_reference: '', reason: '' })
}
function removeSourceRow(index: number) {
  sourceEditorLine.value?.sources.splice(index, 1)
}
async function selectVersion(id: number) {
  if (id === selected.value?.id) return
  if (!confirmDiscard()) return
  notice.value = ''
  await openWorkspace({ settlement_id: id })
}

onMounted(() => {
  if (projectId.value) void openWorkspace()
})
</script>

<template>
  <section class="management settlement-page">
    <div class="row">
      <el-button @click="router.push({ path: '/projects', query: { id: projectId } })"
        >返回项目概览</el-button
      >
      <el-button
        v-if="auth.can('margin.read')"
        @click="router.push({ name: 'project-budget', params: { id: projectId } })"
        >预算管理</el-button
      >
    </div>
    <p v-if="notice" class="success" role="status">{{ notice }}</p>
    <p v-if="actionError" role="alert" class="error-box">
      {{ actionError }}
      <el-button v-if="selected" size="small" @click="reloadSelected">重新加载</el-button>
    </p>
    <p v-if="loadError" role="alert" class="error-box">
      {{ loadError }}
      <el-button v-if="workspace" size="small" @click="reloadSelected">重新加载</el-button>
    </p>
    <p v-if="loading" role="status">正在加载月度决算数据…</p>

    <template v-if="workspace && project">
      <section class="panel management">
        <div class="row">
          <h2>{{ project.number }} · {{ project.name }} · 月度决算</h2>
          <span class="status-pill">{{ selected?.status ?? '未决算' }}</span>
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
            <dt>项目周期</dt>
            <dd>{{ project.starts_on }} 至 {{ project.ends_on }}</dd>
          </div>
          <div>
            <dt>毛利警戒线</dt>
            <dd>{{ project.threshold }}%（项目配置优先）</dd>
          </div>
        </dl>
        <details class="notice-box" open>
          <summary>业务口径与待签认事项</summary>
          <ul>
            <li v-for="(item, index) in workspace.notices" :key="index">{{ item }}</li>
          </ul>
        </details>
      </section>

      <section class="panel management toolbar">
        <div class="row toolbar-row">
          <label
            >决算月份
            <select
              v-model="selectedMonthKey"
              aria-label="决算月份"
              :disabled="loading"
              @change="onMonthChange"
            >
              <option v-for="item in workspace.months" :key="item.key" :value="item.key">
                {{ item.label }} · {{ item.settlement_status
                }}{{ item.has_baseline ? '' : ' · 无预算基准' }}
              </option>
            </select>
          </label>
          <label
            >决算版本
            <select
              :value="selected?.id ?? ''"
              aria-label="决算版本"
              :disabled="loading || !monthVersions.length"
              @change="onVersionSelect"
            >
              <option v-if="!selected" value="">本月暂无决算</option>
              <option v-for="item in monthVersions" :key="item.id" :value="item.id">
                {{ item.label }} · {{ item.kind }} · {{ item.status }} · 修订 {{ item.revision }}
              </option>
            </select>
          </label>
          <span v-if="selected" class="version-meta">
            {{ selected.currency }} · 预算基准
            {{ selected.budget_version_no ? 'V' + selected.budget_version_no : '未绑定' }} · 警戒线
            {{ selected.threshold }}%
          </span>
          <el-button v-if="canCreate" type="primary" :disabled="creating" @click="createDraft"
            >新建本月决算</el-button
          >
          <span v-else-if="!selected && selectedMonth" class="hint"
            >当前角色可查看，但没有决算录入权限。</span
          >
        </div>
        <p
          v-if="selectedMonth && !selectedMonth.has_baseline"
          class="baseline-warning"
          role="status"
        >
          {{
            selectedMonth.label
          }}尚无已确认预算基准。可以先保存草稿，但确认决算前必须由具备预算确认权限的人员完成本月预算确认。
        </p>

        <div class="summary-grid">
          <article class="summary-card">
            <small>当月 · 预算收入</small>
            <strong>{{ moneyText(displayTotals.budgetRevenue) }}</strong>
            <span class="hint">预算毛利率 {{ budgetMargin }}</span>
          </article>
          <article class="summary-card">
            <small>当月 · 实际收入</small>
            <strong>{{ moneyText(displayTotals.actualRevenue) }}</strong>
            <span class="hint"
              >收入差异
              {{ deltaText(displayTotals.actualRevenue - displayTotals.budgetRevenue) }}</span
            >
          </article>
          <article class="summary-card">
            <small>当月 · 实际成本</small>
            <strong>{{ moneyText(displayTotals.actualCost) }}</strong>
            <span class="hint"
              >成本差异 {{ deltaText(displayTotals.actualCost - displayTotals.budgetCost) }}</span
            >
          </article>
          <article class="summary-card">
            <small>当月 · 实际毛利</small>
            <strong :class="{ danger: isNegative(displayTotals.actualGross) }">{{
              moneyText(displayTotals.actualGross)
            }}</strong>
            <span class="hint">预算毛利 {{ moneyText(displayTotals.budgetGross) }}</span>
          </article>
          <article class="summary-card">
            <small>当月 · 实际毛利率</small>
            <strong>{{ actualMargin }}</strong>
            <span class="hint">按实际毛利 ÷ 实际收入重算</span>
          </article>
          <article class="summary-card">
            <small>有效决算累计 · {{ workspace.effective.confirmed_months }} 个月</small>
            <strong :class="{ danger: isNegativeMoney(workspace.effective.gross) }">{{
              moneyText(parseMoney(workspace.effective.gross) ?? 0n)
            }}</strong>
            <span class="hint"
              >累计收入 {{ moneyText(parseMoney(workspace.effective.revenue) ?? 0n) }} · 累计成本
              {{ moneyText(parseMoney(workspace.effective.cost) ?? 0n) }} · 毛利率
              {{
                workspace.effective.margin !== null ? workspace.effective.margin + '%' : '—'
              }}</span
            >
          </article>
        </div>
        <p class="hint">
          金额单位：{{ project.currency }}
          元（精确到分）。累计只统计本项目当前有效的已确认决算版本，历史版本不重复计入。
        </p>
      </section>

      <section class="panel management">
        <template v-if="draftEditable">
          <h2>草稿录入与确认</h2>
          <p>
            按人工来源逐笔登记凭据标识、金额和原因；同一科目可登记多条人工来源自动汇总为实际决算数。实际数与预算基准有差异时必须填写差异原因。
          </p>
          <div class="row">
            <el-button type="primary" :disabled="saving" @click="saveDraft">保存草稿</el-button>
            <el-button
              v-if="project.can_confirm"
              type="success"
              :disabled="saving"
              @click="confirmDraft"
              >确认决算</el-button
            >
            <span v-if="dirty" class="dirty-hint">有未保存修改</span>
          </div>
          <p v-if="!project.can_confirm" class="hint">
            当前角色可以录入和保存草稿，但没有决算确认权限；确认按项目负责人和 settlement.confirm
            能力范围判断。
          </p>
          <p v-if="missingReasons.length" class="baseline-warning">
            尚需填写差异原因：{{ missingReasons.join('、') }}
          </p>
        </template>
        <template v-else-if="isConfirmed && !correctMode">
          <h2>已确认并锁定</h2>
          <p>
            {{ selected?.confirmed_by_name || selected?.actor }} 于
            {{ formatTime(selected?.confirmed_at ?? null) }} 确认。已确认版本禁止直接覆盖。
          </p>
          <div class="row">
            <el-button v-if="project.can_correct" type="warning" @click="startCorrection"
              >发起更正</el-button
            >
          </div>
          <p v-if="!project.can_correct" class="hint">
            当前角色可查看经营结果，但没有决算更正权限；更正需要 settlement.correct
            授权，生成新有效版本并保留原版本。
          </p>
        </template>
        <template v-else-if="correctMode">
          <h2>授权更正 · 基于 {{ selected?.label }}</h2>
          <p>
            更正提交后会立即生成新的有效确认版本；原版本保留为历史只读，累计指标只按新有效版本计算。
          </p>
          <div class="row correction-row">
            <label>
              更正原因
              <input
                v-model.trim="correctionReason"
                aria-label="更正原因"
                maxlength="240"
                placeholder="请填写更正原因，例如核对增补确认单金额"
              />
            </label>
            <el-button type="primary" :disabled="saving" @click="submitCorrection"
              >提交更正</el-button
            >
            <el-button :disabled="saving" @click="cancelCorrection">取消更正</el-button>
          </div>
          <p v-if="missingReasons.length" class="baseline-warning">
            尚需填写差异原因：{{ missingReasons.join('、') }}
          </p>
        </template>
        <template v-else-if="selected?.status === '历史'">
          <h2>历史版本只读</h2>
          <p>
            {{ selected.label }} 已被
            {{ selected.superseded_by_id ? '#' + selected.superseded_by_id : '更新版本' }}
            替代，仅用于追溯原始金额、来源与更正原因。
          </p>
        </template>
        <template v-else-if="!selected">
          <h2>本月尚未创建决算</h2>
          <p>
            创建草稿后，系统会自动带出同项目同月已确认预算基准；月度决算和预算使用独立数据，不会改动原预算。
          </p>
          <p v-if="!project.can_edit" class="hint">当前角色可查看，但没有决算录入权限。</p>
        </template>
      </section>

      <section v-if="selected" class="panel management matrix-panel">
        <div class="row matrix-heading">
          <h2>
            {{ selected.year }} 年 {{ selected.month }} 月 · {{ selected.label }} ·
            {{ selected.kind }} · {{ selected.status }}
          </h2>
          <span class="hint">
            来源：人工{{ tableEditable ? '（可直接输入实际金额并维护来源明细）' : '（只读）' }}
          </span>
        </div>
        <p v-if="selected.budget_version_no" class="hint">
          预算依据：{{ selected.year }} 年 {{ selected.month }} 月已确认预算基准，来自预算版本 V{{
            selected.budget_version_no
          }}；实际数与预算快照均随本决算版本留存。
        </p>
        <div ref="grid" class="grid-wrap" role="region" aria-label="月度决算明细" tabindex="0">
          <table class="settlement-table">
            <thead>
              <tr>
                <th scope="col" class="subject">科目 · 归属</th>
                <th scope="col">月初预算</th>
                <th scope="col">实际决算</th>
                <th scope="col">差异</th>
                <th scope="col">差异原因</th>
                <th scope="col">来源与凭据（人工）</th>
              </tr>
            </thead>
            <tbody>
              <template
                v-for="(line, index) in editorLines"
                :key="line.category_code + line.attribution"
              >
                <tr
                  v-if="index === 0 || editorLines[index - 1].category_code !== line.category_code"
                  class="group-row"
                >
                  <td colspan="6">
                    {{ line.category_name }} · {{ line.category }}（按软件、硬件、公共归属分别列示）
                  </td>
                </tr>
                <tr>
                  <th scope="row" class="subject">
                    <span>{{ line.category_name }}</span>
                    <small>{{ line.attribution }}归属</small>
                  </th>
                  <td class="money-cell">{{ moneyText(lineBudgetCents(line)) }}</td>
                  <td class="money-cell actual-cell">
                    <template v-if="tableEditable && line.sources.length <= 1">
                      <input
                        class="amount-input"
                        type="text"
                        inputmode="decimal"
                        autocomplete="off"
                        placeholder="0.00"
                        :value="line.sources[0]?.amount ?? ''"
                        :aria-label="`${lineLabel(line)} 实际决算`"
                        @input="setPrimaryAmount(index, ($event.target as HTMLInputElement).value)"
                      />
                      <small v-if="line.sources.length === 1" class="hint">对应 1 条人工来源</small>
                    </template>
                    <template v-else>
                      <span class="static-amount">{{ moneyText(lineActualCents(line)) }}</span>
                      <small v-if="line.sources.length > 1" class="hint">
                        {{ line.sources.length }} 条来源自动汇总
                      </small>
                    </template>
                  </td>
                  <td class="money-cell" :class="{ danger: isNegative(varianceOf(line)) }">
                    {{ deltaText(varianceOf(line)) }}
                  </td>
                  <td class="reason-cell">
                    <input
                      v-if="tableEditable"
                      v-model="line.variance_reason"
                      type="text"
                      maxlength="240"
                      placeholder="与预算不同的原因"
                      :aria-label="`${lineLabel(line)} 差异原因`"
                    />
                    <span v-else>{{ line.variance_reason || '—' }}</span>
                  </td>
                  <td class="source-cell">
                    <template v-if="tableEditable">
                      <span v-if="line.sources.length">
                        {{ line.sources.length }} 条人工来源 · 合计
                        {{ moneyText(lineActualCents(line)) }}
                      </span>
                      <span v-else class="hint">暂无人工来源</span>
                      <el-button
                        size="small"
                        :aria-label="`${lineLabel(line)} 编辑来源`"
                        @click="openSourceDialog(index)"
                        >{{ line.sources.length ? '编辑来源' : '填写来源' }}</el-button
                      >
                    </template>
                    <template v-else>
                      <div v-for="(source, sourceIndex) in line.sources" :key="sourceIndex">
                        人工 · {{ source.source_reference }} · {{ sourceAmountText(source) }} ·
                        {{ source.reason }}
                      </div>
                      <span v-if="!line.sources.length" class="hint">暂无来源</span>
                    </template>
                  </td>
                </tr>
              </template>
            </tbody>
            <tfoot>
              <tr>
                <th scope="row" class="subject">收入合计</th>
                <td class="money-cell">{{ moneyText(totals.budgetRevenue) }}</td>
                <td class="money-cell">{{ moneyText(totals.actualRevenue) }}</td>
                <td class="money-cell">
                  {{ deltaText(totals.actualRevenue - totals.budgetRevenue) }}
                </td>
                <td></td>
                <td></td>
              </tr>
              <tr>
                <th scope="row" class="subject">成本合计</th>
                <td class="money-cell">{{ moneyText(totals.budgetCost) }}</td>
                <td class="money-cell">{{ moneyText(totals.actualCost) }}</td>
                <td class="money-cell">{{ deltaText(totals.actualCost - totals.budgetCost) }}</td>
                <td></td>
                <td></td>
              </tr>
              <tr>
                <th scope="row" class="subject">项目毛利</th>
                <td class="money-cell">{{ moneyText(totals.budgetGross) }}</td>
                <td class="money-cell" :class="{ danger: isNegative(totals.actualGross) }">
                  {{ moneyText(totals.actualGross) }}
                </td>
                <td class="money-cell">{{ deltaText(totals.actualGross - totals.budgetGross) }}</td>
                <td></td>
                <td></td>
              </tr>
              <tr>
                <th scope="row" class="subject">项目毛利率</th>
                <td class="money-cell">{{ budgetMargin }}</td>
                <td class="money-cell">{{ actualMargin }}</td>
                <td class="money-cell">按汇总收入与毛利重算</td>
                <td></td>
                <td></td>
              </tr>
            </tfoot>
          </table>
        </div>
        <p class="hint">
          实际金额按每笔人工来源精确到分自动汇总；差异 = 实际 − 预算。实际收入为零时毛利率显示“—”。
        </p>
      </section>

      <section v-if="selected" class="panel management">
        <h2>更正与版本历史（{{ monthVersions.length }} 个版本）</h2>
        <article
          v-for="item in monthVersions"
          :key="item.id"
          class="version-card"
          :class="{ current: item.id === selected.id }"
        >
          <div>
            <strong>{{ item.label }} · {{ item.kind }} · {{ item.status }}</strong>
            <p>
              预算收入 {{ moneyText(parseMoney(item.budget_revenue) ?? 0n) }} · 预算成本
              {{ moneyText(parseMoney(item.budget_cost) ?? 0n) }} · 实际收入
              {{ moneyText(parseMoney(item.actual_revenue) ?? 0n) }} · 实际成本
              {{ moneyText(parseMoney(item.actual_cost) ?? 0n) }} · 实际毛利
              {{ moneyText(parseMoney(item.actual_gross) ?? 0n) }} · 毛利率
              {{ item.actual_margin ?? '—' }}
            </p>
            <p>
              修订 {{ item.revision }} · 编制 {{ item.actor }} · 确认
              {{ item.confirmed_by_name || '—' }} · 确认时间 {{ formatTime(item.confirmed_at) }} ·
              更新时间 {{ formatTime(item.updated_at) }}
            </p>
            <p>
              原因 / 说明：{{ item.reason || '未填写' }}
              <template v-if="item.base_settlement_id">
                · 原版本 #{{ item.base_settlement_id }}
              </template>
              <template v-if="item.superseded_by_id">
                · 已被 #{{ item.superseded_by_id }} 替代
              </template>
            </p>
          </div>
          <el-button :disabled="item.id === selected.id" @click="selectVersion(item.id)">{{
            item.id === selected.id ? '当前查看' : '查看该版本'
          }}</el-button>
        </article>
      </section>
    </template>

    <AppDialog v-model="sourceDialogOpen" :title="sourceDialogTitle">
      <div v-if="sourceEditorLine" class="management source-editor">
        <p class="hint">
          人工来源需逐笔填写金额、凭据标识和原因；多条来源自动汇总为该科目的实际决算金额。清空整行可移除该条来源。
        </p>
        <div v-for="(source, index) in sourceEditorLine.sources" :key="index" class="source-row">
          <strong>来源 {{ index + 1 }}</strong>
          <label>
            金额（元）
            <input
              v-model="source.amount"
              inputmode="decimal"
              :aria-label="`${lineLabel(sourceEditorLine)} 第 ${index + 1} 条来源金额`"
              placeholder="0.00"
            />
          </label>
          <label>
            凭据标识
            <input
              v-model="source.source_reference"
              maxlength="160"
              :aria-label="`${lineLabel(sourceEditorLine)} 第 ${index + 1} 条凭据标识`"
              placeholder="如确认单、验收单编号"
            />
          </label>
          <label>
            来源原因
            <input
              v-model="source.reason"
              maxlength="240"
              :aria-label="`${lineLabel(sourceEditorLine)} 第 ${index + 1} 条来源原因`"
              placeholder="说明该笔实际金额的业务依据"
            />
          </label>
          <el-button @click="removeSourceRow(index)">移除该来源</el-button>
        </div>
        <p v-if="!sourceEditorLine.sources.length" class="hint">
          暂无人工来源，可点击下方按钮添加。
        </p>
        <div class="row">
          <el-button @click="addSourceRow">添加人工来源</el-button>
          <el-button type="primary" @click="sourceDialogOpen = false">完成</el-button>
        </div>
      </div>
    </AppDialog>
  </section>
</template>

<style scoped>
.settlement-page {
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
  white-space: nowrap;
}
.toolbar-row {
  align-items: flex-end;
}
.toolbar-row label {
  min-width: min(100%, 210px);
  flex: 1;
}
.version-meta {
  color: var(--muted);
  font-size: 13px;
  padding-bottom: 8px;
  align-self: center;
}
.hint {
  color: var(--muted);
  font-size: 13px;
}
.error-box,
.baseline-warning {
  border: 1px solid #e9b8b3;
  background: #fff6f5;
  border-radius: 8px;
  padding: 10px 14px;
}
.baseline-warning {
  color: #9a4c1c;
  background: #fff7e8;
  border-color: #f1d5a8;
}
.notice-box {
  border: 1px solid var(--line);
  border-radius: 8px;
  padding: 10px 14px;
  background: #fbfdfc;
}
.notice-box summary {
  cursor: pointer;
  font-weight: 600;
}
.notice-box ul {
  margin: 8px 0 0;
  padding-left: 20px;
  display: grid;
  gap: 4px;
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
  min-width: 0;
}
.summary-card small {
  color: var(--muted);
}
.summary-card strong {
  font-size: 21px;
  font-variant-numeric: tabular-nums;
  overflow-wrap: anywhere;
}
.danger {
  color: var(--danger) !important;
}
.dirty-hint {
  color: #9a4c1c;
  align-self: center;
  font-weight: 600;
}
.correction-row {
  align-items: flex-end;
}
.correction-row label {
  flex: 1;
  min-width: min(100%, 280px);
}
.matrix-heading {
  justify-content: space-between;
  align-items: baseline;
}
.grid-wrap {
  overflow: auto;
  max-width: 100%;
  max-height: 68vh;
  border: 1px solid var(--line);
  border-radius: 10px;
  overscroll-behavior: contain;
  -webkit-overflow-scrolling: touch;
}
.settlement-table {
  border-collapse: separate;
  border-spacing: 0;
  width: max-content;
  min-width: 100%;
  font-variant-numeric: tabular-nums;
}
.settlement-table th,
.settlement-table td {
  border-bottom: 1px solid var(--line);
  border-right: 1px solid var(--line);
  padding: 6px 8px;
  background: #fff;
  vertical-align: middle;
  font-size: 14px;
}
.settlement-table thead th {
  position: sticky;
  top: 0;
  z-index: 2;
  background: #eef5f4;
  white-space: nowrap;
  text-align: center;
  font-size: 13px;
}
.settlement-table .subject {
  position: sticky;
  left: 0;
  z-index: 1;
  background: #f8fbfa;
  text-align: left;
  white-space: nowrap;
  min-width: 150px;
  max-width: 200px;
  font-weight: 600;
}
.settlement-table thead .subject {
  z-index: 3;
  background: #eef5f4;
}
.settlement-table .subject small {
  display: block;
  color: var(--muted);
  font-weight: 400;
  font-size: 12px;
}
.settlement-table .group-row td {
  background: #f2f7f5;
  color: #35625c;
  font-weight: 600;
  font-size: 13px;
  padding: 8px 10px;
  position: sticky;
  left: 0;
  text-align: left;
}
.money-cell {
  text-align: right;
  white-space: nowrap;
  min-width: 128px;
}
.actual-cell {
  min-width: 150px;
}
.amount-input {
  width: 118px;
  height: 36px;
  padding: 0 8px;
  text-align: right;
  font-size: 14px;
  font-variant-numeric: tabular-nums;
  background: #fff;
}
.reason-cell {
  min-width: 230px;
}
.reason-cell input {
  width: 100%;
  min-width: 210px;
  height: 36px;
  font-size: 14px;
}
.source-cell {
  min-width: 240px;
  max-width: 340px;
  white-space: normal;
}
.source-cell .el-button {
  margin-top: 4px;
}
.static-amount {
  display: inline-block;
  min-width: 110px;
  text-align: right;
  font-weight: 600;
}
.settlement-table tfoot th,
.settlement-table tfoot td {
  font-weight: 600;
  background: #f6f9f8;
  white-space: nowrap;
  text-align: right;
}
.settlement-table tfoot th.subject {
  background: #edf4f2;
  text-align: left;
}
.version-card {
  flex-wrap: wrap;
}
.version-card.current {
  border-top-color: var(--primary);
}
.version-card > div {
  min-width: min(100%, 260px);
  flex: 1;
}
.source-editor {
  gap: 12px;
}
.source-row {
  border: 1px solid var(--line);
  border-radius: 8px;
  padding: 10px 12px;
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 8px;
}
@media (max-width: 600px) {
  .toolbar-row label {
    flex-basis: 100%;
  }
  .summary-card strong {
    font-size: 19px;
  }
  .grid-wrap {
    max-height: 62vh;
  }
  .amount-input,
  .reason-cell input {
    height: 42px;
    font-size: 16px;
  }
  .correction-row label {
    flex-basis: 100%;
  }
}
</style>
