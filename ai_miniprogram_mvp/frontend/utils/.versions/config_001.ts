/**
 * 全局配置文件：后端域名、超时时间等。
 *
 * ⚠️ 需要替换的位置：
 * 1. BASE_URL —— 替换为你后端 FastAPI 服务的真实域名（正式环境必须是 HTTPS，
 *    且已在微信公众平台「开发管理 -> 开发设置 -> 服务器域名」的 request 合法域名列表中配置）。
 * 2. 本地开发可先用 http://127.0.0.1:8000 之类的地址，并在微信开发者工具的
 *    「详情 -> 本地设置」中勾选“不校验合法域名、web-view（业务域名）、TLS 版本以及 HTTPS 证书”。
 */
export const BASE_URL = 'https://your-backend-domain.example.com' // TODO: 替换为真实后端域名

// SSE 流式接口的完整地址前缀（与 BASE_URL 相同，拆分出来方便 utils/sse.ts 单独引用）。
export const SSE_BASE_URL = BASE_URL

// 请求默认超时时间（毫秒）。
export const REQUEST_TIMEOUT = 15000

// 本地存储中 token / 用户信息的 key，集中管理避免拼写不一致。
export const STORAGE_KEYS = {
  TOKEN: 'ai_app_access_token',
  USER_INFO: 'ai_app_user_info',
} as const
