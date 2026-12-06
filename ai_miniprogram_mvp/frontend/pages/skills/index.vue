<template>
  <view class="skills-page">
    <view class="skills-page__header">
      <view class="skills-page__header-tabs">
        <text :class="{ 'tab--active': scope === 'all' }" @tap="switchScope('all')">探索</text>
        <text :class="{ 'tab--active': scope === 'mine' }" @tap="switchScope('mine')">我的</text>
        <!-- 技能包对应 PRD F-09（组合推荐，P2/V2.0），本次范围外，先占位提示。 -->
        <text @tap="showPackComingSoon">技能包</text>
      </view>
      <text class="skills-page__header-quota">常驻 {{ mySkillIds.length }}/{{ maxSkillCount }}</text>
    </view>

    <view class="skills-page__search">
      <input
        v-model="keyword"
        class="skills-page__search-input"
        placeholder="搜索技能名称"
        confirm-type="search"
        @confirm="handleSearch"
      />
      <button size="mini" type="primary" @tap="handleSearch">搜索</button>
    </view>

    <scroll-view v-if="scope === 'all'" scroll-x class="skills-page__categories">
      <view
        v-for="cat in categories"
        :key="cat.value"
        class="category-pill"
        :class="{ 'category-pill--active': category === cat.value }"
        @tap="selectCategory(cat.value)"
      >
        {{ cat.label }}
      </view>
    </scroll-view>

    <view v-if="scope === 'all'" class="skills-page__toolbar">
      <view class="skills-page__sort-tabs">
        <text :class="{ 'tab--active': sort === 'popularity' }" @tap="setSort('popularity')">最热</text>
        <text :class="{ 'tab--active': sort === 'created_at' }" @tap="setSort('created_at')">最新</text>
      </view>
    </view>

    <scroll-view
      scroll-y
      class="skills-page__list"
      @scrolltolower="loadMore"
      refresher-enabled
      :refresher-triggered="refreshing"
      @refresherrefresh="handleRefresh"
    >
      <SkillCard
        v-for="skill in displayedSkills"
        :key="skill.id"
        :skill="skill"
        :enabled="mySkillIds.includes(skill.id)"
        :loading="togglingId === skill.id"
        @toggle="handleToggle"
      />
      <view v-if="displayedSkills.length === 0 && !loading" class="skills-page__empty">
        <text>没有找到相关技能</text>
      </view>
      <view v-if="loading" class="skills-page__loading">
        <text>加载中...</text>
      </view>
      <view v-if="!hasMore && displayedSkills.length > 0" class="skills-page__no-more">
        <text>没有更多了</text>
      </view>
    </scroll-view>
  </view>
</template>

<script setup lang="ts">
/**
 * pages/skills/index.vue —— 技能广场页。
 * 支持关键词搜索 + 分类胶囊筛选 + 排序切换 + "我的"已开启技能 Tab，
 * 开关按钮调用 POST /api/skills/{id}/toggle，超限时 Toast 提示。
 */
import { computed, onMounted, ref } from 'vue'
import SkillCard from '@/components/SkillCard.vue'
import { listMySkills, listSkills, toggleSkill, type SkillOut } from '@/api/skill'
import type { ApiError } from '@/utils/request'

const MAX_SKILL_COUNT = 10 // 对应后端 settings.max_enabled_skills_per_user 默认值，仅用于前端展示提示
const maxSkillCount = ref(MAX_SKILL_COUNT)

const categories = [
  { label: '全部分类', value: '' },
  { label: '文案', value: 'copywriting' },
  { label: '图片', value: 'image' },
  { label: '视频', value: 'video' },
  { label: '营销', value: 'marketing' },
  { label: '其他', value: 'other' },
]

const keyword = ref('')
const category = ref('')
const sort = ref<'popularity' | 'created_at'>('popularity')
const scope = ref<'all' | 'mine'>('all')

const allSkills = ref<SkillOut[]>([])
const mySkills = ref<SkillOut[]>([])
const mySkillIds = computed(() => mySkills.value.map((s) => s.id))

const page = ref(1)
const pageSize = 20
const total = ref(0)
const hasMore = computed(() => allSkills.value.length < total.value)
const loading = ref(false)
const refreshing = ref(false)
const togglingId = ref<number | null>(null)

const displayedSkills = computed(() => (scope.value === 'mine' ? mySkills.value : allSkills.value))

onMounted(() => {
  fetchSkills(true)
  fetchMySkills()
})

