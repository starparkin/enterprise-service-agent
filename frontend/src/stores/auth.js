import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import { getCurrentUser, login as loginApi } from '@/api/auth'
import { clearSession, readSession, writeSession } from '@/utils/session'
import { STAFF_ROLES } from '@/utils/constants'

export const useAuthStore = defineStore('auth', () => {
  const initial = readSession()
  const accessToken = ref(initial.accessToken)
  const refreshToken = ref(initial.refreshToken)
  const user = ref(initial.user)
  const initialized = ref(false)

  const isAuthenticated = computed(() => Boolean(accessToken.value && refreshToken.value && user.value))
  const role = computed(() => user.value?.role || '')
  const isStaff = computed(() => STAFF_ROLES.includes(role.value))
  const displayName = computed(() => user.value?.display_name || user.value?.username || '未登录')

  function applySession(data) {
    accessToken.value = data.access_token
    refreshToken.value = data.refresh_token
    user.value = data.user
    writeSession({
      accessToken: accessToken.value,
      refreshToken: refreshToken.value,
      user: user.value,
    })
  }

  function clear() {
    accessToken.value = ''
    refreshToken.value = ''
    user.value = null
    clearSession()
  }

  async function login(credentials) {
    const data = await loginApi(credentials)
    if (!data?.access_token || !data?.refresh_token || !data?.user) {
      throw new Error('登录响应缺少必要字段，请升级前端或检查后端版本')
    }
    if (!STAFF_ROLES.includes(data.user.role)) {
      throw new Error('当前账号不是管理后台账号，请使用管理员、客服或审批人员账号登录')
    }
    applySession(data)
    initialized.value = true
    return data.user
  }

  async function restoreSession() {
    if (initialized.value) return isAuthenticated.value
    if (!isAuthenticated.value) {
      initialized.value = true
      return false
    }
    try {
      const currentUser = await getCurrentUser()
      // HTTP 层可能在 /me 请求前静默刷新了 access_token，先同步最新令牌。
      const latest = readSession()
      accessToken.value = latest.accessToken
      refreshToken.value = latest.refreshToken
      user.value = currentUser
      writeSession({ accessToken: accessToken.value, refreshToken: refreshToken.value, user: user.value })
      initialized.value = true
      return true
    } catch (error) {
      clear()
      initialized.value = true
      throw error
    }
  }

  function logout() {
    // 后端未提供 /auth/logout，这里只撤销浏览器端会话；已签发的 JWT 在过期前仍有效。
    clear()
    initialized.value = true
  }

  function hasRole(roles) {
    return !roles?.length || roles.includes(role.value)
  }

  return {
    accessToken,
    refreshToken,
    user,
    initialized,
    role,
    isAuthenticated,
    isStaff,
    displayName,
    login,
    restoreSession,
    logout,
    hasRole,
  }
})
