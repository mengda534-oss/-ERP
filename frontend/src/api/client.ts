import axios from 'axios'

export const client = axios.create({ baseURL: '/api/v1', timeout: 5000 })

export interface Page<T> {
  items: T[]
  total: number
  page: number
  page_size: number
}

const messages: Record<number, string> = {
  401: '请登录后继续。',
  403: '缺少操作权限，请联系管理员。',
  404: '记录不可用。',
  409: '记录已变更，请刷新并核对版本。',
  422: '请检查输入内容。',
}

export function fieldErrors(error: unknown): Record<string, string> {
  if (!axios.isAxiosError(error) || error.response?.status !== 422) return {}
  const fields = error.response.data?.fields
  if (!fields || typeof fields !== 'object') return {}
  return Object.fromEntries(
    Object.entries(fields).filter(([, value]) => typeof value === 'string'),
  ) as Record<string, string>
}

export function errorMessage(error: unknown, write = false): string {
  if (axios.isAxiosError(error)) {
    const id = error.response?.data?.request_id
    const suffix = typeof id === 'string' && id ? '请求编号 ' + id : ''
    const message = messages[error.response?.status ?? 0]
    if (message) return message + suffix
    if (write) return '提交结果未知，请先核对记录。' + suffix
    if (suffix) return '服务请求失败，请重试。' + suffix
  }
  if (write) return '提交结果未知，请先核对记录。'
  return '无法连接后端服务，请确认服务已启动后重试。'
}
