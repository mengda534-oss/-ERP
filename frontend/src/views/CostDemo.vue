<script setup lang="ts">
import { computed, ref } from 'vue'

const pages = [
  '项目经理工作台',
  '项目详情',
  '预算编制',
  '月度决算',
  '差异分析',
  '总经理工作台',
] as const
const page = ref<(typeof pages)[number]>(pages[0])
const subjects = [
  '软件收入',
  '硬件收入',
  '其他收入',
  '人力成本',
  '硬件采购',
  '软件采购',
  '外包成本',
  '差旅费用',
  '其他成本',
]
const metrics = ['收入', '成本', '毛利', '毛利率']
const selected = ref(0)
const months = ref(
  Array.from({ length: 12 }, (_, index) => {
    const budget = ['100000', '0', '0', '50000', '10000', '0', '0', '0', '0']
    const actual = [...budget]
    if (index === 0) actual[0] = '150000'
    if (index === 1) actual[3] = '80000'
    return {
      index,
      budget,
      actual,
      locked: false,
      closed: false,
      reason: ['客户增补开发', '联调返工，人力投入增加'][index] ?? '',
    }
  }),
)
const current = computed(() => months.value[selected.value])
const acknowledged = ref(new Set<string>())
function cents(value: string) {
  if (!/^\d{1,9}(\.\d{1,2})?$/.test(value)) return NaN
  const [whole, part = ''] = value.split('.')
  return Number(whole) * 100 + Number(part.padEnd(2, '0'))
}
function sum(values: number[]) {
  return values.reduce((total, value) => total + value, 0)
}
function summarize(rows: string[][]) {
  const income = sum(rows.flatMap((row) => row.slice(0, 3).map(cents)))
  const cost = sum(rows.flatMap((row) => row.slice(3).map(cents)))
  const profit = income - cost
  return [income, cost, profit, income ? (profit / income) * 100 : NaN]
}
function format(value: number, index = 0, delta = false) {
  if (!Number.isFinite(value)) return '—'
  const sign = delta && value > 0 ? '+' : ''
  return (
    sign +
    (index === 3
      ? value.toFixed(2) + (delta ? ' 个百分点' : '%')
      : (value / 100).toLocaleString('zh-CN', { maximumFractionDigits: 2 }))
  )
}
function risk(values: number[]) {
  if (values[2] < 0) return values[0] === 0 ? '亏损 · 仅有投入' : '亏损'
  return values[2] * 5 < values[0] ? '低毛利' : ''
}
const annual = computed(() => summarize(months.value.map((m) => m.budget)))
const settled = computed(() => months.value.filter((m) => m.closed))
const cumulative = computed(() => summarize(settled.value.map((m) => m.actual)))
const plan = computed(() => summarize([current.value.budget]))
const actual = computed(() => summarize([current.value.actual]))
const changed = computed(() =>
  current.value.actual.some((v, i) => cents(v) !== cents(current.value.budget[i])),
)
const warnings = computed(() =>
  months.value.flatMap((m) => {
    const results = []
    for (const type of ['预算', '决算']) {
      const forecast = type === '预算'
      if (forecast ? !m.locked : !m.closed) continue
      const totals = summarize([forecast ? m.budget : m.actual])
      const status = risk(totals)
      if (status)
        results.push({
          id: type + m.index,
          month: m.index + 1,
          type,
          totals,
          status,
          reason: forecast ? '预计成本占比偏高' : m.reason,
        })
    }
    return results
  }),
)
function nextStep() {
  page.value = !current.value.locked ? '预算编制' : !current.value.closed ? '月度决算' : '差异分析'
}
function confirmBudget() {
  current.value.locked = true
  page.value = '月度决算'
}
function confirmActual() {
  current.value.closed = true
  page.value = '差异分析'
}
</script>
<template>
  <div class="demo">
    <div class="row">
      <h2>云帆 ERP 定制开发项目</h2>
      <span>虚拟数据 · 刷新重置 · 金额单位为元</span>
    </div>
    <div class="row tabs">
      <button v-for="tab in pages" :key="tab" :aria-pressed="page === tab" @click="page = tab">
        {{ tab }}
      </button>
    </div>
    <div class="row" v-if="page !== '总经理工作台'">
      <select aria-label="经营月份" v-model="selected">
        <option v-for="m in months" :key="m.index" :value="m.index">
          2026 年 {{ m.index + 1 }} 月
        </option>
      </select>
      <span>{{
        current.closed ? '已决算' : current.locked ? '预算已确认 · 待决算' : '预算草稿'
      }}</span>
    </div>
    <section v-if="page === '项目经理工作台' || page === '项目详情'" class="panel">
      <h2>{{ page === '项目详情' ? 'XM-2026-001 · 软件定制开发' : '张经理的月度任务' }}</h2>
      <p>云帆科技（示例） · 2026 年 1 月至 12 月 · 合同 1,200,000 元 · 警戒线 20%</p>
      <div class="stats">
        <div v-for="(label, i) in metrics" :key="label">
          全年预算{{ label }}<strong>{{ format(annual[i], i) }}</strong>
        </div>
      </div>
      <p>
        {{
          current.closed
            ? '核对毛利差异及预警处理情况。'
            : current.locked
              ? '核对本月实际收入和成本，填写差异原因。'
              : '核对合同，填写各月收入和成本，确认所选月份。'
        }}
      </p>
      <el-button type="primary" @click="nextStep">{{
        current.closed ? '查看差异' : current.locked ? '去决算' : '去编制'
      }}</el-button>
    </section>
    <section v-else-if="page === '预算编制'" class="panel">
      <h2>2026 年预算 · V1</h2>
      <p>编辑各月金额，选择上方月份逐月确认。确认后锁定当月数据。</p>
      <p v-if="annual[0] > 120000000" role="alert">
        预算收入超过合同 {{ format(annual[0] - 120000000) }} 元，请核对增补依据。
      </p>
      <div class="scroll">
        <table>
          <thead>
            <tr>
              <th>科目</th>
              <th v-for="m in months" :key="m.index" :class="{ active: m.index === selected }">
                {{ m.index + 1 }} 月
              </th>
              <th>全年</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(name, i) in subjects" :key="name">
              <th>{{ name }}</th>
              <td v-for="m in months" :key="m.index" :class="{ active: m.index === selected }">
                <input
                  inputmode="decimal"
                  :aria-label="m.index + 1 + '月' + name"
                  :disabled="m.locked"
                  v-model="m.budget[i]"
                  :aria-invalid="isNaN(cents(m.budget[i]))"
                />
              </td>
              <td>{{ format(sum(months.map((m) => cents(m.budget[i])))) }}</td>
            </tr>
            <tr v-for="(label, i) in metrics" :key="label">
              <th>{{ label }}</th>
              <td v-for="m in months" :key="m.index">
                {{ format(summarize([m.budget])[i], i)
                }}<span v-if="i === 3" class="error">{{ risk(summarize([m.budget])) }}</span>
              </td>
              <td>{{ format(annual[i], i) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <p v-if="!Number.isFinite(plan[2])" role="alert">请填写非负金额，最多九位整数、两位小数。</p>
      <p v-else>
        {{ selected + 1 }} 月预算毛利 {{ format(plan[2]) }} 元 · {{ format(plan[3], 3) }}
        <span class="error">{{ risk(plan) }}</span>
      </p>
      <el-button
        v-if="!current.locked"
        type="primary"
        :disabled="!Number.isFinite(plan[2])"
        @click="confirmBudget"
        >确认本月预算</el-button
      ><el-button v-else @click="nextStep">继续核对</el-button>
    </section>
    <section v-else-if="page === '总经理工作台'" class="panel">
      <h2>经营预警 · 待确认 {{ warnings.filter((w) => !acknowledged.has(w.id)).length }} 项</h2>
      <p>
        张经理 · 警戒线 20% · 已决算 {{ settled.length }} 个月 · 累计毛利
        {{ format(cumulative[2]) }} 元 · {{ format(cumulative[3], 3) }}
      </p>
      <p v-if="!warnings.length">已确认的预算和决算暂无毛利预警。</p>
      <article v-for="w in warnings" :key="w.id">
        <h2 class="error">
          {{ w.month }} 月{{ w.type }} · {{ w.status }} {{ format(w.totals[3], 3) }}
        </h2>
        <p>
          收入 {{ format(w.totals[0]) }} 元 · 成本 {{ format(w.totals[1]) }} 元 · 毛利
          {{ format(w.totals[2]) }} 元
        </p>
        <p>{{ w.reason }}</p>
        <span v-if="acknowledged.has(w.id)" class="success">总经理已确认知悉</span
        ><el-button v-else type="primary" @click="acknowledged.add(w.id)">确认已知悉</el-button>
      </article>
    </section>
    <section v-else-if="!current.locked || (page === '差异分析' && !current.closed)" class="panel">
      <p>请先确认本月{{ current.locked ? '决算' : '预算' }}。</p>
      <el-button @click="nextStep">继续办理</el-button>
    </section>
    <section v-else class="panel">
      <h2>{{ selected + 1 }} 月{{ page }} · 预算 V1</h2>
      <div class="scroll">
        <table>
          <thead>
            <tr>
              <th>科目</th>
              <th>月初预算</th>
              <th>实际决算</th>
              <th>差异</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(name, i) in subjects" :key="name">
              <th>{{ name }}</th>
              <td>{{ format(cents(current.budget[i])) }}</td>
              <td>
                <input
                  v-if="!current.closed"
                  inputmode="decimal"
                  :aria-label="'实际' + name"
                  v-model="current.actual[i]"
                  :aria-invalid="isNaN(cents(current.actual[i]))"
                /><template v-else>{{ format(cents(current.actual[i])) }}</template>
              </td>
              <td>{{ format(cents(current.actual[i]) - cents(current.budget[i]), 0, true) }}</td>
            </tr>
            <tr v-for="(label, i) in metrics" :key="label">
              <th>{{ label }}</th>
              <td>{{ format(plan[i], i) }}</td>
              <td>{{ format(actual[i], i) }}</td>
              <td>{{ format(actual[i] - plan[i], i, true) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <p v-if="!Number.isFinite(actual[2])" role="alert">
        请填写非负金额，最多九位整数、两位小数。
      </p>
      <p class="error" v-if="risk(actual)">{{ risk(actual) }} · 警戒线 20%</p>
      <label v-if="!current.closed"
        >差异原因（有差异时必填）<input v-model="current.reason"
      /></label>
      <p v-else>{{ current.reason || '无差异说明' }}</p>
      <el-button
        v-if="!current.closed"
        type="primary"
        :disabled="!Number.isFinite(actual[2]) || (changed && !current.reason.trim())"
        @click="confirmActual"
        >确认本月决算</el-button
      >
      <p v-else>
        已决算 {{ settled.length }} 个月，累计毛利 {{ format(cumulative[2]) }} 元，毛利率
        {{ format(cumulative[3], 3) }}。
      </p>
    </section>
  </div>
</template>
<style scoped>
.demo,
section,
article {
  display: grid;
  gap: var(--gap);
  min-width: 0;
  grid-template-columns: minmax(0, 1fr);
}
article {
  border-top: 1px solid var(--line);
  padding-top: 16px;
}
.tabs {
  gap: 6px;
}
.tabs button {
  background: white;
  border: 1px solid var(--line);
  padding: 0 12px;
  border-radius: 8px;
  min-height: var(--control);
}
.tabs [aria-pressed='true'] {
  background: var(--primary);
  color: white;
}
select {
  width: auto;
}
.el-button {
  justify-self: start;
}
.stats {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(145px, 1fr));
  gap: 16px;
  background: #eff8f4;
  padding: 16px;
  border-radius: 8px;
  color: var(--primary);
}
strong {
  display: block;
  font-size: 22px;
}
.scroll {
  overflow: auto;
  max-height: 60vh;
}
table {
  border-spacing: 0;
  width: 100%;
  text-align: right;
  white-space: nowrap;
  font-variant-numeric: tabular-nums;
}
th,
td {
  padding: 6px 10px;
  border-bottom: 1px solid var(--line);
}
th {
  background: #f3f7f6;
  position: sticky;
  left: 0;
  text-align: left;
}
thead th {
  top: 0;
  left: auto;
  z-index: 1;
  text-align: right;
}
thead th:first-child {
  left: 0;
  z-index: 2;
}
.active {
  background: #dcf7eb;
}
td input {
  min-width: 106px;
  text-align: right;
}
td span {
  display: block;
}
</style>
