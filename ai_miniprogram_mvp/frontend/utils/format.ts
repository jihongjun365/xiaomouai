/** 通用格式化工具函数 */

/** 将 ISO 时间字符串格式化为 'YYYY-MM-DD HH:mm' */
export function formatDateTime(iso: string): string {
  if (!iso) return ''
  const d = new Date(iso.replace(/-/g, '/').replace('T', ' ').split('.')[0])
  if (Number.isNaN(d.getTime())) return iso
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`
}

/** 积分流水类型 -> 中文展示文案 */
export const CREDIT_TYPE_LABELS: Record<string, string> = {
  freeze: '预扣冻结',
  settle: '消费结算',
  release: '冻结释放',
  recharge: '充值',
  reward: '奖励赠送',
  refund: '退款',
}

export function creditTypeLabel(type: string): string {
  return CREDIT_TYPE_LABELS[type] || type
}

/** 作品类型 -> 中文展示文案 */
export const WORK_TYPE_LABELS: Record<string, string> = {
  text: '文案',
  article: '文案',
  image: '图片',
  video: '视频',
}

export function workTypeLabel(type: string): string {
  return WORK_TYPE_LABELS[type] || type
}
