<template>
  <view class="chat-page">
    <!-- 自定义导航栏（pages.json 中 index 页设置了 navigationStyle: custom） -->
    <view class="nav-bar" :style="{ paddingTop: statusBarHeight + 'px' }">
      <view class="nav-bar__content">
        <view class="nav-bar__icon-btn" @tap="drawerVisible = true">
          <text class="nav-bar__icon">☰</text>
        </view>
        <text class="nav-bar__title">AI创作对话</text>
        <view class="nav-bar__actions">
          <text class="nav-bar__link" @tap="goSkillSquare">技能广场</text>
          <text class="nav-bar__link" @tap="goInspiration">灵感广场</text>
        </view>
      </view>
    </view>

    <!-- 消息气泡流 -->
    <scroll-view
      class="chat-scroll"
      :style="{ top: navBarHeight + 'px' }"
      scroll-y
      :scroll-top="scrollTop"
      scroll-with-animation
    >
      <view v-if="messages.length === 0" class="chat-empty">
        <text>👋 我是你的AI创作助手，输入内容开始创作吧～</text>
      </view>
      <ChatBubble
        v-for="msg in messages"
        :key="msg.id"
        :role="msg.role"
        :content="msg.content"
        :avatar-url="userStore.userInfo?.avatar_url || ''"
        :streaming="msg.streaming"
      />
      <view class="chat-scroll__bottom-anchor"></view>
    </scroll-view>

    <!-- 底部悬浮输入框 -->
    <view class="input-bar">
      <view class="input-bar__lightning" @tap="skillPanelVisible = true">
        <text>⚡</text>
      </view>
      <input
        v-model="inputText"
        class="input-bar__input"
        placeholder="输入你想创作的内容..."
        confirm-type="send"
        :disabled="sending"
        @confirm="handleSend"
      />
      <view v-if="activeSkill" class="input-bar__skill-tag" @tap="activeSkill = null">
        {{ activeSkill.name }} ✕
      </view>
      <button class="input-bar__send" type="primary" size="mini" :loading="sending" @tap="handleSend">
        发送
      </button>
    </view>

    <AppDrawer
      :visible="drawerVisible"
      :nickname="userStore.userInfo?.nickname"
      :avatar-url="userStore.userInfo?.avatar_url"
      :credit-balance="userStore.creditBalance"
      @close="drawerVisible = false"
    />

    <SkillPanel
      :visible="skillPanelVisible"
      :skills="mySkills"
      :active-skill-id="activeSkill?.id"
      @close="skillPanelVisible = false"
      @select="handleSelectSkill"
    />
  </view>
</template>

<script setup lang="ts">
/**
 * pages/index/index.vue —— 首页 / AI对话创作台。
 *
 * 核心交互：
 * 1. 进入页面时懒创建一个会话（POST /api/conversations）；
 * 2. 用户输入文字 -> 先校验积分余额 -> 调用 utils/sse.ts 的 streamChatMessage
 *    以流式方式接收 AI 回复并逐字拼接到最后一条 assistant 消息上，形成打字机效果；
 * 3. 闪电图标打开"已开启技能"快捷面板（GET /api/skills/mine），选中后该技能 ID
 *    会作为 skill_id 一并带入下一次发送的消息请求体。
 */
import { computed, onMounted, reactive, ref } from 'vue'
import { onShow } from '@dcloudio/uni-app'
import ChatBubble from '@/components/ChatBubble.vue'
import SkillPanel from '@/components/SkillPanel.vue'
import AppDrawer from '@/components/AppDrawer.vue'
import { createConversation } from '@/api/conversation'
import { listMySkills, type SkillOut } from '@/api/skill'
import { streamChatMessage } from '@/utils/sse'
import { useUserStore } from '@/store/user'

const MESSAGE_CREDIT_COST = 10 // 与后端 app/api/conversations.py 中 MESSAGE_CREDIT_COST 保持一致，仅用于前端提前提示

interface ChatMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
  streaming?: boolean
}

const userStore = useUserStore()

const statusBarHeight = ref<number>(20)
const navBarHeight = ref<number>(64)
const drawerVisible = ref(false)
const skillPanelVisible = ref(false)
const inputText = ref('')
const sending = ref(false)
const scrollTop = ref(0)
const conversationId = ref<number | null>(null)
const mySkills = ref<SkillOut[]>([])
const activeSkill = ref<SkillOut | null>(null)

const messages = reactive<ChatMessage[]>([])

onMounted(async () => {
  const sysInfo = uni.getSystemInfoSync()
  statusBarHeight.value = sysInfo.statusBarHeight || 20
  navBarHeight.value = statusBarHeight.value + 44

  await ensureConversation()
  await loadMySkills()
})

onShow(() => {
  // 每次进入页面刷新一下积分余额展示（抽屉菜单里会用到）。
  userStore.refreshBalance().catch(() => undefined)
})

async function ensureConversation() {
  if (conversationId.value) return
  try {
    const conv = await createConversation({ title: '新的创作对话' })
    conversationId.value = conv.id
  } catch (e) {
    console.error('[index] 创建会话失败', e)
  }
}

async function loadMySkills() {
  try {
    mySkills.value = await listMySkills()
  } catch (e) {
    console.error('[index] 获取已开启技能失败', e)
  }
}

function handleSelectSkill(skill: SkillOut) {
  activeSkill.value = skill
  skillPanelVisible.value = false
}

