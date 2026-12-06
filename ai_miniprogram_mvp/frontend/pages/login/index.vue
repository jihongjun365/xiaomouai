<template>
  <view class="login-page">
    <view class="login-page__brand">
      <image class="login-page__logo" src="/static/logo.png" mode="aspectFit" />
      <text class="login-page__title">AI内容创作助手</text>
      <text class="login-page__subtitle">登录后即可开始创作图文、文案与视频</text>
    </view>

    <!-- 微信一键登录：小程序端调用 wx.login 换 code，这里展示的就是官方的绿色授权按钮形态 -->
    <view class="login-page__actions">
      <button class="wx-btn" :loading="loading" :disabled="loading" @tap="handleWechatLogin">
        <text v-if="!loading" class="wx-btn__icon">✓</text>
        <text class="wx-btn__text">{{ loading ? '正在登录…' : '微信一键登录' }}</text>
      </button>

      <!--
        H5 预览专用：浏览器里没有微信运行时，wx.login 拿不到 code。
        这里直接列出后端预览模式提供的演示账号，点一下就是一次"模拟微信登录"，
        登录后拿到的 JWT、用户信息、积分与作品逻辑与真实登录完全一致。
      -->
      <view v-if="previewAccounts.length" class="preview-block">
        <view class="preview-block__divider">
          <view class="preview-block__line"></view>
          <text class="preview-block__text">当前没有微信环境</text>
          <view class="preview-block__line"></view>
        </view>

        <view class="preview-block__tip">
          <text>
            用下面的演示账号模拟「微信一键登录」，登录后就是一个真实用户（同一账号数据会一直保留）。
            在微信开发者工具 / 真机里，上面的按钮会真正拉起微信授权。
          </text>
        </view>

        <view
          v-for="item in previewAccounts"
          :key="item.account"
          class="preview-account"
          :class="{ 'preview-account--loading': loadingAccount === item.account }"
          @tap="handlePreviewLogin(item)"
        >
          <text class="preview-account__avatar">{{ item.avatar_emoji }}</text>
          <view class="preview-account__info">
            <text class="preview-account__name">{{ item.nickname }}</text>
            <text class="preview-account__desc">
              {{ item.description }}{{ item.exists ? ' · 已有数据' : ' · 首次登录' }}
            </text>
          </view>
          <text class="preview-account__arrow">{{ loadingAccount === item.account ? '…' : '›' }}</text>
        </view>
      </view>

      <text v-else class="login-page__hint">
        微信开发者工具 / 真机中才能拉起微信授权；浏览器预览可先用演示账号登录。
      </text>
    </view>

    <view class="login-page__agreement">
      <text>登录即表示同意</text>
      <text class="login-page__link" @tap="showAgreement('用户协议')">《用户协议》</text>
      <text>与</text>
      <text class="login-page__link" @tap="showAgreement('隐私政策')">《隐私政策》</text>
    </view>
  </view>
</template>

<script setup lang="ts">
/**
 * 登录页。
 *
 * 两种登录入口，共用同一套后端用户体系：
 * 1. 微信一键登录按钮：微信小程序里调用 wx.login 换 code，再换 JWT（真实链路）；
 * 2. 演示账号列表（仅预览模式出现）：浏览器里没有微信运行时，点一下等价于
 *    "模拟一次微信一键登录"，由后端 /api/auth/preview-login 生成确定性 openid 后
 *    走与真实登录完全相同的建用户 + 签发 JWT 逻辑。
 */
import { onMounted, ref } from 'vue'
import { useUserStore } from '@/store/user'
import type { PreviewAccount } from '@/api/auth'

const loading = ref(false)
const loadingAccount = ref('')
const previewAccounts = ref<PreviewAccount[]>([])
const userStore = useUserStore()

onMounted(async () => {
  // 非预览模式（生产）下该接口是 404，fetchPreviewAccounts 会静默返回空数组，
  // 页面就只剩下"微信一键登录"按钮，不会有任何多余内容。
  previewAccounts.value = await userStore.fetchPreviewAccounts()
})

function goHome() {
  uni.reLaunch({ url: '/pages/index/index' })
}

/** 微信一键登录：小程序端拉起微信授权；无微信环境时由 store 自动降级到模拟登录。 */
async function handleWechatLogin() {
  if (loading.value) return
  loading.value = true
  try {
    await userStore.wechatLogin()
    uni.showToast({ title: '登录成功', icon: 'success' })
    setTimeout(goHome, 400)
  } catch (e) {
    console.error('[login] 登录失败', e)
    const detail = (e as { message?: string; errMsg?: string })?.message || (e as { errMsg?: string })?.errMsg
    uni.showModal({
      title: '登录失败',
      content: `后端返回：${detail || '未知错误'}`,
      showCancel: false,
    })
  } finally {
    loading.value = false
  }
}

