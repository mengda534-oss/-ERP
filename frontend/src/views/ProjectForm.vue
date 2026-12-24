<script setup lang="ts">
import { ref, computed, watch } from 'vue'
import { useAuth } from '../api/auth'
import { save } from '../api/people'
import { readPage } from '../api/access'
import type { Contract, Customer } from '../api/customers'
import { read, initialPlan, kinds, newKey, type Candidate, type Template } from '../api/projects'
import { useRequest, useSubmit } from '../components/useRequest'
import RequestState from '../components/RequestState.vue'
import PageNav from '../components/PageNav.vue'
import ProjectTeam from './ProjectTeam.vue'
const props = defineProps<{ contract: number }>()
const auth = useAuth()
const emit = defineEmits<{
  saved: [id: number, number: string, own: boolean]
  choose: [id: number]
}>()
const { load, data, error, loading } = useRequest<Awaited<ReturnType<typeof setup>>>()
const { busy, error: failure, submit } = useSubmit(true)
const query = ref(''),
  search = ref(''),
  lead = ref(0),
  members = ref<number[]>([]),
  template = ref(1),
  kind = ref('软件定制'),
  custom = ref('')
const form = ref<ReturnType<typeof initialPlan>>()
const submission = newKey()
async function setup(page: number) {
  if (!props.contract)
    return { list: await readPage<Contract>('/contracts', { page, q: search.value }) }
  const deal = await read<Contract>('/contracts/' + props.contract)
  const [customer, people, templates] = await Promise.all([
    read<Customer>('/customers/' + deal.customer_id),
    read<Candidate[]>('/project-candidates'),
    read<Template[]>('/stage-templates'),
  ])
  return { detail: { deal, customer, people, templates } }
}
const detail = computed(() => data.value?.detail)
const manager = computed(() => detail.value?.people.find((p) => p.id === lead.value))
function searchContracts() {
  search.value = query.value
  void reload()
}
function reload(page = 1) {
  return load(() => setup(page))
}
watch(detail, (d) => {
  if (d) {
    form.value = initialPlan(d.deal, d.customer.name)
    lead.value = d.people.find((p) => p.lead && p.self_account)?.id ?? 0
    template.value = d.templates[0].id
  }
})
watch(kind, (k) => {
  const t = detail.value?.templates.find((t) => t.name === k)
  if (t) template.value = t.id
})
void reload()
async function persist() {
  await submit(async () => {
    const result = await save(
      '/projects',
      {
        ...form.value,
        kind: kind.value === '自定义' ? custom.value : kind.value,
        submission,
        template_id: template.value,
        lead_id: lead.value,
        member_ids: members.value,
        threshold: manager.value?.can_threshold ? form.value?.threshold : '20',
      },
      auth.user!.csrf_token,
    )
    emit('saved', result.id, result.number!, !!manager.value?.self_account)
  })
}
</script>
<template>
  <section class="panel management">
    <h2>{{ contract ? '项目立项' : '选择基础合同' }}</h2>
    <form v-if="!contract" class="row" @submit.prevent="searchContracts">
      <label>合同号<input v-model.trim="query" type="search" maxlength="64" /></label
      ><el-button native-type="submit">查询合同</el-button>
    </form>
    <RequestState
      :loading="loading"
      :error="error"
      :empty="data?.list?.total === 0"
      @retry="reload()"
    >
      <template v-if="data?.list"
        ><article v-for="deal in data.list.items" :key="deal.id">
          <div>
            <strong>{{ deal.number }}</strong>
            <p>
              {{ deal.currency }} 含税 {{ deal.gross }} · {{ deal.starts_on }} 至 {{ deal.ends_on }}
            </p>
          </div>
          <el-button @click="emit('choose', deal.id)">选择合同</el-button>
        </article>
        <PageNav
          v-if="data.list.total > data.list.page_size"
          :page="data.list.page"
          :total="data.list.total"
          :size="data.list.page_size"
          @change="reload"
      /></template>
      <form v-if="detail && form" class="management" @submit.prevent="persist">
        <div>
          <strong
            >{{ detail.customer.name }} · {{ detail.deal.number }} 第
            {{ detail.deal.revision }} 版</strong
          >
          <p>
            {{ detail.deal.currency }} 含税 {{ detail.deal.gross }} · 税额 {{ detail.deal.tax }}
          </p>
          <small>保存时自动生成项目编号</small>
        </div>
        <div class="columns">
          <div class="management">
            <label>项目名称<input v-model.trim="form.name" required maxlength="80" /></label>
            <label
              >项目类型<select v-model="kind">
                <option v-for="k in [...kinds, '自定义']" :key="k">{{ k }}</option>
              </select></label
            >
            <label v-if="kind === '自定义'"
              >自定义类型<input v-model.trim="custom" required maxlength="80"
            /></label>
            <label>开始日期<input v-model="form.starts_on" type="date" required /></label
            ><label
              >结束日期<input v-model="form.ends_on" :min="form.starts_on" type="date" required
            /></label>
            <label
              >计划工时（小时）<input
                v-model="form.hours"
                type="number"
                min="0.01"
                max="99999999.99"
                step="0.01"
                required
            /></label>
            <label
              >毛利警戒线（%）<input
                v-if="manager?.can_threshold"
                v-model="form.threshold"
                type="number"
                min="0"
                max="100"
                step="0.01"
                required /><input v-else disabled value="20"
            /></label>
          </div>
          <div class="management">
            <label
              >阶段模板<select v-model="template">
                <option v-for="t in detail.templates" :key="t.id" :value="t.id">
                  {{ t.name }}
                </option>
              </select></label
            ><small>{{
              detail.templates.find((t) => t.id === template)?.stages.join(' → ')
            }}</small>
            <ProjectTeam
              v-model:lead="lead"
              v-model:members="members"
              :people="detail.people"
              mode="create"
            />
          </div>
        </div>
        <p v-if="failure" role="alert">{{ failure }}</p>
        <div class="row">
          <el-button type="primary" native-type="submit" :disabled="!lead || busy"
            >确认立项</el-button
          ><small>立项后进入待编预算</small>
        </div>
      </form>
    </RequestState>
  </section>
</template>
<style scoped>
.columns {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 300px), 1fr));
  gap: var(--pad);
  align-items: start;
}
</style>
