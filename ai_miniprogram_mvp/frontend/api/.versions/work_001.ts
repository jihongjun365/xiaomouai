/**
 * api/work.ts —— 我的作品接口。
 * 对应后端 app/api/works.py + app/schemas/work.py
 */
import { http } from '@/utils/request'
import type { Page } from './types'

export interface WorkOut {
  id: number
  type: string
  title: string | null
  content: string | null
  created_at: string
}

export interface ListWorksParams {
  type?: string
  page?: number
  page_size?: number
}

/** 分页获取我的作品列表，支持按类型（text/image/video 等）筛选。*/
export function listWorks(params: ListWorksParams = {}): Promise<Page<WorkOut>> {
  return http.get<Page<WorkOut>>('/api/works', {
    type: params.type,
    page: params.page ?? 1,
    page_size: params.page_size ?? 20,
  })
}

/** 删除（软删除）指定作品。后端成功时返回 204 No Content。*/
export function deleteWork(workId: number): Promise<void> {
  return http.delete<void>(`/api/works/${workId}`)
}
