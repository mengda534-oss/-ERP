<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuth } from '../api/auth'
import { type Role, type Account, readPage, saveAccess, scopeNames } from '../api/access'
import { useRequest, useSubmit } from '../components/useRequest'
import RequestState from '../components/RequestState.vue'
import AppDialog from '../components/AppDialog.vue'
import PageNav from '../components/PageNav.vue'
import type { Page } from '../api/client'
import axios from 'axios'
import './management.css'
const auth = useAuth()
const route = useRoute(),
  router = useRouter()
const accounts = route.name === 'accounts'
const username = ref('')
const { data, load, loading, error } = useRequest<{ roles: Role[]; accounts?: Page<Account> }>()
const { submit, busy, error: failure, clear } = useSubmit()
const open = ref(false),
  target = ref<Account | Role>(),
  selected = ref<string[]>([]),
  reason = ref(''),
  notice = ref('')
const roleNames = computed(() =>
  Object.fromEntries((data.value?.roles ?? []).map((r) => [r.code, r.name])),
)
const title = computed(
  () =>
    target.value &&
    ('username' in target.value
      ? '授权 · ' + target.value.username
      : '调整 · ' + target.value.name),
)
function reload() {
  username.value = String(route.query.username ?? '')
  return load(async () => {
    const roles = (await readPage<Role>('/roles')).items
    if (!accounts) return { roles }
    return {
      roles,
      accounts: await readPage<Account>('/accounts', {
        page: route.query.page || 1,
        username: username.value,
      }),
    }
  })
}
watch(() => route.query, reload, { immediate: true })
function search(page = 1) {
  void router.push({ query: { username: username.value.trim(), page } })
}
function edit(item: Account | Role) {
  clear()
  notice.value = ''
  target.value = item
  reason.value = ''
  selected.value =
    'roles' in item ? [...item.roles] : item.options.filter((o) => o.enabled).map((o) => o.code)
  open.value = true
}
async function save() {
  const item = target.value,
    user = auth.user
  if (!item || !user || !auth.can(route.meta.capability)) return
  const ok = await submit(async () => {
    try {
      await saveAccess(item, selected.value, reason.value, user.csrf_token)
    } catch (error) {
      if (axios.isAxiosError(error) && error.response?.status === 409)
        notice.value = error.response.data.message + ' 请求编号 ' + error.response.data.request_id
      throw error
    }
  })
  if (ok) {
    open.value = false
    notice.value = '授权已保存'
    await auth.restore()
    if (!auth.user) await router.replace('/login')
    else if (!auth.can(route.meta.capability)) await router.replace('/forbidden')
    else await reload()
  } else if (notice.value) {
    open.value = false
    await reload()
  }
}
</script>
<template>
  <section class="panel management">
    <form v-if="accounts" class="row" @submit.prevent="search()">
      <label>账号<input v-model="username" maxlength="64" placeholder="输入账号搜索" /></label
      ><el-button native-type="submit" type="primary">查询</el-button>
    </form>
    <p v-else>
      调整会影响该角色的全部账号。系统管理员的技术权限固定，经营权限通过追加业务角色授予。
    </p>
    <p v-if="notice" role="status">{{ notice }}</p>
    <RequestState
      :loading="loading"
      :error="error"
      :empty="accounts && !data?.accounts?.total"
      @retry="reload"
    >
      <template v-if="data?.accounts"
        ><article v-for="item in data.accounts.items" :key="item.id">
          <div>
            <h2>
              {{ item.username }} <small>#{{ item.id }} {{ item.enabled ? '' : '已停用' }}</small>
            </h2>
            <p v-if="item.position_role">任职授予 · {{ roleNames[item.position_role] }}</p>
            <p>
              单独授权 · {{ item.roles.map((code) => roleNames[code]).join('、') || '暂未分配' }}
            </p>
          </div>
          <el-button v-if="auth.can('accounts.manage')" @click="edit(item)">配置角色</el-button>
        </article>
        <PageNav
          :page="data.accounts.page"
          :total="data.accounts.total"
          :size="data.accounts.page_size"
          @change="search"
      /></template>
      <template v-else
        ><article v-for="role in data?.roles" :key="role.code">
          <div>
            <h2>{{ role.name }}</h2>
            <p v-for="o in role.options.filter((o) => o.enabled)" :key="o.code">
              {{ o.name }} · {{ scopeNames[o.scope] }}
            </p>
          </div>
          <el-button
            v-if="role.code !== 'admin' && auth.can('permissions.manage')"
            @click="edit(role)"
            >调整权限</el-button
          >
        </article></template
      >
    </RequestState>
    <AppDialog v-model="open" :title="title || '授权'" :busy="busy"
      ><form v-if="target" class="management" @submit.prevent="save">
        <template v-if="'roles' in target"
          ><label v-for="r in data?.roles" :key="r.code" class="choice"
            ><input type="checkbox" v-model="selected" :value="r.code" />{{ r.name }}</label
          ></template
        >
        <template v-else
          ><label v-for="o in target.options" :key="o.code" class="choice"
            ><input type="checkbox" v-model="selected" :value="o.code" />{{ o.name }} ·
            {{ scopeNames[o.scope] }}</label
          ></template
        >
        <label
          >操作原因<select required v-model="reason">
            <option value="" disabled>请选择</option>
            <option v-for="r in ['岗位调整', '临时支援', '授权回收', '制度调整']" :key="r">
              {{ r }}
            </option>
          </select></label
        >
        <p v-if="failure" role="alert">{{ failure }}</p>
        <el-button
          v-if="auth.can(route.meta.capability)"
          native-type="submit"
          type="primary"
          :loading="busy"
          >保存授权</el-button
        >
      </form></AppDialog
    >
  </section>
</template>
