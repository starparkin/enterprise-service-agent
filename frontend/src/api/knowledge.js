import http from './http'

export function listKnowledgeBases() {
  return http.get('/knowledge-bases')
}

export function createKnowledgeBase(payload) {
  return http.post('/knowledge-bases', payload)
}

export function deleteKnowledgeBase(id) {
  return http.delete(`/knowledge-bases/${id}`)
}

export function listDocuments(kbId) {
  return http.get(`/knowledge-bases/${kbId}/documents`)
}

export function uploadDocument(kbId, file, onProgress) {
  const formData = new FormData()
  formData.append('file', file)
  return http.post(`/knowledge-bases/${kbId}/documents`, formData, {
    timeout: 120000,
    onUploadProgress: (event) => {
      if (onProgress && event.total) {
        onProgress(Math.min(99, Math.round((event.loaded / event.total) * 100)))
      }
    },
  })
}

export function deleteDocument(kbId, documentId) {
  return http.delete(`/knowledge-bases/${kbId}/documents/${documentId}`)
}

export function searchKnowledge(kbId, params) {
  return http.get(`/knowledge-bases/${kbId}/search`, { params })
}
