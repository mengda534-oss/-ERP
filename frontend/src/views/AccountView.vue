<script setup lang="ts">
import { useAuth } from '../api/auth'
const auth = useAuth()
</script>
<template>
  <section v-if="auth.user" class="panel">
    <h2>{{ auth.user.username }}</h2>
    <p>{{ auth.user.initial_admin ? '首位系统管理员' : '个人账号' }}</p>
    <p>
      会话到期时间（北京时间）
      {{ new Date(auth.user.expires_at).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai' }) }}
    </p>
    <p v-if="auth.notice" role="status">{{ auth.notice }}</p>
    <RouterLink to="/change-password">修改密码</RouterLink>
  </section>
</template>
<style scoped>
section {
  display: grid;
  gap: var(--gap);
  overflow-wrap: anywhere;
}
a {
  color: var(--primary);
  width: fit-content;
}
</style>
