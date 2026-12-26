<script setup lang="ts">
import { computed, ref } from 'vue'
import { useAuth } from '../api/auth'
import { save } from '../api/people'
import {
  read,
  kinds,
  type Candidate,
  type Project,
  type Stage,
  type Milestone,
} from '../api/projects'
import { useRequest, useSubmit } from '../components/useRequest'
import AppDialog from '../components/AppDialog.vue'
import ProjectTeam from './ProjectTeam.vue'
const props = defineProps<{ item: Project }>()
const emit = defineEmits<{ saved: [transfer: boolean] }>()
const auth = useAuth()
const titles = {
  base: '修改资料',
  team: '调整成员',
  transfer: '交接项目',
  stage: '阶段计划',
  milestone: '里程碑',
  threshold: '调整警戒线',
}
const mode = ref<keyof typeof titles>('base'),
  open = ref(false),
  reason = ref(''),
  lead = ref(0),
  members = ref<number[]>([]),
  keep = ref(false)
const name = ref(''),
  kind = ref(''),
  custom = ref(''),
  hours = ref(''),
  threshold = ref(''),
  start = ref(''),
  end = ref(''),
  owner = ref(0),
  done = ref(false),
  taskId = ref<number>(),
  stageId = ref(0)
const { load, data: people, error, loading } = useRequest<Candidate[]>()
const { busy, submit, clear, error: failure } = useSubmit(true)
const task = computed(() => mode.value === 'stage' || mode.value === 'milestone')
const team = computed(() => [
  { id: props.item.lead_id, name: props.item.lead },
  ...props.item.members,
])
const ownerSearch = ref('')
const visibleTeam = computed(() =>
  team.value.filter(
    (p) =>
      p.id === owner.value ||
      p.name.includes(ownerSearch.value) ||
      String(p.id) === ownerSearch.value,
  ),
)
const unavailable = computed(() =>
  props.item.members.filter((m) => !people.value?.some((p) => p.id === m.id && p.member)),
)
const retain = computed(() => people.value?.find((p) => p.id === props.item.lead_id)?.member)
function show(action: keyof typeof titles, entry?: Stage | Milestone, stage?: Stage) {
  const p = props.item
  clear()
  ownerSearch.value = ''
  mode.value = action
  reason.value = ''
  open.value = true
  lead.value = action === 'transfer' ? 0 : p.lead_id
  members.value = p.members.map((m) => m.id)
  keep.value = false
  if (action === 'team' || action === 'transfer')
    void load(() => read<Candidate[]>('/project-candidates'))
  name.value = entry?.name ?? (task.value ? '' : p.name)
  kind.value = kinds.includes(p.kind) ? p.kind : '自定义'
  custom.value = p.kind
  hours.value = p.hours
  threshold.value = p.threshold
  start.value = entry && 'starts_on' in entry ? entry.starts_on : p.starts_on
  end.value = entry
    ? 'due_on' in entry
      ? entry.due_on
      : entry.ends_on
    : (stage?.ends_on ?? p.ends_on)
  taskId.value = entry?.id
  stageId.value = stage?.id ?? 0
  owner.value = entry?.owner_id ?? stage?.owner_id ?? p.lead_id
  done.value = !p.can_edit
}
function body() {
  const base = { name: name.value, starts_on: start.value, ends_on: end.value }
  const work = { id: taskId.value, owner_id: owner.value, done: done.value }
  switch (mode.value) {
    case 'base':
      return {
        ...base,
        kind: kind.value === '自定义' ? custom.value : kind.value,
        hours: hours.value,
      }
    case 'threshold':
      return { threshold: threshold.value }
    case 'team':
      return { member_ids: members.value }
    case 'transfer':
      return { lead_id: lead.value, keep_previous: keep.value }
    case 'stage':
      return { stage: { ...base, ...work } }
    case 'milestone':
      return {
        milestone: { ...work, stage_id: stageId.value, name: name.value, due_on: end.value },
      }
  }
}
async function persist() {
  const transfer = mode.value === 'transfer'
  const ok = await submit(() =>
    save(
      '/projects/' + props.item.id + (transfer ? '/handover' : ''),
      { revision: props.item.revision, reason: reason.value, ...body() },
      auth.user!.csrf_token,
      !transfer,
    ),
  )
  if (ok) {
    open.value = false
    emit('saved', transfer)
  }
}
</script>
<template>
  <div class="management">
    <section class="panel management">
      <div class="row">
        <h2>{{ item.number }} · {{ item.name }}</h2>
        <strong class="success">{{ item.status }}</strong>
      </div>
      <div class="facts">
        <div>
          <small>客户与合同</small>
          <p>{{ item.customer }} · {{ item.contract_number }}</p>
          <p v-if="item.contract">
            第 {{ item.contract.revision }} 版 · {{ item.contract.currency }} 含税
            {{ item.contract.gross }} · 税额 {{ item.contract.tax }}
          </p>
          <small v-if="item.contract && item.contract.revision !== item.contract_revision"
            >立项依据第 {{ item.contract_revision }} 版，合同已修订</small
          >
        </div>
        <div>
          <small>{{ item.kind }} · 计划 {{ item.hours }} 小时</small>
          <p>{{ item.starts_on }} 至 {{ item.ends_on }}</p>
        </div>
        <div>
          <small>毛利警戒线</small>
          <p>{{ item.threshold }}%</p>
        </div>
      </div>
      <div>
        <strong>项目经理 · {{ item.lead }}</strong>
        <p>
          项目成员 ·
          {{ item.members.map((m) => m.name + '（' + m.number + '）').join('、') || '暂无' }}
        </p>
      </div>
      <div class="row">
        <el-button
          v-if="item.contract"
          @click="$router.push({ path: '/customers', query: { customer: item.customer_id } })"
          >查看客户合同</el-button
        >
        <el-button
          v-if="auth.can('margin.read')"
          type="primary"
          @click="$router.push({ name: 'project-budget', params: { id: item.id } })"
          >{{
            item.status === '待编预算' && auth.can('budget.edit') ? '预算编制' : '预算管理'
          }}</el-button
        >
        <el-button
          v-if="auth.can('margin.read')"
          @click="$router.push({ name: 'project-settlement', params: { id: item.id } })"
          >月度决算</el-button
        >
        <template v-if="item.can_edit"
          ><el-button @click="show('base')">修改资料</el-button
          ><el-button @click="show('team')">调整成员</el-button
          ><el-button @click="show('transfer')">交接项目</el-button></template
        >
        <el-button v-if="item.can_threshold" @click="show('threshold')">调整警戒线</el-button>
      </div>
    </section>
    <section class="panel management">
      <h2>
        阶段计划 · 已完成 {{ item.stages.filter((s) => s.done).length }} / {{ item.stages.length }}
      </h2>
      <div v-for="stage in item.stages" :key="stage.id">
        <article>
          <div>
            <strong>{{ stage.name }}</strong> · {{ stage.owner }}
            <span v-if="stage.done" class="success">已完成</span>
            <p>{{ stage.starts_on }} 至 {{ stage.ends_on }}</p>
          </div>
          <div v-if="!stage.done" class="row">
            <el-button
              v-if="item.can_edit || stage.owner_id === item.employee_id"
              @click="show('stage', stage)"
              >{{ item.can_edit ? '编辑阶段' : '完成阶段' }}</el-button><el-button
              v-if="item.can_edit"
              @click="show('milestone', undefined, stage)"
              >新增里程碑</el-button
            >
          </div>
        </article>
        <div
          v-for="m in item.milestones.filter((m) => m.stage_id === stage.id)"
          :key="m.id"
          class="row point"
        >
          <span>里程碑 · {{ m.name }} · {{ m.owner }} · {{ m.due_on }}</span
          ><span v-if="m.done" class="success">已完成</span
          ><el-button
            v-else-if="item.can_edit || m.owner_id === item.employee_id"
            @click="show('milestone', m, stage)"
            >{{ item.can_edit ? '编辑里程碑' : '完成里程碑' }}</el-button
          >
        </div>
      </div>
    </section>
    <section class="panel management">
      <h2>变更记录</h2>
      <details v-for="entry in item.history" :key="entry.revision">
        <summary>
          第 {{ entry.revision }} 版 · {{ entry.reason }} · 账号 #{{ entry.actor_id }} ·
          {{ new Date(entry.created_at).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai' }) }}
        </summary>
        <p v-if="entry.transferred !== null">
          {{
            entry.keep_previous ? '原经理留任成员' : '转交未完成事项 ' + entry.transferred + ' 项'
          }}
        </p>
        <p>
          {{ entry.snapshot.name }} · {{ entry.snapshot.kind }} · {{ entry.snapshot.starts_on }} 至
          {{ entry.snapshot.ends_on }} · {{ entry.snapshot.hours }} 小时 · 警戒线
          {{ entry.snapshot.threshold }}%
        </p>
        <p>
          经理 {{ entry.snapshot.lead }} #{{ entry.snapshot.lead_id }} · 成员
          {{ entry.snapshot.members.map((m) => m.name + ' #' + m.id).join('、') || '暂无' }}
        </p>
        <p
          v-for="s in [...entry.snapshot.stages, ...entry.snapshot.milestones]"
          :key="('due_on' in s ? 'm' : 's') + s.id"
        >
          {{ s.name }} · {{ s.owner }} #{{ s.owner_id }} ·
          {{ 'due_on' in s ? s.due_on : s.starts_on + ' 至 ' + s.ends_on }} ·
          {{ s.done ? '已完成' : '未完成' }}
        </p>
      </details>
    </section>
    <AppDialog v-model="open" :title="titles[mode]" :busy="busy"
      ><form class="management" @submit.prevent="persist">
        <template v-if="mode === 'team' || mode === 'transfer'">
          <p v-if="loading">正在加载候选人…</p>
          <p v-else-if="error" role="alert">{{ error }}</p>
          <ProjectTeam
            v-else-if="people"
            v-model:lead="lead"
            v-model:members="members"
            :people="people"
            :mode="mode"
            :previous="item.lead_id"
          />
          <template v-if="mode === 'team' && people && unavailable.length"
            ><small>以下成员资格已变化，请先移交未完成事项并取消勾选。</small
            ><label v-for="p in unavailable" :key="p.id" class="choice"
              ><input v-model="members" type="checkbox" :value="p.id" />{{ p.name }} ·
              {{ p.number }}</label
            ></template
          >
          <template v-if="mode === 'transfer'"
            ><label
              >交接方式<select v-model="keep">
                <option :value="false">转交原经理未完成事项</option>
                <option v-if="retain" :value="true">原经理留任成员并保留事项</option>
              </select></label
            ><small>已完成事项保留原负责人</small></template
          >
        </template>
        <label v-if="mode === 'threshold'"
          >毛利警戒线（%）<input
            v-model="threshold"
            type="number"
            step="0.01"
            min="0"
            max="100"
            required
        /></label>
        <template v-if="mode === 'base' || task">
          <label
            >{{ mode === 'base' ? '项目' : titles[mode] }}名称<input
              v-model.trim="name"
              :disabled="!item.can_edit"
              maxlength="80"
              required
          /></label>
          <template v-if="mode === 'base'"
            ><label
              >项目类型<select v-model="kind">
                <option v-for="k in [...kinds, '自定义']" :key="k">{{ k }}</option>
              </select></label
            ><label v-if="kind === '自定义'"
              >自定义类型<input v-model.trim="custom" required maxlength="80" /></label
            ><label
              >计划工时（小时）<input
                v-model="hours"
                type="number"
                required
                min="0.01"
                max="99999999.99"
                step="0.01" /></label
          ></template>
          <label v-if="mode !== 'milestone'"
            >开始日期<input
              v-model="start"
              type="date"
              required
              :disabled="!item.can_edit" /></label
          ><label
            >{{ mode === 'milestone' ? '计划日期' : '结束日期'
            }}<input v-model="end" type="date" required :disabled="!item.can_edit" :min="start"
          /></label>
          <template v-if="task"
            ><label v-if="item.can_edit && team.length > 5"
              >搜索负责人<input
                v-model.trim="ownerSearch"
                type="search"
                placeholder="姓名或员工 ID" /></label
            ><label
              >事项负责人<select v-model="owner" :disabled="!item.can_edit">
                <option v-for="p in visibleTeam" :key="p.id" :value="p.id">
                  {{ p.name }} #{{ p.id }}
                </option>
              </select></label
            ><label class="choice"
              ><input
                v-model="done"
                :disabled="!item.can_edit"
                type="checkbox"
              />标记已完成并锁定责任人</label
            ></template
          >
        </template>
        <label>变更原因<input v-model.trim="reason" maxlength="80" list="reasons" required /></label
        ><datalist id="reasons">
          <option
            v-for="r in ['计划调整', '交付完成', '人员调整', '岗位交接', '经营目标调整']"
            :key="r"
            :value="r"
          />
        </datalist>
        <p v-if="failure" role="alert">{{ failure }}</p>
        <el-button
          native-type="submit"
          type="primary"
          :disabled="busy || loading || !!(error && ['team', 'transfer'].includes(mode)) || !lead"
          >保存{{ titles[mode] }}</el-button
        >
      </form></AppDialog
    >
  </div>
</template>
<style scoped>
.facts {
  display: grid;
  gap: var(--gap);
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 240px), 1fr));
}
.point {
  padding: 12px 0 0 16px;
  justify-content: space-between;
}
summary {
  cursor: pointer;
}
details p {
  margin-top: 6px;
  color: var(--muted);
}
article {
  flex-wrap: wrap;
}
</style>
