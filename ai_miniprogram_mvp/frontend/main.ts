import { createSSRApp } from 'vue'
import { createPinia } from 'pinia'
import uviewPlus from 'uview-plus'
import App from './App.vue'

/**
 * Uni-app (Vue3) 应用入口。
 * createApp 返回值需要包含 app 实例本身，供 uni-app 编译器注入小程序生命周期。
 */
export function createApp() {
  const app = createSSRApp(App)
  const pinia = createPinia()
  app.use(pinia)
  app.use(uviewPlus)
  return { app }
}
