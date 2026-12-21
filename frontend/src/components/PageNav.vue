<script setup lang="ts">
import { computed } from 'vue'
const props = defineProps<{ page: number; total: number; size: number }>()
const emit = defineEmits<{ change: [page: number] }>()
const pages = computed(() => Math.ceil(props.total / props.size))
</script>
<template>
  <nav aria-label="分页" class="row">
    <span>共 {{ total }} 条</span
    ><el-button :disabled="page <= 1" @click="emit('change', page - 1)">上一页</el-button
    ><span aria-live="polite">{{ page }} / {{ pages }}</span
    ><el-button :disabled="page >= pages" @click="emit('change', page + 1)">下一页</el-button>
  </nav>
</template>
<style scoped>
nav {
  justify-content: flex-end;
  font-size: 14px;
  gap: 8px;
}
nav span:first-child {
  margin-right: auto;
}
nav .el-button {
  padding: 0 10px;
}
</style>
