<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { safeReturn, useAuth } from '../api/auth'
const auth = useAuth()
const route = useRoute()
const router = useRouter()
const login = computed(() => route.name === 'login')
const username = ref('')
const password = ref('')
const next = ref('')
const repeat = ref('')

async function submit() {
  if (auth.busy) return
  const target = safeReturn(route.query.next)
  if (login.value) {
    if (!/^[a-zA-Z0-9_.-]{1,64}$/.test(username.value.trim())) {
      auth.notice = '账号限 1～64 位英文、数字、点、横线或下划线。'
      return
    }
    if (await auth.submit('login', { username: username.value.trim(), password: password.value })) {
      await router.replace(
        auth.user?.must_change_password
          ? { path: '/change-password', query: { next: target } }
          : target,
      )
    }
    return
  }
  if (Array.from(next.value).length < 12) auth.notice = '新密码至少需要 12 个字符。'
  else if (next.value === password.value) auth.notice = '新密码须与当前密码不同。'
  else if (next.value !== repeat.value) auth.notice = '两次输入的新密码不一致。'
  else if (
    await auth.submit('change-password', {
      current_password: password.value,
      new_password: next.value,
    })
  ) {
    await router.replace(target.startsWith('/change-password') ? '/account' : target)
    if (auth.user) auth.notice = '密码已更新，其他设备需重新登录。'
  } else if (!auth.user) await router.replace({ path: '/login', query: { next: route.fullPath } })
}
</script>
<template>
  <div class="access" :class="{ login }">
    <section v-if="login" class="intro">
      <div class="wordmark"><b>W</b>伍德项目成本管理系统</div>
      <div>
        <h2>项目预算与月度决算</h2>
        <p>面向软件开发、软件定制与系统集成项目，归集项目成本，分析毛利差异，跟进经营预警。</p>
      </div>
      <RouterLink to="/demo">查看经营演示（虚拟数据） →</RouterLink>
    </section>
    <form class="panel" @submit.prevent="submit">
      <h1 v-if="login">账号登录</h1>
      <p v-else-if="auth.user?.must_change_password">首次登录，请先修改临时密码。</p>
      <label v-if="login"
        >账号<input
          v-model="username"
          required
          maxlength="64"
          autocomplete="username"
          autocapitalize="none"
          placeholder="请输入账号"
      /></label>
      <label
        >{{ login ? '密码' : '当前密码'
        }}<input
          v-model="password"
          type="password"
          autocomplete="current-password"
          required
          maxlength="128"
          placeholder="请输入密码"
      /></label>
      <template v-if="!login">
        <label
          >新密码<input
            v-model="next"
            type="password"
            autocomplete="new-password"
            required
            maxlength="128"
            placeholder="12～128 个字符"
        /></label>
        <label
          >确认新密码<input
            v-model="repeat"
            type="password"
            autocomplete="new-password"
            required
            maxlength="128"
            placeholder="再次输入新密码"
        /></label>
      </template>
      <p v-if="auth.notice" role="alert">{{ auth.notice }}</p>
      <el-button type="primary" native-type="submit" :loading="auth.busy">{{
        login ? '登录' : '保存新密码'
      }}</el-button>
      <RouterLink v-if="login" to="/">服务状态</RouterLink>
      <RouterLink v-else-if="!auth.user?.must_change_password" to="/account"
        >返回我的账号</RouterLink
      >
    </form>
  </div>
</template>
<style scoped>
.access {
  max-width: 460px;
}
.login {
  max-width: none;
  min-height: 100dvh;
  display: grid;
  grid-template-columns: minmax(0, 480px) minmax(0, 420px);
  place-content: center;
  padding: var(--pad);
}
.intro {
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  gap: 60px;
  background: #103e39;
  color: white;
  padding: 44px;
  border-radius: 16px 0 0 16px;
}
.wordmark {
  display: flex;
  align-items: center;
  gap: 12px;
  font-size: 18px;
  font-weight: 700;
}
b {
  background: #b8f2d6;
  color: #103e39;
  border-radius: 9px;
  padding: 4px 9px;
}
h2 {
  font-size: 28px;
  margin-bottom: 12px;
}
.intro p {
  line-height: 1.9;
  color: #d4eae6;
}
a {
  color: var(--primary);
  text-underline-offset: 4px;
}
.intro a {
  color: #b8f2d6;
}
form {
  display: grid;
  gap: 20px;
  align-content: center;
}
.login form {
  border-radius: 0 16px 16px 0;
  padding: 44px;
}
h1 {
  margin: 0;
  font-size: 26px;
}
form a {
  text-align: center;
}
@media (max-width: 760px) {
  .login {
    grid-template-columns: minmax(0, 460px);
  }
  .intro {
    padding: 22px;
    gap: 20px;
    border-radius: 14px 14px 0 0;
  }
  .login form {
    padding: 22px;
    border-radius: 0 0 14px 14px;
  }
  .wordmark {
    font-size: 16px;
  }
  h2 {
    font-size: 20px;
    margin-bottom: 4px;
  }
  .intro p {
    font-size: 14px;
  }
  h1 {
    font-size: 22px;
  }
}
</style>
