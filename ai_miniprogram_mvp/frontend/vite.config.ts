import { defineConfig } from 'vite'
import uni from '@dcloudio/vite-plugin-uni'

// 后端地址：默认本机 FastAPI 的 8000 端口，可用环境变量覆盖
// （例如 BACKEND_ORIGIN=http://127.0.0.1:8100 npm run dev:h5）。
const backendOrigin = process.env.BACKEND_ORIGIN || 'http://127.0.0.1:8000'

// Uni-app 官方 Vite 配置，编译目标由 CLI 参数 `-p mp-weixin` 决定，无需在此单独区分平台。
export default defineConfig({
  plugins: [uni()],
  /**
   * 必须把 uview-plus 排除在依赖预打包（esbuild optimizeDeps）之外。
   *
   * 原因：uview-plus 3.8 在 H5 端靠 import.meta.glob 遍历 components 目录（glob 模式为
   * "u-x 目录 / u-x.vue 文件"）来注册全部组件。一旦被预打包成 CJS，这个编译期宏在预打包
   * 产物里保持不变，浏览器执行时
   * `import.meta.glob` 不是函数 → 组件注册表为空；同时 vite 会把该依赖标记成
   * `\0uview-plus` / `/@id/__x00__uview-plus` 这类虚拟 id（带 NUL 前缀），后续任何请求
   * 命中它就会报：
   *   The argument 'path' must be a string, Uint8Array, or URL without null bytes.
   *   Received '\x00uview-plus'
   * 并且 HMR 重新解析时（编辑文件、刷新页面）100% 复现，页面就只剩下错误遮罩。
   *
   * 排除后 uview-plus 源码走正常的 vite 插件流水线，glob 由 vite 自身展开成 143 个组件的
   * 静态 import，组件注册和主题系统才能正常工作。
   */
  optimizeDeps: {
    exclude: ['uview-plus'],
  },
  server: {
    host: '0.0.0.0', // 允许通过沙箱/容器的预览域名访问
    port: 5173,
    strictPort: false,
    // 平台预览是通过别的主机名反代进来的，放开 Host 校验避免 403/被拒。
    allowedHosts: true,
    proxy: {
      /**
       * H5 预览时请求统一走同源 /__backend__/api/...，由这里去掉前缀转发给本地 FastAPI，
       * 避免浏览器直连 127.0.0.1 的跨域/回环问题。
       *
       * 为什么不用 /api 前缀：本项目前端源码目录本身就叫 api/（api/auth.ts、api/user.ts ...），
       * `import '@/api/auth'` 编译后是 `/api/auth.ts`，如果直接代理 /api，vite 的模块请求会被
       * 一起转到后端并返回 404，页面直接白屏。用一个后端不可能占用的前缀最稳。
       */
      '/__backend__': {
        target: backendOrigin,
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/__backend__/, ''),
        // SSE 流式接口需要关闭响应缓冲
        configure: (proxy) => {
          proxy.on('proxyRes', (proxyRes) => {
            if (String(proxyRes.headers['content-type'] || '').includes('text/event-stream')) {
              proxyRes.headers['cache-control'] = 'no-cache'
            }
          })
        },
      },
      '/uploads': {
        target: backendOrigin,
        changeOrigin: true,
      },
      '/admin': {
        target: backendOrigin,
        changeOrigin: true,
      },
    },
  },
})
