<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  ChatDotRound,
  CircleCheck,
  Clock,
  Delete,
  Plus,
  Promotion,
  Refresh,
  VideoPause,
  WarningFilled,
} from '@element-plus/icons-vue'
import PageHeader from '@/components/PageHeader.vue'
import ErrorState from '@/components/ErrorState.vue'
import {
  deleteConversation,
  getConversation,
  listConversations,
  streamAgentChat,
} from '@/api/agent'
import { getErrorMessage } from '@/api/http'
import { useAuthStore } from '@/stores/auth'
import { AGENT_RUN_STATUS, AGENT_TOOL_LABELS, infoOf } from '@/utils/constants'
import { formatDateTime } from '@/utils/format'
import { renderMarkdown } from '@/utils/markdown'

const auth = useAuthStore()
const MAX_MESSAGE_LENGTH = 4000
const SUGGESTIONS = [
  { title: '查一下我的订单', prompt: '帮我查询一下我的订单列表和当前状态。' },
  { title: '商品收到时破损了', prompt: '商品收到时外包装破损，我想申请售后，需要提供什么信息？' },
  { title: '退款多久能到账？', prompt: '退款申请一般多久能到账？能帮我查一下退款进度吗？' },
]

/* ------------------------------ 会话列表 ------------------------------ */
const conversations = ref([])
const conversationTotal = ref(0)
const conversationsLoading = ref(false)
const conversationsError = ref('')
const conversationsLoaded = ref(false)

const activeId = ref('')
const activeConversation = computed(() => conversations.value.find((c) => c.id === activeId.value) || null)
const activeTitle = computed(() => activeConversation.value?.title || '新对话')

