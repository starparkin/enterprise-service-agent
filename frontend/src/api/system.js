import axios from 'axios'

const BASE_URL = import.meta.env.VITE_API_BASE_URL || '/api/v1'

/**
 * 健康检查开放，不携带令牌；仅用于登录页展示后端是否可达。
 */
export function checkHealth() {
  return axios.get(`${BASE_URL}/health`, { timeout: 5000 }).then((response) => response.data)
}
