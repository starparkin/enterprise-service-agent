<script setup>
import { computed, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { Refresh, Search } from '@element-plus/icons-vue'
import PageHeader from '@/components/PageHeader.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import ErrorState from '@/components/ErrorState.vue'
import AppEmptyState from '@/components/AppEmptyState.vue'
import { getTicket, listTickets, updateTicketStatus } from '@/api/tickets'
import { getErrorMessage } from '@/api/http'
import { usePagedList } from '@/composables/usePagedList'
import { useAuthStore } from '@/stores/auth'
import { infoOf, TICKET_PRIORITY, TICKET_STATUS, TICKET_TYPES } from '@/utils/constants'
import { formatDateTime, shortId } from '@/utils/format'

const auth = useAuthStore()
const isStaff = computed(() => auth.isStaff)
const canManageTickets = computed(() => ['admin', 'agent'].includes(auth.role))

const { items, total, page, pageSize, loading, error, loaded, filters, search, reset, changePage, changePageSize, refresh } =
  usePagedList(listTickets, {
    pageSize: 20,
    initialFilters: () => ({ status: '', type: '' }),
    immediate: true,
  })

const statusLabel = (status) => infoOf(TICKET_STATUS, status).label
const statusTone = (status) => infoOf(TICKET_STATUS, status).tone
const priorityInfo = (priority) => infoOf(TICKET_PRIORITY, priority)
const typeLabel = (type) => infoOf(TICKET_TYPES, type).label

const ACTION_LABELS = {
  create: '创建工单',
  created: '创建工单',
  assign: '指派处理人',
  process: '开始处理',
  comment: '补充留言',
  complete: '完成工单',
  reject: '驳回工单',
}
const actionLabel = (action) => ACTION_LABELS[action] || action || '处理记录'

const detailOpen = ref(false)
const detailId = ref('')
const detail = ref(null)
const detailLoading = ref(false)
const detailError = ref('')

const canStart = computed(() => detail.value?.status === 'pending')
const canFinish = computed(() => detail.value && ['pending', 'agent_processing'].includes(detail.value.status))
const canHandle = computed(() => canManageTickets.value && (canStart.value || canFinish.value))

async function loadDetail(id = detailId.value) {
  if (!id) return
  detailLoading.value = true
  detailError.value = ''
  try {
    detail.value = await getTicket(id)
  } catch (err) {
    detailError.value = getErrorMessage(err, '工单详情加载失败，请稍后重试')
  } finally {
    detailLoading.value = false
  }
}

function openDetail(row) {
  detailId.value = row.id
  detail.value = row
  detailError.value = ''
  detailOpen.value = true
  loadDetail(row.id)
}

const actionOpen = ref(false)
const actionMode = ref('')
const comment = ref('')
const actionLoading = ref(false)

const actionMeta = computed(() => {
  if (actionMode.value === 'process') {
    return {
      title: '开始处理工单',
      description: '工单将进入“处理中”状态，并记录当前操作人员。可以选择填写处理说明。',
      confirmText: '开始处理',
      commentLabel: '处理说明（选填）',
      placeholder: '例如：已联系客户核实问题，正在排查。',
    }
  }
  if (actionMode.value === 'reject') {
    return {
      title: '驳回工单',
      description: '驳回后工单将结束流转且不可恢复，请填写清晰的原因，便于后续追溯。',
      confirmText: '确认驳回',
      commentLabel: '驳回原因（必填）',
      placeholder: '请说明驳回原因，例如：该问题不属于售后服务范围。',
    }
  }
  return {
    title: '完成工单',
    description: '完成工单前，请确认问题已经解决。完成后工单将结束流转且不可恢复。',
    confirmText: '确认完成',
    commentLabel: '处理结果（选填）',
    placeholder: '例如：已为客户完成退款处理，并电话回访确认。',
  }
})

function openAction(mode) {
  if (!canHandle.value) return
  actionMode.value = mode
  comment.value = ''
  actionOpen.value = true
}

async function confirmAction() {
  if (!detail.value || !actionMode.value) return
  const text = comment.value.trim()
  if (actionMode.value === 'reject' && !text) {
    ElMessage.warning('请填写驳回原因后再提交')
    return
  }
  actionLoading.value = true
  try {
    await updateTicketStatus(detail.value.id, {
      action: actionMode.value,
      comment: text || null,
    })
    ElMessage.success(
      actionMode.value === 'process'
        ? '工单已开始处理'
        : actionMode.value === 'reject'
          ? '工单已驳回'
          : '工单已完成',
    )
    actionOpen.value = false
    await Promise.all([refresh(), loadDetail(detail.value.id)])
  } catch (err) {
    ElMessage.error(getErrorMessage(err, '工单处理失败，请稍后重试'))
  } finally {
    actionLoading.value = false
  }
}
</script>

<template>
  <div class="page tickets-page">
    <PageHeader
      title="工单服务台"
      :description="
        canManageTickets
          ? '查看客户服务请求，跟进处理进度并记录每一次处理动作。'
          : isStaff
            ? '查看工单详情与处理记录。'
            : '查看当前账号提交的服务工单与处理进展。'
      "
    >
      <el-button :icon="Refresh" :loading="loading" @click="refresh">刷新</el-button>
    </PageHeader>

    <section class="filter-card surface" aria-label="工单筛选">
      <div class="filter-fields">
        <span class="field-label">工单状态</span>
        <el-select
          v-model="filters.status"
          placeholder="全部状态"
          clearable
          style="width: 170px"
          aria-label="按工单状态筛选"
          @change="search"
        >
          <el-option v-for="(item, key) in TICKET_STATUS" :key="key" :label="item.label" :value="key" />
        </el-select>
        <span class="field-label">问题类型</span>
        <el-select
          v-model="filters.type"
          placeholder="全部类型"
          clearable
          style="width: 170px"
          aria-label="按问题类型筛选"
          @change="search"
        >
          <el-option v-for="(item, key) in TICKET_TYPES" :key="key" :label="item.label" :value="key" />
        </el-select>
      </div>
      <div class="filter-actions">
        <el-button :icon="Search" @click="search">筛选</el-button>
        <el-button @click="reset">重置</el-button>
      </div>
    </section>

    <section class="data-card surface">
      <div class="data-card__head">
        <div>
          <h2 class="data-card__title">工单列表</h2>
          <p class="data-card__sub">最新提交的工单优先展示</p>
        </div>
        <span class="record-count">共 {{ total }} 条</span>
      </div>

      <div v-if="error" class="data-card__body">
        <ErrorState :message="error" @retry="refresh" />
      </div>
      <template v-else>
        <el-table v-loading="loading" :data="items" row-key="id" class="tickets-table" table-layout="auto">
          <el-table-column label="工单编号" min-width="180">
            <template #default="{ row }">
              <span class="mono">{{ row.ticket_no || shortId(row.id) }}</span>
            </template>
          </el-table-column>
          <el-table-column label="问题类型" min-width="116">
            <template #default="{ row }">{{ typeLabel(row.type) }}</template>
          </el-table-column>
          <el-table-column label="问题摘要" min-width="230" show-overflow-tooltip>
            <template #default="{ row }">
              <div class="summary-cell">
                <span>{{ row.reason || '未填写摘要' }}</span>
                <small>{{ row.description || '' }}</small>
              </div>
            </template>
          </el-table-column>
          <el-table-column label="优先级" min-width="92">
            <template #default="{ row }">
              <StatusBadge :label="priorityInfo(row.priority).label" :tone="priorityInfo(row.priority).tone" />
            </template>
          </el-table-column>
          <el-table-column label="状态" min-width="108">
            <template #default="{ row }">
              <StatusBadge :label="statusLabel(row.status)" :tone="statusTone(row.status)" />
            </template>
          </el-table-column>
          <el-table-column label="提交人 / 处理人" min-width="144">
            <template #default="{ row }">
              <div class="contact-cell">
                <span>{{ row.username || '未知客户' }}</span>
                <small>{{ row.assignee_name || '暂未指派' }}</small>
              </div>
            </template>
          </el-table-column>
          <el-table-column label="提交时间" min-width="150">
            <template #default="{ row }">
              <span class="date-cell">{{ formatDateTime(row.created_at) }}</span>
            </template>
          </el-table-column>
          <el-table-column label="操作" width="92" fixed="right" align="right">
            <template #default="{ row }">
              <button type="button" class="text-button" @click="openDetail(row)">查看详情</button>
            </template>
          </el-table-column>
          <template #empty>
            <AppEmptyState
              :title="loaded ? '暂无符合条件的工单' : '正在加载工单'"
              :description="loaded ? '可以调整状态、类型筛选，或稍后刷新重试。' : '请稍候…'"
            />
          </template>
        </el-table>

        <div v-if="total > 0" class="pager">
          <el-pagination
            :current-page="page"
            :page-size="pageSize"
            :page-sizes="[10, 20, 50, 100]"
            :total="total"
            layout="total, sizes, prev, pager, next"
            background
            @current-change="changePage"
            @size-change="changePageSize"
          />
        </div>
      </template>
    </section>

    <el-drawer
      v-model="detailOpen"
      title="工单详情"
      size="min(640px, 100vw)"
      destroy-on-close
      class="ticket-drawer"
    >
      <div v-if="detailError" class="drawer-state">
        <ErrorState title="工单详情加载失败" :message="detailError" @retry="loadDetail()" />
      </div>
      <div v-else-if="detail" v-loading="detailLoading" class="ticket-detail">
        <div class="detail-hero">
          <div class="detail-hero__no">
            <span class="eyebrow">工单编号</span>
            <h3 class="mono">{{ detail.ticket_no || shortId(detail.id) }}</h3>
          </div>
          <StatusBadge :label="statusLabel(detail.status)" :tone="statusTone(detail.status)" />
        </div>

        <div class="detail-title-row">
          <div>
            <span class="eyebrow">问题摘要</span>
            <h4>{{ detail.reason || '未填写摘要' }}</h4>
          </div>
          <StatusBadge :label="priorityInfo(detail.priority).label" :tone="priorityInfo(detail.priority).tone" />
        </div>
        <p class="description-block">{{ detail.description || '客户未填写详细描述。' }}</p>

        <dl class="info-grid">
          <div>
            <dt>问题类型</dt>
            <dd>{{ typeLabel(detail.type) }}</dd>
          </div>
          <div>
            <dt>提交客户</dt>
            <dd>{{ detail.username || '未知客户' }}</dd>
          </div>
          <div>
            <dt>当前处理人</dt>
            <dd>{{ detail.assignee_name || '暂未指派' }}</dd>
          </div>
          <div>
            <dt>关联订单</dt>
            <dd class="mono" :title="detail.order_id || ''">{{ detail.order_id ? shortId(detail.order_id) : '未关联订单' }}</dd>
          </div>
          <div>
            <dt>提交时间</dt>
            <dd>{{ formatDateTime(detail.created_at, { seconds: true }) }}</dd>
          </div>
          <div>
            <dt>最后更新</dt>
            <dd>{{ formatDateTime(detail.updated_at, { seconds: true }) }}</dd>
          </div>
        </dl>

        <section class="timeline-section">
          <div class="section-head">
            <h4>处理记录</h4>
            <span>{{ (detail.records || []).length }} 条记录</span>
          </div>
          <ol v-if="detail.records?.length" class="timeline">
            <li v-for="record in detail.records" :key="record.id" class="timeline__item">
              <span class="timeline__dot" aria-hidden="true"></span>
              <div class="timeline__body">
                <div class="timeline__head">
                  <strong>{{ actionLabel(record.action) }}</strong>
                  <time>{{ formatDateTime(record.created_at, { seconds: true }) }}</time>
                </div>
                <p v-if="record.content" class="timeline__content">{{ record.content }}</p>
                <span class="timeline__operator">{{ record.operator_name || '系统' }}</span>
              </div>
            </li>
          </ol>
          <div v-else class="section-empty">暂无处理记录。</div>
        </section>

        <div v-if="canHandle" class="drawer-actions">
          <span class="drawer-actions__note">
            {{ canStart ? '开始处理后，工单将进入处理中状态；请根据沟通情况完成或驳回。' : '请根据实际处理结果完成或驳回工单，驳回时须填写原因。' }}
          </span>
          <div class="drawer-actions__buttons">
            <el-button v-if="canFinish" type="danger" plain @click="openAction('reject')">驳回工单</el-button>
            <el-button v-if="canStart" type="primary" @click="openAction('process')">开始处理</el-button>
            <el-button v-else-if="canFinish" type="primary" @click="openAction('complete')">完成工单</el-button>
          </div>
        </div>
        <div v-else-if="!canManageTickets && detail.status !== 'completed' && detail.status !== 'rejected'" class="drawer-terminal">
          {{ isStaff ? '当前账号仅可查看工单与处理记录，不能处理或变更工单状态。' : '客服人员受理后，处理进展会实时更新在此处。' }}
        </div>
        <div v-else-if="['completed', 'rejected'].includes(detail.status)" class="drawer-terminal">
          工单已结束流转（{{ statusLabel(detail.status) }}），没有可执行的处理操作。
        </div>
        <div v-else-if="isStaff" class="drawer-terminal">
          当前工单状态为“{{ statusLabel(detail.status) }}”，暂不提供后台处理操作，请查看处理记录了解进展。
        </div>
      </div>
      <div v-else class="drawer-state">正在加载工单详情…</div>
    </el-drawer>

    <el-dialog v-model="actionOpen" :title="actionMeta.title" width="min(520px, 92vw)" append-to-body>
      <div class="action-dialog">
        <p class="action-dialog__desc">{{ actionMeta.description }}</p>
        <label class="action-label" for="ticket-action-comment">{{ actionMeta.commentLabel }}</label>
        <el-input
          id="ticket-action-comment"
          v-model="comment"
          type="textarea"
          :rows="4"
          maxlength="500"
          show-word-limit
          :placeholder="actionMeta.placeholder"
          resize="vertical"
        />
      </div>
      <template #footer>
        <el-button :disabled="actionLoading" @click="actionOpen = false">取消</el-button>
        <el-button
          :type="actionMode === 'reject' ? 'danger' : 'primary'"
          :loading="actionLoading"
          @click="confirmAction"
        >
          {{ actionMeta.confirmText }}
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.record-count {
  flex: none;
  padding: 5px 10px;
  border-radius: 7px;
  color: #63728b;
  background: #f4f7fc;
  font-size: 11px;
  white-space: nowrap;
}
.tickets-table {
  width: 100%;
}
.summary-cell {
  display: flex;
  flex-direction: column;
  gap: 3px;
  min-width: 0;
  line-height: 1.5;
}
.summary-cell span {
  overflow: hidden;
  color: #2e3b53;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.summary-cell small {
  overflow: hidden;
  color: #8a96a9;
  font-size: 11px;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.contact-cell {
  display: flex;
  flex-direction: column;
  gap: 3px;
  line-height: 1.45;
}
.contact-cell span {
  color: #2e3b53;
}
.contact-cell small {
  color: #8a96a9;
  font-size: 11px;
}
.date-cell {
  color: #738097;
  font-size: 12px;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}
.drawer-state {
  min-height: 240px;
}
.ticket-detail {
  min-height: 220px;
}
.detail-hero {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 14px;
  padding: 17px 18px;
  border-radius: 13px;
  background: linear-gradient(135deg, #f4f8ff, #fbfcff);
  border: 1px solid #e3eaf9;
}
.eyebrow {
  display: block;
  margin-bottom: 5px;
  color: #8b97ad;
  font-size: 10px;
  letter-spacing: 0.06em;
}
.detail-hero h3 {
  margin: 0;
  color: #1f2d47;
  font-size: 15px;
  font-weight: 650;
  word-break: break-all;
}
.detail-title-row {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 14px;
  margin: 22px 2px 0;
}
.detail-title-row h4 {
  margin: 0;
  color: #1f2d47;
  font-size: 17px;
  font-weight: 650;
  line-height: 1.5;
}
.description-block {
  margin: 12px 2px 22px;
  padding: 13px 15px;
  border-radius: 10px;
  background: #f8fafc;
  color: #46546d;
  font-size: 13px;
  line-height: 1.8;
  white-space: pre-wrap;
  word-break: break-word;
}
.info-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 15px 20px;
  margin: 0;
  padding: 0 2px 20px;
}
.info-grid dt {
  margin-bottom: 4px;
  color: #8995a9;
  font-size: 11px;
}
.info-grid dd {
  margin: 0;
  color: #33425b;
  font-size: 13px;
  line-height: 1.6;
  word-break: break-word;
}
.timeline-section {
  padding-top: 18px;
  border-top: 1px solid #edf0f6;
}
.section-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 14px;
}
.section-head h4 {
  margin: 0;
  color: #26344e;
  font-size: 13px;
  font-weight: 650;
}
.section-head span {
  color: #8d98ab;
  font-size: 11px;
}
.timeline {
  margin: 0;
  padding: 0;
  list-style: none;
}
.timeline__item {
  position: relative;
  display: flex;
  gap: 12px;
  padding-bottom: 18px;
}
.timeline__item:last-child {
  padding-bottom: 0;
}
.timeline__item:not(:last-child)::before {
  position: absolute;
  top: 13px;
  bottom: -2px;
  left: 3px;
  width: 1px;
  background: #e4eaf3;
  content: '';
}
.timeline__dot {
  position: relative;
  z-index: 1;
  flex: none;
  width: 7px;
  height: 7px;
  margin-top: 5px;
  border-radius: 50%;
  background: #6079ed;
  box-shadow: 0 0 0 3px #edf1ff;
}
.timeline__body {
  flex: 1;
  min-width: 0;
  padding: 10px 13px;
  border-radius: 10px;
  background: #f8faff;
  border: 1px solid #eef2fb;
}
.timeline__head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
}
.timeline__head strong {
  color: #2c3d5c;
  font-size: 12px;
  font-weight: 650;
}
.timeline__head time {
  color: #96a1b3;
  font-size: 10px;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}
