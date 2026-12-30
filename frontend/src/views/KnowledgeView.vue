<script setup>
import { computed, nextTick, onBeforeUnmount, reactive, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Delete, Plus, Refresh, Search, UploadFilled } from '@element-plus/icons-vue'
import PageHeader from '@/components/PageHeader.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import ErrorState from '@/components/ErrorState.vue'
import AppEmptyState from '@/components/AppEmptyState.vue'
import {
  createKnowledgeBase,
  deleteDocument,
  deleteKnowledgeBase,
  listDocuments,
  listKnowledgeBases,
  searchKnowledge,
  uploadDocument,
} from '@/api/knowledge'
import { getErrorMessage } from '@/api/http'
import { DOCUMENT_STATUS, infoOf, KB_TYPES } from '@/utils/constants'
import { formatDateTime } from '@/utils/format'

const ACCEPTED_EXTENSIONS = ['pdf', 'docx', 'txt', 'md']
const ACCEPT_ATTR = '.pdf,.docx,.txt,.md'
const POLL_INTERVAL = 3000
const UPLOAD_VISIBILITY_WINDOW = 180000

/* ------------------------------ 知识库列表 ------------------------------ */
const bases = ref([])
const basesLoading = ref(false)
const basesLoaded = ref(false)
const basesError = ref('')
const selectedId = ref('')
const activeBase = computed(() => bases.value.find((base) => base.id === selectedId.value) || null)

async function loadBases() {
  basesLoading.value = true
  basesError.value = ''
  try {
    const res = await listKnowledgeBases()
    const list = Array.isArray(res) ? res : res.items || []
    bases.value = list
    if (!list.some((base) => base.id === selectedId.value)) {
      selectedId.value = list[0]?.id || ''
    }
    basesLoaded.value = true
  } catch (err) {
    basesError.value = getErrorMessage(err, '知识库列表加载失败，请稍后重试')
  } finally {
    basesLoading.value = false
  }
}

const typeInfo = (type) => infoOf(KB_TYPES, type)

/* ------------------------------ 创建知识库 ------------------------------ */
const createOpen = ref(false)
const createFormRef = ref(null)
const createSubmitting = ref(false)
const createForm = reactive({ name: '', type: '', description: '' })
const createRules = {
  name: [
    { required: true, message: '请输入知识库名称', trigger: 'blur' },
    { max: 256, message: '名称不能超过 256 个字符', trigger: 'blur' },
  ],
  description: [{ max: 2000, message: '描述不能超过 2000 个字符', trigger: 'blur' }],
}

function openCreate() {
  Object.assign(createForm, { name: '', type: '', description: '' })
  createOpen.value = true
  nextTick(() => createFormRef.value?.clearValidate())
}

async function submitCreate() {
  if (!createFormRef.value) return
  const valid = await createFormRef.value.validate().catch(() => false)
  if (!valid) return
  createSubmitting.value = true
  try {
    const created = await createKnowledgeBase({
      name: createForm.name.trim(),
      type: createForm.type || null,
      description: createForm.description.trim() || null,
    })
    ElMessage.success('知识库创建成功')
    createOpen.value = false
    selectedId.value = created?.id || selectedId.value
    await loadBases()
    if (created?.id && selectedId.value === created.id) await loadDocuments(created.id)
  } catch (err) {
    ElMessage.error(getErrorMessage(err, '知识库创建失败，请稍后重试'))
  } finally {
    createSubmitting.value = false
  }
}

