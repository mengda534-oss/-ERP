import axios from 'axios'

export const client = axios.create({ baseURL: '/api/v1', timeout: 5000 })

export function errorMessage(error: unknown): string {
  if (axios.isAxiosError(error)) {
    const id = error.response?.data?.request_id
    if (typeof id === 'string' && id) return '服务请求失败，请重试。请求编号 ' + id
  }
  return '无法连接后端服务，请确认服务已启动后重试。'
}
