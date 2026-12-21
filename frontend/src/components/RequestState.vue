<script setup lang="ts">
defineProps<{ loading: boolean; error: string; empty: boolean }>()
defineEmits<{ retry: [] }>()
</script>
<template>
  <p v-if="loading" role="status">正在加载…</p>
  <div v-else-if="error" class="row" role="alert">
    {{ error }}<el-button @click="$emit('retry')">重试</el-button>
  </div>
  <p v-else-if="empty" role="status">暂无数据</p>
  <slot v-else />
</template>
<style scoped>
p,
div {
  padding: 32px 0;
  text-align: center;
  justify-content: center;
}
</style>