function plainPreview(text) {
  return String(text || '').replace(/[*_`#>]/g, '').replace(/\s+/g, ' ').trim()
}

async function loadConversations({ silent = false } = {}) {
  if (!silent) conversationsLoading.value = true
  conversationsError.value = ''
  try {
    const res = await listConversations({ page: 1, page_size: 50 })
    conversations.value = Array.isArray(res) ? res : res.items || []
    conversationTotal.value = res?.total ?? conversations.value.length
    conversationsLoaded.value = true
  } catch (err) {
    if (!silent) {
      conversationsError.value = getErrorMessage(err, '会话列表加载失败，请稍后重试')
    }
  } finally {
    if (!silent) conversationsLoading.value = false
  }
}

/* ------------------------------ 消息与流式状态 ------------------------------ */
const messages = ref([])
const activeLoading = ref(false)
const activeError = ref('')
const draft = ref('')
const sending = ref(false)
const inputRef = ref(null)
const messageListRef = ref(null)
const historyDrawer = ref(false)
let abortController = null
let streamState = { done: false, conversationId: null }
let conversationSeq = 0
let localSequence = 0

function displayMessages(list) {
  return (list || [])
    .filter((m) => m.role === 'user' || (m.role === 'assistant' && !m.metadata?.tool_calls && (m.content || '').trim()))
    .map((m) => ({
      id: m.id,
      role: m.role,
      content: m.content || '',
      createdAt: m.created_at,
      steps: [],
      streaming: false,
      error: '',
      approval: null,
      runId: null,
      status: m.role === 'assistant' ? 'completed' : null,
    }))
}

async function loadConversation(id, { silent = false } = {}) {
  if (!id) return
  const seq = ++conversationSeq
  if (!silent) {
    activeLoading.value = true
    activeError.value = ''
  }
  try {
    const detail = await getConversation(id)
    if (seq !== conversationSeq) return
    messages.value = displayMessages(detail.messages)
    activeLoading.value = false
    scrollToBottom()
  } catch (err) {
    if (seq !== conversationSeq) return
    activeLoading.value = false
    if (!silent) activeError.value = getErrorMessage(err, '会话内容加载失败，请稍后重试')
  }
}

async function selectConversation(id) {
  if (sending.value || !id || id === activeId.value) {
    historyDrawer.value = false
    return
  }
  activeId.value = id
  activeError.value = ''
  historyDrawer.value = false
  await loadConversation(id)
  nextTick(() => inputRef.value?.focus())
}

function startNewConversation() {
  if (sending.value) return
  conversationSeq += 1
  activeId.value = ''
  messages.value = []
  activeError.value = ''
  activeLoading.value = false
  draft.value = ''
  historyDrawer.value = false
  nextTick(() => inputRef.value?.focus())
}

async function removeConversation(conversation) {
  if (sending.value) {
    ElMessage.warning('客服正在回复，请等待本轮完成后管理会话')
    return
  }
  try {
    await ElMessageBox.confirm(
      `确认删除会话“${conversation.title || '新会话'}”？该会话的消息将一并删除，无法恢复。`,
      '删除会话',
      { type: 'warning', confirmButtonText: '删除会话', cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  try {
    await deleteConversation(conversation.id)
    ElMessage.success('会话已删除')
    if (activeId.value === conversation.id) {
      conversationSeq += 1
      activeId.value = ''
      messages.value = []
      activeError.value = ''
    }
    await loadConversations()
    if (!activeId.value && conversations.value.length && !messages.value.length) {
      await selectConversation(conversations.value[0].id)
    }
  } catch (err) {
    ElMessage.error(getErrorMessage(err, '会话删除失败，请稍后重试'))
  }
}

/* ------------------------------ 发送与 SSE 事件 ------------------------------ */
function scrollToBottom() {
  nextTick(() => {
    const el = messageListRef.value
    if (el) el.scrollTop = el.scrollHeight
  })
}

function useSuggestion(prompt) {
  if (sending.value) return
  draft.value = prompt
  nextTick(() => inputRef.value?.focus())
}

function handleKeydown(event) {
  if (event.key !== 'Enter' || event.shiftKey || event.isComposing) return
  event.preventDefault()
  submitMessage()
}

function updateStep(assistant, tool, updater) {
  const step = [...assistant.steps].reverse().find((item) => item.name === tool && item.status === 'running')
  if (step) updater(step)
}

function handleStreamEvent(assistant, event, data) {
  if (event === 'thinking') {
    assistant.phase = data.content || '正在思考并规划处理步骤…'
  } else if (event === 'tool_call') {
    assistant.steps.push({
      id: `step-${++localSequence}`,
      name: data.tool || 'unknown',
      label: AGENT_TOOL_LABELS[data.tool] || data.tool || '调用业务工具',
      params: data.params || {},
      status: 'running',
      error: '',
    })
    assistant.phase = `正在调用「${AGENT_TOOL_LABELS[data.tool] || data.tool || '业务工具'}」…`
    scrollToBottom()
  } else if (event === 'tool_result') {
    updateStep(assistant, data.tool, (step) => {
      step.status = data.success ? 'success' : 'failed'
      step.error = data.error || (data.success ? '' : '工具未返回成功结果')
    })
    scrollToBottom()
  } else if (event === 'message') {
    assistant.content = data.content || ''
    if (!data.final) assistant.phase = '正在整理回复…'
    scrollToBottom()
  } else if (event === 'approval_required') {
    assistant.approval = data
    scrollToBottom()
  } else if (event === 'error') {
    assistant.error = data.message || '服务执行异常，请稍后重试。'
  } else if (event === 'done') {
    assistant.streaming = false
    assistant.phase = ''
    assistant.runId = data.agent_run_id || null
    assistant.status = data.status || 'completed'
    if (data.status === 'failed' && !assistant.error) assistant.error = 'Agent 未能完成本次处理，请稍后重试。'
    if (data.ticket_id) assistant.ticketId = data.ticket_id
    streamState.done = true
    streamState.conversationId = data.conversation_id || streamState.conversationId
    if (data.conversation_id) activeId.value = data.conversation_id
    loadConversations({ silent: true })
    scrollToBottom()
  }
}

async function submitMessage() {
  const text = draft.value.trim()
  if (!text) {
    ElMessage.warning('请先输入您想咨询的内容')
    return
  }
  if (sending.value) return
  if (text.length > MAX_MESSAGE_LENGTH) {
    ElMessage.warning(`单条消息不能超过 ${MAX_MESSAGE_LENGTH} 个字符`)
    return
  }

  const now = new Date().toISOString()
  const userMessage = {
    id: `local-user-${++localSequence}`,
    role: 'user',
    content: text,
    createdAt: now,
  }
  const assistant = reactive({
    id: `local-assistant-${++localSequence}`,
    role: 'assistant',
    content: '',
    createdAt: now,
    steps: [],
    streaming: true,
    error: '',
    phase: '正在连接智能客服…',
    approval: null,
    runId: null,
    status: 'running',
  })
  messages.value.push(userMessage, assistant)
  draft.value = ''
  sending.value = true
  streamState = { done: false, conversationId: null }
  abortController = new AbortController()
  scrollToBottom()

  try {
    await streamAgentChat(
      { conversation_id: activeId.value || null, message: text },
      {
        signal: abortController.signal,
        onEvent: (event, data) => handleStreamEvent(assistant, event, data),
      },
    )
    if (!streamState.done) {
      assistant.streaming = false
      assistant.phase = ''
      if (!assistant.error) assistant.error = '智能客服连接意外结束，回复可能不完整，请重试。'
    }
  } catch (err) {
    assistant.streaming = false
    assistant.phase = ''
    if (err?.name === 'AbortError') {
      assistant.aborted = true
      if (!assistant.content) assistant.content = '已停止生成本次回复。'
    } else {
      assistant.error = getErrorMessage(err, '智能客服暂时不可用，请稍后重试')
    }
  } finally {
    sending.value = false
    abortController = null
    await loadConversations({ silent: true })
    nextTick(() => inputRef.value?.focus())
  }
}

function stopGeneration() {
  abortController?.abort()
}

/* ------------------------------ 展示辅助 ------------------------------ */
function timeLabel(value) {
  const text = formatDateTime(value)
  return text === '—' ? '' : text.slice(5)
}

function statusInfo(status) {
  return infoOf(AGENT_RUN_STATUS, status)
}

const examplePrompts = SUGGESTIONS

onMounted(async () => {
  await loadConversations()
  if (!activeId.value && conversations.value.length) {
    await selectConversation(conversations.value[0].id)
  }
})

onBeforeUnmount(() => {
  abortController?.abort()
})
</script>

<template>
  <div class="assistant-page">
    <PageHeader
      title="智能客服"
      description="用自然语言描述问题，Agent 会查询真实订单与售后政策，并在需要时为你创建工单或提交退款审批。"
    >
      <el-button :icon="Plus" :disabled="sending" @click="startNewConversation">新建对话</el-button>
    </PageHeader>

    <section class="assistant-shell" aria-label="智能客服会话">
      <aside class="history-panel">
        <div class="history-head">
          <div>
            <strong>最近会话</strong>
            <span>{{ conversationTotal }} 个会话</span>
          </div>
          <el-button text circle :icon="Refresh" :loading="conversationsLoading" aria-label="刷新会话列表" @click="loadConversations()" />
        </div>

        <div v-if="conversationsLoading && !conversationsLoaded" class="history-skeleton">
          <el-skeleton :rows="5" animated />
        </div>
        <ErrorState
          v-else-if="conversationsError"
          title="会话列表加载失败"
          :message="conversationsError"
          @retry="loadConversations()"
        />
        <div v-else-if="!conversations.length" class="history-empty">
          <div class="history-empty__icon"><el-icon :size="22"><ChatDotRound /></el-icon></div>
          <strong>还没有历史会话</strong>
          <p>发起一次咨询后，会话会自动保存在这里。</p>
        </div>
        <div v-else class="history-list">
          <div
            v-for="conversation in conversations"
            :key="conversation.id"
            class="history-item"
            :class="{ 'is-active': conversation.id === activeId }"
            role="button"
            tabindex="0"
            @click="selectConversation(conversation.id)"
            @keydown.enter.prevent="selectConversation(conversation.id)"
          >
            <div class="history-item__top">
              <strong>{{ conversation.title || '新会话' }}</strong>
              <span>{{ timeLabel(conversation.updated_at) }}</span>
            </div>
            <p>{{ plainPreview(conversation.last_message_preview) || '还没有消息' }}</p>
            <div class="history-item__foot">
              <span>{{ conversation.message_count || 0 }} 条消息</span>
              <el-button
                text
                circle
                size="small"
                :icon="Delete"
                :disabled="sending"
                :aria-label="`删除会话 ${conversation.title || '新会话'}`"
                @click.stop="removeConversation(conversation)"
              />
            </div>
          </div>
        </div>

        <div class="history-foot">
          <el-icon><Clock /></el-icon>
          <span>会话按更新时间排序，仅当前账号可见</span>
        </div>
      </aside>

      <div class="chat-panel">
        <header class="chat-head">
          <button class="mobile-history-button" type="button" aria-label="打开会话历史" @click="historyDrawer = true">
            <el-icon><ChatDotRound /></el-icon>
          </button>
          <div class="agent-avatar"><el-icon :size="20"><ChatDotRound /></el-icon></div>
          <div class="chat-head__copy">
            <h2>{{ activeTitle }}</h2>
            <p><span class="online-dot"></span>智能服务在线 · 可查询订单、售后政策与退款进度</p>
          </div>
          <span class="tool-badge">10 项业务工具</span>
        </header>

        <div ref="messageListRef" class="chat-scroll">
          <ErrorState
            v-if="activeError"
            title="会话内容加载失败"
            :message="activeError"
            @retry="loadConversation(activeId)"
          />
          <div v-else-if="activeLoading" class="chat-skeleton" aria-label="正在加载会话">
            <el-skeleton animated>
              <template #template>
                <div class="skeleton-line skeleton-line--short"></div>
                <div class="skeleton-line"></div>
                <div class="skeleton-line skeleton-line--short"></div>
                <div class="skeleton-line skeleton-line--short"></div>
                <div class="skeleton-line"></div>
              </template>
            </el-skeleton>
          </div>

          <div v-else-if="!messages.length" class="welcome">
            <div class="welcome__mark"><el-icon :size="28"><ChatDotRound /></el-icon></div>
            <h3>今天需要我帮你处理什么？</h3>
            <p>告诉我你的问题，我会结合真实订单与知识库给出答复。涉及退款时，会按流程提交人工审批。</p>
            <div class="suggestions">
              <button
                v-for="item in examplePrompts"
                :key="item.title"
                type="button"
                class="suggestion"
                :disabled="sending"
                @click="useSuggestion(item.prompt)"
              >
                <span>{{ item.title }}</span>
                <small>{{ item.prompt }}</small>
              </button>
            </div>
            <div class="welcome__hint">
              <el-icon><CircleCheck /></el-icon>
              <span>Agent 只调用已授权的真实业务接口，不会编造订单或退款进度。</span>
            </div>
          </div>

          <div v-else class="thread" aria-live="polite">
            <div v-for="message in messages" :key="message.id" class="message-row" :class="`is-${message.role}`">
              <div v-if="message.role === 'assistant'" class="message-avatar message-avatar--assistant">
                <el-icon :size="17"><ChatDotRound /></el-icon>
              </div>
              <div class="message-body">
                <div class="message-meta">
                  <strong>{{ message.role === 'assistant' ? 'Service Agent' : auth.displayName }}</strong>
                  <span>{{ formatDateTime(message.createdAt) }}</span>
                </div>

                <template v-if="message.role === 'user'">
                  <div class="user-bubble">{{ message.content }}</div>
                </template>

                <template v-else>
                  <div class="assistant-bubble" :class="{ 'has-error': message.error, 'is-streaming': message.streaming }">
                    <div v-if="message.steps.length" class="trace">
                      <div v-for="step in message.steps" :key="step.id" class="trace-step">
                        <span class="trace-step__icon" :class="step.status">
                          <el-icon v-if="step.status === 'success'"><CircleCheck /></el-icon>
                          <el-icon v-else-if="step.status === 'failed'"><WarningFilled /></el-icon>
                          <span v-else class="mini-spinner"></span>
                        </span>
                        <div>
                          <strong>{{ step.label }}</strong>
                          <span v-if="step.status === 'running'">正在执行…</span>
                          <span v-else-if="step.status === 'failed'">执行失败：{{ step.error || '工具未返回成功结果' }}</span>
                          <span v-else>已返回结果</span>
                        </div>
                      </div>
                    </div>

                    <div v-if="message.phase && message.streaming" class="phase-line">
                      <span class="phase-spinner"></span>{{ message.phase }}
                    </div>

                    <div v-if="message.content" class="reply-text" v-html="renderMarkdown(message.content)"></div>
                    <div v-else-if="message.streaming && !message.phase" class="typing-dots" aria-label="正在生成回复">
                      <span></span><span></span><span></span>
                    </div>

                    <div v-if="message.error" class="inline-error" role="alert">
                      <el-icon><WarningFilled /></el-icon>
                      <span>{{ message.error }}</span>
                    </div>

                    <div v-if="message.approval" class="approval-card">
                      <div class="approval-card__icon"><el-icon :size="19"><WarningFilled /></el-icon></div>
                      <div class="approval-card__copy">
                        <strong>退款申请已提交人工审批</strong>
                        <p>
                          {{ message.approval.reason || '退款申请需要人工复核。' }}
                          审批结果将由审批专员处理，工单状态会随审批进度更新。
                        </p>
                        <router-link
                          v-if="auth.hasRole(['admin', 'approver'])"
                          :to="{ path: '/approvals', query: { ticket_id: message.approval.ticket_id, status: 'pending' } }"
                        >
                          <el-button type="primary" plain size="small">前往审批中心</el-button>
                        </router-link>
                      </div>
                    </div>

                    <div v-if="message.runId && !message.streaming" class="message-foot">
                      <span class="status-dot" :class="message.status"></span>
                      <span>本次执行：{{ statusInfo(message.status).label }}</span>
                      <router-link
                        v-if="auth.hasRole(['admin', 'agent'])"
                        :to="{ path: '/agent-runs', query: { run: message.runId } }"
                      >查看执行记录</router-link>
                    </div>
                    <div v-else-if="message.aborted" class="message-foot">
                      <span class="status-dot interrupted"></span><span>本次生成已手动停止</span>
                    </div>
                  </div>
                </template>
              </div>
              <div v-if="message.role === 'user'" class="message-avatar message-avatar--user">
                {{ (auth.displayName || 'U').slice(0, 1).toUpperCase() }}
              </div>
            </div>
          </div>
        </div>

        <footer class="composer">
          <div class="composer-box">
            <textarea
              ref="inputRef"
              v-model="draft"
              rows="1"
              :maxlength="MAX_MESSAGE_LENGTH"
              :disabled="sending"
              placeholder="描述你的问题，例如：帮我查一下订单 ORD-… 的物流进度"
              aria-label="输入咨询内容"
              @keydown="handleKeydown"
            ></textarea>
            <button
              v-if="sending"
              type="button"
              class="send-button stop"
              aria-label="停止生成"
              @click="stopGeneration"
            >
              <el-icon :size="18"><VideoPause /></el-icon>
            </button>
            <button
              v-else
              type="button"
              class="send-button"
              :disabled="!draft.trim()"
              aria-label="发送消息"
              @click="submitMessage"
            >
              <el-icon :size="19"><Promotion /></el-icon>
            </button>
          </div>
          <div class="composer-meta">
            <span>Enter 发送 · Shift + Enter 换行</span>
            <span>{{ draft.length }} / {{ MAX_MESSAGE_LENGTH }}</span>
          </div>
          <p class="composer-note">
            <el-icon><CircleCheck /></el-icon>
            回复由 AI 结合业务工具生成，重要业务结果请以订单、工单和审批记录为准。
          </p>
        </footer>
      </div>
    </section>

    <el-drawer v-model="historyDrawer" direction="ltr" size="84%" title="会话历史">
      <div class="drawer-history">
        <div class="drawer-history__top">
          <span>共 {{ conversationTotal }} 个会话</span>
          <el-button :icon="Plus" size="small" :disabled="sending" @click="startNewConversation">新建</el-button>
        </div>
        <ErrorState
          v-if="conversationsError"
          title="会话列表加载失败"
          :message="conversationsError"
          @retry="loadConversations()"
        />
        <div v-else-if="!conversations.length" class="history-empty">
          <strong>还没有历史会话</strong>
          <p>发起一次咨询后，会话会自动保存在这里。</p>
        </div>
        <div v-else class="history-list">
          <div
            v-for="conversation in conversations"
            :key="conversation.id"
            class="history-item"
            :class="{ 'is-active': conversation.id === activeId }"
            role="button"
            tabindex="0"
            @click="selectConversation(conversation.id)"
            @keydown.enter.prevent="selectConversation(conversation.id)"
          >
            <div class="history-item__top">
              <strong>{{ conversation.title || '新会话' }}</strong>
              <span>{{ timeLabel(conversation.updated_at) }}</span>
            </div>
            <p>{{ plainPreview(conversation.last_message_preview) || '还没有消息' }}</p>
            <div class="history-item__foot">
              <span>{{ conversation.message_count || 0 }} 条消息</span>
              <el-button text circle size="small" :icon="Delete" :disabled="sending" @click.stop="removeConversation(conversation)" />
            </div>
          </div>
        </div>
      </div>
    </el-drawer>
  </div>
</template>

<style scoped>
.assistant-page {
  display: flex;
  flex-direction: column;
  min-height: 0;
}
.assistant-shell {
  display: flex;
  height: calc(100vh - 208px);
  min-height: 540px;
  max-height: 900px;
  overflow: hidden;
  border: 1px solid #e3e9f3;
  border-radius: 18px;
  background: #fff;
  box-shadow: 0 12px 34px rgba(28, 49, 91, 0.07);
}

/* 左侧历史会话 */
.history-panel {
  display: flex;
  flex-direction: column;
  flex: none;
  width: 264px;
  min-height: 0;
  border-right: 1px solid #e5eaf3;
  background: #f8fafe;
}
.history-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 19px 16px 12px 20px;
}
.history-head > div {
  display: flex;
  flex-direction: column;
  gap: 3px;
}
.history-head strong {
  color: #1f2d46;
  font-size: 14px;
}
.history-head span {
  color: #8995a9;
  font-size: 11px;
}
.history-list {
  flex: 1;
  min-height: 0;
  padding: 0 10px 12px;
  overflow-y: auto;
}
.history-item {
  position: relative;
  padding: 12px 12px 8px;
  margin-bottom: 4px;
  border: 1px solid transparent;
  border-radius: 11px;
  cursor: pointer;
  outline: none;
  transition: background 0.16s, border-color 0.16s, box-shadow 0.16s;
}
.history-item:hover,
.history-item:focus-visible {
  background: #eef3fd;
}
.history-item.is-active {
  border-color: #cfdcff;
  background: #fff;
  box-shadow: 0 4px 14px rgba(46, 73, 146, 0.07);
}
.history-item.is-active::before {
  content: '';
  position: absolute;
  left: 0;
  top: 13px;
  bottom: 13px;
  width: 3px;
  border-radius: 0 4px 4px 0;
  background: #435fe3;
}
.history-item__top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.history-item__top strong {
  flex: 1;
  overflow: hidden;
  color: #2a3852;
  font-size: 12px;
  font-weight: 650;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.history-item__top span {
  flex: none;
  color: #95a0b2;
  font-size: 10px;
}
.history-item p {
  display: -webkit-box;
  margin: 6px 0 3px;
  overflow: hidden;
  color: #7a869b;
  font-size: 11px;
  line-height: 1.6;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
}
.history-item__foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  min-height: 24px;
  color: #9aa4b5;
  font-size: 10px;
}
.history-item__foot :deep(.el-button) {
  width: 24px;
  height: 24px;
  padding: 0;
  opacity: 0;
  color: #8b96a8;
  transition: opacity 0.15s, color 0.15s;
}
.history-item:hover .history-item__foot :deep(.el-button),
.history-item.is-active .history-item__foot :deep(.el-button),
.history-item__foot :deep(.el-button:focus-visible) {
  opacity: 1;
}
.history-item__foot :deep(.el-button:hover) {
  color: #d9485f;
  background: #fff0f2;
}
.history-foot {
  display: flex;
  align-items: center;
  gap: 7px;
  flex: none;
  padding: 12px 16px;
  border-top: 1px solid #e9edf5;
  color: #97a1b2;
  font-size: 10px;
}
.history-foot .el-icon {
  flex: none;
  font-size: 12px;
}
.history-skeleton {
  flex: 1;
  padding: 8px 18px;
}
.history-empty {
  display: flex;
  flex: 1;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 28px 22px;
  text-align: center;
}
.history-empty__icon {
  display: grid;
  place-items: center;
  width: 46px;
  height: 46px;
  margin-bottom: 12px;
  border-radius: 14px;
  color: #6e84c7;
  background: #e9effd;
}
.history-empty strong {
  color: #34425b;
  font-size: 12px;
}
.history-empty p {
  max-width: 190px;
  margin: 6px 0 0;
  color: #8e99ad;
  font-size: 11px;
  line-height: 1.7;
}
.history-panel :deep(.error-state) {
  flex: 1;
  padding: 26px 16px;
}
.history-panel :deep(.error-state p) {
  font-size: 11px;
}

/* 右侧对话区 */
.chat-panel {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-width: 0;
  min-height: 0;
  background: #fff;
}
.chat-head {
  display: flex;
  align-items: center;
  gap: 11px;
  flex: none;
  min-height: 68px;
  padding: 12px 22px;
  border-bottom: 1px solid #e9edf5;
  background: rgba(255, 255, 255, 0.94);
}
.agent-avatar {
  display: grid;
  place-items: center;
  flex: none;
  width: 39px;
  height: 39px;
  border-radius: 12px;
  color: #fff;
  background: linear-gradient(135deg, #4e6cf0, #304bc9);
  box-shadow: 0 6px 14px rgba(61, 89, 216, 0.24);
}
.chat-head__copy {
  flex: 1;
  min-width: 0;
}
.chat-head__copy h2 {
  margin: 0;
  overflow: hidden;
  color: #1d2b44;
  font-size: 14px;
  font-weight: 700;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.chat-head__copy p {
  display: flex;
  align-items: center;
  gap: 6px;
  margin: 4px 0 0;
  overflow: hidden;
  color: #8994a8;
  font-size: 11px;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.online-dot {
  flex: none;
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #35b787;
  box-shadow: 0 0 0 3px rgba(53, 183, 135, 0.12);
}
.tool-badge {
  flex: none;
  padding: 4px 9px;
  border: 1px solid #e1e8f7;
  border-radius: 999px;
  color: #7180a0;
  background: #f8faff;
  font-size: 10px;
}
.mobile-history-button {
  display: none;
  place-items: center;
  flex: none;
  width: 32px;
  height: 32px;
  border: 0;
  border-radius: 9px;
  color: #52617e;
  background: #f1f5fc;
  cursor: pointer;
}
.chat-scroll {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 24px 26px 12px;
  background:
    radial-gradient(620px 230px at 100% 0%, rgba(226, 233, 255, 0.5), transparent 70%),
    #f9fbff;
  scroll-behavior: smooth;
}
.chat-skeleton {
  max-width: 600px;
  margin: 20px auto 0;
  padding: 22px;
  border: 1px solid #e7ecf6;
  border-radius: 16px;
  background: #fff;
}
.skeleton-line {
  height: 13px;
  width: 92%;
  margin-bottom: 12px;
  border-radius: 6px;
  background: #edf1f8;
}
.skeleton-line--short {
  width: 48%;
}
.welcome {
  display: flex;
  flex-direction: column;
  align-items: center;
  max-width: 720px;
  margin: 0 auto;
  padding: 28px 0 12px;
  text-align: center;
}
.welcome__mark {
  display: grid;
  place-items: center;
  width: 66px;
  height: 66px;
  margin-bottom: 16px;
  border: 1px solid #dbe4fc;
  border-radius: 21px;
  color: #4560dd;
  background: linear-gradient(145deg, #f7f9ff, #e8efff);
  box-shadow: 0 10px 22px rgba(67, 97, 211, 0.08);
}
.welcome h3 {
  margin: 0;
  color: #1f2c45;
  font-size: 21px;
  letter-spacing: -0.02em;
}
.welcome > p {
  max-width: 520px;
  margin: 9px 0 0;
  color: #7a879d;
  font-size: 12px;
  line-height: 1.8;
}
.suggestions {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
  width: 100%;
  margin-top: 24px;
}
.suggestion {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 6px;
  padding: 14px;
  border: 1px solid #e2e8f4;
  border-radius: 13px;
  color: #2f3e5a;
  background: #fff;
  text-align: left;
  cursor: pointer;
  transition: transform 0.16s, border-color 0.16s, box-shadow 0.16s;
}
.suggestion:hover:not(:disabled) {
  border-color: #c2d0f8;
  box-shadow: 0 8px 18px rgba(54, 77, 145, 0.08);
  transform: translateY(-2px);
}
.suggestion:disabled {
  cursor: not-allowed;
  opacity: 0.6;
}
.suggestion span {
  font-size: 12px;
  font-weight: 650;
}
.suggestion small {
  display: -webkit-box;
  overflow: hidden;
  color: #8a95a9;
  font-size: 10px;
  line-height: 1.65;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
}
.welcome__hint {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-top: 20px;
  color: #8c97aa;
  font-size: 10px;
}
.welcome__hint .el-icon {
  color: #45a980;
}

.thread {
  display: flex;
  flex-direction: column;
  gap: 22px;
  max-width: 830px;
  margin: 0 auto;
}
.message-row {
  display: flex;
  align-items: flex-start;
  gap: 10px;
}
.message-row.is-user {
  justify-content: flex-end;
  padding-left: 44px;
}
.message-row.is-assistant {
  padding-right: 28px;
}
.message-avatar {
  display: grid;
  place-items: center;
  flex: none;
  width: 32px;
  height: 32px;
  border-radius: 10px;
  font-size: 12px;
  font-weight: 700;
}
.message-avatar--assistant {
  margin-top: 2px;
  color: #fff;
  background: linear-gradient(135deg, #4e6cf0, #304bc9);
}
.message-avatar--user {
  margin-top: 2px;
  color: #586a8f;
  background: #e9eef7;
}
.message-body {
  display: flex;
  flex-direction: column;
  min-width: 0;
  max-width: 100%;
}
.message-row.is-user .message-body {
  align-items: flex-end;
}
.message-row.is-assistant .message-body {
  flex: 1;
}
.message-meta {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 6px;
  color: #98a3b5;
  font-size: 10px;
}
.message-meta strong {
  color: #52607a;
  font-size: 11px;
  font-weight: 650;
}
.user-bubble {
  max-width: 100%;
  padding: 11px 15px;
  border-radius: 14px 4px 14px 14px;
  color: #fff;
  background: linear-gradient(135deg, #4f6be8, #3f59d8);
  box-shadow: 0 6px 15px rgba(54, 77, 188, 0.16);
  font-size: 13px;
  line-height: 1.75;
  white-space: pre-wrap;
  word-break: break-word;
}
.assistant-bubble {
  width: 100%;
  max-width: 720px;
  padding: 14px 16px;
  border: 1px solid #e5eaf3;
  border-radius: 4px 14px 14px 14px;
  background: #fff;
  box-shadow: 0 5px 16px rgba(31, 49, 86, 0.045);
}
.assistant-bubble.has-error {
  border-color: #f5d8d9;
}
.trace {
  display: flex;
  flex-direction: column;
  gap: 7px;
  margin-bottom: 11px;
  padding-bottom: 11px;
  border-bottom: 1px dashed #e8edf6;
}
.trace-step {
  display: flex;
  align-items: flex-start;
  gap: 8px;
}
.trace-step__icon {
  display: grid;
  place-items: center;
  flex: none;
  width: 18px;
  height: 18px;
  margin-top: 1px;
  border-radius: 50%;
  font-size: 13px;
}
.trace-step__icon.success {
  color: #2ca477;
  background: #eaf8f1;
}
.trace-step__icon.failed {
  color: #d24f5e;
  background: #fff0f1;
}
.trace-step__icon.running {
  color: #5570e4;
  background: #edf1ff;
}
.trace-step > div {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}
.trace-step strong {
  color: #3e4f6d;
  font-size: 11px;
  font-weight: 650;
}
.trace-step span {
  color: #8c98ac;
  font-size: 10px;
  line-height: 1.6;
  word-break: break-word;
}
.mini-spinner {
  width: 9px !important;
  height: 9px !important;
  border: 1.5px solid #b8c7fa;
  border-top-color: #5570e4;
  border-radius: 50%;
  animation: spin 0.8s linear infinite;
}
.phase-line {
  display: flex;
  align-items: center;
  gap: 7px;
  color: #7381a0;
  font-size: 12px;
  line-height: 1.7;
}
.phase-spinner {
  flex: none;
  width: 12px;
  height: 12px;
  border: 2px solid #d7e0fb;
  border-top-color: #5874e8;
  border-radius: 50%;
  animation: spin 0.8s linear infinite;
}
.reply-text {
  color: #31405b;
  font-size: 13px;
  line-height: 1.85;
  overflow-wrap: anywhere;
}
.reply-text :deep(p) {
  margin: 0 0 9px;
}
.reply-text :deep(p:last-child) {
  margin-bottom: 0;
}
.reply-text :deep(h4) {
  margin: 2px 0 7px;
  color: #22324f;
  font-size: 13px;
  font-weight: 680;
}
.reply-text :deep(ul),
.reply-text :deep(ol) {
  margin: 4px 0 10px;
  padding-left: 20px;
}
.reply-text :deep(li) {
  margin: 3px 0;
}
.reply-text :deep(strong) {
  color: #1f2f4c;
  font-weight: 650;
}
.reply-text :deep(code) {
  padding: 1px 5px;
  border-radius: 4px;
  color: #4156a5;
  background: #f0f3fb;
  font-family: Consolas, monospace;
  font-size: 12px;
}
.reply-text :deep(pre) {
  margin: 8px 0;
  padding: 10px 12px;
  overflow-x: auto;
  border-radius: 8px;
  white-space: pre;
  background: #f4f6fb;
}
.reply-text :deep(pre code) {
  padding: 0;
  color: #33415c;
  background: transparent;
}
.reply-text :deep(hr) {
  margin: 10px 0;
  border: 0;
  border-top: 1px solid #e8edf6;
}
.reply-text + .inline-error,
.reply-text + .approval-card,
.reply-text + .message-foot {
  margin-top: 11px;
}
.typing-dots {
  display: flex;
  align-items: center;
  gap: 4px;
  height: 22px;
}
.typing-dots span {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #93a7ec;
  animation: bounce 1.2s infinite ease-in-out;
}
.typing-dots span:nth-child(2) {
  animation-delay: 0.16s;
}
.typing-dots span:nth-child(3) {
  animation-delay: 0.32s;
}
.inline-error {
  display: flex;
  align-items: flex-start;
  gap: 7px;
  padding: 9px 10px;
  border: 1px solid #f6d8db;
  border-radius: 9px;
  color: #b64855;
  background: #fff6f6;
  font-size: 11px;
  line-height: 1.65;
}
.inline-error .el-icon {
  flex: none;
  margin-top: 2px;
  font-size: 14px;
}
.approval-card {
  display: flex;
  align-items: flex-start;
  gap: 9px;
  padding: 12px;
  border: 1px solid #f1ddba;
  border-radius: 11px;
  background: #fffbf2;
}
.approval-card__icon {
  display: grid;
  place-items: center;
  flex: none;
  width: 31px;
  height: 31px;
  border-radius: 9px;
  color: #bf7a22;
  background: #fff1d7;
}
.approval-card__copy {
  min-width: 0;
}
.approval-card strong {
  display: block;
  color: #805319;
  font-size: 12px;
}
.approval-card p {
  margin: 4px 0 8px;
  color: #94764b;
  font-size: 11px;
  line-height: 1.7;
}
.message-foot {
  display: flex;
  align-items: center;
  gap: 6px;
  padding-top: 9px;
  color: #96a1b4;
  font-size: 10px;
}
.message-foot a {
  margin-left: auto;
  color: #4764df;
  text-decoration: none;
}
.message-foot a:hover {
  text-decoration: underline;
}
.status-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #41ad85;
}
.status-dot.pending_approval {
  background: #8b69d8;
}
.status-dot.failed {
  background: #d55260;
}
.status-dot.interrupted {
  background: #98a3b4;
}
.status-dot.running {
  background: #5672e5;
}

/* 输入区 */
.composer {
  flex: none;
  padding: 12px 24px 13px;
  border-top: 1px solid #e9edf5;
  background: #fff;
}
.composer-box {
  display: flex;
  align-items: flex-end;
  gap: 10px;
  max-width: 830px;
  margin: 0 auto;
  padding: 8px 9px 8px 14px;
  border: 1px solid #dce4f1;
  border-radius: 14px;
  background: #fbfcff;
  transition: border-color 0.16s, box-shadow 0.16s;
}
.composer-box:focus-within {
  border-color: #aebff5;
  box-shadow: 0 0 0 3px rgba(80, 109, 235, 0.09);
}
.composer-box textarea {
  flex: 1;
  width: 100%;
  min-height: 28px;
  max-height: 110px;
  padding: 5px 0;
  border: 0;
  outline: none;
  resize: vertical;
  color: #2d3c57;
  background: transparent;
  font: inherit;
  font-size: 13px;
  line-height: 1.65;
}
.composer-box textarea::placeholder {
  color: #a3adbf;
}
.composer-box textarea:disabled {
  cursor: wait;
}
.send-button {
  display: grid;
  place-items: center;
  flex: none;
  width: 34px;
  height: 34px;
  border: 0;
  border-radius: 10px;
  color: #fff;
  background: linear-gradient(135deg, #4d6bec, #3b54d1);
  box-shadow: 0 5px 12px rgba(56, 81, 201, 0.2);
  cursor: pointer;
  transition: opacity 0.16s, transform 0.16s;
}
.send-button:hover:not(:disabled) {
  transform: translateY(-1px);
}
.send-button:disabled {
  cursor: not-allowed;
  opacity: 0.4;
  box-shadow: none;
}
.send-button.stop {
  background: #64718a;
  box-shadow: none;
}
.composer-meta {
  display: flex;
  justify-content: space-between;
  max-width: 830px;
  margin: 6px auto 0;
  color: #a0aaba;
  font-size: 10px;
}
.composer-note {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 5px;
  margin: 6px 0 0;
  color: #9aa5b7;
  font-size: 10px;
  line-height: 1.5;
  text-align: center;
}
.composer-note .el-icon {
  flex: none;
  color: #62b293;
}

.drawer-history {
  display: flex;
  flex-direction: column;
  height: 100%;
}
.drawer-history .history-list {
  padding: 0;
  overflow-y: auto;
}
.drawer-history__top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 10px;
  color: #8490a5;
  font-size: 12px;
}

@keyframes spin {
  to { transform: rotate(360deg); }
}
@keyframes bounce {
  0%, 80%, 100% { transform: translateY(0); opacity: 0.45; }
  40% { transform: translateY(-4px); opacity: 1; }
}

@media (max-width: 1040px) {
  .assistant-shell {
    height: calc(100vh - 196px);
  }
  .history-panel {
    width: 238px;
  }
  .suggestions {
    gap: 8px;
  }
}
@media (max-width: 900px) {
  .history-panel {
    display: none;
  }
  .mobile-history-button {
    display: grid;
  }
  .assistant-shell {
    height: calc(100vh - 214px);
    min-height: 500px;
  }
  .chat-head {
    padding: 11px 15px;
  }
  .chat-scroll {
    padding: 18px 15px 10px;
  }
  .composer {
    padding: 10px 14px 12px;
  }
  .tool-badge {
    display: none;
  }
}
@media (max-width: 640px) {
  .assistant-shell {
    height: calc(100vh - 260px);
    min-height: 480px;
    border-radius: 14px;
  }
  .chat-head__copy p {
    max-width: 200px;
  }
  .welcome {
    padding-top: 18px;
  }
  .welcome h3 {
    font-size: 18px;
  }
  .suggestions {
    grid-template-columns: 1fr;
    margin-top: 18px;
  }
  .suggestion small {
    -webkit-line-clamp: 1;
  }
  .message-row.is-user {
    padding-left: 16px;
  }
  .message-row.is-assistant {
    padding-right: 0;
  }
  .thread {
    gap: 17px;
  }
  .composer-note {
    display: none;
  }
  .composer {
    padding-bottom: 9px;
  }
}
</style>
