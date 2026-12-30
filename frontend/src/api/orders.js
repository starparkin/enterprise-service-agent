import http from './http'

export function listOrders(params) {
  return http.get('/orders', { params })
}

export function getOrder(id) {
  return http.get(`/orders/${id}`)
}

export function updateOrderStatus(id, status) {
  return http.patch(`/orders/${id}/status`, { status })
}

export function cancelOrder(id) {
  return http.patch(`/orders/${id}/cancel`)
}
