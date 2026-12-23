<script setup lang="ts">
import { ref, computed } from 'vue'
import { kinds, type Kind, type Organization, type Unit, save } from '../api/people'
import { useAuth } from '../api/auth'
import AppDialog from '../components/AppDialog.vue'
import UnitNamePicker from '../components/UnitNamePicker.vue'
import { useSubmit } from '../components/useRequest'
const props = defineProps<{ org: Organization; roles: Record<string, string> }>()
const emit = defineEmits<{ saved: [] }>()
const auth = useAuth()
const { busy, submit, error, clear, fields } = useSubmit(true)
const open = ref(false),
  kind = ref<Kind>('companies'),
  target = ref<Unit>(),
  name = ref(''),
  branch = ref<number | null>(null),
  role = ref('employee')
const taken = computed(() => {
  if (kind.value !== 'positions' && kind.value !== 'departments') return []
  return props.org[kind.value]
    .filter(
      (item) =>
        item.id !== target.value?.id &&
        (kind.value === 'positions' || item.branch_id === branch.value),
    )
    .map((item) => item.name)
})
const duplicate = computed(() => taken.value.includes(name.value))
const groups = computed(() =>
  [null, ...props.org.branches].map((unit) => ({
    unit,
    children: props.org.departments.filter((d) => d.branch_id === (unit?.id ?? null)),
  })),
)
function edit(key: Kind, item?: Unit) {
  clear()
  kind.value = key
  target.value = item
  name.value = item?.name ?? ''
  branch.value = item?.branch_id ?? null
  role.value = 'employee'
  open.value = true
}
async function persist() {
  if (!name.value || duplicate.value) return
  const item = target.value
  const path = '/organization/' + kind.value
  const data = item
    ? { name: name.value, revision: item.revision, reason: '制度调整' }
    : {
        name: name.value,
        branch_id: kind.value === 'departments' ? branch.value : null,
        role: kind.value === 'positions' ? role.value : null,
      }
  if (
    await submit(() =>
      save(item ? path + '/' + item.id : path, data, auth.user!.csrf_token, !!item),
    )
  ) {
    open.value = false
    emit('saved')
  }
}
</script>
<template>
  <aside class="panel management">
    <h2>组织架构</h2>
    <template v-if="org.companies[0]">
      <button class="node root" @click="edit('companies', org.companies[0])">
        {{ org.companies[0].name }}
      </button>
      <div v-for="group in groups" :key="group.unit?.id ?? 0" class="tree">
        <button v-if="group.unit" class="node" @click="edit('branches', group.unit)">
          {{ group.unit.name }}</button><strong v-else>总部</strong>
        <button
          v-for="d in group.children"
          :key="d.id"
          class="node child"
          @click="edit('departments', d)"
        >
          {{ d.name }}
        </button>
      </div>
      <div class="row">
        <el-button @click="edit('branches')">新增分支</el-button
        ><el-button @click="edit('departments')">新增部门</el-button>
      </div>
      <h2>岗位与角色</h2>
      <button v-for="p in org.positions" :key="p.id" class="node" @click="edit('positions', p)">
        {{ p.name }} · {{ roles[p.role!] }}
      </button>
      <el-button @click="edit('positions')">新增岗位</el-button>
      <small>点击名称可修改。调岗时自动切换岗位角色。</small>
    </template>
    <el-button v-else type="primary" @click="edit('companies')">新增公司</el-button>
    <AppDialog v-model="open" :busy="busy" :title="(target ? '重命名' : '新增') + kinds[kind]">
      <form class="management" @submit.prevent="persist">
        <label v-if="!target && kind === 'departments'"
          >所属机构<select v-model="branch">
            <option :value="null">总部</option>
            <option v-for="b in org.branches" :key="b.id" :value="b.id">{{ b.name }}</option>
          </select></label
        >
        <UnitNamePicker
          v-if="open && (kind === 'positions' || kind === 'departments')"
          v-model="name"
          :kind="kind"
          :taken="taken"
        />
        <label v-else-if="open">名称<input v-model.trim="name" maxlength="80" required /></label>
        <p v-if="duplicate" role="alert">
          {{ kind === 'departments' ? '该机构已有同名部门' : '已有同名岗位' }}，请选择其他名称。
        </p>
        <label v-if="!target && kind === 'positions'"
          >岗位角色<select v-model="role">
            <option v-for="(label, key) in roles" :key="key" :value="key">{{ label }}</option>
          </select></label
        >
        <p v-if="error" role="alert">{{ Object.values(fields)[0] || error }}</p>
        <small v-if="kind === 'positions'"
          >权限由岗位角色决定。{{
            target ? '当前角色为' + roles[target.role!] : '请选择与职责相符的角色'
          }}。</small
        >
        <el-button
          native-type="submit"
          type="primary"
          :disabled="!name || duplicate"
          :loading="busy"
          >保存</el-button
        >
      </form></AppDialog
    >
  </aside>
</template>
<style scoped>
.tree {
  border-left: 2px solid var(--line);
  padding-left: 14px;
}
.node {
  background: none;
  text-align: left;
  border: 0;
  padding: 6px 0;
  display: block;
  color: var(--primary);
  overflow-wrap: anywhere;
}
.node:hover {
  text-decoration: underline;
}
.root {
  font-weight: 700;
}
.child {
  padding-left: 18px;
  color: var(--muted);
}
</style>
