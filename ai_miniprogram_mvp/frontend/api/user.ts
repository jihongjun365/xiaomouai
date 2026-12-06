/**
 * api/user.ts —— 当前用户信息接口。
 * 对应后端 app/api/users.py + app/schemas/user.py
 */
import { http } from '@/utils/request'

export interface UserOut {
  id: number
  openid: string
  nickname: string | null
  avatar_url: string | null
  credit_balance: number
  created_at: string
}

/** 获取当前登录用户信息（需要 Authorization）。*/
export function getMe(): Promise<UserOut> {
  return http.get<UserOut>('/api/users/me')
}
