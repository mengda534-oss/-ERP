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
  <main>
    <header>伍德智营 <span>ERP</span></header>
    <h1>服务状态</h1>
    <section aria-label="后端健康检查">
      <div>
        <strong>后端 API</strong>
        <code>GET /api/v1/health</code>
      </div>
      <p role="status" :class="{ online: health, offline: error }">
        <template v-if="health">运行正常 · {{ health.status }}</template>
        <template v-else-if="error">连接失败</template>
        <template v-else>正在检查…</template>
      </p>
      <el-button :loading="loading" @click="checkHealth">
        {{ error ? '重试' : '重新检查' }}
      </el-button>
      <p v-if="error" role="alert">{{ error }}</p>
    </section>
  </main>
</template>

<style scoped>
main {
  margin: 12vh auto;
  max-width: 640px;
  padding: 0 16px;
  font-family: Inter, 'Microsoft YaHei', sans-serif;
  color: #182f3c;
}
header {
  font-weight: 700;
  color: #126551;
}
header span {
  font-size: 13px;
  letter-spacing: 0.08em;
}
h1 {
  margin: 40px 0 20px;
  font-size: 28px;
}
section {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 20px;
  padding: 24px;
  border: 1px solid #dbe3e7;
  border-radius: 12px;
}
section div {
  flex: 1 1 200px;
}
code {
  display: block;
  margin-top: 6px;
  color: #516573;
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
  color: #087354;
}
.offline,
[role='alert'] {
  color: #b02f24;
}
[role='alert'] {
  flex-basis: 100%;
  overflow-wrap: anywhere;
}
</style>
