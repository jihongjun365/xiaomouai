/**
 * api/credit.ts —— 积分账本接口。
 * 对应后端 app/api/credits.py + app/schemas/credit.py
 */
import { http } from '@/utils/request'
import type { Page } from './types'

export interface BalanceOut {
  user_id: number
  credit_balance: number
}

export interface LedgerOut {
  id: number
  amount: number
  type: string
  freeze_id: number | null
  remark: string | null
  balance_after: number
  created_at: string
}

/** 查询积分余额。*/
export function getBalance(): Promise<BalanceOut> {
  return http.get<BalanceOut>('/api/credits/balance')
}

/** 分页查询积分流水。*/
export function getLedger(page = 1, pageSize = 20): Promise<Page<LedgerOut>> {
  return http.get<Page<LedgerOut>>('/api/credits/ledger', { page, page_size: pageSize })
}
