// @vitest-environment jsdom
import { createPinia, setActivePinia } from 'pinia'
import { it, expect, vi } from 'vitest'
import { safeReturn, useAuth } from './auth'
import { client } from './client'

it('仅恢复已注册的账号路径', () => {
  expect(safeReturn('/account?tab=profile#top')).toBe('/account?tab=profile#top')
  for (const value of [
    '//other.test',
    '/login',
    '/account/../demo',
    'https://other.test',
    '/%2fother.test',
    ['/change-password'],
  ])
    expect(safeReturn(value)).toBe('/account')
})

it('清空账号后丢弃迟到的身份响应', async () => {
  setActivePinia(createPinia())
  const auth = useAuth()
  const get = vi.spyOn(client, 'get').mockResolvedValueOnce({
    data: { username: 'old', csrf_token: 'secret', expires_at: '2030-01-01T00:00:00Z' },
  })
  const restoring = auth.restore()
  auth.clear()
  await restoring
  expect(auth.user).toBeNull()
  expect(sessionStorage.length).toBe(0)
  get.mockRestore()
})
