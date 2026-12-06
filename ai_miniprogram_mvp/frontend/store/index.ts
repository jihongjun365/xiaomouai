/**
 * store/index.ts —— Pinia 入口，统一导出各 store 模块，
 * 方便页面 `import { useUserStore } from '@/store'` 一处引入。
 */
export { useUserStore } from './user'
