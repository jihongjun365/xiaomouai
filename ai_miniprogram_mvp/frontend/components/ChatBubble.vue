<template>
  <view class="bubble-row" :class="role === 'user' ? 'bubble-row--user' : 'bubble-row--ai'">
    <image
      v-if="role === 'assistant'"
      class="avatar"
      src="/static/ai-avatar.png"
      mode="aspectFill"
    />
    <view class="bubble" :class="role === 'user' ? 'bubble--user' : 'bubble--ai'">
      <text class="bubble__text" selectable>{{ content }}</text>
      <view v-if="streaming" class="bubble__cursor">▍</view>
    </view>
    <image v-if="role === 'user'" class="avatar" :src="avatarUrl || '/static/default-avatar.png'" mode="aspectFill" />
  </view>
</template>

<script setup lang="ts">
/**
 * ChatBubble —— 仿微信/GPT 气泡消息组件。
 * streaming=true 时在气泡末尾显示一个闪烁光标，配合逐字 delta 更新内容，
 * 实现"打字机"效果（真正的逐字内容由父组件在流式回调中持续拼接 content 完成）。
 */
withDefaults(
  defineProps<{
    role: 'user' | 'assistant'
    content: string
    avatarUrl?: string
    streaming?: boolean
  }>(),
  { streaming: false, avatarUrl: '' },
)
</script>

<style lang="scss" scoped>
.bubble-row {
  display: flex;
  align-items: flex-start;
  margin: 16rpx 24rpx;

  &--user {
    flex-direction: row-reverse;
  }
}

.avatar {
  width: 72rpx;
  height: 72rpx;
  border-radius: 50%;
  flex-shrink: 0;
  margin: 0 16rpx;
  background-color: #e0e0e0;
}

.bubble {
  max-width: 68%;
  padding: 20rpx 24rpx;
  border-radius: 16rpx;
  font-size: 30rpx;
  line-height: 1.6;
  word-break: break-word;
  white-space: pre-wrap;

  &--user {
    background-color: #4a6cf7;
    color: #ffffff;
    border-top-right-radius: 4rpx;
  }

  &--ai {
    background-color: #ffffff;
    color: #1a1a1a;
    border-top-left-radius: 4rpx;
    box-shadow: 0 2rpx 8rpx rgba(0, 0, 0, 0.04);
  }
}

.bubble__text {
  white-space: pre-wrap;
}

.bubble__cursor {
  display: inline-block;
  margin-left: 4rpx;
  animation: blink 1s steps(1) infinite;
  color: inherit;
}

@keyframes blink {
  50% {
    opacity: 0;
  }
}
</style>
