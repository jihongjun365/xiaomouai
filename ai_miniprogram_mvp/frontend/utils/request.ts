/**
 * 统一请求工具：封装 uni.request，自动注入 Authorization 头、
 * 统一错误提示、401 自动跳转登录。
 *
 * 后端返回的业务错误格式（见 app/schemas/common.py ErrorResponse 以及
 * conversations.py / skills.py 中抛出的 HTTPException）通常为：
 *   { "detail": { "code": "XXX_ERROR", "message": "..." } }
 * 或 FastAPI 默认的 { "detail": "字符串" }
 * 这里统一做了兼容解析。
 */
import { BASE_URL, REQUEST_TIMEOUT, STORAGE_KEYS } from './config'
import { getItem, removeItem, setItem } from './storage'

/**
 * 预览模式下随每个请求额外带上的"演示账号"头。
 *
 * 背景：预览面板是第三方 iframe，浏览器可能直接拦截 localStorage，登录接口返回的 JWT
 * 可能存不住，于是每个后续请求都没有 Authorization 而报 401（看起来就是"登录不上"）。
 * 后端在 PREVIEW_MODE=true 时允许用这个头做兜底鉴权（仅认后端预置的演示账号），
 * 这样即使浏览器把存储彻底禁掉，登录态依然有效。生产环境后端不认这个头。
 */
const PREVIEW_ACCOUNT_STORAGE_KEY = 'ai_app_preview_account'
const PREVIEW_ACCOUNT_HEADER = 'X-Preview-Account'

export interface ApiError {
  statusCode: number
  code: string
  message: string
}

type RequestMethod = 'GET' | 'POST' | 'PUT' | 'DELETE' | 'PATCH'

interface RequestOptions {
  url: string
  method?: RequestMethod
  data?: Record<string, unknown> | unknown[]
  params?: Record<string, string | number | boolean | undefined | null>
  /** 为 true 时不自动附带 Authorization 头（如登录接口） */
  skipAuth?: boolean
  /** 为 true 时 401 不自动跳转登录页（由调用方自行处理，避免死循环） */
  skipAuthRedirect?: boolean
  /** 为 true 时请求失败不自动弹 Toast（由调用方自行处理） */
  silent?: boolean
}

/**
 * 401 时的"自动恢复登录态"钩子。
 *
 * 由 store/user.ts 在模块加载时注册（`setAuthRecoveryHandler`），返回 true 表示已恢复。
 * 用注册回调而不是在这里直接 import store，是为了避免 request <-> store 的循环依赖
 * （store 依赖 request 发请求，request 又需要 store 的状态方法）。
 */
let authRecoveryHandler: (() => Promise<boolean>) | null = null

/** 防止 401 自动重登被并发/循环触发（见 401 分支说明）。 */
let recoveryAttempted = false

export function setAuthRecoveryHandler(handler: () => Promise<boolean>): void {
  authRecoveryHandler = handler
}

/**
 * token 读写统一走 utils/storage.ts：
 * 内存优先 + 平台存储尽力而为，避免在第三方 iframe（预览面板）/ 隐身模式下
 * localStorage 被拦截导致 token 写不进去、后续请求全部 401（看起来就是"登录不了"）。
 */
export function getToken(): string {
  return getItem(STORAGE_KEYS.TOKEN)
}

export function setToken(token: string): void {
  setItem(STORAGE_KEYS.TOKEN, token)
}

export function clearToken(): void {
  removeItem(STORAGE_KEYS.TOKEN)
}

/** 将 query 参数拼接到 url 上。*/
function buildUrl(url: string, params?: RequestOptions['params']): string {
  const fullUrl = url.startsWith('http') ? url : `${BASE_URL}${url}`
  if (!params) return fullUrl
  const query = Object.entries(params)
    .filter(([, v]) => v !== undefined && v !== null)
    .map(([k, v]) => `${encodeURIComponent(k)}=${encodeURIComponent(String(v))}`)
    .join('&')
  if (!query) return fullUrl
  return fullUrl.includes('?') ? `${fullUrl}&${query}` : `${fullUrl}?${query}`
}