.timeline__content {
  margin: 7px 0 0;
  color: #4a5870;
  font-size: 12px;
  line-height: 1.75;
  white-space: pre-wrap;
  word-break: break-word;
}
.timeline__operator {
  display: block;
  margin-top: 7px;
  color: #929eb1;
  font-size: 10px;
}
.section-empty {
  padding: 20px;
  border-radius: 10px;
  background: #f8fafc;
  color: #8a96a9;
  font-size: 12px;
  text-align: center;
}
.drawer-actions {
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin-top: 24px;
  padding-top: 16px;
  border-top: 1px solid #edf0f6;
}
.drawer-actions__note {
  color: #8a95a9;
  font-size: 11px;
  line-height: 1.65;
}
.drawer-actions__buttons {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  flex-wrap: wrap;
}
.drawer-terminal {
  margin-top: 22px;
  padding: 12px 14px;
  border-radius: 9px;
  color: #768399;
  background: #f7f9fc;
  font-size: 12px;
  line-height: 1.65;
}
.action-dialog__desc {
  margin: 0 0 18px;
  color: #65728a;
  font-size: 13px;
  line-height: 1.8;
}
.action-label {
  display: block;
  margin-bottom: 8px;
  color: #42506a;
  font-size: 12px;
  font-weight: 600;
}
@media (max-width: 640px) {
  .info-grid {
    grid-template-columns: 1fr;
  }
  .pager :deep(.el-pagination__total),
  .pager :deep(.el-pagination__sizes) {
    display: none;
  }
}
</style>
