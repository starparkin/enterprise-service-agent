<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import {
  CircleCheck,
  Clock,
  Cpu,
  DataAnalysis,
  Refresh,
  Search,
  Tickets,
  WarningFilled,
} from '@element-plus/icons-vue'
import PageHeader from '@/components/PageHeader.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import ErrorState from '@/components/ErrorState.vue'
import AppEmptyState from '@/components/AppEmptyState.vue'
import {
  getAgentRun,
  getAgentRunTrajectory,
  getMonitoringCosts,
  getMonitoringStats,
  listAgentRuns,
} from '@/api/monitoring'
import { getErrorMessage } from '@/api/http'
import { useAuthStore } from '@/stores/auth'
import { AGENT_RUN_STATUS, AGENT_TOOL_LABELS, infoOf } from '@/utils/constants'
import { formatDateTime, formatDuration, formatNumber, shortId } from '@/utils/format'

const auth = useAuthStore()
const route = useRoute()
const router = useRouter()
const isAdmin = computed(() => auth.role === 'admin')
const statusOptions = Object.entries(AGENT_RUN_STATUS).map(([value, info]) => ({ value, label: info.label }))

/* ------------------------------ 执行记录列表 ------------------------------ */
const filters = reactive({ status: '', range: [] })
const runs = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)
const loading = ref(false)
const listLoaded = ref(false)
const listError = ref('')

function dateQuery() {
  if (!Array.isArray(filters.range) || filters.range.length !== 2) return {}
  const from = new Date(`${filters.range[0]}T00:00:00`)
  const to = new Date(`${filters.range[1]}T23:59:59.999`)
  if (Number.isNaN(from.getTime()) || Number.isNaN(to.getTime())) return {}
  return { date_from: from.toISOString(), date_to: to.toISOString() }
}

async function loadRuns({ silent = false } = {}) {
  if (!silent) loading.value = true
  listError.value = ''
  try {
    const res = await listAgentRuns({
      page: page.value,
      page_size: pageSize.value,
      ...(filters.status ? { status: filters.status } : {}),
      ...dateQuery(),
    })
    runs.value = res.items || []
    total.value = res.total ?? runs.value.length
    // 删除等外部变化可能导致当前页越界，自动回到最后一页。
    if (!runs.value.length && total.value > 0 && page.value > 1) {
      page.value = Math.max(1, Math.ceil(total.value / pageSize.value))
      return loadRuns({ silent })
    }
    listLoaded.value = true
  } catch (err) {
    listError.value = getErrorMessage(err, 'Agent 执行记录加载失败，请稍后重试')
  } finally {
    if (!silent) loading.value = false
  }
}

function searchRuns() {
  page.value = 1
  loadRuns()
}

function resetFilters() {
  filters.status = ''
  filters.range = []
  page.value = 1
  loadRuns()
}

function changeSize() {
  page.value = 1
  loadRuns()
}

/* ------------------------------ 统计概览 ------------------------------ */
const stats = ref(null)
const costs = ref(null)
const statsLoading = ref(false)
const statsError = ref('')

async function loadStats() {
  statsLoading.value = true
  statsError.value = ''
  try {
    const [statsResult, costResult] = await Promise.all([
      getMonitoringStats(),
      isAdmin.value ? getMonitoringCosts().catch(() => null) : Promise.resolve(null),
    ])
    stats.value = statsResult
    costs.value = costResult
  } catch (err) {
    statsError.value = getErrorMessage(err, '执行统计加载失败，请稍后重试')
  } finally {
    statsLoading.value = false
  }
}

const today = computed(() => stats.value?.today || null)
const statCards = computed(() => {
  const data = today.value
  const usage = stats.value?.token_usage
  return [
    {
      key: 'total',
      label: '今日执行次数',
      value: data ? formatNumber(data.total_runs) : '—',
      note: data ? `成功 ${data.successful_runs} · 失败 ${data.failed_runs} · 中断 ${data.interrupted_runs}` : '正在统计今日执行情况',
      icon: Cpu,
      tone: 'primary',
    },
    {
      key: 'rate',
      label: '今日成功率',
      value: data ? `${Number(data.success_rate || 0).toFixed(1)}%` : '—',
      note: data ? `成功 ${data.successful_runs} / 共 ${data.total_runs} 次` : '已完成与待审批计入成功',
      icon: CircleCheck,
      tone: 'success',
    },
    {
      key: 'duration',
      label: '今日平均耗时',
      value: data && data.total_runs ? formatDuration(data.avg_duration_ms) : '—',
      note: data ? (data.running_runs ? `${data.running_runs} 次仍在执行中` : '按已结束的执行统计') : '等待统计数据',
      icon: Clock,
      tone: 'warning',
    },
    {
      key: 'tokens',
      label: '累计 Token 消耗',
      value: usage ? formatNumber(usage.total_tokens) : '—',
      note: usage ? `输入 ${formatNumber(usage.total_input_tokens)} · 输出 ${formatNumber(usage.total_output_tokens)}` : '跨全部历史执行累计',
      icon: DataAnalysis,
      tone: 'violet',
    },
  ]
})

