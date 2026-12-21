<script setup lang="ts">
import { watch, onUnmounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuth } from './api/auth'
import { client } from './api/client'
import axios from 'axios'
import { ElConfigProvider } from 'element-plus'
import AppLayout from './layouts/AppLayout.vue'
import './theme.css'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
const route = useRoute()
const router = useRouter()
const auth = useAuth()
watch(
  () => auth.user?.expires_at,
  (expires, _, cleanup) => {
    if (!expires) return
    const timer = globalThis.setTimeout(
      refresh,
      Math.max(0, Date.parse(expires) - Date.now()) + 250,
    )
    cleanup(() => globalThis.clearTimeout(timer))
  },
  { immediate: true },
)
async function refresh() {
  if (!route.name || auth.busy) return
  await auth.restore()
  if (!auth.user && route.meta.protected)
    await router.replace({ path: '/login', query: { next: route.fullPath } })
  else if (auth.user?.must_change_password && route.meta.protected && route.name !== 'password')
    await router.replace('/change-password')
  else if (route.meta.capability && !auth.can(route.meta.capability))
    await router.replace('/forbidden')
  else if (auth.user && route.name === 'login') await router.replace('/account')
}
const interceptor = client.interceptors.response.use(undefined, async (error: unknown) => {
  if (
    axios.isAxiosError(error) &&
    !error.config?.url?.startsWith('/auth/') &&
    [401, 403].includes(error.response?.status ?? 0)
  )
    await refresh()
  throw error
})
const timer = globalThis.setInterval(() => {
  if (auth.user && !document.hidden) void refresh()
}, 30000)
onUnmounted(() => {
  client.interceptors.response.eject(interceptor)
  globalThis.clearInterval(timer)
})
globalThis.addEventListener('focus', refresh)
onUnmounted(() => globalThis.removeEventListener('focus', refresh))
</script>

<template>
  <el-config-provider :locale="zhCn">
    <RouterView v-if="route.name === 'login'" />
    <AppLayout v-else-if="route.name" />
  </el-config-provider>
</template>
