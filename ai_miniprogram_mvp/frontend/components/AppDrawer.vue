<template>
  <view v-if="visible" class="drawer-mask" @tap="emit('close')">
    <view class="drawer" @tap.stop>
      <view class="drawer__user">
        <image class="drawer__avatar" :src="avatarUrl || '/static/default-avatar.png'" mode="aspectFill" />
        <view class="drawer__user-info">
          <text class="drawer__nickname">{{ nickname || '未登录' }}</text>
          <view class="drawer__id-row" @tap.stop="copyDigitalId">
            <text class="drawer__id">ID: {{ digitalId || '-' }}</text>
            <text class="drawer__id-copy-icon">⧉</text>
          </view>
        </view>
      </view>

      <view class="drawer__menu">
        <view class="drawer__menu-item" @tap="go('/pages/index/index')">
          <text class="drawer__menu-icon">+</text>
          <text>新对话</text>
        </view>
        <view class="drawer__menu-item" @tap="goHistory">
          <text class="drawer__menu-icon">🕐</text>
          <text>历史对话</text>
        </view>
        <view class="drawer__menu-item" @tap="go('/pages/works/index')">
          <text class="drawer__menu-icon">🖼</text>
          <text>我的作品</text>
        </view>
      </view>

      <view class="drawer__divider"></view>

      <view class="drawer__menu">
        <view class="drawer__menu-item" @tap="go('/pages/skills/index')">
          <text class="drawer__menu-icon">⚡</text>
          <text>技能广场</text>
        </view>
        <!-- 团队管理/内容监控对应 PRD F-18（B端团队版，P2/V2.0），本次范围外，
             暂时置灰不可点，避免用户点击后无任何反馈；接口就位后替换为真实跳转。 -->
        <view class="drawer__menu-item drawer__menu-item--disabled" @tap="showComingSoon">
          <text class="drawer__menu-icon">👥</text>
          <text>团队管理</text>
        </view>
        <view class="drawer__menu-item drawer__menu-item--disabled" @tap="showComingSoon">
          <text class="drawer__menu-icon">📊</text>
          <text>内容监控</text>
        </view>
      </view>

      <view class="drawer__divider"></view>

      <view class="drawer__menu">
        <view class="drawer__menu-item" @tap="goLedger">
          <text class="drawer__menu-icon">💠</text>
          <text>我的积分</text>
          <text class="drawer__badge">{{ creditBalance }}</text>
        </view>
        <!-- 做任务领积分对应 PRD F-15（签到/分享任务，P1/V1.1），本次范围外。 -->
        <view class="drawer__menu-item drawer__menu-item--disabled" @tap="showComingSoon">
          <text class="drawer__menu-icon">🎁</text>
          <text>做任务领积分</text>
        </view>
        <view class="drawer__menu-item" @tap="goRecharge">
          <text class="drawer__menu-icon">✨</text>
          <text class="drawer__menu-text--highlight">开通会员</text>
        </view>
      </view>

      <view class="drawer__divider"></view>

      <!-- 邀请好友对应 PRD F-17（邀请裂变，P1/V1.2），本次范围外，先占位。 -->
      <view class="drawer__menu">
        <view class="drawer__menu-item drawer__menu-item--disabled" @tap="showComingSoon">
          <text class="drawer__menu-icon">⤴</text>
          <text>邀请好友</text>
        </view>
      </view>
    </view>
  </view>
</template>

<script setup lang="ts">
/**
 * AppDrawer —— 首页左侧抽屉菜单。
 * 布局参考同类产品的抽屉结构：用户信息 -> 新对话/历史/作品 -> 技能/团队/监控 ->
 * 积分/任务/会员 -> 邀请好友，分组之间用分隔线隔开。
 *
 * digitalId 是展示给用户的独立数字ID（非数据库自增主键），
 * 由父组件传入 userStore 中的展示用ID字段，避免把内部主键当对外ID暴露。
 */
const props = defineProps<{
  visible: boolean
  nickname?: string | null
  avatarUrl?: string | null
  digitalId?: string | number | null
  creditBalance?: number
}>()

const emit = defineEmits<{
  (e: 'close'): void
}>()

function go(url: string) {
  emit('close')
  uni.navigateTo({ url })
}

function goHistory() {
  // 历史对话列表页面本次未在范围内单独实现，先复用对话创作台入口。
  // 如需要独立的历史会话列表页，可基于 GET /api/conversations 分页接口新建页面。
  go('/pages/index/index')
}

function goLedger() {
  go('/pages/credits/ledger')
}

function goRecharge() {
  go('/pages/recharge/index')
}

function copyDigitalId() {
  if (!props.digitalId) return
  uni.setClipboardData({
    data: String(props.digitalId),
    success: () => {
      uni.showToast({ title: '已复制', icon: 'success' })
    },
  })
}

function showComingSoon() {
  uni.showToast({ title: '功能即将上线', icon: 'none' })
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
  width: 75vw;
  height: 100%;
  background: #fff;
  padding-top: calc(var(--status-bar-height, 20px) + 40rpx);
  box-sizing: border-box;
  overflow-y: auto;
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

.drawer__user-info {
  flex: 1;
  min-width: 0;
}

.drawer__nickname {
  display: block;
  font-size: 30rpx;
  font-weight: 600;
  margin-bottom: 6rpx;
}

.drawer__id-row {
  display: flex;
  align-items: center;
  gap: 8rpx;
}

.drawer__id {
  font-size: 24rpx;
  color: #8a8a8a;
}

.drawer__id-copy-icon {
  font-size: 22rpx;
  color: #b0b0b0;
}

.drawer__divider {
  height: 1rpx;
  background: #ebebeb;
  margin: 0 32rpx;
}

.drawer__menu {
  padding: 12rpx 0;
}

.drawer__menu-item {
  display: flex;
  align-items: center;
  padding: 24rpx 32rpx;
  font-size: 28rpx;
  color: #1a1a1a;
  gap: 20rpx;

  &:active {
    background: #f5f6fa;
  }

  &--disabled {
    opacity: 0.45;
  }
}

.drawer__menu-icon {
  font-size: 30rpx;
  width: 36rpx;
  text-align: center;
  flex-shrink: 0;
}

.drawer__menu-text--highlight {
  color: #4a6cf7;
  font-weight: 600;
}

.drawer__badge {
  margin-left: auto;
  font-size: 24rpx;
  color: #4a6cf7;
  background: #eef1ff;
  border-radius: 20rpx;
  padding: 4rpx 16rpx;
}
</style>
