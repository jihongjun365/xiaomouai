<template>
  <view v-if="visible" class="drawer-mask" @tap="emit('close')">
    <view class="drawer" @tap.stop>
      <view class="drawer__user">
        <image class="drawer__avatar" :src="avatarUrl || '/static/default-avatar.png'" mode="aspectFill" />
        <view class="drawer__user-info">
          <text class="drawer__nickname">{{ nickname || '未登录' }}</text>
          <text class="drawer__credit">积分余额：{{ creditBalance }}</text>
        </view>
      </view>
      <view class="drawer__menu">
        <view class="drawer__menu-item" @tap="go('/pages/index/index')">
          <text>💬 AI对话创作台</text>
        </view>
        <view class="drawer__menu-item" @tap="go('/pages/skills/index')">
          <text>⚡ 技能广场</text>
        </view>
        <view class="drawer__menu-item" @tap="go('/pages/inspiration/index')">
          <text>✨ 灵感广场</text>
        </view>
        <view class="drawer__menu-item" @tap="go('/pages/works/index')">
          <text>🖼 我的作品</text>
        </view>
        <view class="drawer__menu-item" @tap="go('/pages/profile/index')">
          <text>👤 个人中心</text>
        </view>
      </view>
    </view>
  </view>
</template>

<script setup lang="ts">
/** AppDrawer —— 首页左侧抽屉菜单。 */
defineProps<{
  visible: boolean
  nickname?: string | null
  avatarUrl?: string | null
  creditBalance?: number
}>()

const emit = defineEmits<{
  (e: 'close'): void
}>()

function go(url: string) {
  emit('close')
  uni.navigateTo({ url })
}
</script>

<style lang="scss" scoped>
.drawer-mask {
  position: fixed;
  left: 0;
  right: 0;
  top: 0;
  bottom: 0;
  background: rgba(0, 0, 0, 0.4);
  z-index: 999;
  display: flex;
}

.drawer {
  width: 70vw;
  height: 100%;
  background: #fff;
  padding-top: calc(var(--status-bar-height, 20px) + 40rpx);
  box-sizing: border-box;
}

.drawer__user {
  display: flex;
  align-items: center;
  padding: 0 32rpx 32rpx;
  border-bottom: 1rpx solid #ebebeb;
}

.drawer__avatar {
  width: 96rpx;
  height: 96rpx;
  border-radius: 50%;
  margin-right: 20rpx;
  background: #e0e0e0;
}

.drawer__nickname {
  display: block;
  font-size: 30rpx;
  font-weight: 600;
  margin-bottom: 6rpx;
}

.drawer__credit {
  display: block;
  font-size: 24rpx;
  color: #8a8a8a;
}

.drawer__menu {
  padding: 16rpx 0;
}

.drawer__menu-item {
  padding: 28rpx 32rpx;
  font-size: 28rpx;
  color: #1a1a1a;

  &:active {
    background: #f5f6fa;
  }
}
</style>
