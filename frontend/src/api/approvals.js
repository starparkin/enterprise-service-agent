import http from './http'

export function listApprovals(params) {
  return http.get('/approvals', { params })
}

export function reviewApproval(id, payload) {
  return http.patch(`/approvals/${id}/review`, payload)
}
