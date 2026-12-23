<script setup lang="ts">
import { ref } from 'vue'
const props = defineProps<{ label: string; limit: number; pattern?: string }>()
const number = defineModel<string>({ required: true })
const manual = ref(false)
const draft = ref('')
function toggle() {
  if (manual.value) number.value = draft.value
  else {
    draft.value = number.value
    number.value = ''
  }
}
</script>
<template>
  <label
    >{{ props.label }}生成方式<select v-model="manual" @change="toggle">
      <option :value="false">保存时自动编号</option>
      <option :value="true">使用已有{{ label }}</option>
    </select></label
  >
  <label v-if="manual"
    >{{ label }}<input v-model.trim="number" required :maxlength="limit" :pattern="pattern"
  /></label>
</template>
