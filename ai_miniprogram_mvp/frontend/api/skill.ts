/**
 * api/skill.ts —— 技能广场接口。
 * 对应后端 app/api/skills.py + app/schemas/skill.py
 */
import { http } from '@/utils/request'
import type { Page } from './types'

export interface SkillOut {
  id: number
  name: string
  author?: string | null
  category: string
  /** 产出内容类型标签，对齐 schema.sql skills.output_type（图文/文章/PPT/图片/视频/网页） */
  output_type?: string | null
  cover_image_url?: string | null
  description: string | null
  popularity: number
  is_active: boolean
  created_at: string
}

export interface SkillToggleResponse {
  skill_id: number
  enabled: boolean
}

export interface ListSkillsParams {
  keyword?: string
  category?: string
  sort?: 'popularity' | 'created_at'
  page?: number
  page_size?: number
}

/** 技能检索：支持关键词 / 分类 / 排序 / 分页。*/
export function listSkills(params: ListSkillsParams = {}): Promise<Page<SkillOut>> {
  return http.get<Page<SkillOut>>('/api/skills', {
    keyword: params.keyword,
    category: params.category,
    sort: params.sort ?? 'popularity',
    page: params.page ?? 1,
    page_size: params.page_size ?? 20,
  })
}

/** 我的已开启技能列表（后端直接返回数组，非分页结构）。*/
export function listMySkills(): Promise<SkillOut[]> {
  return http.get<SkillOut[]>('/api/skills/mine')
}

/**
 * 开启/关闭技能。
 * 超限时后端返回 HTTP 400，body: { detail: { code: 'SKILL_LIMIT_EXCEEDED', message: '...' } }，
 * utils/request.ts 中 parseErrorMessage 已统一解析为 ApiError { code, message }，
 * 调用方可以 catch (e: ApiError) 并判断 e.code === 'SKILL_LIMIT_EXCEEDED'。
 */
export function toggleSkill(skillId: number): Promise<SkillToggleResponse> {
  return http.post<SkillToggleResponse>(`/api/skills/${skillId}/toggle`, undefined, { silent: true })
}
