<script setup lang="ts">
import { ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { type AuditEvent, type Role, readPage } from '../api/access'
import type { Page } from '../api/client'
import { useRequest } from '../components/useRequest'
import RequestState from '../components/RequestState.vue'
import PageNav from '../components/PageNav.vue'
import AppDialog from '../components/AppDialog.vue'
import './management.css'
const route = useRoute(),
  router = useRouter()
const { load, data, error, loading } = useRequest<Page<AuditEvent>>()
const actions: Record<string, string> = {
  'account.bootstrap': '首位管理员初始化',
  'account.create': '创建账号',
  'account.disable': '停用账号',
  'account.reset': '重置密码',
  'employee.create': '新增员工',
  'employee.update': '员工变更',
  'customer.create': '客户建档',
  'customer.update': '客户修改',
  'customer.transfer': '负责人交接',
  'contact.create': '新增联系人',
  'contact.update': '修改联系人',
  'project.create': '项目立项',
  'project.update': '项目维护',
  'project.handover': '项目交接',
  'template.create': '新增阶段模板',
  'contract.create': '合同签订',
  'contract.revise': '合同修订',
  'organization.create': '创建组织资源',
  'organization.rename': '组织资源改名',
  'account.roles': '账号角色变更',
  'role.permissions': '角色权限变更',
}
const labels = ref<Record<string, string>>({})
const action = ref(''),
  actor = ref(''),
  target = ref(''),
  open = ref(false),
  event = ref<AuditEvent>()
function show(item: AuditEvent) {
  event.value = item
  open.value = true
}
function reload() {
  const q = route.query
  action.value = String(q.action ?? '')
  actor.value = String(q.actor_id ?? '')
  target.value = String(q.target_id ?? '')
  open.value = false
  event.value = undefined
  return load(async () => {
    const roles = await readPage<Role>('/roles')
    for (const r of roles.items) {
      labels.value[r.code] = r.name
      for (const o of r.options) labels.value[o.code] = o.name
    }
    return readPage<AuditEvent>('/audit-events', {
      action: action.value,
      actor_id: actor.value || undefined,
      target_id: target.value,
      page: q.page || 1,
      page_size: 10,
    })
  })
}
watch(() => route.query, reload, { immediate: true })
function search(page = 1) {
  void router.push({
    query: { action: action.value, actor_id: actor.value, target_id: target.value.trim(), page },
  })
}
const types: Record<string, string> = {
  account: '账号',
  employee: '员工',
  customers: '客户',
  contacts: '联系人',
  contracts: '合同',
  projects: '项目',
  stage_templates: '阶段模板',
  role: '角色',
  companies: '公司',
  branches: '分支',
  departments: '部门',
  positions: '岗位',
}
const keys: Record<string, string> = {
  owner_id: '负责人 #',
  lead_id: '项目经理 #',
  member_ids: '成员 #',
  completed_stages: '完成阶段 #',
  completed_milestones: '完成里程碑 #',
  contract_id: '合同 #',
  transferred: '移交事项数 ',
  customer_id: '客户 #',
  department_id: '部门 #',
  position_id: '岗位 #',
  manager_id: '上级 #',
  account_id: '账号 #',
  branch_id: '分支 #',
  enabled: '启用 ',
  must_change_password: '待改密 ',
}
function summary(values: Record<string, string[]>) {
  return (
    Object.entries(values)
      .flatMap(([key, codes]) =>
        codes.map(
          (code) =>
            (keys[key] ?? '') +
            (labels.value[code] ||
              ({ True: '是', False: '否' } as Record<string, string>)[code] ||
              code),
        ),
      )
      .join('、') || '无'
  )
}
function time(value: string) {
  return new Date(value).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai' })
}
</script>
<template>
  <section class="panel management">
    <form class="row" @submit.prevent="search()">
      <label
        >操作类型<select v-model="action">
          <option value="">全部</option>
          <option v-for="(label, key) in actions" :key="key" :value="key">{{ label }}</option>
        </select></label
      >
      <label>操作者编号<input v-model="actor" inputmode="numeric" pattern="[1-9][0-9]*" /></label
      ><label
        >对象编号<input v-model="target" maxlength="64" placeholder="账号编号或角色代码" /></label
      ><el-button native-type="submit" type="primary">筛选</el-button>
    </form>
    <RequestState :loading="loading" :error="error" :empty="!data?.total" @retry="reload"
      ><template v-if="data">
        <article v-for="item in data.items" :key="item.id">
          <div>
            <h2>{{ actions[item.action] || item.action }}</h2>
            <p>
              {{ types[item.target_type] }} #{{ item.target_id }} · {{ item.actor }} #{{
                item.actor_id
              }}
            </p>
            <p>{{ time(item.created_at) }} 北京时间</p>
            <p>{{ item.reason }} · {{ summary(item.after) }}</p>
          </div>
          <el-button @click="show(item)">详情</el-button>
        </article>
        <PageNav
          :total="data.total"
          :size="data.page_size"
          :page="data.page"
          @change="search" /></template
    ></RequestState>
    <AppDialog v-model="open" title="审计详情"
      ><div v-if="event" class="management">
        <p>{{ actions[event.action] }} · #{{ event.target_id }} · 版本 {{ event.revision }}</p>
        <p>{{ event.actor }} · {{ time(event.created_at) }} · {{ event.reason }}</p>
        <p>变更前 · {{ summary(event.before) }}</p>
        <p>变更后 · {{ summary(event.after) }}</p>
        <p>请求编号 {{ event.request_id }}</p>
      </div></AppDialog
    >
  </section>
</template>
