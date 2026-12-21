<script setup lang="ts">
import { ref, watch } from 'vue'
import { Close } from '@element-plus/icons-vue'
const open = defineModel<boolean>({ required: true })
defineProps<{ title: string; busy?: boolean }>()
const panel = ref<HTMLDialogElement>()
watch(
  open,
  (value) => {
    if (value) panel.value?.showModal()
    else panel.value?.close()
  },
  { flush: 'post' },
)
</script>
<template>
  <dialog ref="panel" :aria-label="title" @cancel.prevent="!busy && (open = false)">
    <header class="row">
      <h2>{{ title }}</h2>
      <button class="icon" aria-label="关闭" :disabled="busy" @click="open = false">
        <Close />
      </button>
    </header>
    <slot />
  </dialog>
</template>
<style scoped>
dialog {
  border: 0;
  border-radius: 14px;
  padding: var(--pad);
  width: min(440px, 92vw);
  color: inherit;
  box-shadow: 0 16px 60px #10282330;
}
dialog::backdrop {
  background: #10282766;
}
header {
  justify-content: space-between;
  margin-bottom: var(--gap);
}
</style>
