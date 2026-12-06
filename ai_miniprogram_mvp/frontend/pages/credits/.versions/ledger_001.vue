<template>
  <view class="ledger-page">
    <scroll-view
      scroll-y
      class="ledger-page__list"
      @scrolltolower="loadMore"
      refresher-enabled
      :refresher-triggered="refreshing"
      @refresherrefresh="handleRefresh"
    >
      <view v-for="item in items" :key="item.id" class="ledger-item">
        <view class="ledger-item__main">
          <text class="ledger-item__type">{{ creditTypeLabel(item.type) }}</text>
          <text class="ledger-item__remark">{{ item.remark || '-' }}</text>
          <text class="ledger-item__time">{{ formatDateTime(item.created_at) }}</text>
        </view>
        <view class="ledger-item__amount-col">
          <text class="ledger-item__amount" :class="{ 'ledger-item__amount--negative': item.amount < 0 }">
            {{ item.amount > 0 ? '+' : '' }}{{ item.amount }}
          </text>
          <text class="ledger-item__balance">余额 {{ item.balance_after }}</text>
        </view>
      </view>
      <view v-if="items.length === 0 && !loading" class="ledger-page__empty">
        <text>暂无积分流水记录</text>
      </view>
      <view v-if="loading" class="ledger-page__loading"><text>加载中...</text></view>
      <view v-if="!hasMore && items.length > 0" class="ledger-page__no-more"><text>没有更多了</text></view>
    </scroll-view>
  </view>
</template>

<script setup lang="ts">
/** pages/credits/ledger.vue —— 积分流水明细页。 */
import { computed, onMounted, ref } from 'vue'
import { getLedger, type LedgerOut } from '@/api/credit'
import { creditTypeLabel, formatDateTime } from '@/utils/format'

const items = ref<LedgerOut[]>([])
const page = ref(1)
const pageSize = 20
const total = ref(0)
const hasMore = computed(() => items.value.length < total.value)
const loading = ref(false)
const refreshing = ref(false)

onMounted(() => fetchLedger(true))

async function fetchLedger(reset = false) {
  if (loading.value) return
  loading.value = true
  try {
    if (reset) page.value = 1
    const res = await getLedger(page.value, pageSize)
    total.value = res.total
    items.value = reset ? res.items : [...items.value, ...res.items]
  } catch (e) {
    console.error('[ledger] 加载积分流水失败', e)
  } finally {
    loading.value = false
    refreshing.value = false
  }
}

function loadMore() {
  if (!hasMore.value || loading.value) return
  page.value += 1
  fetchLedger(false)
}

function handleRefresh() {
  refreshing.value = true
  fetchLedger(true)
}
</script>

<style lang="scss" scoped>
.ledger-page {
  height: 100vh;
  background: #f5f6fa;
}

.ledger-page__list {
  height: 100%;
  padding-top: 16rpx;
}

.ledger-item {
  display: flex;
  justify-content: space-between;
  background: #fff;
  margin: 0 24rpx 16rpx;
  border-radius: 16rpx;
  padding: 20rpx 24rpx;
  box-shadow: 0 2rpx 8rpx rgba(0, 0, 0, 0.04);
}

.ledger-item__main {
  display: flex;
  flex-direction: column;
  gap: 6rpx;
}

.ledger-item__type {
  font-size: 28rpx;
  font-weight: 600;
}

.ledger-item__remark {
  font-size: 22rpx;
  color: #8a8a8a;
}

.ledger-item__time {
  font-size: 20rpx;
  color: #b0b0b0;
}

.ledger-item__amount-col {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 6rpx;
}

.ledger-item__amount {
  font-size: 30rpx;
  font-weight: 700;
  color: #16a34a;

  &--negative {
    color: #ff4d4f;
  }
}

.ledger-item__balance {
  font-size: 20rpx;
  color: #b0b0b0;
}

.ledger-page__empty,
.ledger-page__loading,
.ledger-page__no-more {
  text-align: center;
  color: #b0b0b0;
  font-size: 24rpx;
  padding: 60rpx 0;
}
</style>
