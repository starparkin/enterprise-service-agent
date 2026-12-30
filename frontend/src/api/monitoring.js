import http from './http'

export function listAgentRuns(params) {
  return http.get('/monitoring/runs', { params })
}

export function getAgentRun(id) {
  return http.get(`/monitoring/runs/${id}`)
}

export function getAgentRunTrajectory(id) {
  return http.get(`/monitoring/runs/${id}/trajectory`)
}

export function getMonitoringStats() {
  return http.get('/monitoring/stats')
}

export function getMonitoringCosts() {
  return http.get('/monitoring/costs')
}
