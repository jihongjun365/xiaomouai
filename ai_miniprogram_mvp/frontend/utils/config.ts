/**
 * 全局配置文件：后端域名、超时时间等。
 *
 * ⚠️ 需要替换的位置：
 * 1. BASE_URL —— 替换为你后端 FastAPI 服务的真实域名（正式环境必须是 HTTPS，
 *    且已在微信公众平台「开发管理 -> 开发设置 -> 服务器域名」的 request 合法域名列表中配置）。
 * 2. 本地开发可先用 http://127.0.0.1:8000 之类的地址，并在微信开发者工具的
 *    「详情 -> 本地设置」中勾选“不校验合法域名、web-view（业务域名）、TLS 版本以及 HTTPS 证书”。
 *
 * 三种运行方式对应的 BASE_URL 取值：
 * - 微信小程序 + 本机后端（微信开发者工具）：`http://127.0.0.1:8000`
 * - 浏览器 H5 预览（npm run dev:h5）：用 dev 代理模式 `H5_DEV_PROXY_MODE = true`，
 *   见下方说明，此时 BASE_URL 为同源的 `/__backend__`，由 vite 代理转发到后端。
 * - 云端沙箱 / 手机真机预览：填后端的完整公网地址（必须 HTTPS）。
 */

/**
 * 是否使用 H5 开发代理模式（仅对 `npm run dev:h5` 生效）。
 *
 * 浏览器里直接请求 http://127.0.0.1:8000 会遇到跨域与“回环地址”限制（尤其是通过
 * Arena / 云端沙箱的预览域名打开时，用户浏览器的 127.0.0.1 并不是后端所在机器），
 * 因此 H5 预览改为：请求发往同源的 `/__backend__/api/...`，由 vite.config.ts 的
 * devServer.proxy 去掉前缀后转发到本地 FastAPI（默认 http://127.0.0.1:8000，
 * 可用环境变量 BACKEND_ORIGIN 覆盖）。
 *
 * 编译到微信小程序（mp-weixin）时，这个开关不生效，仍然使用下面的 BASE_URL，
 * 保证小程序真机/开发者工具的直接 HTTP 调用行为不受影响。
 */
export const H5_DEV_PROXY_MODE = true

/**
 * H5 代理模式下 BASE_URL 指向同源的 `/__backend__`（vite devServer 会去掉该前缀并转发到
 * 本地 FastAPI）；否则为后端完整地址。
 *
 * 这里不能用空字符串走同源 `/api`：前端源码里本身就有 api/ 目录（api/auth.ts 等），
 * `import '@/api/auth'` 编译后是 `/api/auth.ts`，把 /api 直接代理到后端会让这些模块请求
 * 404、页面白屏；用 /__backend__ 前缀可以和后端 /api 路径拼接，同时不会撞上源码路径。
 */
// #ifdef H5
export const BASE_URL = H5_DEV_PROXY_MODE ? '/__backend__' : 'http://127.0.0.1:8000'
// #endif
// #ifndef H5
export const BASE_URL = 'http://127.0.0.1:8000'
// #endif

// SSE 流式接口的完整地址前缀（与 BASE_URL 相同，拆分出来方便 utils/sse.ts 单独引用）。
export const SSE_BASE_URL = BASE_URL

// 请求默认超时时间（毫秒）。
export const REQUEST_TIMEOUT = 15000

// 本地存储中 token / 用户信息的 key，集中管理避免拼写不一致。
export const STORAGE_KEYS = {
  TOKEN: 'ai_app_access_token',
  USER_INFO: 'ai_app_user_info',
} as const
