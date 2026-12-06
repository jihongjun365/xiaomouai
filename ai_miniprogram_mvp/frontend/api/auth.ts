/**
 * api/auth.ts —— 认证相关接口。
 * 对应后端 app/api/auth.py。
 *
 * ⚠️ 重要字段说明（与题面描述略有差异，已核对后端真实实现 app/schemas/auth.py）：
 * 后端 /api/auth/wx-login 实际返回的是：
 *   { access_token: string, token_type: 'bearer', user_id: number, is_new_user: boolean }
 * 而不是 { token, user }。因此前端登录后需要再调用一次
 * GET /api/users/me（见 api/user.ts）来获取完整的用户信息（昵称、头像、积分余额等）。
 *
 * 关于"没有微信环境"：
 * wx.login 只有微信小程序运行时才有（微信开发者工具 / 真机 / HBuilderX 小程序模拟器）。
 * 在浏览器里跑 `npm run dev:h5` 时拿不到 code，因此后端在预览模式（PREVIEW_MODE=true）
 * 下额外提供了 `preview-login` / `preview-accounts` 两个接口，用演示账号模拟
 * "微信一键登录"的完整效果；它们在生产环境不存在（路由直接 404）。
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

// --- 预览模式：模拟微信一键登录 ---------------------------------------------------

export interface PreviewAccount {
  account: string
  nickname: string
  avatar_emoji: string
  description: string
  openid: string
  exists: boolean
}

export interface PreviewAccountList {
  accounts: PreviewAccount[]
  hint: string
}

export interface PreviewLoginPayload {
  account: string
  nickname?: string
  avatar_url?: string
}

/** 拉取可一键登录的演示账号（仅 PREVIEW_MODE=true 时后端返回 200，否则 404）。*/
export function getPreviewAccounts(): Promise<PreviewAccountList> {
  return http.get<PreviewAccountList>('/api/auth/preview-accounts', undefined, {
    skipAuth: true,
    silent: true,
  })
}

/** 用演示账号模拟"微信一键登录"，返回结构与 wxLogin 完全一致。*/
export function previewLogin(payload: PreviewLoginPayload): Promise<WxLoginResponse> {
  return http.post<WxLoginResponse>('/api/auth/preview-login', payload, { skipAuth: true })
}
