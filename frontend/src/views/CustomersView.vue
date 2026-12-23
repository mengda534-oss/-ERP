<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuth } from '../api/auth'
import { client } from '../api/client'
import { save } from '../api/people'
import {
  workspace,
  breakdown,
  ratePercent,
  rateRatio,
  type Contract,
  type Contact,
  type Version,
} from '../api/customers'
import { useRequest, useSubmit } from '../components/useRequest'
import RequestState from '../components/RequestState.vue'
import AppDialog from '../components/AppDialog.vue'
import AutomaticNumber from '../components/AutomaticNumber.vue'
import PageNav from '../components/PageNav.vue'
import './management.css'
const route = useRoute(),
  router = useRouter(),
  auth = useAuth()
const { load, data, error, loading } = useRequest<Awaited<ReturnType<typeof workspace>>>()
const { submit, error: failure, busy, clear } = useSubmit(true)
const versions = useRequest<Version[]>()
const detail = computed(() => data.value?.detail)
const list = computed(() => data.value?.list ?? detail.value?.contracts)
const notice = ref('')
const page = ref(1),
  keyword = ref(''),
  query = ref('')
const titles = {
  add: '新增客户',
  rename: '修改客户',
  transfer: '交接负责人',
  contact: '新增联系人',
  edit: '修改联系人',
  sign: '签订合同',
  revise: '修订合同',
  history: '修订历史',
}
const mode = ref<keyof typeof titles>('add'),
  open = ref(false)
const name = ref(''),
  owner = ref<number>(),
  channel = ref(''),
  number = ref('')
const contact = ref<Contact>(),
  contract = ref<Contract>()
const start = ref(''),
  end = ref(''),
  currency = ref('CNY'),
  gross = ref(''),
  selectedRate = ref(''),
  customRate = ref('')