async function fetchSkills(reset = false) {
  if (loading.value) return
  loading.value = true
  try {
    if (reset) page.value = 1
    const res = await listSkills({
      keyword: keyword.value || undefined,
      category: category.value || undefined,
      sort: sort.value,
      page: page.value,
      page_size: pageSize,
    })
    total.value = res.total
    allSkills.value = reset ? res.items : [...allSkills.value, ...res.items]
  } catch (e) {
    console.error('[skills] 加载技能列表失败', e)
  } finally {
    loading.value = false
    refreshing.value = false
  }
}

async function fetchMySkills() {
  try {
    mySkills.value = await listMySkills()
  } catch (e) {
    console.error('[skills] 加载我的技能失败', e)
  }
}

function handleSearch() {
  fetchSkills(true)
}

function selectCategory(value: string) {
  category.value = value
  fetchSkills(true)
}

function switchScope(value: 'all' | 'mine') {
  scope.value = value
  if (value === 'mine') fetchMySkills()
}

function setSort(value: 'popularity' | 'created_at') {
  sort.value = value
  fetchSkills(true)
}

function showPackComingSoon() {
  uni.showToast({ title: '技能包功能即将上线', icon: 'none' })
}

function loadMore() {
  if (scope.value !== 'all' || !hasMore.value || loading.value) return
  page.value += 1
  fetchSkills(false)
}

function handleRefresh() {
  refreshing.value = true
  if (scope.value === 'mine') {
    fetchMySkills().finally(() => (refreshing.value = false))
  } else {
    fetchSkills(true)
  }
}

async function handleToggle(skill: SkillOut, value: boolean) {
  if (togglingId.value) return
  togglingId.value = skill.id
  try {
    const res = await toggleSkill(skill.id)
    if (res.enabled) {
      if (!mySkillIds.value.includes(skill.id)) mySkills.value.push(skill)
    } else {
      mySkills.value = mySkills.value.filter((s) => s.id !== skill.id)
    }
    uni.showToast({ title: res.enabled ? '已开启' : '已关闭', icon: 'success' })
  } catch (e) {
    const err = e as ApiError
    if (err.code === 'SKILL_LIMIT_EXCEEDED') {
      uni.showToast({ title: err.message || `已开启技能数量不能超过${MAX_SKILL_COUNT}个`, icon: 'none' })
    } else {
      uni.showToast({ title: err.message || '操作失败', icon: 'none' })
    }
  } finally {
    togglingId.value = null
    void value
  }
}
</script>

<style lang="scss" scoped>
.skills-page {
  height: 100vh;
  display: flex;
  flex-direction: column;
  background: #f5f6fa;
}

.skills-page__header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 24rpx 24rpx 0;
  background: #fff;
}

.skills-page__header-tabs {
  display: flex;
  gap: 40rpx;
  font-size: 30rpx;
  color: #8a8a8a;

  text:first-child {
    color: #1a1a1a;
    font-weight: 600;
  }
}

.skills-page__header-quota {
  font-size: 24rpx;
  color: #ff9c4a;
  background: #fff4ea;
  border-radius: 20rpx;
  padding: 4rpx 16rpx;
}

.skills-page__search {
  display: flex;
  align-items: center;
  padding: 20rpx 24rpx;
  gap: 12rpx;
  background: #fff;
}

.skills-page__search-input {
  flex: 1;
  background: #f5f6fa;
  border-radius: 32rpx;
  padding: 14rpx 24rpx;
  font-size: 26rpx;
}

.skills-page__categories {
  white-space: nowrap;
  background: #fff;
  padding: 0 16rpx 16rpx;
}

.category-pill {
  display: inline-block;
  padding: 10rpx 24rpx;
  margin: 0 8rpx;
  border-radius: 32rpx;
  background: #f5f6fa;
  font-size: 24rpx;
  color: #595959;

  &--active {
    background: #4a6cf7;
    color: #fff;
  }
}

.skills-page__toolbar {
  display: flex;
  justify-content: flex-end;
  align-items: center;
  padding: 16rpx 24rpx;
  background: #fff;
  border-bottom: 1rpx solid #ebebeb;
}

.skills-page__sort-tabs {
  display: flex;
  gap: 24rpx;
  font-size: 24rpx;
  color: #8a8a8a;
}

.tab--active {
  color: #4a6cf7;
  font-weight: 600;
}

.skills-page__list {
  flex: 1;
  padding-top: 20rpx;
}

.skills-page__empty,
.skills-page__loading,
.skills-page__no-more {
  text-align: center;
  color: #b0b0b0;
  font-size: 24rpx;
  padding: 40rpx 0;
}
</style>
