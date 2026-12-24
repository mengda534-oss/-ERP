<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuth } from '../api/auth'
import { save } from '../api/people'
import { readPage } from '../api/access'
import { read, kinds, type Project, type Summary, type Template } from '../api/projects'
import { useRequest, useSubmit } from '../components/useRequest'
import PageNav from '../components/PageNav.vue'
import RequestState from '../components/RequestState.vue'
import ProjectForm from './ProjectForm.vue'
import ProjectDetail from './ProjectDetail.vue'
import './management.css'
const auth = useAuth(),
  route = useRoute(),
  router = useRouter()
const q = ref(''),
  kind = ref(''),
  status = ref(''),
  sort = ref('number'),
  notice = ref(''),
  name = ref(''),
  stages = ref('')
const canCreate = computed(
  () => auth.can('project.read') && auth.can('project.edit') && auth.can('customers.manage'),
)
const creating = computed(() => route.query.contract !== undefined && canCreate.value)
const { load, data, error, loading } = useRequest<Awaited<ReturnType<typeof workspace>>>()
const { submit, busy, error: failure } = useSubmit(true)
async function workspace(page: number) {
  if (route.query.id) return { item: await read<Project>('/projects/' + Number(route.query.id)) }
  if (route.query.templates || !auth.can('project.read'))
    return { templates: await read<Template[]>('/stage-templates') }
  return {
    list: await readPage<Summary>('/projects', {
      page,
      q: q.value,
      kind: kind.value,
      status: status.value,
      sort: sort.value,
    }),
  }
}
function searchProjects() {
  notice.value = ''
  void reload()
}
function reload(page = 1) {
  return load(() => workspace(page))
}
watch(
  [() => route.fullPath, () => auth.user?.id, () => auth.user?.capabilities.join()],
  () => {
    if (auth.user && !creating.value) void reload()
  },
  { immediate: true },
)
function go(query: Record<string, number> = {}, message = '') {
  notice.value = message
  void router.push({ path: '/projects', query })
}
function saved(transfer: boolean) {
  if (transfer) go({}, '项目交接成功，项目权限已更新。')
  else {
    notice.value = '已保存变更'
    void reload()
  }
}
async function addTemplate() {
  if (
    await submit(() =>
      save(
        '/stage-templates',
        { name: name.value, stages: stages.value.split(/[、,，]/).map((s) => s.trim()) },
        auth.user!.csrf_token,
      ),
    )
  ) {
    name.value = stages.value = ''
    notice.value = '模板已保存，供新项目选用'
    void reload()
  }
}
</script>
<template>
  <section class="management">
    <div class="row">
      <el-button
        v-if="auth.can('project.read') && (creating || route.query.id || route.query.templates)"
        @click="go()"
        >返回项目列表</el-button
      >
      <template v-else
        ><el-button v-if="canCreate" type="primary" @click="go({ contract: 0 })">项目立项</el-button
        ><el-button
          v-if="auth.can('accounts.manage') && auth.can('project.read')"
          @click="go({ templates: 1 })"
          >阶段模板</el-button
        ></template
      >
    </div>
    <p v-if="notice" class="success" role="status">{{ notice }}</p>
    <ProjectForm
      v-if="creating"
      :key="route.fullPath"
      :contract="Number(route.query.contract)"
      @choose="(id) => go({ contract: id })"
      @saved="(id, number, own) => go(own ? { id } : {}, '立项成功 · ' + number + ' · 待编预算')"
    />
    <template v-else>
      <form
        v-if="auth.can('project.read') && !route.query.id && !route.query.templates"
        class="row filters"
        @submit.prevent="searchProjects"
      >
        <label
          >搜索项目<input
            v-model.trim="q"
            type="search"
            maxlength="80"
            placeholder="编号、名称、客户、合同或经理"
        /></label>
        <label
          >项目类型<input
            v-model.trim="kind"
            list="kinds"
            placeholder="全部类型"
            maxlength="80" /><datalist id="kinds">
            <option v-for="k in kinds" :key="k" :value="k" /></datalist
        ></label>
        <label
          >状态<select v-model="status">
            <option value="">全部状态</option>
            <option>待编预算</option>
            <option>执行中</option>
          </select></label
        >
        <label
          >排序<select v-model="sort">
            <option value="number">编号升序</option>
            <option value="start">开始日期</option>
            <option value="newest">最新立项</option>
          </select></label
        >
        <el-button native-type="submit">查询</el-button>
      </form>
      <RequestState :loading="loading" :error="error" :empty="false" @retry="reload()">
        <ProjectDetail v-if="data?.item" :item="data.item" @saved="saved" />
        <section v-if="data?.list" class="panel management">
          <h2>项目列表（{{ data.list.total }}）</h2>
          <p v-if="!data.list.total">
            暂无符合条件的项目{{ canCreate ? '，可选择已签合同立项。' : '。' }}
          </p>
          <article v-for="p in data.list.items" :key="p.id">
            <div>
              <strong>{{ p.number }} · {{ p.name }}</strong>
              <p>{{ p.customer }} · {{ p.contract_number }} · {{ p.kind }}</p>
              <p>{{ p.starts_on }} 至 {{ p.ends_on }} · {{ p.lead }}</p>
            </div>
            <div class="management">
              <strong class="success">{{ p.status }}</strong><el-button @click="go({ id: p.id })"
                >项目概览</el-button
              >
            </div>
          </article>
          <PageNav
            v-if="data.list.total > data.list.page_size"
            :page="data.list.page"
            :size="data.list.page_size"
            :total="data.list.total"
            @change="reload"
          />
        </section>
        <section v-if="data?.templates" class="panel management">
          <h2>阶段模板</h2>
          <form v-if="auth.can('accounts.manage')" class="row" @submit.prevent="addTemplate">
            <label>模板名称<input v-model.trim="name" required maxlength="80" /></label
            ><label
              >阶段名称（用顿号分隔）<input
                v-model.trim="stages"
                required
                placeholder="需求、实施、验收" /></label
            ><el-button native-type="submit" :disabled="busy">新增模板</el-button>
          </form>
          <p v-if="failure" role="alert">{{ failure }}</p>
          <article v-for="t in data.templates" :key="t.id">
            <strong>{{ t.name }}</strong><span>{{ t.stages.join(' → ') }}</span>
          </article>
        </section>
      </RequestState></template
    >
  </section>
</template>
<style scoped>
.filters label:first-child {
  flex: 1;
  min-width: min(100%, 240px);
}
.filters label:nth-child(2) {
  max-width: 150px;
}
article > div:last-child {
  flex-shrink: 0;
}
@media (max-width: 600px) {
  form.row.filters {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .filters label:first-child {
    grid-column: span 2;
  }
}
</style>