const topTools = computed(() => stats.value?.tool_calls?.top_tools || [])

async function refreshAll() {
  await Promise.all([loadRuns(), loadStats()])
}

/* ------------------------------ 执行详情 ------------------------------ */
const detailOpen = ref(false)
const detailLoading = ref(false)
const detailError = ref('')
const detailId = ref('')
const detail = ref(null)
const trajectory = ref(null)
const detailTab = ref('trajectory')

function toolLabel(name) {
  return AGENT_TOOL_LABELS[name] || name || '未知工具'
}

function stepTitle(step) {
  return step.type === 'tool' ? toolLabel(step.title) : step.title
}

function timelineType(status) {
  if (status === 'failed') return 'danger'
  if (['success', 'completed', 'pending_approval'].includes(status)) return 'success'
  if (status === 'running') return 'primary'
  return 'info'
}

function prettyJson(value) {
  if (value === null || value === undefined) return '—'
  try {
    return JSON.stringify(value, null, 2)
  } catch {
    return String(value)
  }
}

function toolSucceeded(call) {
  if (call.finished_at === null || call.finished_at === undefined) return null
  return call.result?.success !== false && !call.error_message
}

async function openRun(id) {
  if (!id) return
  detailId.value = id
  detailOpen.value = true
  detailLoading.value = true
  detailError.value = ''
  detail.value = null
  trajectory.value = null
  detailTab.value = 'trajectory'
  try {
    const [runResult, trajectoryResult] = await Promise.all([
      getAgentRun(id),
      getAgentRunTrajectory(id),
    ])
    if (detailId.value !== id) return
    detail.value = runResult
    trajectory.value = trajectoryResult
  } catch (err) {
    if (detailId.value !== id) return
    detailError.value = getErrorMessage(err, '执行详情加载失败，请稍后重试')
  } finally {
    if (detailId.value === id) detailLoading.value = false
  }
}

function retryDetail() {
  openRun(detailId.value)
}

function handleDetailClosed() {
  detailId.value = ''
  detail.value = null
  trajectory.value = null
  detailError.value = ''
  if (route.query.run) {
    const query = { ...route.query }
    delete query.run
    router.replace({ path: route.path, query })
  }
}

async function refreshDetail() {
  await openRun(detailId.value)
}

onMounted(async () => {
  await Promise.all([loadRuns(), loadStats()])
  if (route.query.run) openRun(String(route.query.run))
})
</script>

