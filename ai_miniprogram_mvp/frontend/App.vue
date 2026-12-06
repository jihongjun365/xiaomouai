<script setup lang="ts">
import { onLaunch, onShow } from '@dcloudio/uni-app'
import { useUserStore } from '@/store/user'

// 小程序启动时尝试静默登录（wx.login -> 后端 /api/auth/wx-login），
// 便于首次进入即可直接使用，无需每个页面单独判断登录态。
onLaunch(() => {
  const userStore = useUserStore()
  userStore.silentLogin().catch((err) => {
    console.warn('[App] 静默登录失败，稍后将在需要登录的页面引导用户手动登录', err)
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