/** 统一解析后端错误体，兼容多种 detail 结构。*/
function parseErrorMessage(data: unknown, fallback: string): { code: string; message: string } {
  if (data && typeof data === 'object') {
    const detail = (data as Record<string, unknown>).detail
    if (detail && typeof detail === 'object') {
      const d = detail as Record<string, unknown>
      return {
        code: (d.code as string) || 'UNKNOWN_ERROR',
        message: (d.message as string) || fallback,
      }
    }
    if (typeof detail === 'string') {
      return { code: 'UNKNOWN_ERROR', message: detail }
    }
    const code = (data as Record<string, unknown>).code as string | undefined
    const message = (data as Record<string, unknown>).message as string | undefined
    if (code || message) {
      return { code: code || 'UNKNOWN_ERROR', message: message || fallback }
    }
  }
  return { code: 'UNKNOWN_ERROR', message: fallback }
}

/** 401 时清空登录态并跳转登录页；使用 redirectTo 避免返回栈里残留失效页面。*/
function redirectToLogin(): void {
  clearToken()
  const pages = getCurrentPages()
  const current = pages[pages.length - 1]?.route || ''
  if (current === 'pages/login/index') return
  uni.redirectTo({ url: '/pages/login/index' })
}

/**
 * 发起一次 HTTP 请求。
 * 泛型 T 为期望返回的业务数据类型（即后端 response_model 对应的结构）。
 */
export function request<T = unknown>(options: RequestOptions): Promise<T> {
  const { url, method = 'GET', data, params, skipAuth, skipAuthRedirect, silent } = options

  const header: Record<string, string> = {
    'Content-Type': 'application/json',
  }
  if (!skipAuth) {
    const token = getToken()
    if (token) {
      header.Authorization = `Bearer ${token}`
    }
    // 预览模式兜底：即使 token 取不到，也把演示账号带上，后端据此恢复登录态
    const previewAccount = getItem(PREVIEW_ACCOUNT_STORAGE_KEY)
    if (previewAccount) {
      header[PREVIEW_ACCOUNT_HEADER] = previewAccount
    }
  }

  return new Promise<T>((resolve, reject) => {
    uni.request({
      url: buildUrl(url, params),
      method,
      data,
      header,
      timeout: REQUEST_TIMEOUT,
      success: (res) => {
        const status = res.statusCode
        if (status >= 200 && status < 300) {
          resolve(res.data as T)
          return
        }
        const { code, message } = parseErrorMessage(res.data, `请求失败（${status}）`)
        if (status === 401) {
          // token 失效/丢失：先给**一次**自动重登的机会（预览模式下用上次的演示账号重新换 JWT），
          // 失败才跳登录页。注意必须限次，否则 "重登 -> 仍然 401 -> 再重登" 会变成死循环
          // （后端日志里会看到 preview-login 与 users/me 401 成对无限重复）。
          if (!skipAuthRedirect && !recoveryAttempted) {
            recoveryAttempted = true
            Promise.resolve(authRecoveryHandler ? authRecoveryHandler() : false)
              .then((restored) => {
                if (!restored) redirectToLogin()
              })
              .catch(() => redirectToLogin())
              .finally(() => {
                // 5 秒后允许下一次恢复尝试（正常使用不会频繁触发）
                setTimeout(() => {
                  recoveryAttempted = false
                }, 5000)
              })
          }
          reject({ statusCode: status, code, message } as ApiError)
          return
        }
        if (!silent) {
          uni.showToast({ title: message, icon: 'none' })
        }
        reject({ statusCode: status, code, message } as ApiError)
      },
      fail: (err) => {
        const message = (err && (err.errMsg as string)) || '网络连接失败，请检查网络'
        if (!silent) {
          uni.showToast({ title: message, icon: 'none' })
        }
        reject({ statusCode: 0, code: 'NETWORK_ERROR', message } as ApiError)
      },
    })
  })
}

export const http = {
  get: <T = unknown>(url: string, params?: RequestOptions['params'], opts?: Partial<RequestOptions>) =>
    request<T>({ url, method: 'GET', params, ...opts }),
  post: <T = unknown>(url: string, data?: RequestOptions['data'], opts?: Partial<RequestOptions>) =>
    request<T>({ url, method: 'POST', data, ...opts }),
  put: <T = unknown>(url: string, data?: RequestOptions['data'], opts?: Partial<RequestOptions>) =>
    request<T>({ url, method: 'PUT', data, ...opts }),
  delete: <T = unknown>(url: string, params?: RequestOptions['params'], opts?: Partial<RequestOptions>) =>
    request<T>({ url, method: 'DELETE', params, ...opts }),
}
