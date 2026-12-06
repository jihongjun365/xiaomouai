<template>
  <view class="skill-card">
    <view class="skill-card__main">
      <view class="skill-card__title-row">
        <text class="skill-card__name">{{ skill.name }}</text>
        <text class="skill-card__category">{{ skill.category }}</text>
      </view>
      <text class="skill-card__desc">{{ skill.description || '暂无简介' }}</text>
      <view class="skill-card__meta">
        <text class="skill-card__popularity">🔥 使用量 {{ skill.popularity }}</text>
      </view>
    </view>
    <switch
      :checked="enabled"
      color="#4a6cf7"
      :disabled="loading"
      @change="(e: any) => emit('toggle', skill, e.detail.value)"
    />
  </view>
</template>

<script setup lang="ts">
/**
 * SkillCard —— 技能广场卡片：名称/作者分类/简介/使用量 + 开关按钮。
 * 后端 SkillOut 目前未提供作者字段，这里用 category 兼顾展示；
 * 如后端后续新增 author 字段，可在 api/skill.ts 的 SkillOut 中补充并在此渲染。
 */
import type { SkillOut } from '@/api/skill'

defineProps<{
  skill: SkillOut
  enabled: boolean
  loading?: boolean
}>()

const emit = defineEmits<{
  (e: 'toggle', skill: SkillOut, value: boolean): void
}>()
</script>

<style lang="scss" scoped>
.skill-card {
  display: flex;
  align-items: center;
  justify-content: space-between;
  background: #fff;
  border-radius: 16rpx;
  padding: 24rpx;
  margin: 0 24rpx 20rpx;
  box-shadow: 0 2rpx 8rpx rgba(0, 0, 0, 0.04);
}

.skill-card__main {
  flex: 1;
  margin-right: 20rpx;
  min-width: 0;
}

.skill-card__title-row {
  display: flex;
  align-items: center;
  margin-bottom: 8rpx;
}

.skill-card__name {
  font-size: 30rpx;
  font-weight: 600;
  margin-right: 12rpx;
}

.skill-card__category {
  font-size: 22rpx;
  color: #4a6cf7;
  background: #eef1ff;
  border-radius: 8rpx;
  padding: 2rpx 10rpx;
}

.skill-card__desc {
  display: block;
  font-size: 26rpx;
  color: #8a8a8a;
  margin-bottom: 8rpx;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.skill-card__meta {
  font-size: 22rpx;
  color: #b0b0b0;
}
</style>
