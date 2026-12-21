// @vitest-environment jsdom
import { createApp, nextTick } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import { ElButton } from 'element-plus'
import { expect, it, vi } from 'vitest'
import { errorMessage } from '../api/client'
import { useRequest, useSubmit } from '../components/useRequest'
import ExamplesView from './ExamplesView.vue'

it('筛选条件组合后回到第一页，字段错误保留输入', async ({ onTestFinished }) => {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/examples', name: 'examples', component: ExamplesView }],
  })
  await router.push('/examples?page=2')
  const root = document.createElement('div')
  document.body.append(root)
  const app = createApp(ExamplesView).use(router).use(ElButton)
  app.mount(root)
  onTestFinished(() => {
    app.unmount()
    root.remove()
  })
  const keyword = root.querySelector('input')!
  keyword.value = '基础'
  keyword.dispatchEvent(new Event('input'))
  const status = root.querySelector('select')!
  status.value = '已启用'
  status.dispatchEvent(new Event('change'))
  root.querySelector('form')!.requestSubmit()
  await vi.waitFor(() => expect(root.querySelectorAll('tbody tr')).toHaveLength(3))
  expect(router.currentRoute.value.query).toEqual({ q: '基础', status: '已启用' })
  expect(root.textContent).not.toContain('移动端样例')
  const dialog = root.querySelector('dialog')!
  dialog.showModal = vi.fn()
  root.querySelector('button')!.click()
  await nextTick()
  const field = dialog.querySelector('input')!
  field.value = '基础样例 1'
  field.dispatchEvent(new Event('input'))
  dialog.querySelector('form')!.requestSubmit()
  await vi.waitFor(() => expect(dialog.textContent).toContain('名称已存在'))
  expect(dialog.textContent).toContain('demo-create')
  expect(field.value).toBe('基础样例 1')
  expect(document.activeElement).toBe(field)
})

it('旧请求的成功和失败都不能覆盖新结果', async () => {
  const state = useRequest<string>()
  let finish!: (value: string) => void
  let fail!: () => void
  const first = state.load(
    () =>
      new Promise((resolve) => {
        finish = resolve
      }),
  )
  const second = state.load(
    () =>
      new Promise((_, reject) => {
        fail = reject
      }),
  )
  await state.load(async () => '最新')
  finish('过期')
  fail()
  await Promise.all([first, second])
  expect(state.data.value).toBe('最新')
  expect(state.error.value).toBe('')
})

it('同一轮提交只执行一次，失败释放锁并提示核对', async () => {
  const state = useSubmit()
  const write = vi.fn().mockRejectedValue(new Error())
  await Promise.all([state.submit(write), state.submit(write)])
  expect(write).toHaveBeenCalledTimes(1)
  expect(state.busy.value).toBe(false)
  expect(state.error.value).toContain('先核对')
})

it.each([
  [401, '登录'],
  [403, '权限'],
  [404, '不可用'],
  [409, '版本'],
  [422, '输入'],
] as const)('处理 %i 并附请求编号', (status, tip) => {
  const text = errorMessage({
    isAxiosError: true,
    response: { status, data: { request_id: 'test-id' } },
  })
  expect(text).toContain(tip)
  expect(text).toContain('test-id')
})
