import axios from 'axios'
import { clearSession, getAccessToken, getRefreshToken, updateTokens } from '@/utils/session'

const BASE_URL = import.meta.env.VITE_API_BASE_URL || '/api/v1'

export class ApiError extends Error {
  constructor(message, { status = 0, code = null, details = null } = {}) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.details = details
  }
}

const statusMessages = {
  400: '请求参数有误，请检查后重试',
  401: '登录状态已失效，请重新登录',
  403: '当前账号无权执行此操作',
  404: '请求的资源不存在',
  409: '数据状态冲突，请刷新后重试',
  422: '提交的数据未通过校验',
  429: '请求过于频繁，请稍后重试',
}

function readableMessage(data) {
  if (!data) return ''
  if (typeof data === 'string') {
    const text = data.trim()
    return text && !text.startsWith('<') ? text.slice(0, 300) : ''
  }
  if (typeof data !== 'object') return ''
  const detail = data.detail
  if (typeof data.message === 'string' && data.message.trim()) return data.message
  if (typeof detail === 'string' && detail.trim()) return detail
  if (detail && typeof detail === 'object' && typeof detail.message === 'string') return detail.message
  const detailList = Array.isArray(data.details) ? data.details : Array.isArray(detail) ? detail : null
  if (detailList?.length) {
    return detailList
      .map((item) => (typeof item === 'string' ? item : item?.msg || item?.message || ''))
      .filter(Boolean)
      .join('；')
  }
  return ''
}

export function toApiError(error, fallback = '请求失败，请稍后重试') {
  if (error instanceof ApiError) return error
  const response = error?.response
  const status = response?.status || 0
  let message = ''

  if (error?.code === 'ECONNABORTED') {
    message = '请求超时，请稍后重试'
  } else if (!response) {
    message = error?.message && error.message !== 'Network Error'
      ? error.message
      : '无法连接后端服务，请确认服务已启动后重试'
  } else {
    message = readableMessage(response.data) || statusMessages[status] || (status >= 500 ? '服务暂时不可用，请稍后重试' : '')
  }

  return new ApiError(message || fallback, {
    status,
    code: response?.data?.code ?? error?.code ?? null,
    details: response?.data?.details ?? null,
  })
}

export function getErrorMessage(error, fallback = '操作失败，请稍后重试') {
  return error?.message || fallback
}

const http = axios.create({
  baseURL: BASE_URL,
  timeout: 20000,
})

const refreshClient = axios.create({
  baseURL: BASE_URL,
  timeout: 15000,
})

let refreshPromise = null

function unwrapAuthResponse(payload) {
  if (payload && typeof payload === 'object' && 'data' in payload && 'code' in payload) {
    return payload.data
  }
  return payload
}

async function refreshAccessToken() {
  const refreshToken = getRefreshToken()
  if (!refreshToken) throw new ApiError('登录状态已失效，请重新登录', { status: 401 })
  if (!refreshPromise) {
    refreshPromise = refreshClient
      .post('/auth/refresh', { refresh_token: refreshToken })
      .then((response) => {
        const payload = unwrapAuthResponse(response.data)
        if (!payload?.access_token) {
          throw new ApiError('刷新登录态失败，请重新登录', { status: 401 })
        }
        updateTokens(payload.access_token, payload.refresh_token)
        return payload.access_token
      })
      .finally(() => {
        refreshPromise = null
      })
  }
  return refreshPromise
}

http.interceptors.request.use((config) => {
  if (!config.skipAuth) {
    const token = getAccessToken()
    if (token) {
      config.headers.Authorization = `Bearer ${token}`
    }
  }
  return config
})

http.interceptors.response.use(
  (response) => response.data,
  async (error) => {
    const original = error?.config
    const status = error?.response?.status
    const isAuthRequest = ['/auth/login', '/auth/refresh', '/auth/register'].some((path) =>
      String(original?.url || '').includes(path),
    )

    if (status === 401 && original && !original.skipAuth && !isAuthRequest) {
      if (!original._retry && getRefreshToken()) {
        original._retry = true
        try {
          const token = await refreshAccessToken()
          original.headers = original.headers || {}
          original.headers.Authorization = `Bearer ${token}`
          return http(original)
        } catch (refreshError) {
          clearSession()
          window.dispatchEvent(new Event('auth:expired'))
          throw new ApiError('登录状态已失效，请重新登录', { status: 401, code: 'SESSION_EXPIRED' })
        }
      }
      if (original._retry || !getRefreshToken()) {
        clearSession()
        window.dispatchEvent(new Event('auth:expired'))
      }
    }

    return Promise.reject(toApiError(error))
  },
)

export default http
