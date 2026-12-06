/**
 * api/conversation.ts —— AI 对话创作台接口。
 * 对应后端 app/api/conversations.py + app/schemas/conversation.py / message.py
 *
 * 注意：发送消息接口 (POST /api/conversations/{id}/messages) 返回的是
 * text/event-stream 流式响应，不适合用普通 http.post 处理，
 * 已在 utils/sse.ts 中单独封装 streamChatMessage，本文件只保留
 * “创建会话” 与 “历史会话列表” 两个普通 JSON 接口。
 */
import { http } from '@/utils/request'
import type { Page } from './types'

export interface ConversationCreate {
  title?: string | null
  skill_id?: number | null
}

export interface ConversationOut {
  id: number
  title: string | null
  skill_id: number | null
  status: number
  created_at: string
  updated_at: string
}

/** 创建一个新的 AI 对话创作台会话。*/
export function createConversation(payload: ConversationCreate = {}): Promise<ConversationOut> {
  return http.post<ConversationOut>('/api/conversations', payload)
}

/** 分页获取历史会话列表。*/
export function listConversations(page = 1, pageSize = 20): Promise<Page<ConversationOut>> {
  return http.get<Page<ConversationOut>>('/api/conversations', { page, page_size: pageSize })
}

/** 发送消息的请求体类型，供 utils/sse.ts 的 streamChatMessage 使用。
 * 对齐后端 app/schemas/message.py MessageCreate：content / skill_id / style_params。
 * （题面中提到的 content_type 字段在当前后端 schema 中不存在，故未加入，
 *  如后端后续扩展该字段，在此处与 MessageCreate 同步补充即可。）
 */
export interface MessageCreate {
  content: string
  skill_id?: number | null
  style_params?: Record<string, unknown> | null
}
