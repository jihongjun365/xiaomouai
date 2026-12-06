/**
 * store/user.ts —— 用户 / 登录态 / 积分余额 全局状态（Pinia）。
 */
import { defineStore } from 'pinia'
import { wxLogin } from '@/api/auth'
import { getMe, type UserOut } from '@/api/user'
import { getBalance } from '@/api/credit'
import { clearToken, getToken, setToken } from '@/utils/request'

interface UserState {
  token: string
  userInfo: UserOut | null
  creditBalance: number
  /** 避免多处同时触发静默登录造成重复请求 */
  loginPromise: Promise<void> | null
}

export const useUserStore = defineStore('user', {
  state: (): UserState => ({
    token: getToken(),
    userInfo: null,
    creditBalance: 0,
    loginPromise: null,
  }),

  getters: {
    isLoggedIn: (state) => !!state.token,
  },

  actions: {
    /**
     * 静默登录：调用 wx.login 获取 code，再换取后端 JWT，
     * 成功后拉取用户信息与积分余额。已登录时直接复用已有 token 刷新用户信息。
     */
    async silentLogin(): Promise<void> {
      if (this.loginPromise) return this.loginPromise
      this.loginPromise = this._doSilentLogin().finally(() => {
        this.loginPromise = null
      })
      return this.loginPromise
    },

    async _doSilentLogin(): Promise<void> {
      if (this.token) {
        // 已有 token，尝试直接刷新用户信息；若 401 会被 utils/request.ts 自动跳转登录页。
        await this.fetchUserInfo()
        return
      }
      // 微信小程序 / App 走真实 uni.login；H5 浏览器里没有微信登录能力（uni.login 会失败），
      // 这里用一段存在 localStorage 的稳定随机 code 代替，后端预览模式（PREVIEW_MODE=true）
      // 会用该 code 生成确定性的假 openid，因此刷新页面后仍是同一个账号。
      let code = ''
      try {
        const loginRes = await uni.login({ provider: 'weixin' } as UniNamespace.LoginOptions)
        // uni.login 在不同平台返回结构略有差异，微信小程序下为 { code }
        code = (loginRes as unknown as { code?: string }).code || ''
      } catch (e) {
        console.warn('[user] uni.login 不可用，尝试非微信环境登录兜底', e)
      }
      // #ifdef H5
      if (!code) {
        const KEY = 'ai_app_h5_preview_code'
        code = uni.getStorageSync(KEY) || ''
        if (!code) {
          code = `h5preview_${Math.random().toString(36).slice(2, 12)}`
          uni.setStorageSync(KEY, code)
        }
      }
      // #endif
      if (!code) throw new Error('wx.login 未返回 code')
      const data = await wxLogin(code)
      this.token = data.access_token
      setToken(data.access_token)
      await this.fetchUserInfo()
    },

    /** 拉取 /api/users/me，并顺带同步积分余额字段。*/
    async fetchUserInfo(): Promise<UserOut> {
      const info = await getMe()
      this.userInfo = info
      this.creditBalance = info.credit_balance
      return info
    },

    /** 单独刷新积分余额（发送消息前/充值后等场景调用，比整条用户信息更轻量）。*/
    async refreshBalance(): Promise<number> {
      const res = await getBalance()
      this.creditBalance = res.credit_balance
      return res.credit_balance
    },

    logout(): void {
      this.token = ''
      this.userInfo = null
      this.creditBalance = 0
      clearToken()
    },
  },
})
