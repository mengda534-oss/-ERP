<script setup lang="ts">
import { computed, ref } from 'vue'
import { matches, type Candidate } from '../api/projects'
const props = defineProps<{
  people: Candidate[]
  mode: 'create' | 'team' | 'transfer'
  previous?: number
}>()
const lead = defineModel<number>('lead', { required: true })
const members = defineModel<number[]>('members', { required: true })
const keyword = ref(''),
  manager = ref('')
const leads = computed(() =>
  props.people.filter(
    (p) => p.lead && p.id !== props.previous && (p.id === lead.value || matches(p, manager.value)),
  ),
)
const options = computed(() =>
  props.people.filter(
    (p) =>
      p.member &&
      p.id !== lead.value &&
      (members.value.includes(p.id) || matches(p, keyword.value)),
  ),
)
</script>
<template>
  <template v-if="mode !== 'team'">
    <label v-if="people.filter((p) => p.lead).length > 5"
      >查找经理<input v-model="manager" type="search" placeholder="姓名或工号"
    /></label>
    <label
      >项目经理<select
        v-model="lead"
        required
        @change="members = members.filter((id) => id !== lead)"
      >
        <option disabled :value="0">请选择经理</option>
        <option v-for="p in leads" :key="p.id" :value="p.id">{{ p.name }} · {{ p.number }}</option>
      </select></label
    >
    <small v-if="!leads.length">暂无符合条件的经理，请核对人员范围、账号及项目权限。</small>
  </template>
  <template v-if="mode !== 'transfer'">
    <label
      >项目成员（已选 {{ members.length }} 人）<input
        v-model="keyword"
        type="search"
        placeholder="跨部门搜索姓名或工号"
    /></label>
    <div class="options">
      <label v-for="p in options" :key="p.id" class="choice"
        ><input v-model="members" type="checkbox" :value="p.id" />{{ p.name }} ·
        {{ p.number }}</label
      ><small v-if="!options.length">暂无匹配成员，需启用账号并具备参与项目查看权限。</small>
    </div>
  </template>
</template>
<style scoped>
.options {
  max-height: 180px;
  overflow: auto;
}
.choice {
  min-height: 44px;
}
</style>
