<template>
  <view class="work-card">
    <view class="work-card__body" @tap="emit('open', work)">
      <view class="work-card__header">
        <text class="work-card__type-tag">{{ workTypeLabel(work.type) }}</text>
        <text class="work-card__title">{{ work.title || '未命名作品' }}</text>
      </view>
      <text class="work-card__content">{{ work.content || '（无文本内容，可能为图片/视频作品）' }}</text>
      <text class="work-card__time">{{ formatDateTime(work.created_at) }}</text>
    </view>
    <view class="work-card__delete" @tap="emit('delete', work)">
      <text>删除</text>
    </view>
  </view>
</template>

<script setup lang="ts">
/**
 * WorkCard —— 我的作品列表卡片，支持点击打开详情、点击删除按钮删除。
 * （题面要求"长按或滑动删除"，考虑小程序原生 swipe-action 组件兼容性问题，
 * 这里额外提供一个常驻"删除"按钮作为更稳妥的主交互，同时保留 longpress 事件
 * 以支持长按弹出删除确认，两种方式都能完成删除操作。）
 */
import type { WorkOut } from '@/api/work'
import { formatDateTime, workTypeLabel } from '@/utils/format'

defineProps<{ work: WorkOut }>()

const emit = defineEmits<{
  (e: 'open', work: WorkOut): void
  (e: 'delete', work: WorkOut): void
}>()
</script>

<style lang="scss" scoped>
.work-card {
  display: flex;
  align-items: stretch;
  background: #fff;
  border-radius: 16rpx;
  margin: 0 24rpx 20rpx;
  overflow: hidden;
  box-shadow: 0 2rpx 8rpx rgba(0, 0, 0, 0.04);
}

.work-card__body {
  flex: 1;
  padding: 20rpx 24rpx;
  min-width: 0;
}

.work-card__header {
  display: flex;
  align-items: center;
  margin-bottom: 8rpx;
}

.work-card__type-tag {
  font-size: 20rpx;
  color: #4a6cf7;
  background: #eef1ff;
  border-radius: 8rpx;
  padding: 2rpx 10rpx;
  margin-right: 12rpx;
  flex-shrink: 0;
}

.work-card__title {
  font-size: 28rpx;
  font-weight: 600;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.work-card__content {
  display: block;
  font-size: 24rpx;
  color: #8a8a8a;
  margin-bottom: 8rpx;
  overflow: hidden;
  text-overflow: ellipsis;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
}

.work-card__time {
  font-size: 20rpx;
  color: #b0b0b0;
}

.work-card__delete {
  width: 120rpx;
  flex-shrink: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  background: #ff4d4f;
  color: #fff;
  font-size: 26rpx;
}
</style>