<template>
  <div class="runs-page">
    <PageHeader
      title="Agent 执行记录"
      description="查看智能客服每次调用的完整执行轨迹、工具参数与结果、耗时和 Token 消耗，便于定位问题与审计。"
    >
      <el-button :icon="Refresh" :loading="loading || statsLoading" @click="refreshAll">刷新数据</el-button>
    </PageHeader>

    <div v-if="statsError" class="stats-error" role="alert">
      <span><el-icon><WarningFilled /></el-icon>{{ statsError }}</span>
      <el-button text type="primary" size="small" @click="loadStats">重新加载统计</el-button>
    </div>

    <section class="stats-grid" aria-label="执行统计">
      <article v-for="card in statCards" :key="card.key" class="stat-card" :class="`tone-${card.tone}`">
        <div class="stat-card__top">
          <span>{{ card.label }}</span>
          <span class="stat-card__icon"><el-icon :size="19"><component :is="card.icon" /></el-icon></span>
        </div>
        <strong v-if="!statsLoading" class="stat-card__value">{{ card.value }}</strong>
        <span v-else class="stat-card__skeleton"></span>
        <p>{{ card.note }}</p>
      </article>
    </section>

    <section v-if="!statsError && stats" class="insight-bar">
      <div class="insight-bar__total">
        <span class="insight-dot"></span>
        <span>今日 <b>{{ today?.total_runs || 0 }}</b> 次执行</span>
        <span class="insight-divider"></span>
        <span>累计工具调用 <b>{{ stats.tool_calls?.total || 0 }}</b> 次</span>
        <span v-if="today?.running_runs" class="insight-running">有 {{ today.running_runs }} 次正在执行</span>
      </div>
      <div v-if="topTools.length" class="insight-tools">
        <span class="insight-tools__label">常用工具</span>
        <span v-for="tool in topTools" :key="tool.name" class="tool-pill">
          {{ toolLabel(tool.name) }} <b>{{ tool.count }}</b>
        </span>
      </div>
      <span v-if="isAdmin" class="cost-note">
        费用统计：仅累计 Token{{ costs?.pricing_configured ? '' : '，未配置单价，不估算金额' }}
      </span>
    </section>

    <section class="runs-card">
      <header class="runs-card__head">
        <div>
          <h2>执行列表</h2>
          <p>按开始时间倒序排列，展示当前可访问账号的全部 Agent 运行。</p>
        </div>
        <span class="runs-count">共 {{ total }} 次</span>
      </header>

      <div class="filter-bar">
        <div class="filter-field">
          <span>执行状态</span>
          <el-select v-model="filters.status" placeholder="全部状态" clearable style="width: 168px" @change="searchRuns">
            <el-option v-for="item in statusOptions" :key="item.value" :label="item.label" :value="item.value" />
          </el-select>
        </div>
        <div class="filter-field">
          <span>开始日期</span>
          <el-date-picker
            v-model="filters.range"
            type="daterange"
            range-separator="至"
            start-placeholder="开始日期"
            end-placeholder="结束日期"
            value-format="YYYY-MM-DD"
            unlink-panels
            style="width: 258px"
            @change="searchRuns"
          />
        </div>
        <div class="filter-actions">
          <el-button type="primary" :icon="Search" @click="searchRuns">查询</el-button>
          <el-button @click="resetFilters">重置</el-button>
        </div>
      </div>

      <ErrorState
        v-if="listError"
        title="Agent 执行记录加载失败"
        :message="listError"
        @retry="loadRuns()"
      />

      <div v-else-if="!listLoaded && loading" class="table-skeleton">
        <el-skeleton :rows="6" animated />
      </div>

      <template v-else>
        <el-table
          v-loading="loading"
          :data="runs"
          row-key="id"
          class="runs-table"
          header-cell-class-name="runs-table__header"
        >
          <el-table-column label="执行记录" min-width="252">
            <template #default="{ row }">
              <button type="button" class="run-identity" @click="openRun(row.id)">
                <span class="run-identity__icon"><el-icon :size="15"><Cpu /></el-icon></span>
                <span class="run-identity__text">
                  <strong>{{ row.message || '未记录用户输入' }}</strong>
                  <small>Run {{ shortId(row.id, 12) }}</small>
                </span>
              </button>
            </template>
          </el-table-column>
          <el-table-column label="状态" width="130">
            <template #default="{ row }">
              <StatusBadge
                :label="infoOf(AGENT_RUN_STATUS, row.status).label"
                :tone="infoOf(AGENT_RUN_STATUS, row.status).tone"
              />
            </template>
          </el-table-column>
          <el-table-column label="开始时间" width="150">
            <template #default="{ row }">
              <span class="cell-time">{{ formatDateTime(row.started_at) }}</span>
            </template>
          </el-table-column>
          <el-table-column label="耗时" width="104">
            <template #default="{ row }">
              <span class="cell-mono">{{ formatDuration(row.duration_ms) }}</span>
            </template>
          </el-table-column>
          <el-table-column label="Token" width="110">
            <template #default="{ row }">
              <span class="cell-mono">{{ row.token_usage?.total_tokens ? formatNumber(row.token_usage.total_tokens) : '—' }}</span>
            </template>
          </el-table-column>
          <el-table-column label="工具调用" width="104" align="center">
            <template #default="{ row }">
              <span class="tool-count" :class="{ 'is-zero': !row.tool_calls?.length }">
                <el-icon><Tickets /></el-icon>{{ row.tool_calls?.length || 0 }}
              </span>
            </template>
          </el-table-column>
          <el-table-column label="操作" width="90" fixed="right" align="right">
            <template #default="{ row }">
              <el-button link type="primary" @click="openRun(row.id)">查看详情</el-button>
            </template>
          </el-table-column>
          <template #empty>
            <AppEmptyState
              title="没有符合条件的执行记录"
              description="调整状态或日期筛选条件后再试。新的智能客服对话产生后，记录会自动出现在这里。"
            />
          </template>
        </el-table>

        <div v-if="total > 0" class="pagination-row">
          <span>第 {{ page }} / {{ Math.max(1, Math.ceil(total / pageSize)) }} 页</span>
          <el-pagination
            v-model:current-page="page"
            v-model:page-size="pageSize"
            background
            layout="total, sizes, prev, pager, next"
            :total="total"
            :page-sizes="[10, 20, 50]"
            @current-change="loadRuns()"
            @size-change="changeSize"
          />
        </div>
      </template>
    </section>

    <el-drawer
      v-model="detailOpen"
      size="760px"
      :title="detail ? `执行详情 · ${shortId(detail.id, 12)}` : '执行详情'"
      class="run-drawer"
      @closed="handleDetailClosed"
    >
      <div v-loading="detailLoading" class="drawer-body">
        <ErrorState
          v-if="detailError"
          title="执行详情加载失败"
          :message="detailError"
          @retry="retryDetail"
        />
        <el-skeleton v-else-if="detailLoading && !detail" :rows="10" animated />
        <template v-else-if="detail">
          <div class="detail-headline">
            <div class="detail-headline__status">
              <StatusBadge
                :label="infoOf(AGENT_RUN_STATUS, detail.status).label"
                :tone="infoOf(AGENT_RUN_STATUS, detail.status).tone"
              />
              <span class="detail-id">Run {{ detail.id }}</span>
            </div>
            <el-button text type="primary" :icon="Refresh" :loading="detailLoading" @click="refreshDetail">刷新</el-button>
          </div>

          <div class="detail-metrics">
            <div>
              <span>开始时间</span>
              <strong>{{ formatDateTime(detail.started_at, { seconds: true }) }}</strong>
            </div>
            <div>
              <span>结束时间</span>
              <strong>{{ formatDateTime(detail.finished_at, { seconds: true }) }}</strong>
            </div>
            <div>
              <span>执行耗时</span>
              <strong>{{ formatDuration(detail.duration_ms) }}</strong>
            </div>
            <div>
              <span>Token 合计</span>
              <strong>{{ formatNumber(detail.token_usage?.total_tokens || 0) }}</strong>
            </div>
          </div>

          <section class="detail-section">
            <h3>用户输入</h3>
            <div class="detail-quote">{{ detail.message || '未记录用户输入' }}</div>
            <dl class="detail-meta">
              <div><dt>会话 ID</dt><dd>{{ detail.conversation_id || '—' }}</dd></div>
              <div><dt>用户 ID</dt><dd>{{ detail.user_id || '—' }}</dd></div>
              <div><dt>关联工单</dt><dd>{{ detail.ticket_id || '未产生工单' }}</dd></div>
            </dl>
          </section>

          <section v-if="detail.error_message" class="detail-section">
            <div class="detail-error" role="alert">
              <el-icon><WarningFilled /></el-icon>
              <div><strong>执行异常</strong><p>{{ detail.error_message }}</p></div>
            </div>
          </section>

          <section class="detail-section">
            <h3>Agent 最终回复</h3>
            <div v-if="detail.output" class="detail-reply">{{ detail.output }}</div>
            <div v-else class="detail-empty">本次执行没有生成最终回复。</div>
          </section>

          <section class="detail-section token-section">
            <h3>模型用量</h3>
            <div class="token-grid">
              <div><span>输入 Token</span><strong>{{ formatNumber(detail.token_usage?.input_tokens || 0) }}</strong></div>
              <div><span>输出 Token</span><strong>{{ formatNumber(detail.token_usage?.output_tokens || 0) }}</strong></div>
              <div><span>合计</span><strong>{{ formatNumber(detail.token_usage?.total_tokens || 0) }}</strong></div>
            </div>
            <p v-if="isAdmin && costs && !costs.pricing_configured" class="pricing-note">
              后端尚未配置模型单价，当前只展示 Token 用量，金额不估算为 0。
            </p>
          </section>

          <el-tabs v-model="detailTab" class="detail-tabs">
            <el-tab-pane label="执行轨迹" name="trajectory">
              <div v-if="trajectory?.steps?.length" class="timeline-wrap">
                <el-timeline>
                  <el-timeline-item
                    v-for="step in trajectory.steps"
                    :key="step.index"
                    :type="timelineType(step.status)"
                    :timestamp="formatDateTime(step.timestamp, { seconds: true })"
                    placement="top"
                  >
                    <div class="timeline-card">
                      <div class="timeline-card__head">
                        <strong>{{ stepTitle(step) }}</strong>
                        <span v-if="step.duration_ms !== null && step.duration_ms !== undefined">
                          {{ formatDuration(step.duration_ms) }}
                        </span>
                      </div>
                      <p>{{ step.detail || '—' }}</p>
                    </div>
                  </el-timeline-item>
                </el-timeline>
              </div>
              <AppEmptyState
                v-else
                compact
                title="暂无执行轨迹"
                description="本次执行还没有可展示的步骤。"
              />
            </el-tab-pane>
            <el-tab-pane :label="`工具调用（${detail.tool_calls?.length || 0}）`" name="tools">
              <div v-if="detail.tool_calls?.length" class="tool-calls">
                <el-collapse>
                  <el-collapse-item v-for="(call, index) in detail.tool_calls" :key="call.id" :name="call.id">
                    <template #title>
                      <div class="tool-call-title">
                        <span class="tool-call-index">{{ String(index + 1).padStart(2, '0') }}</span>
                        <strong>{{ toolLabel(call.tool_name) }}</strong>
                        <span class="tool-call-code">{{ call.tool_name }}</span>
                        <span class="tool-call-state" :class="toolSucceeded(call) === null ? 'running' : toolSucceeded(call) ? 'ok' : 'fail'">
                          {{ toolSucceeded(call) === null ? '执行中' : toolSucceeded(call) ? '成功' : '失败' }}
                        </span>
                        <span class="tool-call-time">{{ formatDuration(call.duration_ms) }}</span>
                      </div>
                    </template>
                    <div class="tool-call-detail">
                      <div>
                        <span class="code-label">调用参数</span>
                        <pre>{{ prettyJson(call.arguments) }}</pre>
                      </div>
                      <div>
                        <span class="code-label">返回结果</span>
                        <pre>{{ prettyJson(call.result) }}</pre>
                      </div>
                      <div v-if="call.error_message" class="tool-call-error">
                        <span class="code-label">错误信息</span>
                        <p>{{ call.error_message }}</p>
                      </div>
                    </div>
                  </el-collapse-item>
                </el-collapse>
              </div>
              <AppEmptyState
                v-else
                compact
                title="本次执行没有调用工具"
                description="Agent 直接根据对话内容生成了回复。"
              />
            </el-tab-pane>
          </el-tabs>
        </template>
      </div>
    </el-drawer>
  </div>
