<script setup lang="ts">
import { computed, ref } from 'vue'

const props = defineProps<{ kind: 'departments' | 'positions'; taken: string[] }>()
const name = defineModel<string>({ required: true })
const options = {
  departments: [
    '总经理办公室',
    '行政部',
    '人力资源部',
    '财务部',
    '市场部',
    '销售部',
    '商务部',
    '采购部',
    '产品部',
    '研发部',
    '技术部',
    '测试部',
    '项目管理部',
    '实施部',
    '工程部',
    '运维部',
    '客户服务部',
    '综合管理部',
  ],
  positions: [
    '总经理',
    '部门经理',
    '项目经理',
    '项目主管',
    '产品经理',
    '需求分析师',
    '架构师',
    '软件工程师',
    '前端工程师',
    '后端工程师',
    '测试工程师',
    '实施工程师',
    '运维工程师',
    '技术支持',
    'UI 设计师',
    '销售经理',
    '销售专员',
    '商务专员',
    '采购专员',
    '财务经理',
    '会计',
    '出纳',
    '人事专员',
    '行政专员',
    '实习生',
  ],
}
const presets = computed(() => options[props.kind])
const title = computed(() => (props.kind === 'departments' ? '部门' : '岗位'))
const custom = ref(!!name.value && !presets.value.includes(name.value))
const typed = ref(custom.value ? name.value : '')
const selected = ref(custom.value ? '' : name.value)
function switchMode(next: boolean) {
  if (custom.value === next) return
  if (custom.value) typed.value = name.value
  else selected.value = name.value
  custom.value = next
  name.value = next ? typed.value : selected.value
}
</script>
<template>
  <div class="management">
    <div class="modes" role="group" :aria-label="title + '名称来源'">
      <button type="button" :aria-pressed="!custom" @click="switchMode(false)">
        常用{{ title }}
      </button>
      <button type="button" :aria-pressed="custom" @click="switchMode(true)">自定义</button>
    </div>
    <label v-if="custom"
      >{{ title }}名称<input v-model.trim="name" maxlength="80" required
    /></label>
    <div v-else class="choices" role="group" :aria-label="'选择' + title">
      <button
        v-for="option in presets"
        :key="option"
        type="button"
        :disabled="taken.includes(option)"
        :aria-pressed="name === option"
        @click="name = option"
      >
        {{ option }}<small v-if="taken.includes(option)">已添加</small>
      </button>
    </div>
  </div>
</template>
<style scoped>
.modes,
.choices {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
}
.modes {
  background: #eef4f3;
  border-radius: 10px;
  padding: 4px;
}
button {
  min-height: var(--control);
  border: 1px solid var(--line);
  border-radius: 8px;
  background: white;
  padding: 6px 4px;
  font-size: 14px;
}
.modes button {
  background: transparent;
  border-color: transparent;
  font-weight: 600;
}
button:enabled:hover {
  border-color: var(--primary);
}
button[aria-pressed='true'] {
  background: var(--primary);
  color: white;
}
button:disabled {
  color: var(--muted);
  background: #f4f7f7;
}
button small {
  display: block;
  font-size: 12px;
  margin: 0;
}
.choices {
  max-height: 36vh;
  overflow: auto;
  padding: 5px;
  grid-template-columns: repeat(auto-fit, minmax(110px, 1fr));
}
</style>
