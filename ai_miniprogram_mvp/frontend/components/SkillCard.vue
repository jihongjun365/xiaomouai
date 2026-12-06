<template>
  <view class="skill-card">
    <image
      v-if="skill.cover_image_url"
      class="skill-card__cover"
      :src="skill.cover_image_url"
      mode="aspectFill"
    />
    <view class="skill-card__main">
      <view class="skill-card__title-row">
        <text class="skill-card__name">{{ skill.name }}</text>
        <switch
          class="skill-card__switch"
          :checked="enabled"
          color="#4a6cf7"
          :disabled="loading"
          @change="(e: any) => emit('toggle', skill, e.detail.value)"
        />
      </view>
      <text class="skill-card__desc">{{ skill.description || '暂无简介' }}</text>
      <view class="skill-card__meta">
        <text v-if="skill.output_type" class="skill-card__tag">{{ skill.output_type }}</text>
        <text class="skill-card__author">by {{ skill.author || 'JustAI官方' }}</text>
        <text class="skill-card__popularity">{{ formatPopularity(skill.popularity) }}次使用</text>
      </view>
    </view>
  </view>
</template>

<script setup lang="ts">
/**
 * SkillCard —— 技能广场卡片。
 * 布局参考：封面图(可选) + 名称 + 开关（同一行），描述下方横排展示
 * "产出类型标签 / by作者 / 使用次数"，和截图里的技能列表项保持一致。
 *
 * skill.cover_image_url / skill.author / skill.output_type 这三个字段
 * 对应 database/schema.sql 中 skills 表已有但当前后端 SkillOut 尚未暴露的列，
 * 需要在 app/schemas/skill.py 的 SkillOut 中补充这三个字段后端才会真正返回；
 * 这里用可选链/默认值兜底，字段缺失时自动降级为纯文字展示，不会报错。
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

function formatPopularity(count?: number) {
  if (!count) return '0'
  if (count >= 10000) return `${(count / 10000).toFixed(1)}万`
  return String(count)
}
</script>

<style lang="scss" scoped>
.skill-card {
  display: flex;
  background: #fff;
  border-radius: 16rpx;
  padding: 20rpx;
  margin: 0 24rpx 20rpx;
  box-shadow: 0 2rpx 8rpx rgba(0, 0, 0, 0.04);
}

.skill-card__cover {
  width: 120rpx;
  height: 120rpx;
  border-radius: 12rpx;
  margin-right: 20rpx;
  background: #f0f1f5;
  flex-shrink: 0;
}

.skill-card__main {
  flex: 1;
  min-width: 0;
}

.skill-card__title-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 8rpx;
}

.skill-card__name {
  font-size: 30rpx;
  font-weight: 600;
  flex: 1;
  margin-right: 12rpx;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.skill-card__switch {
  flex-shrink: 0;
  transform: scale(0.8);
}

.skill-card__desc {
  display: block;
  font-size: 26rpx;
  color: #8a8a8a;
  margin-bottom: 10rpx;
  overflow: hidden;
  text-overflow: ellipsis;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
}

.skill-card__meta {
  display: flex;
  align-items: center;
  gap: 12rpx;
  font-size: 22rpx;
  color: #b0b0b0;
}

.skill-card__tag {
  color: #4a6cf7;
  background: #eef1ff;
  border-radius: 8rpx;
  padding: 2rpx 10rpx;
}

.skill-card__author {
  color: #8a8a8a;
}
</style>
