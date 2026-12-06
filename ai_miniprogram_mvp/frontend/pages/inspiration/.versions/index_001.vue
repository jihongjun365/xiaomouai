<template>
  <view class="inspiration-page">
    <text class="inspiration-page__emoji">✨</text>
    <text class="inspiration-page__title">灵感广场</text>
    <text class="inspiration-page__desc">
      这里将展示社区优质创作案例、热门主题与灵感模板，激发你的创作思路。
    </text>
    <text class="inspiration-page__tip">
      （占位页面：当前后端未提供灵感广场相关接口，待后端补充
      "案例/模板列表" 类接口后，可参考 pages/skills/index.vue 的分页检索写法接入。）
    </text>
    <button class="inspiration-page__btn" type="primary" @tap="goChat">去创作台试试</button>
  </view>
</template>

<script setup lang="ts">
/** pages/inspiration/index.vue —— 灵感广场占位页（题面要求的顶部快捷入口之一）。 */
function goChat() {
  uni.navigateTo({ url: '/pages/index/index' })
}
</script>

<style lang="scss" scoped>
.inspiration-page {
  display: flex;
  flex-direction: column;
  align-items: center;
  padding: 160rpx 60rpx 0;
  text-align: center;
}

.inspiration-page__emoji {
  font-size: 100rpx;
  margin-bottom: 24rpx;
}

.inspiration-page__title {
  font-size: 34rpx;
  font-weight: 700;
  margin-bottom: 16rpx;
}

.inspiration-page__desc {
  font-size: 26rpx;
  color: #595959;
  margin-bottom: 20rpx;
  line-height: 1.6;
}

.inspiration-page__tip {
  font-size: 22rpx;
  color: #b0b0b0;
  margin-bottom: 60rpx;
  line-height: 1.6;
}
</style>
