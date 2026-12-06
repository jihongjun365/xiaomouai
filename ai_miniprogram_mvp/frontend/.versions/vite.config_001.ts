import { defineConfig } from 'vite'
import uni from '@dcloudio/vite-plugin-uni'

// Uni-app 官方 Vite 配置，编译目标由 CLI 参数 `-p mp-weixin` 决定，无需在此单独区分平台。
export default defineConfig({
  plugins: [uni()],
})
