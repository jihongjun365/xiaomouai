/**
 * api/auth.ts —— 认证相关接口。
 * 对应后端 app/api/auth.py。
 *
 * ⚠️ 重要字段说明（与题面描述略有差异，已核对后端真实实现 app/schemas/auth.py）：
 * 后端 /api/auth/wx-login 实际返回的是：
 *   { access_token: string, token_type: 'bearer', user_id: number, is_new_user: boolean }
 * 而不是 { token, user }。因此前端登录后需要再调用一次
 * GET /api/users/me（见 api/user.ts）来获取完整的用户信息（昵称、头像、积分余额等）。
 */
import { http } from '@/utils/request'

export interface WxLoginRequest {
  code: string
}

export interface WxLoginResponse {
  access_token: string
  token_type: string
  user_id: number
  is_new_user: boolean
}

/** 使用 wx.login 得到的 code 调用后端换取 JWT token。*/
export function wxLogin(code: string): Promise<WxLoginResponse> {
  return http.post<WxLoginResponse>('/api/auth/wx-login', { code } as WxLoginRequest, { skipAuth: true })
}
