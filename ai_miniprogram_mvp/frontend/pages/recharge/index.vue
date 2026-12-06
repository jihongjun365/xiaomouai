<template>
  <view class="recharge-page">
    <view class="recharge-page__balance">
      <text class="recharge-page__balance-label">当前积分余额</text>
      <text class="recharge-page__balance-value">{{ creditBalance }}</text>
    </view>

    <view class="recharge-page__grid">
      <view
        v-for="plan in plans"
        :key="plan.plan_id"
        class="recharge-page__card"
        :class="{ 'recharge-page__card--active': selectedPlanId === plan.plan_id }"
        @tap="selectedPlanId = plan.plan_id"
      >
        <text class="recharge-page__card-name">{{ plan.name }}</text>
        <text class="recharge-page__card-credits">赠送 {{ plan.bonus_credits }} 积分</text>
        <text class="recharge-page__card-price">¥{{ plan.amount_yuan }}</text>
      </view>
    </view>

    <button class="recharge-page__btn" type="primary" :loading="paying" @tap="handleRecharge">
      {{ paying ? '处理中...' : '立即购买' }}
    </button>

    <view v-if="previewMode" class="recharge-page__tip recharge-page__tip--preview">
      <text>
        🧪 当前后端处于 PREVIEW_MODE（预览模式）：微信支付需要真实商户号才能在真机上拉起支付，
        没有真实商户号/证书时无法调用 uni.requestPayment。预览模式下点击"立即购买"会跳过真实
        微信支付，直接调用 POST /api/orders/{id}/mock-pay 模拟支付成功，方便本地联调"创建订单
        -> 支付成功 -> 积分到账"的完整链路。该接口仅 PREVIEW_MODE=true 时后端才会响应，生产环境
        会直接返回 404，不会影响真实资金安全。
      </text>
    </view>
    <view v-else class="recharge-page__tip">
      <text>
        ⚠️ 已对接完整的下单 / 微信支付 / 支付回调 / 积分到账接口链路（见后端
        app/api/orders.py + app/services/payment_service.py）。真机上拉起微信支付需要后端
        配置真实的微信支付商户号、API证书、APIv3密钥（详见后端 README「支付订单模块」）；
        开发阶段也可以使用微信支付提供的沙箱环境（仿真）测试下单与回调流程。
      </text>
    </view>
  </view>
</template>

<script setup lang="ts">
/**
 * pages/recharge/index.vue —— 会员购买页。
 *
 * 真实流程：
 * 1) 调用 GET /api/plans 展示月卡/季卡/年卡套餐；
 * 2) 点击"立即购买"调用 POST /api/orders 创建订单，后端会调用微信支付统一下单(JSAPI)接口，
 *    返回 uni.requestPayment 所需的 timeStamp/nonceStr/package/signType/paySign 五个参数；
 * 3) 调用 uni.requestPayment 发起微信支付（小程序端）；
 * 4) 支付成功后，微信支付服务器会异步回调后端 POST /api/pay/notify 完成"订单标记已支付 +
 *    积分到账"，前端收到 uni.requestPayment 的 success 回调后，轮询 GET /api/orders/{id}
 *    确认订单状态已变为 paid（因为回调是异步的，前端 success 回调触发时后端可能还没处理完）；
 * 5) 确认到账后刷新积分余额展示。
 *
 * ⚠️ 微信支付需要真实商户号才能在真机上拉起支付，当前为完整接口链路（下单参数组装、签名算法、
 * 回调验签与解密、积分到账均为真实实现），但本地没有真实商户号/私钥时 uni.requestPayment
 * 必定会失败；开发阶段可以用微信支付官方提供的"沙箱环境"测试下单接口，或者在后端开启
 * PREVIEW_MODE=true 后使用下面的"模拟支付成功"分支本地测通整条链路，不需要真实微信支付。
 */
import { computed, onMounted, ref } from 'vue'
import { useUserStore } from '@/store/user'
import { createOrder, getOrder, getPlans, mockPay, type OrderOut, type PlanOut } from '@/api/order'

const userStore = useUserStore()
const creditBalance = computed(() => userStore.creditBalance)

const plans = ref<PlanOut[]>([])
const selectedPlanId = ref<number | null>(null)
const paying = ref(false)
const previewMode = ref(false)

onMounted(async () => {
  userStore.refreshBalance().catch(() => undefined)
  try {
    plans.value = await getPlans()
    if (plans.value.length > 0) {
      selectedPlanId.value = plans.value[0].plan_id
    }
  } catch {
    uni.showToast({ title: '套餐加载失败，请重试', icon: 'none' })
  }
})

/** 轮询订单状态直到变为 paid（或达到最大尝试次数），用于确认支付回调已处理完成。*/
async function pollOrderUntilPaid(orderId: number, maxTries = 10, intervalMs = 1500): Promise<OrderOut | null> {
  for (let i = 0; i < maxTries; i++) {
    const order = await getOrder(orderId).catch(() => null)
    if (order && order.status === 'paid') return order
    await new Promise((resolve) => setTimeout(resolve, intervalMs))
  }
  return null
}

async function handleRecharge() {
  if (!selectedPlanId.value) {
    uni.showToast({ title: '请选择一个套餐', icon: 'none' })
    return
  }
  if (paying.value) return
  paying.value = true

  try {
    const { order, pay_params, preview_mode } = await createOrder(selectedPlanId.value)
    previewMode.value = preview_mode

    if (preview_mode) {
      // 预览模式：没有真实微信支付商户号，直接调用"模拟支付成功"接口走通整条链路。
      await mockPay(order.id)
      uni.showToast({ title: '【预览模式】模拟支付成功', icon: 'success' })
      await userStore.refreshBalance()
      paying.value = false
      return
    }

    // 生产/真实环境：调用 uni.requestPayment 发起微信支付。
    await new Promise<void>((resolve, reject) => {
      uni.requestPayment({
        provider: 'wxpay',
        timeStamp: pay_params.timeStamp,
        nonceStr: pay_params.nonceStr,
        package: pay_params.package,
        signType: pay_params.signType as 'RSA',
        paySign: pay_params.paySign,
        success: () => resolve(),
        fail: (err) => reject(err),
      } as UniNamespace.RequestPaymentOptions)
    })

    uni.showLoading({ title: '确认支付结果...' })
    const paidOrder = await pollOrderUntilPaid(order.id)
    uni.hideLoading()
    if (paidOrder) {
      uni.showToast({ title: '支付成功', icon: 'success' })
      await userStore.refreshBalance()
    } else {
      uni.showToast({ title: '支付结果确认中，请稍后查看订单记录', icon: 'none' })
    }
  } catch (err) {
    uni.hideLoading()
    const message = (err as { errMsg?: string })?.errMsg || '支付失败或已取消'
    uni.showToast({ title: message, icon: 'none' })
  } finally {
    paying.value = false
  }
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

.recharge-page__card-name {
  display: block;
  font-size: 32rpx;
  font-weight: 700;
  margin-bottom: 8rpx;
}

.recharge-page__card-credits {
  display: block;
  font-size: 24rpx;
  color: #4a6cf7;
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

.recharge-page__tip--preview {
  color: #e67e22;
}
</style>
