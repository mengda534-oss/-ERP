import type { Page } from './client'
export const statuses = ['已启用', '已停用']
export interface Example {
  id: number
  name: string
  status: string
}
const wait = () => new Promise((resolve) => setTimeout(resolve, 300))
export function createExamples() {
  const records: Example[] = Array.from({ length: 18 }, (_, index) => ({
    id: index + 1,
    name:
      ['基础样例', '移动端样例', '用于检验窄屏换行与详情阅读的超长名称样例'][index % 3] +
      ' ' +
      (index + 1),
    status: statuses[index % 2],
  }))
  async function list(
    keyword: string,
    status: string,
    page: number,
    fail = false,
  ): Promise<Page<Example>> {
    await wait()
    if (fail)
      throw { isAxiosError: true, response: { status: 503, data: { request_id: 'demo-read' } } }
    const filtered = records.filter(
      (item) => item.name.includes(keyword) && (!status || status === item.status),
    )
    const size = 5
    const current = Math.min(page, Math.max(1, Math.ceil(filtered.length / size)))
    return {
      items: filtered.slice((current - 1) * size, current * size),
      total: filtered.length,
      page: current,
      page_size: size,
    }
  }
  async function add(name: string) {
    await wait()
    if (records.some((item) => item.name === name))
      throw {
        isAxiosError: true,
        response: {
          status: 422,
          data: { request_id: 'demo-create', fields: { name: '名称已存在，请更换名称。' } },
        },
      }
    records.unshift({ id: records.length + 1, name, status: statuses[0] })
  }
  return { list, add }
}