</template>

<style scoped>
.runs-page {
  min-width: 0;
}
.stats-error {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 14px;
  padding: 10px 14px;
  border: 1px solid #f4d9d9;
  border-radius: 11px;
  color: #b64e58;
  background: #fff7f7;
  font-size: 12px;
}
.stats-error > span {
  display: flex;
  align-items: center;
  gap: 7px;
}

/* 统计卡片 */
.stats-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 16px;
}
.stat-card {
  position: relative;
  min-width: 0;
  padding: 18px 19px 16px;
  overflow: hidden;
  border: 1px solid #e5eaf3;
  border-radius: 15px;
  background: #fff;
  box-shadow: 0 6px 20px rgba(30, 51, 92, 0.04);
}
.stat-card::after {
  content: '';
  position: absolute;
  right: -26px;
  bottom: -38px;
  width: 110px;
  height: 110px;
  border-radius: 50%;
  background: var(--tint);
  opacity: 0.65;
  pointer-events: none;
}
.stat-card.tone-primary { --accent: #4a66e5; --tint: #edf1ff; }
.stat-card.tone-success { --accent: #2b9d78; --tint: #e9f7f2; }
.stat-card.tone-warning { --accent: #c98a2b; --tint: #fff4e2; }
.stat-card.tone-violet { --accent: #7b67d6; --tint: #f2eeff; }
.stat-card__top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  color: #77849a;
  font-size: 12px;
}
.stat-card__icon {
  display: grid;
  place-items: center;
  width: 36px;
  height: 36px;
  margin: -4px -4px 0 0;
  border-radius: 11px;
  color: var(--accent);
  background: var(--tint);
}
.stat-card__value {
  display: block;
  margin-top: -6px;
  color: #1c2b46;
  font-size: 27px;
  font-weight: 750;
  line-height: 1.3;
  letter-spacing: -0.035em;
}
.stat-card__skeleton {
  display: block;
  width: 96px;
  height: 29px;
  margin: 5px 0 3px;
  border-radius: 7px;
  background: #eef2f8;
  animation: pulse 1.4s infinite;
}
.stat-card p {
  position: relative;
  z-index: 1;
  margin: 6px 0 0;
  overflow: hidden;
  color: #8a95a8;
  font-size: 10px;
  line-height: 1.6;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.insight-bar {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px 16px;
  margin-top: 14px;
  padding: 11px 15px;
  border: 1px solid #dfe7f4;
  border-radius: 12px;
  background: linear-gradient(100deg, #f8faff, #f2f6ff);
  color: #657490;
  font-size: 11px;
}
.insight-bar__total {
  display: flex;
  align-items: center;
  gap: 7px;
  white-space: nowrap;
}
.insight-bar b {
  color: #2f4479;
  font-weight: 700;
}
.insight-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #5a76e8;
  box-shadow: 0 0 0 3px rgba(90, 118, 232, 0.12);
}
.insight-divider {
  width: 1px;
  height: 11px;
  margin: 0 2px;
  background: #d8e0ef;
}
.insight-running {
  padding: 2px 7px;
  border-radius: 999px;
  color: #2e67b2;
  background: #e6f0ff;
  font-size: 10px;
}
.insight-tools {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  margin-left: auto;
}
.insight-tools__label {
  color: #8c97ab;
  margin-right: 1px;
}
.tool-pill {
  padding: 3px 7px;
  border: 1px solid #e0e7f3;
  border-radius: 999px;
  color: #5b6b8b;
  background: #fff;
  font-size: 10px;
  white-space: nowrap;
}
.tool-pill b {
  margin-left: 2px;
  color: #3c57bb;
}
.cost-note {
  flex-basis: 100%;
  padding-top: 9px;
  border-top: 1px dashed #dde6f4;
  color: #8d98aa;
  font-size: 10px;
}

/* 列表 */
.runs-card {
  margin-top: 16px;
  overflow: hidden;
  border: 1px solid #e4eaf3;
  border-radius: 16px;
  background: #fff;
  box-shadow: 0 8px 24px rgba(31, 50, 87, 0.045);
}
.runs-card__head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  padding: 19px 22px 4px;
}
.runs-card__head h2 {
  margin: 0;
  color: #1e2d46;
  font-size: 15px;
  font-weight: 700;
}
.runs-card__head p {
  margin: 5px 0 0;
  color: #8b96a8;
  font-size: 11px;
  line-height: 1.6;
}
.runs-count {
  flex: none;
  padding: 4px 9px;
  border-radius: 6px;
  color: #73809a;
  background: #f4f7fc;
  font-size: 10px;
  white-space: nowrap;
}
.filter-bar {
  display: flex;
  align-items: flex-end;
  flex-wrap: wrap;
  gap: 12px 14px;
  padding: 15px 22px 17px;
  border-bottom: 1px solid #edf1f7;
}
.filter-field {
  display: flex;
  flex-direction: column;
  gap: 5px;
}
.filter-field > span {
  padding-left: 2px;
  color: #7c889d;
  font-size: 10px;
}
.filter-actions {
  display: flex;
  gap: 8px;
  margin-left: auto;
}
.runs-table {
  width: 100%;
}
.runs-table :deep(.runs-table__header) {
  color: #78859b;
  background: #f8faff !important;
  font-size: 11px;
  font-weight: 650;
}
.runs-table :deep(.el-table__cell) {
  padding: 13px 0;
  border-bottom-color: #eef2f7;
}
.runs-table :deep(.el-table__body tr:hover > td) {
  background: #fafcff;
}
.run-identity {
  display: flex;
  align-items: center;
  gap: 10px;
  width: 100%;
  padding: 0;
  border: 0;
  background: transparent;
  text-align: left;
  cursor: pointer;
}
.run-identity__icon {
  display: grid;
  place-items: center;
  flex: none;
  width: 31px;
  height: 31px;
  border-radius: 9px;
  color: #5872db;
  background: #eff3ff;
}
.run-identity__text {
  display: flex;
  flex-direction: column;
  min-width: 0;
  gap: 3px;
}
.run-identity__text strong {
  display: block;
  overflow: hidden;
  max-width: 100%;
  color: #32405a;
  font-size: 12px;
  font-weight: 600;
  line-height: 1.5;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.run-identity__text small {
  color: #99a4b6;
  font-size: 10px;
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
}
.run-identity:hover strong {
  color: #3f5cd3;
}
.cell-time {
  color: #5e6c85;
  font-size: 11px;
  white-space: nowrap;
}
.cell-mono {
  color: #5f6d86;
  font-size: 11px;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}
.tool-count {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 3px 7px;
  border-radius: 6px;
  color: #5369c7;
  background: #f0f4ff;
  font-size: 10px;
  font-weight: 600;
}
.tool-count.is-zero {
  color: #948fa5;
  background: #f5f4f8;
}
.pagination-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 12px;
  padding: 15px 22px;
  border-top: 1px solid #edf1f7;
  color: #8c97ab;
  font-size: 11px;
}
.table-skeleton {
  padding: 24px 22px 32px;
}
.runs-card :deep(.empty-state) {
  width: 100%;
}

/* Drawer */
.drawer-body {
  min-height: 260px;
}
.detail-headline {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 14px;
}
.detail-headline__status {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  min-width: 0;
}
.detail-id {
  overflow: hidden;
  color: #8b97aa;
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 10px;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.detail-metrics {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 10px;
}
.detail-metrics > div {
  min-width: 0;
  padding: 11px 12px;
  border: 1px solid #e8edf5;
  border-radius: 10px;
  background: #f9fbfe;
}
.detail-metrics span {
  display: block;
  margin-bottom: 4px;
  color: #8a96aa;
  font-size: 10px;
}
.detail-metrics strong {
  display: block;
  overflow: hidden;
  color: #354663;
  font-size: 11px;
  font-weight: 650;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-variant-numeric: tabular-nums;
}
.detail-section {
  margin-top: 20px;
}
.detail-section h3 {
  margin: 0 0 8px;
  color: #33425e;
  font-size: 12px;
  font-weight: 700;
}
.detail-quote {
  padding: 11px 13px;
  border-left: 3px solid #617ae7;
  border-radius: 4px 9px 9px 4px;
  color: #3a4a66;
  background: #f4f7ff;
  font-size: 12px;
  line-height: 1.75;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
.detail-meta {
  display: flex;
  flex-direction: column;
  gap: 5px;
  margin: 11px 0 0;
}
.detail-meta > div {
  display: flex;
  align-items: baseline;
  gap: 8px;
}
.detail-meta dt {
  flex: none;
  width: 58px;
  color: #96a1b3;
  font-size: 10px;
}
.detail-meta dd {
  min-width: 0;
  margin: 0;
  overflow-wrap: anywhere;
  color: #71809a;
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 10px;
  line-height: 1.6;
}
.detail-reply {
  padding: 12px 13px;
  border: 1px solid #e5eaf3;
  border-radius: 10px;
  color: #34445f;
  background: #fff;
  font-size: 12px;
  line-height: 1.8;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
.detail-empty {
  padding: 14px;
  border: 1px dashed #dfe6f0;
  border-radius: 9px;
  color: #929daf;
  font-size: 11px;
  text-align: center;
}
.detail-error {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  padding: 10px 12px;
  border: 1px solid #f6d9d9;
  border-radius: 10px;
  color: #b44d58;
  background: #fff7f7;
}
.detail-error .el-icon {
  flex: none;
  margin-top: 2px;
  font-size: 15px;
}
.detail-error strong {
  display: block;
  font-size: 11px;
}
.detail-error p {
  margin: 4px 0 0;
  font-size: 11px;
  line-height: 1.7;
  white-space: pre-wrap;
}
.token-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
}
.token-grid > div {
  padding: 10px 12px;
  border-radius: 9px;
  background: #f7f9fd;
}
.token-grid span {
  display: block;
  color: #8e99ac;
  font-size: 10px;
}
.token-grid strong {
  display: block;
  margin-top: 3px;
  color: #334568;
  font-size: 15px;
  font-variant-numeric: tabular-nums;
}
.pricing-note {
  margin: 8px 0 0;
  color: #96a0b0;
  font-size: 10px;
  line-height: 1.6;
}
.detail-tabs {
  margin-top: 16px;
}
.detail-tabs :deep(.el-tabs__header) {
  margin-bottom: 14px;
}
.timeline-wrap {
  padding: 6px 2px 0;
}
.timeline-card {
  padding: 10px 12px;
  border: 1px solid #e8edf5;
  border-radius: 10px;
  background: #fbfcff;
}
.timeline-card__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}
.timeline-card__head strong {
  color: #364762;
  font-size: 12px;
  font-weight: 650;
}
.timeline-card__head span {
  flex: none;
  color: #8d99ac;
  font-size: 10px;
  font-variant-numeric: tabular-nums;
}
.timeline-card p {
  margin: 5px 0 0;
  color: #7e8b9f;
  font-size: 11px;
  line-height: 1.7;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
.tool-calls :deep(.el-collapse) {
  border: 0;
}
.tool-calls :deep(.el-collapse-item) {
  margin-bottom: 8px;
  overflow: hidden;
  border: 1px solid #e5eaf3;
  border-radius: 10px;
  background: #fff;
}
.tool-calls :deep(.el-collapse-item__header) {
  height: auto;
  min-height: 46px;
  padding: 0 12px;
  border-bottom: 0;
  line-height: 1.4;
}
.tool-calls :deep(.el-collapse-item__wrap) {
  border-bottom: 0;
}
.tool-calls :deep(.el-collapse-item__content) {
  padding: 0 12px 12px;
}
.tool-call-title {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 7px;
  width: 100%;
  min-width: 0;
  padding-right: 8px;
}
.tool-call-index {
  color: #9ba6b8;
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 10px;
}
.tool-call-title strong {
  color: #34445f;
  font-size: 12px;
  font-weight: 650;
}
.tool-call-code {
  overflow: hidden;
  max-width: 180px;
  color: #939eb1;
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 10px;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.tool-call-state {
  padding: 2px 6px;
  border-radius: 5px;
  font-size: 10px;
}
.tool-call-state.ok { color: #258d69; background: #eaf8f2; }
.tool-call-state.fail { color: #bc4e5a; background: #fff0f1; }
.tool-call-state.running { color: #4466cf; background: #eef3ff; }
.tool-call-time {
  margin-left: auto;
  color: #8c98ac;
  font-size: 10px;
  font-variant-numeric: tabular-nums;
}
.tool-call-detail {
  display: flex;
  flex-direction: column;
  gap: 11px;
}
.code-label {
  display: block;
  margin-bottom: 4px;
  color: #8b97a9;
  font-size: 10px;
  font-weight: 600;
}
.tool-call-detail pre {
  max-height: 230px;
  margin: 0;
  padding: 10px;
  overflow: auto;
  border: 1px solid #e8edf5;
  border-radius: 8px;
  color: #51617d;
  background: #f8fafd;
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 10px;
  line-height: 1.65;
  white-space: pre-wrap;
  word-break: break-word;
}
.tool-call-error p {
  margin: 0;
  padding: 8px 10px;
  border: 1px solid #f6d9d9;
  border-radius: 8px;
  color: #b54c57;
  background: #fff7f7;
  font-size: 11px;
  line-height: 1.6;
}

@keyframes pulse {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.45; }
}

@media (max-width: 1100px) {
  .stats-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .insight-tools {
    margin-left: 0;
  }
}
@media (max-width: 720px) {
  .stats-grid {
    gap: 11px;
  }
  .stat-card {
    padding: 14px 14px 12px;
  }
  .stat-card__value {
    font-size: 23px;
  }
  .runs-card__head {
    padding: 16px 15px 4px;
  }
  .filter-bar {
    padding: 13px 15px;
  }
  .filter-field,
  .filter-field :deep(.el-select),
  .filter-field :deep(.el-date-editor) {
    width: 100% !important;
  }
  .filter-field {
    flex: 1 1 100%;
  }
  .filter-actions {
    width: 100%;
    margin-left: 0;
  }
  .filter-actions .el-button {
    flex: 1;
    margin-left: 0;
  }
  .pagination-row {
    justify-content: center;
    padding: 13px 10px;
  }
  .pagination-row > span {
    display: none;
  }
  .detail-metrics {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .cost-note {
    display: none;
  }
}
</style>
