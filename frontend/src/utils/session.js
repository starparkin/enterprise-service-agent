const STORAGE_KEY = 'esa.admin.session.v1'

function getStorage() {
  try {
    return typeof window !== 'undefined' ? window.localStorage : null
  } catch {
    return null
  }
}

function readRaw() {
  const storage = getStorage()
  if (!storage) return {}
  try {
    const parsed = JSON.parse(storage.getItem(STORAGE_KEY) || '{}')
    return parsed && typeof parsed === 'object' ? parsed : {}
  } catch {
    return {}
  }
}

function writeRaw(value) {
  const storage = getStorage()
  if (!storage) return
  try {
    storage.setItem(STORAGE_KEY, JSON.stringify(value))
  } catch {
    // 浏览器禁用存储时仍可在当前标签页内使用，刷新后需要重新登录。
  }
}

/**
 * 读写与 Pinia 解耦，HTTP 层刷新令牌时无需导入 store，避免循环依赖。
 */
export function readSession() {
  const session = readRaw()
  return {
    accessToken: typeof session.accessToken === 'string' ? session.accessToken : '',
    refreshToken: typeof session.refreshToken === 'string' ? session.refreshToken : '',
    user: session.user && typeof session.user === 'object' ? session.user : null,
  }
}

export function writeSession(session) {
  writeRaw({
    accessToken: session.accessToken || '',
    refreshToken: session.refreshToken || '',
    user: session.user || null,
  })
}

export function clearSession() {
  const storage = getStorage()
  if (!storage) return
  try {
    storage.removeItem(STORAGE_KEY)
  } catch {
    // ignore storage failures
  }
}

export function getAccessToken() {
  return readSession().accessToken
}

export function getRefreshToken() {
  return readSession().refreshToken
}

export function updateTokens(accessToken, refreshToken) {
  const current = readSession()
  writeSession({
    ...current,
    accessToken: accessToken || current.accessToken,
    refreshToken: refreshToken || current.refreshToken,
  })
}
