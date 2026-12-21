import { ref, shallowRef } from 'vue'
import { errorMessage, fieldErrors } from '../api/client'
export function useRequest<T>() {
  const data = shallowRef<T>()
  const loading = ref(false)
  const error = ref('')
  let latest = 0
  async function load(read: () => Promise<T>) {
    const current = ++latest
    loading.value = true
    error.value = ''
    data.value = undefined
    try {
      const result = await read()
      if (current === latest) data.value = result
    } catch (cause) {
      if (current === latest) error.value = errorMessage(cause)
    } finally {
      if (current === latest) loading.value = false
    }
  }
  return { data, loading, error, load }
}

export function useSubmit() {
  const busy = ref(false)
  const error = ref('')
  const fields = ref<Record<string, string>>({})
  function clear() {
    error.value = ''
    fields.value = {}
  }
  async function submit(write: () => Promise<void>) {
    if (busy.value) return false
    busy.value = true
    clear()
    try {
      await write()
      return true
    } catch (cause) {
      fields.value = fieldErrors(cause)
      error.value = errorMessage(cause, true)
      return false
    } finally {
      busy.value = false
    }
  }
  return { busy, error, fields, submit, clear }
}
