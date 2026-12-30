function pad(value) {
  return String(value).padStart(2, '0')
}

/**
 * 后端部分模型使用不带时区的 UTC 时间；带 Z / 偏移量的时间保持原样。
 */
export function parseDate(value) {
  if (!value) return null
  if (value instanceof Date) return Number.isNaN(value.getTime()) ? null : value
  let text = String(value).trim()
  if (!text) return null
  if (/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}/.test(text) && !/([zZ]|[+-]\d{2}:?\d{2})$/.test(text)) {
    text += 'Z'
  }
  const date = new Date(text)
  return Number.isNaN(date.getTime()) ? null : date
}

export function formatDateTime(value, { seconds = false, fallback = '—' } = {}) {
  const date = parseDate(value)
  if (!date) return fallback
  const base = `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}`
  return seconds ? `${base}:${pad(date.getSeconds())}` : base
}

export function formatDate(value, { fallback = '—' } = {}) {
  const date = parseDate(value)
  if (!date) return fallback
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`
}

export function formatMoney(value) {
  const amount = Number(value ?? 0)
  if (!Number.isFinite(amount)) return '—'
  return `¥${amount.toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
}

export function formatNumber(value) {
  const number = Number(value ?? 0)
  return Number.isFinite(number) ? number.toLocaleString('zh-CN') : '—'
}

export function formatDuration(milliseconds) {
  const ms = Number(milliseconds)
  if (!Number.isFinite(ms) || ms < 0) return '—'
  if (ms < 1000) return `${Math.round(ms)} ms`
  if (ms < 60_000) return `${(ms / 1000).toFixed(1)} 秒`
  const minutes = Math.floor(ms / 60_000)
  const seconds = Math.round((ms % 60_000) / 1000)
  if (minutes < 60) return `${minutes} 分 ${seconds} 秒`
  return `${Math.floor(minutes / 60)} 小时 ${minutes % 60} 分`
}

export function shortId(value, length = 8) {
  if (!value) return '—'
  const text = String(value)
  return text.length > length + 2 ? `${text.slice(0, length)}…` : text
}

export function formatFileSize(bytes) {
  const size = Number(bytes)
  if (!Number.isFinite(size) || size < 0) return '—'
  if (size < 1024) return `${size} B`
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`
  return `${(size / 1024 / 1024).toFixed(1)} MB`
}

export function formatScore(value) {
  const score = Number(value)
  if (!Number.isFinite(score)) return '—'
  return score.toFixed(4)
}

/**
 * 审批剩余时间：仅用于显示，超时状态仍以后端返回的 status 为准。
 */
export function remainingTime(value) {
  const date = parseDate(value)
  if (!date) return ''
  const diff = date.getTime() - Date.now()
  if (diff <= 0) return '已到超时时间'
  const hours = Math.floor(diff / 3_600_000)
  const minutes = Math.max(1, Math.round((diff % 3_600_000) / 60_000))
  if (hours >= 24) {
    const days = Math.floor(hours / 24)
    return `剩余 ${days} 天 ${hours % 24} 小时`
  }
  return `剩余 ${hours} 小时 ${minutes} 分钟`
}
