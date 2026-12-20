// @vitest-environment jsdom
import { createApp } from 'vue'
import { ElButton } from 'element-plus'
import { afterEach, expect, it, vi } from 'vitest'
import { client } from '../api/client'
import HealthView from './HealthView.vue'

function renderHealth() {
  const root = document.createElement('div')
  const app = createApp(HealthView).use(ElButton)
  app.mount(root)
  return { app, root }
}

afterEach(() => {
  vi.restoreAllMocks()
})

it('响应异常时移除旧状态，允许原地重试', async ({ onTestFinished }) => {
  const get = vi
    .spyOn(client, 'get')
    .mockResolvedValueOnce({ data: { status: 'ok' } })
    .mockResolvedValueOnce({ data: '<html>index</html>' })
    .mockResolvedValueOnce({ data: { status: 'ok' } })
  const { app, root } = renderHealth()
  onTestFinished(() => app.unmount())
  const status = root.querySelector('[role=status]')!
  const button = root.querySelector('button')!
  expect(status.textContent).toContain('正在检查…')
  await vi.waitFor(() => expect(status.textContent).toContain('ok'))
  expect(get).toHaveBeenCalledWith('/health')
  button.click()
  await vi.waitFor(() => expect(status.textContent).toContain('连接失败'))
  expect(button.textContent).toContain('重试')
  button.click()
  await vi.waitFor(() => expect(status.textContent).toContain('ok'))
  expect(root.querySelector('[role=alert]')).toBeNull()
})

it('服务异常显示请求编号，隐藏内部错误', async ({ onTestFinished }) => {
  vi.spyOn(client, 'get').mockRejectedValue({
    isAxiosError: true,
    response: { data: { request_id: 'req-123', message: '内部错误' } },
  })
  const { app, root } = renderHealth()
  onTestFinished(() => app.unmount())
  await vi.waitFor(() =>
    expect(root.querySelector('[role=alert]')?.textContent).toContain('req-123'),
  )
  expect(root.textContent).not.toContain('内部错误')
})
