export const STAFF_ROLES = Object.freeze(['admin', 'agent', 'approver'])

export const ROLE_LABELS = Object.freeze({
  admin: '系统管理员',
  agent: '客服专员',
  approver: '审批专员',
  customer: '客户',
})

export const ORDER_STATUS = Object.freeze({
  pending: { label: '待支付', tone: 'warning' },
  paid: { label: '已支付', tone: 'primary' },
  shipped: { label: '已发货', tone: 'info' },
  delivered: { label: '已送达', tone: 'violet' },
  completed: { label: '已完成', tone: 'success' },
  cancelled: { label: '已取消', tone: 'neutral' },
})

export const ORDER_NEXT_STATUS = Object.freeze({
  pending: { value: 'paid', label: '标记为已支付' },
  paid: { value: 'shipped', label: '标记为已发货' },
  shipped: { value: 'delivered', label: '标记为已送达' },
  delivered: { value: 'completed', label: '完成订单' },
})

export const TICKET_TYPES = Object.freeze({
  refund: { label: '退款', tone: 'violet' },
  return: { label: '退货', tone: 'info' },
  exchange: { label: '换货', tone: 'primary' },
  complaint: { label: '投诉', tone: 'danger' },
  inquiry: { label: '咨询', tone: 'neutral' },
})

export const TICKET_STATUS = Object.freeze({
  pending: { label: '待处理', tone: 'warning' },
  agent_processing: { label: '处理中', tone: 'primary' },
  awaiting_info: { label: '待补充', tone: 'info' },
  pending_approval: { label: '待审批', tone: 'violet' },
  manual_processing: { label: '人工处理中', tone: 'info' },
  completed: { label: '已完成', tone: 'success' },
  rejected: { label: '已驳回', tone: 'danger' },
  failed: { label: '已失败', tone: 'danger' },
})

export const TICKET_PRIORITY = Object.freeze({
  low: { label: '低', tone: 'neutral' },
  normal: { label: '普通', tone: 'info' },
  high: { label: '高', tone: 'warning' },
  urgent: { label: '紧急', tone: 'danger' },
})

export const TICKET_ACTIONS = Object.freeze({
  create: '创建工单',
  assign: '指派处理人',
  process: '开始处理',
  reject: '驳回工单',
  complete: '完成工单',
  refund_request: '发起退款申请',
  approve: '审批通过',
  reject_refund: '审批驳回',
})

export const APPROVAL_STATUS = Object.freeze({
  pending: { label: '待审批', tone: 'warning' },
  approved: { label: '已通过', tone: 'success' },
  rejected: { label: '已驳回', tone: 'danger' },
  expired: { label: '已超时', tone: 'neutral' },
})

export const KB_TYPES = Object.freeze({
  product_manual: { label: '商品手册', tone: 'primary' },
  faq: { label: '常见问题', tone: 'info' },
  policy: { label: '售后政策', tone: 'violet' },
  general: { label: '通用知识', tone: 'neutral' },
})

export const DOCUMENT_STATUS = Object.freeze({
  pending: { label: '解析中', tone: 'warning' },
  processing: { label: '解析中', tone: 'warning' },
  completed: { label: '已完成', tone: 'success' },
  failed: { label: '解析失败', tone: 'danger' },
})

export function infoOf(map, key) {
  return map[key] || { label: key || '未知', tone: 'neutral' }
}
