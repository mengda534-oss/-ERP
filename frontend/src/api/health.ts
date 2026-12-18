import { client } from './client'

export interface Health {
  status: 'ok'
}

export async function getHealth(): Promise<Health> {
  const { data } = await client.get<Health>('/health')
  if (data?.status !== 'ok') throw new Error('健康检查响应异常')
  return data
}
