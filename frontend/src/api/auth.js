import http from './http'

function unwrap(payload) {
  if (payload && typeof payload === 'object' && 'data' in payload && 'code' in payload) {
    return payload.data
  }
  return payload
}

export async function login(credentials) {
  const response = await http.post('/auth/login', credentials, { skipAuth: true })
  return unwrap(response)
}

export async function getCurrentUser() {
  const response = await http.get('/auth/me')
  return unwrap(response)
}
