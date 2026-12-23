import { defineStore } from 'pinia'
import { ref } from 'vue'
import axios from 'axios'
import { client, errorMessage, fieldErrors } from './client'

export interface Identity {
  id: number
  username: string
  initial_admin: boolean
  roles: Record<string, string>
  capabilities: string[]
  scopes: Record<string, string[]>
  must_change_password: boolean
  expires_at: string
  csrf_token: string
}

export function safeReturn(value: unknown) {
  return typeof value === 'string' &&
    /^\/(account|change-password|accounts|roles|audit-events|employees|customers|projects)(?:[?#].*)?$/.test(
      value,
    )
    ? value
    : '/account'
}

export const useAuth = defineStore('auth', () => {
  const user = ref<Identity | null>(null)
  const notice = ref('')
  const busy = ref(false)
  let revision = 0

  function clear(expired = false) {
    revision++
    user.value = null
    notice.value = expired ? '会话已过期，请重新登录。' : ''
    sessionStorage.removeItem('wood.signedIn')
  }

  function accept(data: Identity) {
    if (!data?.username || !data.csrf_token || !Number.isFinite(Date.parse(data.expires_at)))
      throw new Error('身份响应无效')
    if (user.value?.csrf_token !== data.csrf_token) notice.value = ''
    user.value = data
    sessionStorage.setItem('wood.signedIn', '1')
  }

  async function restore() {
    if (busy.value) return
    const version = ++revision
    try {
      const response = await client.get<Identity>('/auth/me')
      if (version === revision) accept(response.data)
    } catch (error) {
      if (version !== revision) return
      if (axios.isAxiosError(error) && error.response?.status === 401) {
        if (user.value || sessionStorage.getItem('wood.signedIn')) clear(true)
      } else {
        clear()
        notice.value = errorMessage(error)
      }
    }
  }

  async function submit(
    action: 'login' | 'logout' | 'change-password',
    body?: Record<string, string>,
  ) {
    if (busy.value) return false
    busy.value = true
    const version = ++revision
    notice.value = ''
    try {
      const headers = action === 'login' ? {} : { 'X-CSRF-Token': user.value?.csrf_token }
      const response = await client.post<Identity>('/auth/' + action, body, { headers })
      if (version !== revision) return false
      if (action === 'logout') clear()
      else accept(response.data)
      return true
    } catch (error) {
      if (version !== revision) return false
      const status = axios.isAxiosError(error) ? error.response?.status : null
      if (status === 401 && action !== 'login') clear(true)
      else if (status === 401) notice.value = '账号或密码错误，或账号已停用。'
      else if (status === 403) notice.value = '请刷新页面核对登录状态，或联系管理员检查访问地址。'
      else notice.value = Object.values(fieldErrors(error))[0] || errorMessage(error, true)
      return false
    } finally {
      busy.value = false
    }
  }
  function can(capability: unknown): boolean {
    if (Array.isArray(capability)) return capability.some(can)
    return (
      typeof capability === 'string' &&
      !!user.value &&
      !user.value.must_change_password &&
      user.value.capabilities.includes(capability)
    )
  }
  return { user, notice, busy, clear, restore, submit, can }
})
