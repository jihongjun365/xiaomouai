/**
 * api/types.ts —— 公共分页/错误类型。
 * 对应后端 app/schemas/common.py
 */
export interface Page<T> {
  items: T[]
  total: number
  page: number
  page_size: number
}

export interface ErrorResponse {
  code: string
  message: string
  detail?: string | null
}