function goSkillSquare() {
  uni.navigateTo({ url: '/pages/skills/index' })
}

function goInspiration() {
  uni.navigateTo({ url: '/pages/inspiration/index' })
}

function scrollToBottom() {
  // scroll-view 用一个持续递增的 scrollTop 触发滚动到底部；
  // 用一个足够大的数值即可保证始终滚到最底。
  scrollTop.value += 100000
}

async function handleSend() {
  const content = inputText.value.trim()
  if (!content || sending.value) return

  if (!conversationId.value) {
    await ensureConversation()
    if (!conversationId.value) {
      uni.showToast({ title: '会话创建失败，请重试', icon: 'none' })
      return
    }
  }

  // --- 发送前校验积分余额 ---
  try {
    const balance = await userStore.refreshBalance()
    if (balance < MESSAGE_CREDIT_COST) {
      uni.showModal({
        title: '积分不足',
        content: `发送一条消息需要 ${MESSAGE_CREDIT_COST} 积分，当前余额 ${balance}，是否前往充值？`,
        confirmText: '去充值',
        success: (res) => {
          if (res.confirm) {
            uni.navigateTo({ url: '/pages/recharge/index' })
          }
        },
      })
      return
    }
  } catch (e) {
    console.warn('[index] 查询积分余额失败，跳过预检', e)
  }

  const userMsg: ChatMessage = { id: `u_${Date.now()}`, role: 'user', content }
  const aiMsg: ChatMessage = { id: `a_${Date.now()}`, role: 'assistant', content: '', streaming: true }
  messages.push(userMsg)
  messages.push(aiMsg)
  inputText.value = ''
  sending.value = true
  scrollToBottom()

  streamChatMessage(
    conversationId.value,
    {
      content,
      skill_id: activeSkill.value?.id ?? null,
    },
    {
      onDelta: (delta) => {
        aiMsg.content += delta
        scrollToBottom()
      },
      onDone: () => {
        aiMsg.streaming = false
        sending.value = false
        userStore.refreshBalance().catch(() => undefined)
      },
      onError: (code, message) => {
        aiMsg.streaming = false
        aiMsg.content = aiMsg.content || '（生成失败）'
        sending.value = false
        if (code === 'INSUFFICIENT_CREDITS') {
          uni.showModal({
            title: '积分不足',
            content: '积分余额不足，无法继续生成，是否前往充值？',
            confirmText: '去充值',
            success: (res) => {
              if (res.confirm) uni.navigateTo({ url: '/pages/recharge/index' })
            },
          })
        } else {
          uni.showToast({ title: message, icon: 'none' })
        }
      },
      onNetworkError: (message) => {
        aiMsg.streaming = false
        sending.value = false
        uni.showToast({ title: message || '网络异常，请重试', icon: 'none' })
      },
    },
  )
}
</script>

<style lang="scss" scoped>
.chat-page {
  position: relative;
  height: 100vh;
  background: #f5f6fa;
  overflow: hidden;
}

.nav-bar {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  background: #ffffff;
  z-index: 100;
  box-shadow: 0 2rpx 8rpx rgba(0, 0, 0, 0.04);
}

.nav-bar__content {
  height: 44px;
  display: flex;
  align-items: center;
  padding: 0 20rpx;
}

.nav-bar__icon-btn {
  width: 60rpx;
  display: flex;
  align-items: center;
}

.nav-bar__icon {
  font-size: 36rpx;
}

.nav-bar__title {
  flex: 1;
  text-align: center;
  font-size: 32rpx;
  font-weight: 600;
}

.nav-bar__actions {
  display: flex;
  gap: 16rpx;
}

.nav-bar__link {
  font-size: 22rpx;
  color: #4a6cf7;
  white-space: nowrap;
}

.chat-scroll {
  position: absolute;
  left: 0;
  right: 0;
  bottom: 110rpx;
  box-sizing: border-box;
  padding-top: 20rpx;
}

.chat-empty {
  text-align: center;
  color: #b0b0b0;
  font-size: 26rpx;
  padding: 120rpx 60rpx;
}

.chat-scroll__bottom-anchor {
  height: 20rpx;
}

.input-bar {
  position: fixed;
  left: 0;
  right: 0;
  bottom: 0;
  display: flex;
  align-items: center;
  padding: 12rpx 20rpx calc(12rpx + env(safe-area-inset-bottom));
  background: #ffffff;
  box-shadow: 0 -2rpx 8rpx rgba(0, 0, 0, 0.04);
  box-sizing: border-box;
  z-index: 100;
}

.input-bar__lightning {
  width: 64rpx;
  height: 64rpx;
  border-radius: 50%;
  background: #eef1ff;
  display: flex;
  align-items: center;
  justify-content: center;
  margin-right: 12rpx;
  font-size: 30rpx;
  flex-shrink: 0;
}

.input-bar__input {
  flex: 1;
  background: #f5f6fa;
  border-radius: 32rpx;
  padding: 16rpx 24rpx;
  font-size: 28rpx;
  margin-right: 12rpx;
}

.input-bar__skill-tag {
  font-size: 20rpx;
  color: #4a6cf7;
  background: #eef1ff;
  border-radius: 20rpx;
  padding: 6rpx 14rpx;
  margin-right: 12rpx;
  white-space: nowrap;
}

.input-bar__send {
  flex-shrink: 0;
}
</style>
