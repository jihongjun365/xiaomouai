<template>
  <view class="login-page">
    <image class="login-page__logo" src="/static/logo.png" mode="aspectFit" />
    <text class="login-page__title">AI内容创作助手</text>
    <text class="login-page__subtitle">登录后即可开始创作图文、文案与视频</text>
    <button class="login-page__btn" type="primary" :loading="loading" @tap="handleLogin">
      微信一键登录
    </button>
  </view>
</template>

<script setup lang="ts">
/**
 * 登录页：当静默登录（App.vue onLaunch 中的 silentLogin）失败，
 * 或 token 过期被 utils/request.ts 自动重定向过来时展示。
 * 微信小程序登录规范要求用户态的头像/昵称需用户主动点击按钮触发
 * （wx.getUserProfile 等），这里以“微信一键登录”按钮承载该动作。
 */
import { ref } from 'vue'
import { useUserStore } from '@/store/user'

const loading = ref(false)
const userStore = useUserStore()

async function handleLogin() {
  loading.value = true
  try {
    await userStore.silentLogin()
    uni.showToast({ title: '登录成功', icon: 'success' })
    setTimeout(() => {
      uni.reLaunch({ url: '/pages/index/index' })
    }, 400)
  } catch (e) {
    console.error('[login] 登录失败', e)
    uni.showToast({ title: '登录失败，请重试', icon: 'none' })
  } finally {
    loading.value = false
  }
}
</script>

<style lang="scss" scoped>
.login-page {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  height: 100vh;
  padding: 0 80rpx;
  box-sizing: border-box;
  background: linear-gradient(180deg, #eef1ff 0%, #ffffff 60%);
}

.login-page__logo {
  width: 160rpx;
  height: 160rpx;
  margin-bottom: 40rpx;
  border-radius: 32rpx;
}

.login-page__title {
  font-size: 40rpx;
  font-weight: 700;
  margin-bottom: 16rpx;
}

.login-page__subtitle {
  font-size: 26rpx;
  color: #8a8a8a;
  margin-bottom: 80rpx;
  text-align: center;
}

.login-page__btn {
  width: 100%;
}
</style>
