<script setup lang="ts">
import { ref, watch } from 'vue'
import { Search } from '@element-plus/icons-vue'
const props = defineProps<{ keyword: string; status: string; options: string[] }>()
const emit = defineEmits<{ search: [keyword: string, status: string] }>()
const text = ref('')
const choice = ref('')
function reset() {
  text.value = ''
  choice.value = ''
  emit('search', '', '')
}
watch(
  () => [props.keyword, props.status],
  () => {
    text.value = props.keyword
    choice.value = props.status
  },
  { immediate: true },
)
</script>
<template>
  <form class="row" role="search" @submit.prevent="emit('search', text.trim(), choice)">
    <label>关键词<input type="search" v-model="text" placeholder="输入名称" /></label
    ><label
      >状态<select v-model="choice">
        <option value="">全部状态</option>
        <option v-for="option in options" :key="option">{{ option }}</option>
      </select></label
    >
    <div class="row">
      <el-button native-type="submit" type="primary" :icon="Search">查询</el-button
      ><el-button @click="reset">重置</el-button>
    </div>
  </form>
</template>
<style scoped>
form {
  align-items: end;
}
label {
  flex: 1 1 160px;
  min-width: 0;
}
label:first-child {
  flex: 2 1 240px;
}
</style>
