/**
 * store/user.ts —— 用户 / 登录态 / 积分余额 全局状态（Pinia）。
 */
import { defineStore } from 'pinia'
import { getPreviewAccounts, previewLogin, wxLogin, type PreviewAccount } from '@/api/auth'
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
      const data = await this.wechatLogin()
      this.token = data.access_token
      setToken(data.access_token)
      await this.fetchUserInfo()
    },

    /**
     * 「微信一键登录」的真实实现：微信小程序里走 wx.login 换 code，
     * 没有微信环境（浏览器 H5 预览）时自动降级到后端的预览模式模拟登录。
     *
     * 为什么要降级：wx.login 只存在于微信小程序运行时，浏览器里调用会直接失败
     * （uni.login:fail method 'uni.login' not supported），而预览页是跑在浏览器里的，
     * 所以需要一个与真实登录"同构"的替代入口：后端 /api/auth/preview-login 会用
     * 演示账号生成确定性 openid，再走完全相同的"查/建用户 + 签发 JWT"逻辑。
     */
    async wechatLogin(payload?: { account?: string; nickname?: string; avatar_url?: string }) {
      let code = ''
      try {
        const loginRes = await uni.login({ provider: 'weixin' } as UniNamespace.LoginOptions)
        // uni.login 在不同平台返回结构略有差异，微信小程序下为 { code }
        code = (loginRes as unknown as { code?: string }).code || ''
      } catch (e) {
        // 浏览器等无微信环境，属预期情况，不当作错误抛给用户
        console.info('[user] 当前环境没有微信登录能力，改用预览模式模拟登录', e)
      }

      if (code) {
        return wxLogin(code)
      }

      // 没有微信环境：走预览模式模拟登录。
      // account 持久化在本地，保证同一浏览器刷新后仍是同一个用户（等价于同一个微信 openid）；
      // 昵称同样按账号缓存，这样静默登录（没带 nickname）时个人中心也能显示"阿蓝"而不是兜底串。
      const ACCOUNT_KEY = 'ai_app_preview_account'
      const account = payload?.account || (uni.getStorageSync(ACCOUNT_KEY) as string) || 'preview-demo-a'
      uni.setStorageSync(ACCOUNT_KEY, account)
      const NICKNAME_KEY = `ai_app_nickname_${account}`
      if (payload?.nickname) {
        uni.setStorageSync(NICKNAME_KEY, payload.nickname)
      }
      const data = await previewLogin({
        account,
        nickname: payload?.nickname || (uni.getStorageSync(NICKNAME_KEY) as string) || undefined,
        avatar_url: payload?.avatar_url,
      })
      this.token = data.access_token
      setToken(data.access_token)
      await this.fetchUserInfo()
      return data
    },

    /** 预览模式下可一键登录的演示账号列表（非预览模式会 404，此处静默降级为 null）。*/
    async fetchPreviewAccounts(): Promise<PreviewAccount[]> {
      try {
        const res = await getPreviewAccounts()
        return res.accounts
      } catch {
        return []
      }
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
