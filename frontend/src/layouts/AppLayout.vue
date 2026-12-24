<script setup lang="ts">
import { computed, nextTick, ref, watch, onMounted, onUnmounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Expand, User } from '@element-plus/icons-vue'
import { useAuth } from '../api/auth'
import AppDialog from '../components/AppDialog.vue'
const route = useRoute()
const auth = useAuth()
const router = useRouter()
async function logout() {
  if ((await auth.submit('logout')) || !auth.user) await router.replace('/login')
}
const links = computed(() =>
  router
    .getRoutes()
    .filter((item) => item.meta.icon && (!item.meta.capability || auth.can(item.meta.capability))),
)
const drawer = ref(false)
const heading = ref<HTMLElement>()
const media = matchMedia('(min-width: 960px)')
const desktop = ref(media.matches)
function resize() {
  drawer.value = false
  desktop.value = media.matches
}
onMounted(() => media.addEventListener('change', resize))
onUnmounted(() => media.removeEventListener('change', resize))
watch(
  () => route.path,
  async () => {
    document.title = route.meta.title + ' · 伍德项目成本管理系统'
    await nextTick()
    heading.value?.focus()
  },
  { immediate: true },
)
</script>
<template>
  <div class="shell">
    <component :is="desktop ? 'aside' : AppDialog" v-model="drawer" title="主导航" class="drawer"
      ><div v-if="desktop" class="brand"><b>W</b>伍德项目成本管理系统</div>
      <nav aria-label="主导航">
        <RouterLink v-for="link in links" :key="link.path" :to="link.path" @click="drawer = false"
          ><component :is="link.meta.icon" />{{ link.meta.title }}</RouterLink
        >
      </nav></component
    >
    <div>
      <header>
        <button
          v-if="!desktop"
          class="icon"
          aria-label="打开导航"
          :aria-expanded="drawer"
          @click="drawer = true"
        >
          <Expand /></button
        ><strong>{{
          desktop
            ? ['demo', 'projects', 'project-budget'].includes(String(route.name))
              ? '项目管理'
              : '系统管理'
            : '伍德项目成本管理系统'
        }}</strong>
        <div class="identity">
          <RouterLink :to="auth.user ? '/account' : '/login'"
            ><User /><span>{{ auth.user?.username || '登录' }}</span></RouterLink
          ><button v-if="auth.user" :disabled="auth.busy" @click="logout">退出</button>
        </div>
      </header>
      <main>
        <h1 tabindex="-1" ref="heading">{{ route.meta.title }}</h1>
        <p v-if="auth.user && auth.notice && !route.meta.protected" role="alert">
          {{ auth.notice }}
        </p>
        <RouterView
          v-if="
            !route.meta.protected ||
            (auth.user && (!route.meta.capability || auth.can(route.meta.capability)))
          "
          :key="String(auth.user?.id ?? 'guest') + route.path"
        />
      </main>
    </div>
  </div>
</template>
<style scoped>
.shell {
  display: grid;
  grid-template-columns: 258px minmax(0, 1fr);
  min-height: 100dvh;
}
aside {
  background: #103e39;
  color: white;
  padding: 0 16px;
}
.brand,
header,
.identity,
nav a {
  display: flex;
  align-items: center;
  gap: 12px;
}
.brand {
  height: 88px;
  font-size: 17px;
  font-weight: 700;
  padding-left: 12px;
}
b {
  background: #b8f2d6;
  color: #103e39;
  border-radius: 9px;
  padding: 5px 8px;
  font-size: 20px;
}
nav a {
  padding: 0 16px;
  min-height: 48px;
  color: inherit;
  text-decoration: none;
  border-radius: 8px;
  margin-bottom: 6px;
}
nav a:hover {
  background: #678d852b;
}
nav a.router-link-active {
  background: #d4f6e6;
  color: #105143;
  font-weight: 600;
}
header {
  height: 64px;
  padding: 0 var(--pad);
  background: white;
  border-bottom: 1px solid var(--line);
  color: var(--muted);
}
.identity {
  margin-left: auto;
  gap: 8px;
}
.identity a,
.identity button {
  color: var(--primary);
  display: flex;
  align-items: center;
  gap: 6px;
  min-height: var(--control);
  border: none;
  background: transparent;
  text-decoration: none;
}
.identity span {
  max-width: 16ch;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
@media (max-width: 600px) {
  header strong {
    display: none;
  }
  .identity span {
    max-width: 14ch;
  }
}
main {
  max-width: 1260px;
  margin: auto;
  padding: var(--pad);
}
h1 {
  font-size: 26px;
  margin: 0 0 20px;
}
h1:focus {
  outline: none;
}
dialog.drawer {
  margin: 0;
  width: min(300px, 86vw);
  height: 100dvh;
  max-height: none;
  border-radius: 0;
}
@media (max-width: 959px) {
  .shell {
    grid-template-columns: minmax(0, 1fr);
  }
  header {
    gap: 6px;
  }
  h1 {
    font-size: 22px;
  }
}
</style>
