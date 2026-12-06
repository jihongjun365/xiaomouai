<template>
  <view class="recharge-page">
    <view class="recharge-page__balance">
      <text class="recharge-page__balance-label">当前积分余额</text>
      <text class="recharge-page__balance-value">{{ creditBalance }}</text>
    </view>

    <view class="recharge-page__grid">
      <view
        v-for="pkg in packages"
        :key="pkg.credits"
        class="recharge-page__card"
        :class="{ 'recharge-page__card--active': selected === pkg.credits }"
        @tap="selected = pkg.credits"
      >
        <text class="recharge-page__card-credits">{{ pkg.credits }} 积分</text>
        <text class="recharge-page__card-price">¥{{ pkg.price }}</text>
      </view>
    </view>

    <button class="recharge-page__btn" type="primary" @tap="handleRecharge">立即充值</button>

    <view class="recharge-page__tip">
      <text>
        ⚠️ 这里是占位页面：真实充值需要对接微信支付（wx.requestPayment）与后端下单/支付回调接口，
        当前后端 README 未提供相关接口，故仅做 UI 占位，实际项目请联系后端补充
        下单 / 支付结果通知 / 到账 的完整链路后在此替换为真实调用。
      </text>
    </view>
  </view>
</template>

<script setup lang="ts">
/**
 * pages/recharge/index.vue —— 积分充值占位页。
 * 题面说明"充值页面可以只做占位"，此处仅展示套餐选择 UI，未对接真实支付。
 */
import { ref } from 'vue'
import { useUserStore } from '@/store/user'
import { computed, onMounted } from 'vue'

const userStore = useUserStore()
const creditBalance = computed(() => userStore.creditBalance)

const packages = [
  { credits: 100, price: 6 },
  { credits: 500, price: 28 },
  { credits: 1000, price: 50 },
  { credits: 5000, price: 228 },
]

const selected = ref(packages[1].credits)

onMounted(() => {
  userStore.refreshBalance().catch(() => undefined)
})

function handleRecharge() {
  // TODO: 对接微信支付。真实流程大致为：
  // 1) 调用后端下单接口创建充值订单，获取支付所需参数；
  // 2) 调用 uni.requestPayment / wx.requestPayment 发起微信支付；
  // 3) 支付成功后，后端通过支付回调给用户入账积分（走 CreditLedger type=recharge）；
  // 4) 前端收到 success 回调后调用 userStore.refreshBalance() 刷新余额展示。
  uni.showToast({ title: '演示环境暂未接入支付', icon: 'none' })
}
</script>

<style lang="scss" scoped>
.recharge-page {
  min-height: 100vh;
  background: #f5f6fa;
  padding: 32rpx;
  box-sizing: border-box;
}

.recharge-page__balance {
  background: linear-gradient(135deg, #4a6cf7, #6a8bff);
  border-radius: 16rpx;
  padding: 32rpx;
  color: #fff;
  margin-bottom: 32rpx;
}

.recharge-page__balance-label {
  display: block;
  font-size: 24rpx;
  opacity: 0.85;
  margin-bottom: 8rpx;
}

.recharge-page__balance-value {
  display: block;
  font-size: 48rpx;
  font-weight: 700;
}

.recharge-page__grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 20rpx;
  margin-bottom: 32rpx;
}

.recharge-page__card {
  background: #fff;
  border-radius: 16rpx;
  padding: 32rpx 0;
  text-align: center;
  border: 2rpx solid transparent;

  &--active {
    border-color: #4a6cf7;
    background: #eef1ff;
  }
}

.recharge-page__card-credits {
  display: block;
  font-size: 32rpx;
  font-weight: 700;
  margin-bottom: 8rpx;
}

.recharge-page__card-price {
  display: block;
  font-size: 24rpx;
  color: #8a8a8a;
}

.recharge-page__btn {
  margin-bottom: 32rpx;
}

.recharge-page__tip {
  font-size: 22rpx;
  color: #b0b0b0;
  line-height: 1.6;
}
</style>
