<template>
  <view class="works-page">
    <view class="works-page__tabs">
      <text
        v-for="tab in tabs"
        :key="tab.value"
        class="works-page__tab"
        :class="{ 'works-page__tab--active': activeType === tab.value }"
        @tap="switchType(tab.value)"
      >
        {{ tab.label }}
      </text>
    </view>

    <scroll-view
      scroll-y
      class="works-page__list"
      @scrolltolower="loadMore"
      refresher-enabled
      :refresher-triggered="refreshing"
      @refresherrefresh="handleRefresh"
    >
      <WorkCard
        v-for="work in works"
        :key="work.id"
        :work="work"
        @delete="handleDelete"
        @open="handleOpen"
      />
      <view v-if="works.length === 0 && !loading" class="works-page__empty">
        <text>暂无作品，快去创作台生成你的第一个作品吧～</text>
      </view>
      <view v-if="loading" class="works-page__loading"><text>加载中...</text></view>
      <view v-if="!hasMore && works.length > 0" class="works-page__no-more"><text>没有更多了</text></view>
    </scroll-view>
  </view>
</template>

<script setup lang="ts">
/**
 * pages/works/index.vue —— 我的作品页。
 * 分类 Tab（全部/文案/图片/视频）+ 下拉刷新 + 上拉加载更多分页 + 删除。
 */
import { computed, onMounted, ref } from 'vue'
import WorkCard from '@/components/WorkCard.vue'
import { deleteWork, listWorks, type WorkOut } from '@/api/work'

const tabs = [
  { label: '全部', value: '' },
  { label: '文案', value: 'text' },
  { label: '图片', value: 'image' },
  { label: '视频', value: 'video' },
]

const activeType = ref('')
const works = ref<WorkOut[]>([])
const page = ref(1)
const pageSize = 20
const total = ref(0)
const hasMore = computed(() => works.value.length < total.value)
const loading = ref(false)
const refreshing = ref(false)

onMounted(() => fetchWorks(true))

async function fetchWorks(reset = false) {
  if (loading.value) return
  loading.value = true
  try {
    if (reset) page.value = 1
    const res = await listWorks({
      type: activeType.value || undefined,
      page: page.value,
      page_size: pageSize,
    })
    total.value = res.total
    works.value = reset ? res.items : [...works.value, ...res.items]
  } catch (e) {
    console.error('[works] 加载作品失败', e)
  } finally {
    loading.value = false
    refreshing.value = false
  }
}

function switchType(value: string) {
  activeType.value = value
  fetchWorks(true)
}

function loadMore() {
  if (!hasMore.value || loading.value) return
  page.value += 1
  fetchWorks(false)
}

function handleRefresh() {
  refreshing.value = true
  fetchWorks(true)
}

function handleOpen(work: WorkOut) {
  uni.showModal({
    title: work.title || '作品详情',
    content: work.content || '（无文本内容）',
    showCancel: false,
  })
}

function handleDelete(work: WorkOut) {
  uni.showModal({
    title: '确认删除',
    content: '删除后不可恢复，确认删除该作品吗？',
    success: async (res) => {
      if (!res.confirm) return
      try {
        await deleteWork(work.id)
        works.value = works.value.filter((w) => w.id !== work.id)
        total.value = Math.max(0, total.value - 1)
        uni.showToast({ title: '已删除', icon: 'success' })
      } catch (e) {
        console.error('[works] 删除失败', e)
        uni.showToast({ title: '删除失败', icon: 'none' })
      }
    },
  })
}
</script>

<style lang="scss" scoped>
.works-page {
  height: 100vh;
  display: flex;
  flex-direction: column;
  background: #f5f6fa;
}

.works-page__tabs {
  display: flex;
  background: #fff;
  padding: 20rpx 24rpx;
  gap: 40rpx;
  border-bottom: 1rpx solid #ebebeb;
}

.works-page__tab {
  font-size: 28rpx;
  color: #8a8a8a;

  &--active {
    color: #4a6cf7;
    font-weight: 600;
  }
}

.works-page__list {
  flex: 1;
  padding-top: 20rpx;
}

.works-page__empty,
.works-page__loading,
.works-page__no-more {
  text-align: center;
  color: #b0b0b0;
  font-size: 24rpx;
  padding: 60rpx 0;
}
</style>