const rates = ['0', '1', '3', '5', '6', '9', '13']
const rate = computed(() =>
  rateRatio(selectedRate.value === 'custom' ? customRate.value : selectedRate.value),
)
const amounts = computed(() => breakdown(gross.value, rate.value))
function reload(next = page.value) {
  page.value = next
  return load(() => workspace(Number(route.query.customer), next, query.value))
}
watch(
  [() => route.query.customer, () => auth.user?.id, () => auth.user?.capabilities.join()],
  () => {
    open.value = false
    notice.value = ''
    if (auth.user) void reload(1)
  },
  { immediate: true },
)
function search() {
  query.value = keyword.value
  void reload(1)
}
function history() {
  return versions.load(
    async () => (await client.get<Version[]>('/contracts/' + contract.value?.id + '/history')).data,
  )
}
function show(action: keyof typeof titles, item?: Contact | Contract) {
  clear()
  notice.value = ''
  mode.value = action
  contact.value = item && 'channel' in item ? item : undefined
  contract.value = item && 'number' in item ? item : undefined
  name.value = action === 'rename' ? detail.value!.customer.name : (contact.value?.name ?? '')
  owner.value = undefined
  channel.value = contact.value?.channel ?? ''
  const deal = contract.value
  number.value = deal?.number ?? ''
  start.value = deal?.starts_on ?? ''
  end.value = deal?.ends_on ?? ''
  currency.value = deal?.currency ?? 'CNY'
  gross.value = deal?.gross ?? ''
  const percent = deal ? ratePercent(deal.tax_rate) : ''
  customRate.value = percent && !rates.includes(percent) ? percent : ''
  selectedRate.value = customRate.value ? 'custom' : percent
  if (action === 'history') void history()
  open.value = true
}
async function persist() {
  const user = auth.user
  if (!user) return
  const send = (path: string, body: object, patch = false) =>
    save(path, body, user.csrf_token, patch)
  const ok = await submit(async () => {
    if (mode.value === 'add') return send('/customers', { name: name.value, owner_id: owner.value })
    const { id, revision } = detail.value!.customer
    if (mode.value === 'rename')
      return send('/customers/' + id, { revision, name: name.value }, true)
    if (mode.value === 'transfer')
      return send('/customers/' + id + '/handover', { revision, owner_id: owner.value })
    if (mode.value === 'contact' || mode.value === 'edit') {
      const body = { name: name.value, channel: channel.value }
      const old = contact.value
      if (old) return send('/contacts/' + old.id, { ...body, revision: old.revision }, true)
      return send('/contacts', { ...body, customer_id: id })
    }
    const terms = {
      starts_on: start.value,
      ends_on: end.value,
      currency: currency.value,
      gross: gross.value,
      tax_rate: rate.value,
      tax: amounts.value?.tax,
    }
    const old = contract.value
    if (old) return send('/contracts/' + old.id, { ...terms, revision: old.revision }, true)
    const saved = await send('/contracts', {
      ...terms,
      customer_id: id,
      number: number.value || undefined,
    })
    notice.value = '签订成功 · 合同号 ' + saved.number
  })
  if (ok) {
    open.value = false
    if (mode.value === 'add') keyword.value = query.value = ''
    await reload(['sign', 'add'].includes(mode.value) ? 1 : page.value)
  }
}
function stamp(value: string) {
  return new Date(value).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai' })
}
</script>
<template>
  <section class="management">
    <div class="row">
      <el-button v-if="route.query.customer" @click="router.push('/customers')"
        >返回客户列表</el-button
      >
      <form v-else class="row" @submit.prevent="search">
        <label>客户名称<input v-model.trim="keyword" maxlength="80" type="search" /></label
        ><el-button native-type="submit">查询</el-button
        ><el-button type="primary" :disabled="!data" @click="show('add')">新增客户</el-button>
      </form>
    </div>
    <p v-if="notice" role="status" class="success">{{ notice }}</p>
    <RequestState
      :loading="loading"
      :error="error"
      :empty="!detail && !list?.total"
      @retry="reload()"
    >
      <section v-if="data?.list" class="management panel">
        <article v-for="item in data.list.items" :key="item.id">
          <div>
            <h2>{{ item.name }}</h2>
            <p>客户 #{{ item.id }} · 负责人 {{ item.owner }}</p>
          </div>
          <el-button @click="router.push({ query: { customer: item.id } })">查看客户</el-button>
        </article>
      </section>
      <template v-if="detail">
        <section class="management panel">
          <div class="row">
            <h2>{{ detail.customer.name }}</h2>
            <span>负责人 {{ detail.customer.owner }} #{{ detail.customer.owner_id }}</span>
          </div>
          <div class="row">
            <el-button type="primary" @click="show('sign')">签订合同</el-button
            ><el-button @click="show('rename')">修改客户</el-button
            ><el-button @click="show('transfer')">交接负责人</el-button>
          </div>
          <details>
            <summary>交接记录（{{ detail.transfers.length }}）</summary>
            <p v-for="row in detail.transfers" :key="row.revision">
              {{ row.previous }} #{{ row.previous_id }} → {{ row.owner }} #{{ row.owner_id }} ·
              操作人 #{{ row.actor_id }} · {{ stamp(row.created_at) }} 北京时间
            </p>
          </details>
        </section>
        <section class="management panel">
          <div class="row">
            <h2>联系人</h2>
            <el-button @click="show('contact')">新增联系人</el-button>
          </div>
          <article v-for="item in detail.contacts" :key="item.id">
            <div>
              {{ item.name }}
              <p>{{ item.channel }}</p>
            </div>
            <el-button @click="show('edit', item)">修改联系人</el-button>
          </article>
        </section>
        <section class="management panel">
          <h2>基础合同（{{ detail.contracts.total }}）</h2>
          <article v-for="item in detail.contracts.items" :key="item.id" class="deal">
            <div>
              <h2>{{ item.number }} · 第 {{ item.revision }} 版</h2>
              <p>{{ item.starts_on }} 至 {{ item.ends_on }}</p>
              <strong>{{ item.currency }} 含税 {{ item.gross }}</strong>
              <p>
                税率 {{ ratePercent(item.tax_rate) }}% · 税额 {{ item.tax }} · 未税
                {{ breakdown(item.gross, item.tax_rate)?.net }}
              </p>
            </div>
            <div class="row">
              <el-button @click="show('revise', item)">修订合同</el-button
              ><el-button @click="show('history', item)">修订历史</el-button>
              <el-button
                v-if="auth.can('project.edit') && auth.can('project.read')"
                type="primary"
                @click="router.push({ path: '/projects', query: { contract: item.id } })"
                >从合同立项</el-button
              >
            </div>
          </article>
        </section>
      </template>
      <PageNav
        v-if="list && list.total > list.page_size"
        :page="page"
        :size="list.page_size"
        :total="list.total"
        @change="reload"
      />
    </RequestState>
    <AppDialog v-model="open" :title="titles[mode]" :busy="busy">
      <div v-if="mode === 'history'" class="management">
        <RequestState
          :loading="versions.loading.value"
          :error="versions.error.value"
          :empty="!versions.data.value?.length"
          @retry="history"
          ><article v-for="v in versions.data.value" :key="v.snapshot.revision">
            <div>
              <b>{{ v.snapshot.number }} · 第 {{ v.snapshot.revision }} 版</b>
              <p>{{ v.snapshot.starts_on }} 至 {{ v.snapshot.ends_on }}</p>
              <p>
                {{ v.snapshot.currency }} 含税 {{ v.snapshot.gross }} · 税率
                {{ ratePercent(v.snapshot.tax_rate) }}% · 税额 {{ v.snapshot.tax }}
              </p>
              <p>操作人 #{{ v.actor_id }} · {{ stamp(v.created_at) }} 北京时间</p>
            </div>
          </article></RequestState
        >
      </div>
      <form v-else class="management" @submit.prevent="persist">
        <label v-if="mode === 'add' || mode === 'rename'"
          >客户全称<input v-model.trim="name" required maxlength="80"
        /></label>
        <template v-if="mode === 'add' || mode === 'transfer'"
          ><label
            >负责人<select v-model="owner" required>
              <option disabled :value="undefined">请选择员工</option>
              <option
                v-for="person in data?.owners"
                :key="person.id"
                :disabled="person.id === detail?.customer.owner_id"
                :value="person.id"
              >
                {{ person.name }} · {{ person.number }}
              </option>
            </select></label
          ><small v-if="mode === 'transfer'"
            >交接后，联系人和全部合同按新负责人重新授权。</small
          ></template
        >
        <template v-if="mode === 'contact' || mode === 'edit'"
          ><label>联系人姓名<input v-model.trim="name" required maxlength="80" /></label
          ><label>电话或邮箱<input v-model.trim="channel" required maxlength="80" /></label
        ></template>
        <template v-if="mode === 'sign' || mode === 'revise'"
          ><p v-if="contract">合同号 {{ contract.number }}</p>
          <AutomaticNumber v-else-if="open" v-model="number" label="合同号" :limit="64" />
          <label>开始日期<input v-model="start" type="date" required /></label
          ><label>结束日期<input v-model="end" type="date" :min="start" required /></label
          ><label
            >币种<select v-model="currency">
              <option v-for="code in ['CNY', 'USD', 'EUR', 'HKD']" :key="code">{{ code }}</option>
            </select></label
          ><label
            >含税金额<input
              v-model.trim="gross"
              inputmode="decimal"
              placeholder="1060.00"
              required /></label
          ><label
            >税率<select v-model="selectedRate" required>
              <option value="" disabled>请选择税率</option>
              <option v-for="percent in rates" :key="percent" :value="percent">
                {{ percent }}%
              </option>
              <option value="custom">自定义</option>
            </select></label
          >
          <label v-if="selectedRate === 'custom'"
            >自定义税率（%）<input
              v-model.trim="customRate"
              inputmode="decimal"
              placeholder="例如 2.5"
              required
          /></label>
          <p v-if="amounts" aria-live="polite">税额 {{ amounts.tax }} · 未税 {{ amounts.net }}</p>
          <small v-else
            >含税金额须为正，最多两位小数。税率为 0% 至 100%，最多四位小数。</small
          ></template
        >
        <p v-if="failure" role="alert">{{ failure }}</p>
        <el-button
          native-type="submit"
          type="primary"
          :loading="busy"
          :disabled="(mode === 'sign' || mode === 'revise') && !amounts"
          >确认{{ titles[mode] }}</el-button
        >
      </form></AppDialog
    >
  </section>
</template>
<style scoped>
.deal {
  flex-wrap: wrap;
}
summary {
  cursor: pointer;
  color: var(--primary);
}
strong {
  font-variant-numeric: tabular-nums;
}
</style>
