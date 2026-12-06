<script setup lang="ts">
import { onLaunch, onShow } from '@dcloudio/uni-app'
import { useUserStore } from '@/store/user'

// 启动时恢复登录态，优先顺序：
// 1. 本地已有 token -> 直接刷新用户信息（正常情况）；
// 2. 本地没有 token，但之前登录过 -> 用上次的演示账号自动重新登录。
//    预览面板是第三方 iframe，浏览器可能拦截 localStorage，刷新后读不到上次的 token，
//    这时自动重登可以避免"一打开就 401、看起来像登录不上"；
// 3. 都没命中 -> 保持未登录，交给登录页引导用户主动登录。
onLaunch(() => {
  const userStore = useUserStore()
  userStore
    .silentLogin()
    .catch(async () => {
      const restored = await userStore.reLoginIfPossible()
      if (!restored) {
        console.warn('[App] 尚未登录，将在登录页引导用户主动登录')
      }
    })
})

onShow(() => {
  // 预留：从后台恢复时可在此刷新积分余额等信息。
})
</script>

<style lang="scss">
/* 引入 uView Plus 全局样式，必须在 App.vue 中全局引入一次 */
@import 'uview-plus/index.scss';
@import './uni.scss';

page {
  background-color: $uni-bg-color;
  height: 100%;
  font-family: -apple-system, 'Helvetica Neue', Helvetica, 'PingFang SC', 'Hiragino Sans GB', 'Microsoft YaHei',
    Arial, sans-serif;
}
</style>
