<script setup lang="ts">
import { ref, computed, watch } from 'vue'
import { useAuth } from '../api/auth'
import { useRouter } from 'vue-router'
import { client, type Page } from '../api/client'
import { readPage, type Role } from '../api/access'
import { type Organization, type Employee, type Assignment, save } from '../api/people'
import { useRequest, useSubmit } from '../components/useRequest'
import PageNav from '../components/PageNav.vue'
import RequestState from '../components/RequestState.vue'
import AppDialog from '../components/AppDialog.vue'
import AutomaticNumber from '../components/AutomaticNumber.vue'
import OrganizationTree from './OrganizationTree.vue'
import './management.css'
const auth = useAuth()
const router = useRouter()
const admin = computed(() => auth.can('accounts.manage'))
const { data, load, error, loading } = useRequest<{
  staff: Page<Employee>
  org?: Organization
  roles: Record<string, string>
}>()
const history = useRequest<Assignment[]>()
const { busy, submit, error: failure, clear } = useSubmit(true)
const keyword = ref(''),
  query = ref(''),
  page = ref(1),
  notice = ref('')
const org = computed(() => data.value?.org)
const open = ref(false),
  target = ref<Employee>()
const titles = {
  edit: '编辑任职',
  add: '新增员工',
  history: '任职历史',
  disable: '停用账号',
  'reset-password': '重置密码',
}
const mode = ref<keyof typeof titles>('add')
const name = ref(''),
  number = ref(''),
  department = ref<number>(),
  position = ref<number>(),
  manager = ref<number | null>(null)
const link = ref('none'),
  username = ref(''),
  password = ref(''),
  existing = ref<number>(),
  reason = ref('岗位调整')