/** 演示账号登录（仅预览模式）。 */
async function handlePreviewLogin(item: PreviewAccount) {
  if (loading.value || loadingAccount.value) return
  loadingAccount.value = item.account
  try {
    await userStore.wechatLogin({ account: item.account, nickname: item.nickname })
    uni.showToast({ title: `已登录：${item.nickname}`, icon: 'success' })
    setTimeout(goHome, 400)
  } catch (e) {
    console.error('[login] 演示账号登录失败', e)
    // 把真实原因显示出来，避免只有一句笼统提示、排查时无从下手
    const detail = (e as { message?: string; errMsg?: string })?.message || (e as { errMsg?: string })?.errMsg
    uni.showModal({
      title: '登录失败',
      content: `后端返回：${detail || '未知错误'}\n请确认后端 http://127.0.0.1:8000 正在运行。`,
      showCancel: false,
    })
  } finally {
    loadingAccount.value = ''
  }
}

function showAgreement(name: string) {
  uni.showModal({
    title: name,
    content: `${name}为演示占位内容，正式上线前需替换为法务审定的正式文本（这也是微信小程序审核的必过项）。`,
    showCancel: false,
  })
}
</script>

<style lang="scss" scoped>
.login-page {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: space-between;
  min-height: 100vh;
  padding: 120rpx 56rpx 60rpx;
  box-sizing: border-box;
  background: linear-gradient(180deg, #eef1ff 0%, #ffffff 55%);
}

.login-page__brand {
  display: flex;
  flex-direction: column;
  align-items: center;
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
  color: #1a1a1a;
}

.login-page__subtitle {
  font-size: 26rpx;
  color: #8a8a8a;
  text-align: center;
}

.login-page__actions {
  width: 100%;
  display: flex;
  flex-direction: column;
  align-items: center;
}

/* 微信官方授权按钮的视觉：绿色、圆角、带对勾图标 */
.wx-btn {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 100%;
  height: 96rpx;
  border: none;
  border-radius: 48rpx;
  background: #07c160;
  color: #ffffff;
  font-size: 32rpx;
  font-weight: 600;
  box-shadow: 0 12rpx 28rpx rgba(7, 193, 96, 0.28);
}

.wx-btn::after {
  border: none;
}

.wx-btn__icon {
  width: 40rpx;
  height: 40rpx;
  line-height: 40rpx;
  margin-right: 12rpx;
  border-radius: 50%;
  background: rgba(255, 255, 255, 0.24);
  text-align: center;
  font-size: 26rpx;
}

.wx-btn__text {
  color: #ffffff;
}

.login-page__hint {
  margin-top: 28rpx;
  font-size: 24rpx;
  color: #9a9a9a;
  text-align: center;
}

/* ---------------- 预览模式：演示账号 ---------------- */
.preview-block {
  width: 100%;
  margin-top: 48rpx;
}

.preview-block__divider {
  display: flex;
  align-items: center;
  margin-bottom: 24rpx;
}

.preview-block__line {
  flex: 1;
  height: 1px;
  background: #e6e8f0;
}

.preview-block__text {
  margin: 0 20rpx;
  font-size: 24rpx;
  color: #9aa0b4;
  white-space: nowrap;
}

.preview-block__tip {
  margin-bottom: 24rpx;
  padding: 20rpx 24rpx;
  border-radius: 16rpx;
  background: #f4f6ff;
  font-size: 23rpx;
  line-height: 1.6;
  color: #5a6285;
}

.preview-account {
  display: flex;
  align-items: center;
  padding: 24rpx 28rpx;
  margin-bottom: 20rpx;
  border-radius: 20rpx;
  background: #ffffff;
  border: 1px solid #eceef6;
  box-shadow: 0 6rpx 18rpx rgba(74, 108, 247, 0.06);
}

.preview-account--loading {
  opacity: 0.6;
}

.preview-account__avatar {
  width: 72rpx;
  height: 72rpx;
  margin-right: 20rpx;
  border-radius: 50%;
  background: #f4f6ff;
  text-align: center;
  line-height: 72rpx;
  font-size: 38rpx;
}

.preview-account__info {
  flex: 1;
  display: flex;
  flex-direction: column;
}

.preview-account__name {
  font-size: 30rpx;
  font-weight: 600;
  color: #1a1a1a;
}

.preview-account__desc {
  margin-top: 6rpx;
  font-size: 22rpx;
  color: #8a90a6;
}

.preview-account__arrow {
  font-size: 36rpx;
  color: #b9bfd4;
}

.login-page__agreement {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  align-items: center;
  font-size: 22rpx;
  color: #9a9a9a;
  line-height: 1.8;
}

.login-page__link {
  color: #4a6cf7;
}
</style>
