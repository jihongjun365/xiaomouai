/**
 * utils/storage.ts —— 安全版本地存储（内存优先 + 平台存储尽力而为）。
 *
 * 为什么需要它：
 * 1. **存储会被浏览器直接拦截**：本项目的 H5 预览是嵌在预览面板（第三方 iframe）里打开的，
 *    Safari / Chrome 的"阻止跨站跟踪"、隐身模式、`storage-access` 受限等场景下，
 *    iframe 内访问 `localStorage` 会抛 `SecurityError`。uni-h5 的 `uni.setStorageSync`
 *    内部就是包了一层 localStorage，同样会抛错；`uni.getStorageSync` 则会**静默返回空串**。
 * 2. 直接后果：登录接口明明成功返回了 JWT，但 token 写不进存储，后续所有请求都取不到
 *    token → 后端全部 401 → 用户看到的就是"登录不了"。后端日志里表现为
 *    `POST /api/auth/preview-login 200` 紧跟一串 `GET /api/users/me 401`。
 * 3. 小程序端 `uni.setStorageSync` 是稳定可用的，所以这里保留它作为持久化层，
 *    只是**不再把它当作唯一来源**：内存里的值永远是最新的，页面刷新后才依赖持久化层。
 *
 * 行为约定：
 * - `setItem` 一定成功（先写内存），持久化失败只会导致"刷新后需要重新登录"，不会报错；
 * - `getItem` 读不到时返回空串，绝不抛异常；
 * - `isPersistent()` 用于在界面上提示"当前环境无法长期保存登录态"。
 */

/** 进程内缓存：同一页面生命周期内（含多次路由跳转）一定有效。 */
const memory = new Map<string, string>()

/** 探测持久化能力的结果缓存（null = 尚未探测）。 */
let persistentAvailable: boolean | null = null

/** 探测当前环境能否真正持久化（写 -> 读 -> 删 全链路探测）。 */
export function isPersistent(): boolean {
  if (persistentAvailable !== null) return persistentAvailable
  try {
    const probeKey = '__storage_probe__'
    uni.setStorageSync(probeKey, 'ok')
    const readBack = uni.getStorageSync(probeKey)
    uni.removeStorageSync(probeKey)
    persistentAvailable = readBack === 'ok'
  } catch {
    // 第三方 iframe / 隐身模式 / 用户禁用站点数据都会走到这里
    persistentAvailable = false
  }
  return persistentAvailable
}

export function getItem(key: string): string {
  const cached = memory.get(key)
  if (cached !== undefined) return cached
  if (!isPersistent()) return ''
  try {
    const value = uni.getStorageSync(key)
    if (typeof value === 'string' && value) {
      memory.set(key, value)
      return value
    }
    return ''
  } catch {
    return ''
  }
}

export function setItem(key: string, value: string): void {
  // 内存永远先写入：即使持久化被拦截，当前页面/路由内的登录态也是有效的
  memory.set(key, value)
  if (!isPersistent()) return
  try {
    uni.setStorageSync(key, value)
  } catch {
    // 持久化失败（配额、权限），降级为仅内存有效，不影响本次使用
    persistentAvailable = false
  }
}

export function removeItem(key: string): void {
  memory.delete(key)
  if (!isPersistent()) return
  try {
    uni.removeStorageSync(key)
  } catch {
    persistentAvailable = false
  }
}
