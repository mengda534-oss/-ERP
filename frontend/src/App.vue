<script setup lang="ts">
import { ElConfigProvider } from 'element-plus'
import AppLayout from './layouts/AppLayout.vue'
import './theme.css'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
</script>

<template>
  <el-config-provider :locale="zhCn">
    <AppLayout />
  </el-config-provider>
</template>