async function removeBase(kb) {
  if (isUploading.value) {
    ElMessage.warning('文档上传进行中，请等待上传完成后再删除知识库')
    return
  }
  try {
    await ElMessageBox.confirm(
      `确认删除知识库“${kb.name}”？库内文档及解析结果将一并移除，删除后不可恢复。`,
      '删除知识库',
      { type: 'warning', confirmButtonText: '确认删除', cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  try {
    await deleteKnowledgeBase(kb.id)
    ElMessage.success('知识库已删除')
    if (selectedId.value === kb.id) selectedId.value = ''
    await loadBases()
  } catch (err) {
    ElMessage.error(getErrorMessage(err, '知识库删除失败，请稍后重试'))
  }
}

/* ------------------------------ 文档列表与轮询 ------------------------------ */
const documents = ref([])
const docsLoading = ref(false)
const docsLoaded = ref(false)
const docsError = ref('')
const deletingDocId = ref('')
let pollTimer = null
let docsRequestSeq = 0
let uploadFollowupKbId = ''
let uploadFollowupUntil = 0
let uploadFollowupDocId = ''

function stopPolling() {
  if (pollTimer) {
    clearTimeout(pollTimer)
    pollTimer = null
  }
}

function clearUploadFollowup() {
  uploadFollowupKbId = ''
  uploadFollowupUntil = 0
  uploadFollowupDocId = ''
}

function schedulePoll(kbId) {
  stopPolling()
  if (!kbId || kbId !== selectedId.value) return
  const parsing = documents.value.some((doc) => ['pending', 'processing'].includes(doc.status))
  const waitingForUpload = uploadFollowupKbId === kbId && Date.now() < uploadFollowupUntil
  if (!parsing && !waitingForUpload) return
  pollTimer = setTimeout(() => {
    pollTimer = null
    if (selectedId.value === kbId) loadDocuments(kbId, { silent: true })
  }, POLL_INTERVAL)
}

async function loadDocuments(kbId = selectedId.value, { silent = false } = {}) {
  if (!kbId) {
    documents.value = []
    docsLoaded.value = true
    docsError.value = ''
    docsLoading.value = false
    stopPolling()
    return
  }
  const seq = ++docsRequestSeq
  if (!silent) {
    docsLoading.value = true
    docsError.value = ''
  }
  try {
    const res = await listDocuments(kbId)
    if (seq !== docsRequestSeq || kbId !== selectedId.value) return
    documents.value = Array.isArray(res) ? res : res.items || []
    docsLoaded.value = true
    if (
      uploadFollowupKbId === kbId
      && (
        (uploadFollowupDocId && documents.value.some((doc) => doc.id === uploadFollowupDocId))
        || (!uploadFollowupDocId && documents.value.length)
      )
    ) {
      clearUploadFollowup()
    }
    schedulePoll(kbId)
  } catch (err) {
    if (seq !== docsRequestSeq || kbId !== selectedId.value) return
    if (silent) {
      schedulePoll(kbId)
    } else {
      docsError.value = getErrorMessage(err, '文档列表加载失败，请稍后重试')
    }
  } finally {
    if (seq === docsRequestSeq) docsLoading.value = false
  }
}

function reloadDocuments() {
  if (selectedId.value) loadDocuments(selectedId.value)
}

watch(selectedId, (kbId) => {
  stopPolling()
  clearUploadFollowup()
  docsRequestSeq += 1
  docsLoading.value = false
  docsLoaded.value = false
  docsError.value = ''
  documents.value = []
  resetSearch()
  if (kbId) loadDocuments(kbId)
})

const docStatus = (status) => infoOf(DOCUMENT_STATUS, status)

async function removeDocument(doc) {
  const kbId = selectedId.value
  if (!kbId) return
  try {
    await ElMessageBox.confirm(
      `确认删除文档“${doc.title || '未命名文档'}”？该文档的解析分块将一并移除，删除后不可恢复。`,
      '删除文档',
      { type: 'warning', confirmButtonText: '确认删除', cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  deletingDocId.value = doc.id
  try {
    await deleteDocument(kbId, doc.id)
    ElMessage.success('文档已删除')
    await Promise.all([loadDocuments(kbId), loadBases()])
  } catch (err) {
    ElMessage.error(getErrorMessage(err, '文档删除失败，请稍后重试'))
  } finally {
    deletingDocId.value = ''
  }
}

/* ------------------------------ 上传文档 ------------------------------ */
const fileInputRef = ref(null)
const uploads = ref([])
const uploadingCount = ref(0)
const isUploading = computed(() => uploadingCount.value > 0)
const visibleUploads = computed(() => uploads.value.filter((item) => item.kbId === selectedId.value))
let uploadSeq = 0

function pickFiles() {
  if (!activeBase.value || isUploading.value) return
  fileInputRef.value?.click()
}

function onFileChange(event) {
  const files = Array.from(event.target.files || [])
  event.target.value = ''
  enqueueUploads(files)
}

function onDrop(event) {
  if (!activeBase.value || isUploading.value) return
  enqueueUploads(Array.from(event.dataTransfer?.files || []))
}

function enqueueUploads(files) {
  if (!files.length || !activeBase.value || isUploading.value) return
  const kbId = selectedId.value
  const valid = []
  const rejected = []
  for (const file of files) {
    const ext = file.name.split('.').pop()?.toLowerCase() || ''
    if (!ACCEPTED_EXTENSIONS.includes(ext)) rejected.push(`${file.name}（格式不支持）`)
    else if (!file.size) rejected.push(`${file.name}（空文件）`)
    else valid.push(file)
  }
  if (rejected.length) {
    ElMessage.warning(`以下文件未上传：${rejected.join('、')}。仅支持 PDF、DOCX、TXT、MD 非空文件。`)
  }
  if (!valid.length) return
  runUploads(kbId, valid)
}

async function runUploads(kbId, files) {
  uploadingCount.value += 1
  try {
    for (const file of files) {
      uploads.value.push({
        id: ++uploadSeq,
        kbId,
        name: file.name,
        progress: 0,
        status: 'uploading',
        error: '',
      })
      const entry = uploads.value[uploads.value.length - 1]
      try {
        const uploaded = await uploadDocument(kbId, file, (progress) => {
          entry.progress = progress
        })
        entry.progress = 100
        entry.status = 'done'
        if (selectedId.value === kbId) {
          uploadFollowupKbId = kbId
          uploadFollowupUntil = Date.now() + UPLOAD_VISIBILITY_WINDOW
          uploadFollowupDocId = uploaded?.id || ''
          await Promise.all([loadDocuments(kbId), loadBases()])
        } else {
          await loadBases()
        }
      } catch (err) {
        entry.status = 'error'
        entry.error = getErrorMessage(err, '上传失败，请稍后重试')
        ElMessage.error(`${file.name}：${entry.error}`)
      }
    }
  } finally {
    uploadingCount.value -= 1
  }
}

function clearUploadHistory() {
  if (isUploading.value) return
  uploads.value = uploads.value.filter((item) => item.kbId !== selectedId.value)
}

/* ------------------------------ 知识检索 ------------------------------ */
const query = ref('')
const topK = ref(5)
const searching = ref(false)
const searchError = ref('')
const searchResult = ref(null)

function resetSearch() {
  query.value = ''
  searchError.value = ''
  searchResult.value = null
  searching.value = false
}

async function runSearch() {
  const q = query.value.trim()
  if (!q) {
    ElMessage.warning('请输入要检索的问题或关键词')
    return
  }
  const kbId = selectedId.value
  if (!kbId) return
  searching.value = true
  searchError.value = ''
  searchResult.value = null
  try {
    const res = await searchKnowledge(kbId, { q, top_k: topK.value })
    if (kbId !== selectedId.value) return
    searchResult.value = {
      query: res.query || q,
      results: res.results || [],
      total: res.total ?? (res.results || []).length,
    }
  } catch (err) {
    if (kbId !== selectedId.value) return
    searchError.value = getErrorMessage(err, '知识检索失败，请稍后重试')
  } finally {
    if (kbId === selectedId.value) searching.value = false
  }
}

function formatScore(score) {
  const value = Number(score)
  return Number.isFinite(value) ? value.toFixed(4) : '—'
}

async function refreshWorkspace() {
  await loadBases()
  if (selectedId.value) await loadDocuments(selectedId.value)
}

onBeforeUnmount(stopPolling)
loadBases()
</script>

<template>
  <div class="page knowledge-page">
    <PageHeader title="知识库" description="维护客服知识文档，查看解析进度，并直接验证语义检索效果。">
      <el-button :icon="Refresh" :loading="basesLoading" @click="refreshWorkspace">刷新</el-button>
    </PageHeader>

    <div v-if="basesError && !bases.length" class="kb-error surface">
      <ErrorState :message="basesError" @retry="loadBases" />
    </div>

    <div v-else class="kb-shell">
      <aside class="kb-panel surface" aria-label="知识库列表">
        <div class="kb-panel__head">
          <div>
            <h2>知识库</h2>
            <p>{{ bases.length }} 个</p>
          </div>
          <el-button type="primary" size="small" :icon="Plus" @click="openCreate">新建</el-button>
        </div>

        <div v-if="basesError" class="kb-panel__warning">
          <span>{{ basesError }}</span>
          <button type="button" @click="loadBases">重试</button>
        </div>

        <div v-if="basesLoading && !bases.length" class="kb-panel__loading">正在加载知识库…</div>
        <div v-else-if="basesLoaded && !bases.length" class="kb-panel__empty">
          <span>还没有知识库</span>
          <small>新建一个知识库，再上传企业知识文档。</small>
          <el-button type="primary" plain size="small" :icon="Plus" @click="openCreate">创建第一个知识库</el-button>
        </div>
        <ul v-else class="kb-list">
          <li v-for="kb in bases" :key="kb.id" class="kb-item" :class="{ 'is-active': kb.id === selectedId }">
            <button
              type="button"
              class="kb-item__main"
              :aria-current="kb.id === selectedId ? 'true' : undefined"
              @click="selectedId = kb.id"
            >
              <span class="kb-item__name">{{ kb.name }}</span>
              <span v-if="kb.description" class="kb-item__desc">{{ kb.description }}</span>
              <span class="kb-item__meta">
                <span v-if="kb.type" class="kb-type">{{ typeInfo(kb.type).label }}</span>
                <span>{{ kb.document_count ?? 0 }} 篇文档</span>
              </span>
            </button>
            <button
              type="button"
              class="kb-item__delete"
              :aria-label="`删除知识库 ${kb.name}`"
              :title="isUploading ? '上传进行中，暂不可删除' : '删除知识库'"
              :disabled="isUploading"
              @click="removeBase(kb)"
            >
              <el-icon><Delete /></el-icon>
            </button>
          </li>
        </ul>
      </aside>

      <main class="kb-main">
        <section v-if="!activeBase && basesLoaded" class="kb-blank surface">
          <AppEmptyState
            title="选择一个知识库开始管理"
            :description="bases.length ? '在左侧选择知识库，查看文档并测试检索效果。' : '创建知识库后，即可上传 PDF、DOCX、TXT 或 Markdown 文档。'"
          />
        </section>

        <template v-else-if="activeBase">
          <section class="docs-panel surface">
            <div class="docs-head">
              <div class="docs-head__title">
                <span class="eyebrow">当前知识库</span>
                <h2>{{ activeBase.name }}</h2>
                <p>
                  {{ activeBase.description || '暂无知识库描述' }}
                </p>
              </div>
              <div class="docs-head__meta">
                <StatusBadge v-if="activeBase.type" :label="typeInfo(activeBase.type).label" :tone="typeInfo(activeBase.type).tone" />
                <span>创建于 {{ formatDateTime(activeBase.created_at) }}</span>
              </div>
            </div>

            <div
              class="upload-zone"
              :class="{ 'is-disabled': isUploading }"
              role="button"
              tabindex="0"
              :aria-disabled="isUploading"
              aria-label="上传知识文档"
              @click="pickFiles"
              @keydown.enter.prevent="pickFiles"
              @keydown.space.prevent="pickFiles"
              @dragover.prevent
              @drop.prevent="onDrop"
            >
              <span class="upload-zone__icon"><el-icon><UploadFilled /></el-icon></span>
              <div class="upload-zone__text">
                <strong>{{ isUploading ? '文档上传中，请稍候…' : '拖拽文档到此处，或点击选择文件' }}</strong>
                <small>支持 PDF、DOCX、TXT、MD；上传后由服务端异步解析排版，下方进度会自动刷新。</small>
              </div>
              <el-button type="primary" plain size="small" :disabled="isUploading">选择文件</el-button>
              <input
                ref="fileInputRef"
                class="visually-hidden"
                type="file"
                multiple
                :accept="ACCEPT_ATTR"
                tabindex="-1"
                aria-hidden="true"
                @change="onFileChange"
              />
            </div>

            <div v-if="visibleUploads.length" class="upload-list" aria-live="polite">
              <div class="upload-list__head">
                <span>本次上传</span>
                <button v-if="!isUploading" type="button" class="link-button" @click="clearUploadHistory">清除记录</button>
              </div>
              <div v-for="item in visibleUploads" :key="item.id" class="upload-item" :class="`is-${item.status}`">
                <div class="upload-item__row">
                  <span class="upload-item__name">{{ item.name }}</span>
                  <span class="upload-item__state">
                    {{ item.status === 'uploading' ? `${item.progress}%` : item.status === 'done' ? '已上传，等待解析' : '上传失败' }}
                  </span>
                </div>
                <el-progress
                  :percentage="item.progress"
                  :status="item.status === 'error' ? 'exception' : item.status === 'done' ? 'success' : undefined"
                  :stroke-width="5"
                  :show-text="false"
                />
                <small v-if="item.status === 'error'" class="upload-item__error">{{ item.error }}</small>
              </div>
            </div>

            <div class="docs-toolbar">
              <div>
                <h3>知识文档</h3>
                <span>解析状态每 {{ POLL_INTERVAL / 1000 }} 秒自动检查</span>
              </div>
              <button type="button" class="text-button" :disabled="docsLoading" @click="reloadDocuments">刷新文档</button>
            </div>

            <ErrorState v-if="docsError" :message="docsError" @retry="reloadDocuments" />
            <el-table
              v-else
              v-loading="docsLoading && !docsLoaded"
              :data="documents"
              row-key="id"
              class="docs-table"
              table-layout="auto"
            >
              <el-table-column label="文档标题" min-width="230">
                <template #default="{ row }">
                  <div class="doc-title">
                    <strong>{{ row.title || '未命名文档' }}</strong>
                    <small class="mono">{{ row.id }}</small>
                  </div>
                </template>
              </el-table-column>
              <el-table-column label="格式" min-width="76">
                <template #default="{ row }">
                  <span class="file-type">{{ (row.file_type || '—').toUpperCase() }}</span>
                </template>
              </el-table-column>
              <el-table-column label="解析状态" min-width="108">
                <template #default="{ row }">
                  <StatusBadge :label="docStatus(row.status).label" :tone="docStatus(row.status).tone" />
                </template>
              </el-table-column>
              <el-table-column label="分块数" min-width="76" align="center">
                <template #default="{ row }">
                  <span class="chunk-count">{{ row.chunk_count ?? 0 }}</span>
                </template>
              </el-table-column>
              <el-table-column label="上传时间" min-width="150">
                <template #default="{ row }">
                  <span class="date-cell">{{ formatDateTime(row.created_at) }}</span>
                </template>
              </el-table-column>
              <el-table-column label="操作" width="82" fixed="right" align="right">
                <template #default="{ row }">
                  <button
                    type="button"
                    class="text-button text-button--danger"
                    :disabled="deletingDocId === row.id"
                    @click="removeDocument(row)"
                  >
                    {{ deletingDocId === row.id ? '删除中' : '删除' }}
                  </button>
                </template>
              </el-table-column>
              <template #empty>
                <AppEmptyState
                  :title="docsLoaded ? '这个知识库还没有文档' : '正在加载文档'"
                  :description="docsLoaded ? '拖拽或选择 PDF、DOCX、TXT、MD 文件开始构建知识库。' : '请稍候…'"
                />
              </template>
            </el-table>
          </section>

          <section class="search-panel surface">
            <div class="search-head">
              <div>
                <span class="eyebrow">检索测试</span>
                <h3>从当前知识库中查找相关内容</h3>
              </div>
              <small>返回语义最相近的文档片段，用于验证知识是否可被召回</small>
            </div>

            <form class="search-form" @submit.prevent="runSearch">
              <label for="kb-search-query" class="visually-hidden">检索问题或关键词</label>
              <el-input
                id="kb-search-query"
                v-model="query"
                size="large"
                clearable
                maxlength="500"
                placeholder="例如：商品签收后几天内可以申请退货？"
                :disabled="searching"
              >
                <template #prefix>
                  <el-icon><Search /></el-icon>
                </template>
              </el-input>
              <label for="kb-search-topk" class="topk-label">返回条数</label>
              <el-select id="kb-search-topk" v-model="topK" style="width: 96px" :disabled="searching" aria-label="返回结果条数">
                <el-option v-for="count in [3, 5, 10, 20, 50]" :key="count" :label="`${count} 条`" :value="count" />
              </el-select>
              <el-button type="primary" size="large" native-type="submit" :loading="searching">开始检索</el-button>
            </form>

            <div v-if="searchError" class="search-error" role="alert">
              <span>{{ searchError }}</span>
              <button type="button" class="link-button" @click="runSearch">重试</button>
            </div>

            <div v-else-if="searching" class="search-state">正在检索相关知识片段…</div>
            <div v-else-if="searchResult" class="search-results">
              <div class="search-results__summary">
                <span>检索问题：“{{ searchResult.query }}”</span>
                <strong>找到 {{ searchResult.total }} 条片段</strong>
              </div>
              <ol v-if="searchResult.results.length" class="result-list">
                <li v-for="(hit, index) in searchResult.results" :key="hit.chunk_id || index" class="result-item">
                  <div class="result-item__rank">{{ String(index + 1).padStart(2, '0') }}</div>
                  <div class="result-item__body">
                    <div class="result-item__meta">
                      <span class="result-item__doc">{{ hit.document_title || '未命名文档' }}</span>
                      <span>片段 #{{ hit.chunk_index ?? index }}</span>
                      <span class="result-item__score">相似度 {{ formatScore(hit.score) }}</span>
                    </div>
                    <p class="result-item__content">{{ hit.content }}</p>
                  </div>
                </li>
              </ol>
              <div v-else class="search-state">
                没有找到与“{{ searchResult.query }}”相关的片段。可以尝试换一种表述，或确认相关文档已完成解析。
              </div>
            </div>
            <div v-else class="search-state">
              输入一个客户可能会问的问题，验证对应知识能否被正确召回。
            </div>
          </section>
        </template>

        <section v-else class="kb-blank surface">
          <div class="kb-loading">正在加载知识库…</div>
        </section>
      </main>
    </div>

    <el-dialog v-model="createOpen" title="新建知识库" width="min(540px, 92vw)" append-to-body destroy-on-close>
      <el-form
        ref="createFormRef"
        :model="createForm"
        :rules="createRules"
        label-position="top"
        class="create-form"
        @submit.prevent="submitCreate"
      >
        <el-form-item label="知识库名称" prop="name">
          <el-input
            v-model="createForm.name"
            maxlength="256"
            placeholder="例如：售后服务政策库"
            autocomplete="off"
            @input="createForm.name = createForm.name.slice(0, 256)"
          />
        </el-form-item>
        <el-form-item label="知识类型（选填）" prop="type">
          <el-select v-model="createForm.type" placeholder="未分类" clearable style="width: 100%">
            <el-option v-for="(item, key) in KB_TYPES" :key="key" :label="item.label" :value="key" />
          </el-select>
        </el-form-item>
        <el-form-item label="知识库描述（选填）" prop="description">
          <el-input
            v-model="createForm.description"
            type="textarea"
            :rows="3"
            maxlength="2000"
            show-word-limit
            placeholder="说明这个知识库收录哪些资料，便于后续维护。"
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button :disabled="createSubmitting" @click="createOpen = false">取消</el-button>
        <el-button type="primary" :loading="createSubmitting" @click="submitCreate">创建知识库</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.surface {
  border: 1px solid #e7ebf3;
  border-radius: 14px;
  background: #fff;
}
.kb-error {
  min-height: 300px;
  padding: 24px;
}
.kb-shell {
  display: grid;
  grid-template-columns: 292px minmax(0, 1fr);
  align-items: start;
  gap: 18px;
}
.kb-panel {
  position: sticky;
  top: 82px;
  overflow: hidden;
}
.kb-panel__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 18px 16px 16px 18px;
  border-bottom: 1px solid #eef1f7;
}
.kb-panel__head h2 {
  margin: 0;
  color: #1f2e48;
  font-size: 15px;
  font-weight: 680;
}
.kb-panel__head p {
  margin: 3px 0 0;
  color: #929eb1;
  font-size: 11px;
}
.kb-panel__warning {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin: 12px;
  padding: 9px 10px;
  border-radius: 8px;
  color: #9c5b33;
  background: #fff7ee;
  font-size: 11px;
  line-height: 1.6;
}
.kb-panel__warning button {
  flex: none;
  padding: 0;
  border: 0;
  color: #b76a2e;
  background: transparent;
  font-size: 11px;
  cursor: pointer;
}
.kb-panel__loading {
  padding: 30px 18px;
  color: #8b97ad;
  font-size: 12px;
  text-align: center;
}
.kb-panel__empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 7px;
  padding: 30px 20px 32px;
  text-align: center;
}
.kb-panel__empty span {
  color: #40506c;
  font-size: 13px;
  font-weight: 600;
}
.kb-panel__empty small {
  margin-bottom: 5px;
  color: #8b97a9;
  font-size: 11px;
  line-height: 1.7;
}
.kb-list {
  margin: 0;
  padding: 8px;
  list-style: none;
  max-height: calc(100vh - 230px);
  overflow-y: auto;
}
.kb-item {
  position: relative;
  display: flex;
  align-items: stretch;
  margin-bottom: 4px;
  border-radius: 10px;
  transition: background 0.16s ease;
}
.kb-item:hover {
  background: #f7f9fd;
}
.kb-item.is-active {
  background: #eff3ff;
  box-shadow: inset 2px 0 0 #5d76ed;
}
.kb-item__main {
  flex: 1;
  min-width: 0;
  padding: 11px 4px 11px 12px;
  border: 0;
  background: transparent;
  text-align: left;
  cursor: pointer;
  font-family: inherit;
}
.kb-item__name {
  display: block;
  overflow: hidden;
  color: #2c3c57;
  font-size: 13px;
  font-weight: 600;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.kb-item.is-active .kb-item__name {
  color: #3653c8;
}
.kb-item__desc {
  display: -webkit-box;
  overflow: hidden;
  margin-top: 4px;
  color: #8a96a9;
  font-size: 11px;
  line-height: 1.55;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
}
.kb-item__meta {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 5px 8px;
  margin-top: 8px;
  color: #97a2b4;
  font-size: 10px;
}
.kb-type {
  padding: 2px 6px;
  border-radius: 5px;
  color: #667899;
  background: #edf1f8;
}
.kb-item__delete {
  flex: none;
  align-self: center;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 28px;
  height: 28px;
  margin-right: 6px;
  padding: 0;
  border: 0;
  border-radius: 7px;
  color: #99a5b8;
  background: transparent;
  cursor: pointer;
  font-size: 13px;
}
.kb-item__delete:hover:not(:disabled) {
  color: #d55151;
  background: #fff0f0;
}
.kb-item__delete:disabled {
  cursor: not-allowed;
  opacity: 0.45;
}
.kb-main {
  display: flex;
  flex-direction: column;
  gap: 18px;
  min-width: 0;
}
.kb-blank {
  min-height: 300px;
  display: flex;
  align-items: center;
  justify-content: center;
}
.kb-loading {
  color: #8b97ad;
  font-size: 12px;
}
.docs-panel {
  overflow: hidden;
  padding: 22px 22px 8px;
}
.docs-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 20px;
  margin-bottom: 18px;
}
.eyebrow {
  display: block;
  margin-bottom: 5px;
  color: #8b97ad;
  font-size: 10px;
  letter-spacing: 0.06em;
}
.docs-head__title {
  min-width: 0;
}
.docs-head__title h2 {
  margin: 0;
  color: #1f2e48;
  font-size: 21px;
  font-weight: 680;
  letter-spacing: -0.025em;
  line-height: 1.4;
  word-break: break-word;
}
.docs-head__title p {
  margin: 7px 0 0;
  color: #75839b;
  font-size: 12px;
  line-height: 1.75;
  white-space: pre-wrap;
  word-break: break-word;
}
.docs-head__meta {
  display: flex;
  align-items: flex-end;
  flex-direction: column;
  flex: none;
  gap: 8px;
}
.docs-head__meta > span {
  color: #98a3b5;
  font-size: 10px;
  white-space: nowrap;
}
.upload-zone {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 15px 16px;
  border: 1px dashed #cbd7f1;
  border-radius: 12px;
  background: linear-gradient(120deg, #f8faff, #fcfdff);
  cursor: pointer;
  outline: none;
  transition: border-color 0.16s ease, background 0.16s ease;
}
.upload-zone:hover,
.upload-zone:focus-visible {
  border-color: #8398eb;
  background: #f3f7ff;
}
.upload-zone.is-disabled {
  cursor: progress;
  opacity: 0.76;
}
.upload-zone__icon {
  flex: none;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 38px;
  height: 38px;
  border-radius: 10px;
  color: #5b73dc;
  background: #e9efff;
  font-size: 19px;
}
.upload-zone__text {
  flex: 1;
  min-width: 0;
}
.upload-zone__text strong {
  display: block;
  color: #334663;
  font-size: 12px;
  font-weight: 600;
}
.upload-zone__text small {
  display: block;
  margin-top: 4px;
  color: #8b98ac;
  font-size: 10px;
  line-height: 1.65;
}
.upload-zone > .el-button {
  flex: none;
}
.upload-list {
  margin-top: 12px;
  padding: 11px 13px 4px;
  border-radius: 10px;
  background: #f8fafd;
}
.upload-list__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 8px;
  color: #65748e;
  font-size: 11px;
}
.upload-item {
  margin-bottom: 10px;
}
.upload-item__row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 5px;
  font-size: 11px;
}
.upload-item__name {
  overflow: hidden;
  color: #44546e;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.upload-item__state {
  flex: none;
  color: #7f8ca2;
  font-size: 10px;
}
.upload-item.is-error .upload-item__state {
  color: #d25b5b;
}
.upload-item.is-done .upload-item__state {
  color: #479778;
}
.upload-item__error {
  display: block;
  margin-top: 3px;
  color: #d25b5b;
  font-size: 10px;
  line-height: 1.6;
}
.docs-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  margin-top: 20px;
  padding-bottom: 12px;
  border-bottom: 1px solid #edf0f6;
}
.docs-toolbar h3 {
  margin: 0;
  color: #263650;
  font-size: 13px;
  font-weight: 660;
}
.docs-toolbar span {
  display: block;
  margin-top: 3px;
  color: #96a2b5;
  font-size: 10px;
}
.text-button--danger {
  color: #cb5d5d;
}
.docs-table {
  width: calc(100% + 12px);
  margin: 0 -6px;
}
.doc-title {
  display: flex;
  flex-direction: column;
  gap: 3px;
  min-width: 0;
}
.doc-title strong {
  overflow: hidden;
  color: #31415d;
  font-size: 12px;
  font-weight: 550;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.doc-title small {
  color: #9aa6b7;
  font-size: 9px;
}
.file-type {
  display: inline-block;
  padding: 2px 6px;
  border-radius: 5px;
  color: #61738f;
  background: #eff2f8;
  font-size: 9px;
  font-weight: 650;
  letter-spacing: 0.03em;
}
.chunk-count {
  color: #465571;
  font-size: 12px;
  font-variant-numeric: tabular-nums;
}
.date-cell {
  color: #7e8ba0;
  font-size: 11px;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}
.search-panel {
  padding: 21px 22px 22px;
}
.search-head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 20px;
  margin-bottom: 15px;
}
.search-head h3 {
  margin: 0;
  color: #23344f;
  font-size: 16px;
  font-weight: 650;
  letter-spacing: -0.015em;
}
.search-head small {
  color: #96a2b4;
  font-size: 10px;
  line-height: 1.6;
}
.search-form {
  display: flex;
  align-items: center;
  gap: 9px;
}
.search-form > .el-input {
  flex: 1;
  min-width: 0;
}
.topk-label {
  flex: none;
  margin-left: 4px;
  color: #8290a6;
  font-size: 11px;
}
.search-error {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-top: 14px;
  padding: 11px 13px;
  border-radius: 9px;
  color: #9b5b52;
  background: #fff6f5;
  font-size: 12px;
  line-height: 1.65;
}
.link-button {
  flex: none;
  padding: 0;
  border: 0;
  color: #5e76df;
  background: transparent;
  font-size: 11px;
  cursor: pointer;
}
.search-state {
  margin-top: 16px;
  padding: 22px 16px;
  border-radius: 10px;
  color: #8d99ad;
  background: #f9fafd;
  font-size: 12px;
  line-height: 1.75;
  text-align: center;
}
.search-results {
  margin-top: 18px;
}
.search-results__summary {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 8px;
  color: #7d8a9f;
  font-size: 11px;
}
.search-results__summary span {
  min-width: 0;
  overflow-wrap: anywhere;
}
.search-results__summary strong {
  flex: none;
  color: #536bdd;
  font-weight: 600;
}
.result-list {
  margin: 0;
  padding: 0;
  list-style: none;
}
.result-item {
  display: flex;
  gap: 13px;
  padding: 14px 0;
  border-bottom: 1px solid #eef1f6;
}
.result-item:last-child {
  padding-bottom: 2px;
  border-bottom: 0;
}
.result-item__rank {
  flex: none;
  width: 26px;
  padding-top: 2px;
  color: #a4b0c3;
  font-size: 11px;
  font-weight: 650;
  font-variant-numeric: tabular-nums;
  letter-spacing: 0.04em;
}
.result-item__body {
  flex: 1;
  min-width: 0;
}
.result-item__meta {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px 10px;
  color: #8b98ac;
  font-size: 10px;
}
.result-item__doc {
  color: #435674;
  font-size: 11px;
  font-weight: 600;
}
.result-item__score {
  margin-left: auto;
  padding: 2px 7px;
  border-radius: 5px;
  color: #4e69d8;
  background: #edf2ff;
  font-variant-numeric: tabular-nums;
}
.result-item__content {
  margin: 8px 0 0;
  color: #44536d;
  font-size: 12px;
  line-height: 1.85;
  white-space: pre-wrap;
  word-break: break-word;
}
.create-form :deep(.el-form-item__label) {
  color: #66748d;
  font-size: 12px;
  font-weight: 550;
}
.visually-hidden {
  position: absolute !important;
  width: 1px !important;
  height: 1px !important;
  overflow: hidden !important;
  clip: rect(0 0 0 0) !important;
  white-space: nowrap !important;
}
@media (max-width: 1100px) {
  .kb-shell {
    grid-template-columns: 250px minmax(0, 1fr);
    gap: 14px;
  }
  .docs-panel,
  .search-panel {
    padding-right: 16px;
    padding-left: 16px;
  }
  .docs-head {
    flex-direction: column;
    gap: 10px;
  }
  .docs-head__meta {
    align-items: flex-start;
    flex-direction: row;
    align-items: center;
  }
}
@media (max-width: 860px) {
  .kb-shell {
    grid-template-columns: minmax(0, 1fr);
  }
  .kb-panel {
    position: static;
  }
  .kb-list {
    display: flex;
    max-height: none;
    gap: 6px;
    overflow-x: auto;
    padding: 8px;
  }
  .kb-item {
    flex: none;
    width: 235px;
    margin: 0;
    border: 1px solid #edf0f6;
  }
  .kb-panel__head {
    padding-top: 14px;
    padding-bottom: 12px;
  }
  .search-head {
    align-items: flex-start;
    flex-direction: column;
    gap: 6px;
  }
  .search-form {
    flex-wrap: wrap;
  }
  .search-form > .el-input {
    flex-basis: 100%;
  }
  .search-form > .el-button {
    flex: 1;
  }
  .topk-label {
    margin-left: 0;
  }
}
@media (max-width: 560px) {
  .upload-zone {
    align-items: flex-start;
    flex-wrap: wrap;
  }
  .upload-zone__text {
    flex-basis: calc(100% - 52px);
  }
  .upload-zone > .el-button {
    margin-left: 50px;
  }
  .search-results__summary {
    flex-direction: column;
    gap: 4px;
  }
}
</style>