function reload(next = page.value) {
  page.value = next
  return load(async () => {
    const staff = await readPage<Employee>('/employees', {
      page: next,
      page_size: 10,
      q: query.value,
    })
    const roles: Record<string, string> = {}
    if (!admin.value) return { staff, roles }
    const [units, options] = await Promise.all([
      client.get<Organization>('/organization'),
      readPage<Role>('/roles'),
    ])
    for (const r of options.items) if (r.code !== 'admin') roles[r.code] = r.name
    return { staff, org: units.data, roles }
  })
}
watch(
  [() => auth.user?.id, () => auth.user?.capabilities.join()],
  () => {
    open.value = false
    if (auth.user) void reload(1)
  },
  { immediate: true },
)
watch(open, (value) => {
  if (!value) password.value = ''
})
function search() {
  query.value = keyword.value.trim()
  void reload(1)
}
function readHistory() {
  return history.load(
    async () =>
      (await client.get<Assignment[]>('/employees/' + target.value?.id + '/history')).data,
  )
}
function show(action: keyof typeof titles, item?: Employee) {
  clear()
  notice.value = ''
  mode.value = action
  target.value = item
  name.value = item?.name ?? ''
  number.value = item?.number ?? ''
  department.value = item?.department_id ?? org.value?.departments[0]?.id
  position.value = item?.position_id ?? org.value?.positions[0]?.id
  manager.value = item?.manager_id ?? null
  link.value = 'none'
  existing.value = undefined
  username.value = ''
  password.value = ''
  reason.value =
    action === 'disable' ? '授权回收' : action === 'reset-password' ? '密码重置' : '岗位调整'
  if (action === 'history') void readHistory()
  open.value = true
}
async function persist() {
  const item = target.value,
    user = auth.user,
    action = mode.value
  if (!user || !admin.value) return
  let message = titles[action] + '成功'
  const ok = await submit(async () => {
    if (item && (action === 'disable' || action === 'reset-password')) {
      await save(
        '/accounts/' + item.account_id + '/' + action,
        {
          revision: item.account_revision,
          reason: reason.value,
          password: action === 'disable' ? undefined : password.value,
        },
        user.csrf_token,
      )
      return
    }
    const saved = await save(
      item ? '/employees/' + item.id : '/employees',
      {
        ...(item
          ? { revision: item.revision, reason: reason.value }
          : { number: number.value || undefined }),
        name: name.value,
        department_id: department.value,
        position_id: position.value,
        manager_id: manager.value,
        account_id: link.value === 'existing' ? existing.value : undefined,
        account:
          link.value === 'new' ? { username: username.value, password: password.value } : undefined,
      },
      user.csrf_token,
      !!item,
    )
    if (!item) message += ' · 工号 ' + saved.number
  })
  if (!ok) return
  open.value = false
  notice.value = message
  if (!item) {
    query.value = ''
    keyword.value = ''
    page.value = 1
  }
  await auth.restore()
  if (!auth.user) await router.replace('/login')
  else await reload()
}
</script>
<template>
  <RequestState :loading="loading" :error="error" :empty="!data" @retry="reload()">
    <div v-if="data" class="people" :class="{ split: admin }">
      <OrganizationTree v-if="admin && org" :org="org" :roles="data.roles" @saved="reload()" />
      <section class="management panel">
        <h2>
          员工列表 <small>共 {{ data.staff.total }} 人</small>
        </h2>
        <form class="row" @submit.prevent="search">
          <label>工号或姓名<input v-model="keyword" maxlength="80" /></label
          ><el-button native-type="submit">查询</el-button
          ><el-button
            v-if="admin"
            type="primary"
            :disabled="!org?.positions.length || !org.departments.length"
            @click="show('add')"
            >新增员工</el-button
          >
        </form>
        <p v-if="admin && (!org?.departments.length || !org.positions.length)">
          请先建立公司、部门和岗位。
        </p>
        <p v-if="notice" class="success" role="status">{{ notice }}</p>
        <p v-if="!data.staff.total">暂无员工</p>
        <article v-for="item in data.staff.items" :key="item.id">
          <div>
            <h2>
              {{ item.name }} <small>{{ item.number }}</small>
            </h2>
            <p>{{ item.department }} · {{ item.position }}</p>
            <p v-if="item.manager">直属上级 · {{ item.manager }}</p>
            <p v-if="admin">
              账号 · {{ item.username || '未关联' }} {{ item.enabled === false ? '已停用' : '' }}
            </p>
          </div>
          <div v-if="admin" class="row actions">
            <el-button @click="show('edit', item)">编辑任职</el-button
            ><el-button @click="show('history', item)">任职历史</el-button>
            <template v-if="item.enabled"
              ><el-button @click="show('reset-password', item)">重置密码</el-button
              ><el-button @click="show('disable', item)">停用账号</el-button></template
            >
          </div>
        </article>
        <PageNav
          v-if="data.staff.total"
          :page="page"
          :size="10"
          :total="data.staff.total"
          @change="reload"
        />
      </section>
    </div>
  </RequestState>
  <AppDialog v-if="admin" v-model="open" :busy="busy" :title="titles[mode]">
    <template v-if="admin && open && org">
      <p v-if="target">{{ target.name }} · {{ target.number }} {{ target.username }}</p>
      <RequestState
        v-if="mode === 'history'"
        :loading="history.loading.value"
        :error="history.error.value"
        :empty="!history.data.value?.length"
        @retry="readHistory"
      >
        <div v-for="row in history.data.value" :key="row.revision" class="snapshot">
          <strong>{{ row.department }} · {{ row.position }}</strong>
          <p>直属上级 · {{ row.manager || '无' }}</p>
          <small
            >{{
              new Date(row.created_at).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai' })
            }}
            北京时间 · 操作人 #{{ row.actor_id }}</small
          >
        </div></RequestState
      >
      <form v-else class="management" @submit.prevent="persist">
        <template v-if="mode === 'add' || mode === 'edit'">
          <AutomaticNumber
            v-if="!target"
            v-model="number"
            label="工号"
            :limit="32"
            pattern="[A-Za-z0-9_\-]+"
          />
          <label>姓名<input v-model.trim="name" required maxlength="80" /></label>
          <label
            >部门<select v-model="department" required>
              <option v-for="d in org.departments" :key="d.id" :value="d.id">
                {{ org.branches.find((b) => b.id === d.branch_id)?.name || '总部' }} / {{ d.name }}
              </option>
            </select></label
          >
          <label
            >岗位<select v-model="position" required>
              <option v-for="p in org.positions" :key="p.id" :value="p.id">
                {{ p.name }} · {{ data?.roles[p.role!] }}
              </option>
            </select></label
          >
          <label
            >直属上级<select v-model="manager">
              <option :value="null">无</option>
              <option
                v-for="m in org.managers.filter((m) => m.id !== target?.id)"
                :key="m.id"
                :value="m.id"
              >
                {{ m.label }}
              </option>
            </select></label
          >
          <label v-if="!target?.account_id"
            >账号关联<select v-model="link">
              <option value="none">暂不关联</option>
              <option value="new">创建账号</option>
              <option value="existing">绑定已有账号</option>
            </select></label
          >
          <label v-if="link === 'existing'"
            >已有账号<select v-model="existing" required>
              <option v-for="a in org.accounts" :key="a.id" :value="a.id">{{ a.label }}</option>
            </select></label
          >
          <label v-if="link === 'new'"
            >登录账号<input v-model.trim="username" required maxlength="64" autocomplete="off"
          /></label>
        </template>
        <p v-else>
          确认{{ titles[mode] }}？该账号的所有会话将立即失效。{{
            mode === 'reset-password' ? '下次登录须修改临时密码。' : ''
          }}
        </p>
        <label v-if="link === 'new' || mode === 'reset-password'"
          >临时密码<input
            v-model="password"
            type="password"
            autocomplete="new-password"
            required
            minlength="12"
            maxlength="128"
            placeholder="12 至 128 个字符"
        /></label>
        <label v-if="target"
          >操作原因<select v-model="reason">
            <option
              v-for="r in ['岗位调整', '制度调整', '授权回收', '临时支援', '密码重置']"
              :key="r"
            >
              {{ r }}
            </option>
          </select></label
        >
        <p v-if="failure" role="alert">{{ failure }}</p>
        <el-button native-type="submit" type="primary" :loading="busy"
          >确认{{ titles[mode] }}</el-button
        >
      </form></template
    ></AppDialog
  >
</template>
<style scoped>
.people {
  display: grid;
  gap: var(--gap);
  align-items: start;
  grid-template-columns: minmax(0, 1fr);
}
.actions {
  gap: 8px;
  max-width: 212px;
}
article {
  flex-wrap: wrap;
}
.snapshot {
  padding: 14px 0;
  border-top: 1px solid var(--line);
  overflow-wrap: anywhere;
}
@media (min-width: 1100px) {
  .split {
    grid-template-columns: 288px minmax(0, 1fr);
  }
}
</style>
