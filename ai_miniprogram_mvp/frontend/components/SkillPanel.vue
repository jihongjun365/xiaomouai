<template>
  <view v-if="visible" class="skill-panel-mask" @tap="emit('close')">
    <view class="skill-panel" @tap.stop>
      <view class="skill-panel__header">
        <text class="skill-panel__title">选择已开启的技能</text>
        <text class="skill-panel__link" @tap="goToSkillSquare">去技能广场 &gt;</text>
      </view>
      <scroll-view scroll-y class="skill-panel__list">
        <view v-if="skills.length === 0" class="skill-panel__empty">
          <text>暂未开启任何技能，去技能广场逛逛吧～</text>
        </view>
        <view
          v-for="item in skills"
          :key="item.id"
          class="skill-panel__item"
          :class="{ 'skill-panel__item--active': item.id === activeSkillId }"
          @tap="emit('select', item)"
        >
          <text class="skill-panel__item-name">⚡ {{ item.name }}</text>
          <text class="skill-panel__item-desc">{{ item.description || '暂无简介' }}</text>
        </view>
      </scroll-view>
    </view>
  </view>
</template>

<script setup lang="ts">
/**
 * SkillPanel —— 输入框闪电图标点击后弹出的"已开启技能"快捷选择面板。
 * 数据来源：GET /api/skills/mine
 */
import type { SkillOut } from '@/api/skill'

const props = defineProps<{
  visible: boolean
  skills: SkillOut[]
  activeSkillId?: number | null
}>()

const emit = defineEmits<{
  (e: 'close'): void
  (e: 'select', skill: SkillOut): void
}>()

function goToSkillSquare() {
  emit('close')
  uni.navigateTo({ url: '/pages/skills/index' })
}

void props
</script>

<style lang="scss" scoped>
.skill-panel-mask {
  position: fixed;
  left: 0;
  right: 0;
  bottom: 0;
  top: 0;
  background: rgba(0, 0, 0, 0.4);
  z-index: 999;
  display: flex;
  align-items: flex-end;
}

.skill-panel {
  width: 100%;
  max-height: 60vh;
  background: #fff;
  border-radius: 24rpx 24rpx 0 0;
  padding: 24rpx 24rpx calc(24rpx + env(safe-area-inset-bottom));
  box-sizing: border-box;
}

.skill-panel__header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 16rpx;
}

.skill-panel__title {
  font-size: 32rpx;
  font-weight: 600;
}

.skill-panel__link {
  font-size: 26rpx;
  color: #4a6cf7;
}

.skill-panel__list {
  max-height: 50vh;
}

.skill-panel__empty {
  text-align: center;
  color: #8a8a8a;
  padding: 60rpx 0;
  font-size: 28rpx;
}

.skill-panel__item {
  padding: 20rpx;
  border-radius: 12rpx;
  background: #f5f6fa;
  margin-bottom: 16rpx;

  &--active {
    background: #eef1ff;
    border: 2rpx solid #4a6cf7;
  }
}

.skill-panel__item-name {
  display: block;
  font-size: 28rpx;
  font-weight: 600;
  margin-bottom: 6rpx;
}

.skill-panel__item-desc {
  display: block;
  font-size: 24rpx;
  color: #8a8a8a;
}
</style>
