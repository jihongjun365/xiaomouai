import { defineConfig } from 'vite'
import uni from '@dcloudio/vite-plugin-uni'

// 后端地址：默认本机 FastAPI 的 8000 端口，可用环境变量覆盖
// （例如 BACKEND_ORIGIN=http://127.0.0.1:8100 npm run dev:h5）。
const backendOrigin = process.env.BACKEND_ORIGIN || 'http://127.0.0.1:8000'

// Uni-app 官方 Vite 配置，编译目标由 CLI 参数 `-p mp-weixin` 决定，无需在此单独区分平台。
export default defineConfig({
  plugins: [uni()],
  server: {
    host: '0.0.0.0', // 允许通过沙箱/容器的预览域名访问
    port: 5173,
    strictPort: false,
    // 平台预览是通过别的主机名反代进来的，放开 Host 校验避免 403/被拒。
    allowedHosts: true,
    proxy: {
      // H5 预览时 utils/config.ts 的 BASE_URL 为空，请求走同源 /api，
      // 由这里转发给本地 FastAPI，避免浏览器直连 127.0.0.1 的跨域/回环问题。
      '/api': {
        target: backendOrigin,
        changeOrigin: true,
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
