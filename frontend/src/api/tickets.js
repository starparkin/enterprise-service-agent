import http from './http'

export function listTickets(params) {
  return http.get('/tickets', { params })
}

export function getTicket(id) {
  return http.get(`/tickets/${id}`)
}

export function updateTicketStatus(id, payload) {
  return http.patch(`/tickets/${id}/status`, payload)
}
