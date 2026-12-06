<template>
  <view class="profile-page">
    <view class="profile-page__header">
      <image class="profile-page__avatar" :src="userInfo?.avatar_url || '/static/default-avatar.png'" mode="aspectFill" />
      <view class="profile-page__info">
        <text class="profile-page__nickname">{{ userInfo?.nickname || '未设置昵称' }}</text>
        <view class="profile-page__id-row" @tap="copyUserId">
          <text class="profile-page__id">ID: {{ userInfo?.id ?? '-' }}</text>
          <text class="profile-page__copy">复制</text>
        </view>
      </view>
    </view>

    <view class="profile-page__credit-card" @tap="goLedger">
      <view>
        <text class="profile-page__credit-label">积分余额</text>
        <text class="profile-page__credit-value">{{ creditBalance }}</text>
      </view>
      <view class="profile-page__credit-actions">
        <text class="profile-page__credit-link">查看流水 &gt;</text>
        <button size="mini" type="primary" @tap.stop="goRecharge">充值</button>
      </view>
    </view>

    <view class="profile-page__section">
      <view class="profile-page__section-title" @tap="goWorks">
        <text>我的作品</text>
        <text class="profile-page__section-more">查看全部 &gt;</text>
      </view>
      <view class="profile-page__work-types">
        <view class="profile-page__work-type" @tap="goWorks('image')">
          <text class="profile-page__work-icon">🖼</text>
          <text>图片</text>
        </view>
        <view class="profile-page__work-type" @tap="goWorks('text')">
          <text class="profile-page__work-icon">📝</text>
          <text>文案</text>
        </view>
        <view class="profile-page__work-type" @tap="goWorks('video')">
          <text class="profile-page__work-icon">🎬</text>
          <text>视频</text>
        </view>
      </view>
    </view>

    <view class="profile-page__menu">
      <view class="profile-page__menu-item" @tap="goSkills">
        <text>⚡ 技能广场</text>
      </view>
      <view class="profile-page__menu-item" @tap="logout">
        <text>🚪 退出登录</text>
      </view>
    </view>
  </view>
</template>

<script setup lang="ts">
/**
 * pages/profile/index.vue —— 个人中心页。
 * 头像/昵称/数字ID（点击复制）、积分余额展示（点击查看流水）、我的作品入口（分类）。
 */
import { computed, onMounted } from 'vue'
import { useUserStore } from '@/store/user'

const userStore = useUserStore()
const userInfo = computed(() => userStore.userInfo)
const creditBalance = computed(() => userStore.creditBalance)

onMounted(() => {
  if (!userInfo.value) {
    userStore.fetchUserInfo().catch(() => undefined)
  } else {
    userStore.refreshBalance().catch(() => undefined)
  }
})

function copyUserId() {
  if (!userInfo.value) return
  uni.setClipboardData({
    data: String(userInfo.value.id),
    success: () => {
      uni.showToast({ title: '已复制', icon: 'success' })
    },
  })
}

function goLedger() {
  uni.navigateTo({ url: '/pages/credits/ledger' })
}

function goRecharge() {
  uni.navigateTo({ url: '/pages/recharge/index' })
}

function goWorks(type?: string) {
  const url = type ? `/pages/works/index?type=${type}` : '/pages/works/index'
  uni.navigateTo({ url })
}

function goSkills() {
  uni.navigateTo({ url: '/pages/skills/index' })
}

function logout() {
  uni.showModal({
    title: '退出登录',
    content: '确认退出当前账号吗？',
    success: (res) => {
      if (!res.confirm) return
      userStore.logout()
      uni.reLaunch({ url: '/pages/login/index' })
    },
  })
}
</script>

<style lang="scss" scoped>
.profile-page {
  min-height: 100vh;
  background: #f5f6fa;
  padding-bottom: 40rpx;
}

.profile-page__header {
  display: flex;
  align-items: center;
  padding: 60rpx 32rpx 40rpx;
  background: linear-gradient(180deg, #eef1ff 0%, #f5f6fa 100%);
}

.profile-page__avatar {
  width: 128rpx;
  height: 128rpx;
  border-radius: 50%;
  margin-right: 24rpx;
  background: #e0e0e0;
}

.profile-page__nickname {
  display: block;
  font-size: 34rpx;
  font-weight: 700;
  margin-bottom: 10rpx;
}

.profile-page__id-row {
  display: flex;
  align-items: center;
  gap: 12rpx;
}

.profile-page__id {
  font-size: 24rpx;
  color: #8a8a8a;
}

.profile-page__copy {
  font-size: 22rpx;
  color: #4a6cf7;
  border: 1rpx solid #4a6cf7;
  border-radius: 20rpx;
  padding: 2rpx 12rpx;
}

.profile-page__credit-card {
  margin: 0 24rpx 24rpx;
  background: #fff;
  border-radius: 16rpx;
  padding: 28rpx 24rpx;
  display: flex;
  justify-content: space-between;
  align-items: center;
  box-shadow: 0 2rpx 8rpx rgba(0, 0, 0, 0.04);
}

.profile-page__credit-label {
  display: block;
  font-size: 24rpx;
  color: #8a8a8a;
  margin-bottom: 8rpx;
}

.profile-page__credit-value {
  display: block;
  font-size: 40rpx;
  font-weight: 700;
  color: #4a6cf7;
}

.profile-page__credit-actions {
  display: flex;
  align-items: center;
  gap: 16rpx;
}

.profile-page__credit-link {
  font-size: 22rpx;
  color: #8a8a8a;
}

.profile-page__section {
  margin: 0 24rpx 24rpx;
  background: #fff;
  border-radius: 16rpx;
  padding: 24rpx;
  box-shadow: 0 2rpx 8rpx rgba(0, 0, 0, 0.04);
}

.profile-page__section-title {
  display: flex;
  justify-content: space-between;
  font-size: 28rpx;
  font-weight: 600;
  margin-bottom: 20rpx;
}

.profile-page__section-more {
  font-size: 22rpx;
  color: #8a8a8a;
  font-weight: 400;
}

.profile-page__work-types {
  display: flex;
  justify-content: space-around;
}

.profile-page__work-type {
  display: flex;
  flex-direction: column;
  align-items: center;
  font-size: 24rpx;
  color: #595959;
  gap: 8rpx;
}

.profile-page__work-icon {
  font-size: 44rpx;
}

.profile-page__menu {
  margin: 0 24rpx;
  background: #fff;
  border-radius: 16rpx;
  overflow: hidden;
  box-shadow: 0 2rpx 8rpx rgba(0, 0, 0, 0.04);
}

.profile-page__menu-item {
  padding: 28rpx 24rpx;
  font-size: 28rpx;
  border-bottom: 1rpx solid #ebebeb;

  &:last-child {
    border-bottom: none;
  }
}
</style>
