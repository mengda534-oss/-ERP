<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { errorMessage } from '../api/client'
import { getHealth, type Health } from '../api/health'

const health = ref<Health>()
const error = ref('')
const loading = ref(false)

async function checkHealth() {
  loading.value = true
  error.value = ''
  health.value = undefined
  try {
    health.value = await getHealth()
  } catch (cause) {
    error.value = errorMessage(cause)
  } finally {
    loading.value = false
  }
}

onMounted(checkHealth)
</script>

<template>
  <section class="panel row" aria-label="后端健康检查">
    <div>
      <strong>后端 API</strong>
      <code>GET /api/v1/health</code>
    </div>
    <p role="status" :class="{ online: health, offline: error }">
      <template v-if="health">运行正常 · {{ health.status }}</template>
      <template v-else-if="error">连接失败</template>
      <template v-else>正在检查…</template>
    </p>
    <el-button type="primary" :loading="loading" @click="checkHealth">
      {{ error ? '重试' : '重新检查' }}
    </el-button>
    <p v-if="error" role="alert">{{ error }}</p>
  </section>
</template>

<style scoped>
section div {
  flex: 1 1 200px;
}
code {
  display: block;
  margin-top: 6px;
  color: var(--muted);
}
p {
  margin: 0;
  font-size: 14px;
}
[role='status']::before {
  content: '';
  display: inline-block;
  width: 8px;
  height: 8px;
  margin-right: 8px;
  border-radius: 50%;
  background: currentColor;
}
.online {
  color: var(--success);
}
.offline,
[role='alert'] {
  color: var(--danger);
}
[role='alert'] {
  flex-basis: 100%;
  overflow-wrap: anywhere;
}
</style>
