import { client } from './client'

export interface Health {
  status: 'ok'
}

export interface Ready {
  status: 'ready'
}

export async function getReady(): Promise<Ready> {
  const { data } = await client.get<Ready>('/ready')
  if (data?.status !== 'ready') throw new Error('数据库就绪检查响应异常')
  return data
}

export async function getHealth(): Promise<Health> {
  const { data } = await client.get<Health>('/health')
  if (data?.status !== 'ok') throw new Error('健康检查响应异常')
  return data
}
