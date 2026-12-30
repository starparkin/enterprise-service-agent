import http from './http'
import { getAccessToken } from '@/utils/session'

const BASE_URL = import.meta.env.VITE_API_BASE_URL || '/api/v1'

export function listConversations(params) {
  return http.get('/conversations', { params })
}

export function createConversation(payload = { title: '新会话' }) {
  return http.post('/conversations', payload)
}

export function getConversation(id) {
  return http.get(`/conversations/${id}`)
}

export function deleteConversation(id) {
  return http.delete(`/conversations/${id}`)
}

export function listMessages(id) {
  return http.get(`/conversations/${id}/messages`)
}

function readableError(data) {
  if (!data) return ''
  if (typeof data === 'string') {
    const text = data.trim()
    return text && !text.startsWith('<') ? text.slice(0, 200) : ''
  }
  if (typeof data.detail === 'string') return data.detail
  if (typeof data.detail?.message === 'string') return data.detail.message
  if (typeof data.message === 'string') return data.message
  return ''
}

/**
 * 使用 fetch 读取 POST 返回的 text/event-stream（axios 浏览器端无法逐块读取）。
 * 新后端不会发送逐字 token；message 事件表示一条完整回复，不能伪造打字机效果。
 */
export async function streamAgentChat(payload, { onEvent, signal } = {}) {
  let response
  try {
    response = await fetch(`${BASE_URL}/agent/chat`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Accept: 'text/event-stream',
        ...(getAccessToken() ? { Authorization: `Bearer ${getAccessToken()}` } : {}),
      },
      body: JSON.stringify(payload),
      signal,
    })
  } catch (error) {
    if (error?.name === 'AbortError') throw error
    throw new Error('无法连接智能客服服务，请确认后端已启动后重试')
  }

  if (!response.ok) {
    let data = null
    try {
      data = await response.json()
    } catch {
      // 非 JSON 错误响应仅按状态码给出提示。
    }
    const message = response.status === 401
      ? '登录状态已失效，请重新登录'
      : response.status === 403
        ? '当前账号无权使用智能客服'
        : readableError(data) || `智能客服服务请求失败（${response.status}）`
    const error = new Error(message)
    error.status = response.status
    throw error
  }
  if (!response.body) throw new Error('当前浏览器不支持流式响应，请升级浏览器后重试')

  const reader = response.body.getReader()
  const decoder = new TextDecoder('utf-8')
  let buffer = ''

  const dispatch = async (rawFrame) => {
    const lines = rawFrame.replace(/\r\n/g, '\n').split('\n')
    let event = 'message'
    const dataLines = []
    for (const line of lines) {
      if (line.startsWith('event:')) event = line.slice(6).trim()
      else if (line.startsWith('data:')) dataLines.push(line.slice(5).trimStart())
    }
    if (!dataLines.length) return
    let data
    try {
      data = JSON.parse(dataLines.join('\n'))
    } catch {
      throw new Error('服务返回的流式数据无法解析，请稍后重试')
    }
    if (onEvent) await onEvent(event, data)
  }

  try {
    while (true) {
      const { value, done } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })
      buffer = buffer.replace(/\r\n/g, '\n')
      let boundary = buffer.indexOf('\n\n')
      while (boundary !== -1) {
        await dispatch(buffer.slice(0, boundary))
        buffer = buffer.slice(boundary + 2)
        boundary = buffer.indexOf('\n\n')
      }
    }
    buffer += decoder.decode()
    if (buffer.trim()) await dispatch(buffer)
  } catch (error) {
    if (error?.name === 'AbortError') throw error
    throw error instanceof Error ? error : new Error('智能客服连接中断，请重试')
  } finally {
    reader.releaseLock?.()
  }
}
