<script setup lang="ts">
import { computed, ref, watch, nextTick } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Plus } from '@element-plus/icons-vue'
import FilterBar from '../components/FilterBar.vue'
import PageNav from '../components/PageNav.vue'
import RequestState from '../components/RequestState.vue'
import AppDialog from '../components/AppDialog.vue'
import { useRequest, useSubmit } from '../components/useRequest'
import { createExamples, statuses, type Example } from '../api/examples'
import type { Page } from '../api/client'
const route = useRoute()
const router = useRouter()
const examples = createExamples()
const { load, data, loading, error } = useRequest<Page<Example>>()
const keyword = computed(() => (typeof route.query.q === 'string' ? route.query.q.trim() : ''))
const status = computed(() => statuses.find((value) => value === route.query.status) ?? '')
function read(fail = false) {
  const raw = route.query.page
  const page =
    typeof raw === 'string' && Number.isSafeInteger(Number(raw)) && Number(raw) > 0
      ? Number(raw)
      : 1
  return load(() => examples.list(keyword.value, status.value, page, fail))
}
watch(
  () => route.query,
  () => read(),
  { immediate: true },
)
watch(data, (result) => {
  if (
    result &&
    route.name === 'examples' &&
    route.query.page !== undefined &&
    route.query.page !== String(result.page)
  )
    router.replace({ query: { ...route.query, page: result.page } })
})
function search(q: string, filter: string) {
  const query = { q: q || undefined, status: filter || undefined }
  if (router.resolve({ query }).fullPath === route.fullPath) read()
  else router.push({ query })
}
const selected = ref<Example>()
const open = ref(false)
const name = ref('')
const input = ref<HTMLInputElement>()
const notice = ref('')
const { busy, submit, fields, error: saveError, clear } = useSubmit()
function show(item?: Example) {
  selected.value = item
  name.value = ''
  clear()
  notice.value = ''
  open.value = true
}
async function save() {
  if (busy.value) return
  clear()
  const value = name.value.trim()
  if (!value) fields.value.name = '请输入名称。'
  else if (await submit(() => examples.add(value))) {
    open.value = false
    notice.value = '已添加示例'
    if (route.name === 'examples') search('', '')
    return
  }
  await nextTick()
  input.value?.focus()
}
</script>
<template>
  <section class="panel">
    <div class="row">
      <h2>虚拟数据</h2>
      <el-button :icon="Plus" type="primary" @click="show()">新增示例</el-button>
    </div>
    <p class="hint">仅在当前页面演示，刷新或离开后重置。</p>
    <FilterBar :keyword="keyword" :status="status" :options="statuses" @search="search" />
    <p v-if="notice" role="status" class="success">{{ notice }}</p>
    <RequestState :loading="loading" :error="error" :empty="!data?.items.length" @retry="read()">
      <template v-if="data"
        ><div class="scroll" role="region" aria-label="示例列表" tabindex="0">
          <table>
            <thead>
              <tr>
                <th>名称</th>
                <th>状态</th>
                <th>编号</th>
                <th>操作</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="item in data.items" :key="item.id">
                <td>{{ item.name }}</td>
                <td>
                  <span :class="{ success: item.status === statuses[0] }">{{ item.status }}</span>
                </td>
                <td>{{ item.id }}</td>
                <td>
                  <el-button
                    link
                    type="primary"
                    :aria-label="'详情 ' + item.name"
                    @click="show(item)"
                    >详情</el-button
                  >
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <PageNav
          :page="data.page"
          :total="data.total"
          :size="data.page_size"
          @change="router.push({ query: { ...route.query, page: $event } })" /></template
    ></RequestState>
    <el-button :disabled="loading" @click="read(true)">模拟读取失败</el-button>
    <AppDialog v-model="open" :busy="busy" :title="selected ? '示例详情' : '新增示例'">
      <template v-if="selected"
        ><h2>{{ selected.name }}</h2>
        <p>编号 {{ selected.id }} · {{ selected.status }}</p></template
      >
      <form v-else novalidate @submit.prevent="save">
        <label for="name">名称（必填）</label
        ><input
          autofocus
          id="name"
          ref="input"
          v-model="name"
          required
          maxlength="80"
          :readonly="busy"
          :aria-invalid="!!fields.name"
          :aria-describedby="fields.name ? 'name-error' : undefined"
          @input="clear"
        />
        <p v-if="fields.name" role="alert" id="name-error">{{ fields.name }}</p>
        <p role="alert" v-if="saveError">{{ saveError }}</p>
        <div class="row">
          <el-button :disabled="busy" @click="open = false">取消</el-button
          ><el-button native-type="submit" :loading="busy" type="primary">保存</el-button>
        </div>
      </form></AppDialog
    >
  </section>
</template>
<style scoped>
.panel {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--gap);
}
.panel > .row {
  justify-content: space-between;
}
.panel > .el-button {
  justify-self: start;
}
.hint {
  color: var(--muted);
  font-size: 14px;
}
form .row {
  justify-content: end;
  margin-top: var(--gap);
}
input {
  margin: 6px 0;
}
h2 {
  overflow-wrap: anywhere;
}
.scroll {
  overflow: auto;
}
table {
  width: 100%;
  border-spacing: 0;
  text-align: left;
  table-layout: fixed;
}
th,
td {
  padding: 8px 12px;
  border-bottom: 1px solid var(--line);
  overflow-wrap: anywhere;
}
th {
  background: #f1f6f6;
  color: var(--muted);
  font-size: 14px;
}
th:not(:first-child) {
  width: 16%;
}
td:last-child .el-button {
  min-height: var(--control);
  min-width: 44px;
}
@media (max-width: 600px) {
  th,
  td {
    padding: 6px;
    font-size: 14px;
  }
  th:nth-child(3),
  td:nth-child(3) {
    display: none;
  }
  th:nth-child(2) {
    width: 68px;
  }
  th:last-child {
    width: 58px;
  }
}
</style>
