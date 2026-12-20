import { expect, it, vi } from 'vitest'
import { client, errorMessage } from './client'
import { getReady } from './health'

it('就绪检查区分进程存活和数据库就绪，失败时显示请求编号', async () => {
  const get = vi
    .spyOn(client, 'get')
    .mockResolvedValueOnce({ data: { status: 'ready' } })
    .mockResolvedValueOnce({ data: { status: 'ok' } })
    .mockRejectedValueOnce({
      isAxiosError: true,
      response: { status: 503, data: { code: 'not_ready', request_id: 'req-503' } },
    })
  try {
    await expect(getReady()).resolves.toEqual({ status: 'ready' })
    expect(get).toHaveBeenCalledWith('/ready')
    await expect(getReady()).rejects.toThrow('数据库就绪检查响应异常')
    await expect(getReady().catch(errorMessage)).resolves.toContain('req-503')
  } finally {
    get.mockRestore()
  }
})
