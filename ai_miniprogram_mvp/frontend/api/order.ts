/**
 * api/order.ts —— 会员套餐 / 订单 / 微信支付接口。
 * 对应后端 app/api/orders.py + app/schemas/order.py
 */
import { http } from '@/utils/request'
import type { Page } from './types'

/** 会员套餐（月卡/季卡/年卡）。*/
export interface PlanOut {
  plan_id: number
  code: string
  name: string
  /** 价格，单位：分（微信支付要求）。*/
  amount: number
  /** 价格，单位：元，直接用于展示。*/
  amount_yuan: number
  bonus_credits: number
  period_days: number
}

/** 小程序 uni.requestPayment 所需的五个参数。*/
export interface WxPayParamsOut {
  timeStamp: string
  nonceStr: string
  package: string
  signType: string
  paySign: string
}

export interface OrderOut {
  id: number
  user_id: number
  product_type: string
  product_id: number
  /** 金额，单位：分。*/
  amount: number
  pay_channel: string
  wx_transaction_id: string | null
  /** pending-待支付 / paid-已支付 / closed-已关闭 / refunded-已退款 */
  status: 'pending' | 'paid' | 'closed' | 'refunded'
  created_at: string
  paid_at: string | null
}

export interface OrderCreateOut {
  order: OrderOut
  pay_params: WxPayParamsOut
  /** 为 true 时 pay_params 是占位值，前端应调用 mockPay 而不是 uni.requestPayment。*/
  preview_mode: boolean
}

/** 获取会员套餐列表（月卡/季卡/年卡），无需登录。*/
export function getPlans(): Promise<PlanOut[]> {
  return http.get<PlanOut[]>('/api/plans')
}

/** 创建订单，返回订单信息 + 微信支付参数。*/
export function createOrder(planId: number): Promise<OrderCreateOut> {
  return http.post<OrderCreateOut>('/api/orders', { plan_id: planId })
}

/** 查询订单状态，支付完成后可轮询此接口确认是否到账。*/
export function getOrder(orderId: number): Promise<OrderOut> {
  return http.get<OrderOut>(`/api/orders/${orderId}`)
}

/** 分页查询我的订单列表。*/
export function listOrders(page = 1, pageSize = 20): Promise<Page<OrderOut>> {
  return http.get<Page<OrderOut>>('/api/orders', { page, page_size: pageSize })
}

/**
 * 【仅PREVIEW_MODE可用】模拟支付成功：跳过真实微信支付，直接让订单变为已支付并发放积分。
 * 生产环境后端会对该接口返回 404，前端不应在生产包里提示/暴露这个入口。
 */
export function mockPay(orderId: number): Promise<OrderOut> {
  return http.post<OrderOut>(`/api/orders/${orderId}/mock-pay`)
}
