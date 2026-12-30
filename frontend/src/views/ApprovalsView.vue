<script setup>
import { computed, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { InfoFilled, Refresh, Search } from '@element-plus/icons-vue'
import PageHeader from '@/components/PageHeader.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import ErrorState from '@/components/ErrorState.vue'
import AppEmptyState from '@/components/AppEmptyState.vue'
import { listApprovals, reviewApproval } from '@/api/approvals'
import { getErrorMessage } from '@/api/http'
import { usePagedList } from '@/composables/usePagedList'
import { APPROVAL_STATUS, infoOf } from '@/utils/constants'
import { formatDateTime, shortId } from '@/utils/format'

const { items, total, page, pageSize, loading, error, loaded, filters, search, reset, changePage, changePageSize, refresh } =
  usePagedList(listApprovals, { pageSize: 20, initialFilters: () => ({ status: 'pending' }), immediate: true })

const statusInfo = (status) => infoOf(APPROVAL_STATUS, status)

const detailOpen = ref(false)
const detail = ref(null)

function openDetail(row) {
  detail.value = row
  detailOpen.value = true
}

const actionOpen = ref(false)
const actionMode = ref('')
const comment = ref('')
const actionLoading = ref(false)
const actionMeta = computed(() => {
  if (actionMode.value === 'rejected') {
    return {
      title: '驳回退款申请',
      description: '驳回后审批任务将结束，并同步更新关联退款申请与工单的状态。此操作不可撤销。',
      label: '驳回原因（必填）',
      placeholder: '请说明驳回原因，例如：退款金额与订单实付金额不符。',
      confirmText: '确认驳回',
    }
  }
  return {
    title: '通过退款申请',
    description: '通过后审批任务将结束，并同步更新关联退款申请与工单的状态。请确认已核对退款金额与原因。',
    label: '审批意见（选填）',
    placeholder: '例如：核对订单与退款金额无误，同意退款。',
    confirmText: '确认通过',
  }
})

function openAction(mode) {
  if (!detail.value || detail.value.status !== 'pending') return
  actionMode.value = mode
  comment.value = ''
  actionOpen.value = true
}

async function confirmAction() {
  if (!detail.value || !actionMode.value) return
  const text = comment.value.trim()
  if (actionMode.value === 'rejected' && !text) {
    ElMessage.warning('请填写驳回原因后再提交')
    return
  }
  actionLoading.value = true
  try {
    await reviewApproval(detail.value.id, { action: actionMode.value, comment: text || null })
    ElMessage.success(actionMode.value === 'approved' ? '已通过退款申请' : '已驳回退款申请')
    actionOpen.value = false
    detailOpen.value = false
    await refresh()
  } catch (err) {
    ElMessage.error(getErrorMessage(err, '审批提交失败，请刷新后重试'))
  } finally {
    actionLoading.value = false
  }
}
</script>

<template>
  <div class="page approvals-page">
    <PageHeader title="退款审批" description="集中处理退款审批任务，保留每一次审批的决定、意见与时间。">
      <el-button :icon="Refresh" :loading="loading" @click="refresh">刷新</el-button>
    </PageHeader>

    <div class="contract-note" role="note">
      <el-icon class="contract-note__icon"><InfoFilled /></el-icon>
      <p>
        当前接口只返回审批任务本身，不包含退款金额、退款原因及关联工单。请在审批前通过其他已授权渠道核对申请信息，再作出决定。
      </p>
    </div>

    <section class="filter-card surface" aria-label="审批任务筛选">
      <div class="filter-fields">
        <span class="field-label">任务状态</span>
        <el-select
          v-model="filters.status"
          placeholder="全部状态"
          clearable
          style="width: 170px"
          aria-label="按审批任务状态筛选"
          @change="search"
        >
          <el-option v-for="(item, key) in APPROVAL_STATUS" :key="key" :label="item.label" :value="key" />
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
          <h2 class="data-card__title">审批任务</h2>
          <p class="data-card__sub">默认展示待处理任务；可切换状态查看已审批记录</p>
        </div>
        <span class="record-count">共 {{ total }} 条</span>
      </div>

      <div v-if="error" class="data-card__body">
        <ErrorState :message="error" @retry="refresh" />
      </div>
      <template v-else>
        <el-table v-loading="loading" :data="items" row-key="id" class="approvals-table" table-layout="auto">
          <el-table-column label="审批任务" min-width="190">
            <template #default="{ row }">
              <div class="task-cell">
                <span class="mono">{{ shortId(row.id) }}</span>
                <small>任务 ID</small>
              </div>
            </template>
          </el-table-column>
          <el-table-column label="关联退款申请" min-width="190">
            <template #default="{ row }">
              <div class="task-cell">
                <span class="mono">{{ row.refund_request_id || '—' }}</span>
                <small>refund_request_id</small>
              </div>
            </template>
          </el-table-column>
          <el-table-column label="审批人" min-width="118">
            <template #default="{ row }">
              <span>{{ row.approver_name || '未指派' }}</span>
            </template>
          </el-table-column>
          <el-table-column label="任务状态" min-width="108">
            <template #default="{ row }">
              <StatusBadge :label="statusInfo(row.status).label" :tone="statusInfo(row.status).tone" />
            </template>
          </el-table-column>
          <el-table-column label="创建时间" min-width="150">
            <template #default="{ row }">
              <span class="date-cell">{{ formatDateTime(row.created_at) }}</span>
            </template>
          </el-table-column>
          <el-table-column label="处理时间" min-width="150">
            <template #default="{ row }">
              <span class="date-cell">{{ row.decided_at ? formatDateTime(row.decided_at) : '尚未处理' }}</span>
            </template>
          </el-table-column>
          <el-table-column label="操作" width="94" fixed="right" align="right">
            <template #default="{ row }">
              <button type="button" class="text-button" @click="openDetail(row)">
                {{ row.status === 'pending' ? '处理' : '查看' }}
              </button>
            </template>
          </el-table-column>
          <template #empty>
            <AppEmptyState
              :title="loaded ? (filters.status === 'pending' ? '当前没有待处理的审批任务' : '暂无符合条件的审批任务') : '正在加载审批任务'"
              :description="loaded ? '可以切换任务状态查看历史记录，或稍后刷新重试。' : '请稍候…'"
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
      title="审批任务详情"
      size="min(560px, 100vw)"
      destroy-on-close
      class="approval-drawer"
    >
      <div v-if="detail" class="approval-detail">
        <div class="detail-hero">
          <div>
            <span class="eyebrow">退款审批任务</span>
            <h3 class="mono">{{ detail.id }}</h3>
          </div>
          <StatusBadge :label="statusInfo(detail.status).label" :tone="statusInfo(detail.status).tone" />
        </div>

        <div class="info-list">
          <div class="info-row">
            <span>关联退款申请</span>
            <strong class="mono">{{ detail.refund_request_id || '—' }}</strong>
          </div>
          <div class="info-row">
            <span>审批人</span>
            <strong>{{ detail.approver_name || '未指派' }}</strong>
          </div>
          <div class="info-row">
            <span>创建时间</span>
            <strong>{{ formatDateTime(detail.created_at, { seconds: true }) }}</strong>
          </div>
          <div class="info-row">
            <span>期望完成时间</span>
            <strong>{{ detail.expires_at ? formatDateTime(detail.expires_at, { seconds: true }) : '未设置' }}</strong>
          </div>
          <div class="info-row">
            <span>审批时间</span>
            <strong>{{ detail.decided_at ? formatDateTime(detail.decided_at, { seconds: true }) : '尚未审批' }}</strong>
          </div>
        </div>

        <section v-if="detail.comment || detail.status !== 'pending'" class="decision-card" :class="`decision-card--${detail.status}`">
          <span class="eyebrow">审批意见</span>
          <p>{{ detail.comment || '审批人未填写意见。' }}</p>
        </section>

        <div v-if="detail.status === 'pending'" class="decision-hint">
          在作出决定前，请先确认退款金额、退款原因与关联订单。通过或驳回都会同步改变退款申请和工单的状态，且不可撤销。
        </div>
        <div v-else class="decision-hint decision-hint--closed">
          该任务已于 {{ formatDateTime(detail.decided_at || detail.updated_at, { seconds: true }) }} 结束，审批结果不可再次修改。
        </div>

        <div v-if="detail.status === 'pending'" class="drawer-actions">
          <div class="drawer-actions__buttons">
            <el-button type="danger" plain @click="openAction('rejected')">驳回</el-button>
            <el-button type="primary" @click="openAction('approved')">通过</el-button>
          </div>
        </div>
      </div>
    </el-drawer>

    <el-dialog v-model="actionOpen" :title="actionMeta.title" width="min(520px, 92vw)" append-to-body>
      <div class="action-dialog">
        <p class="action-dialog__desc">{{ actionMeta.description }}</p>
        <div class="target-summary">
          <span>审批任务</span>
          <strong class="mono">{{ detail?.id }}</strong>
        </div>
        <label for="approval-action-comment" class="action-label">{{ actionMeta.label }}</label>
        <el-input
          id="approval-action-comment"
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
          :type="actionMode === 'rejected' ? 'danger' : 'primary'"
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
.contract-note {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  margin-bottom: 16px;
  padding: 12px 15px;
  border: 1px solid #dce5fb;
  border-radius: 11px;
  background: #f5f8ff;
}
.contract-note__icon {
  flex: none;
  margin-top: 2px;
  color: #6076dc;
  font-size: 15px;
}
.contract-note p {
  margin: 0;
  color: #5d6b84;
  font-size: 12px;
  line-height: 1.75;
}
.record-count {
  flex: none;
  padding: 5px 10px;
  border-radius: 7px;
  color: #63728b;
  background: #f4f7fc;
  font-size: 11px;
  white-space: nowrap;
}
.approvals-table {
  width: 100%;
}
.task-cell {
  display: flex;
  flex-direction: column;
  gap: 3px;
  min-width: 0;
}
.task-cell span {
  overflow: hidden;
  color: #30405c;
  font-size: 12px;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.task-cell small {
  color: #929db0;
  font-size: 10px;
}
.date-cell {
  color: #738097;
  font-size: 12px;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}
.approval-detail {
  min-height: 240px;
}
.detail-hero {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 14px;
  padding: 17px 18px;
  border-radius: 13px;
  background: linear-gradient(135deg, #f5f8ff, #fcfdff);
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
  font-size: 13px;
  font-weight: 650;
  line-height: 1.6;
  word-break: break-all;
}
.info-list {
  margin-top: 20px;
  border-top: 1px solid #eef1f7;
}
.info-row {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 18px;
  padding: 12px 2px;
  border-bottom: 1px solid #f0f2f7;
}
.info-row span {
  flex: none;
  color: #8b96a9;
  font-size: 12px;
}
.info-row strong {
  color: #34435d;
  font-size: 12px;
  font-weight: 500;
  line-height: 1.6;
  text-align: right;
  word-break: break-all;
}
.decision-card {
  margin-top: 20px;
  padding: 14px 15px;
  border-radius: 10px;
  border: 1px solid #e6ebf4;
  background: #f8faff;
}
.decision-card--approved {
  border-color: #d4eedf;
  background: #f3fbf6;
}
.decision-card--rejected {
  border-color: #f3d8d8;
  background: #fff7f7;
}
.decision-card p {
  margin: 0;
  color: #43526b;
  font-size: 13px;
  line-height: 1.75;
  white-space: pre-wrap;
  word-break: break-word;
}
.decision-hint {
  margin-top: 18px;
  padding: 12px 14px;
  border-radius: 10px;
  color: #73623e;
  background: #fffaf1;
  font-size: 11px;
  line-height: 1.75;
}
.decision-hint--closed {
  color: #758298;
  background: #f7f9fc;
}
.drawer-actions {
  margin-top: 22px;
  padding-top: 16px;
  border-top: 1px solid #edf0f6;
}
.drawer-actions__buttons {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
}
.action-dialog__desc {
  margin: 0 0 14px;
  color: #65728a;
  font-size: 13px;
  line-height: 1.8;
}
.target-summary {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 18px;
  padding: 10px 12px;
  border-radius: 8px;
  background: #f6f8fc;
}
.target-summary span {
  flex: none;
  color: #8490a5;
  font-size: 11px;
}
.target-summary strong {
  color: #3f4f6a;
  font-size: 11px;
  font-weight: 500;
  word-break: break-all;
  text-align: right;
}
.action-label {
  display: block;
  margin-bottom: 8px;
  color: #42506a;
  font-size: 12px;
  font-weight: 600;
}
@media (max-width: 640px) {
  .info-row {
    flex-direction: column;
    gap: 5px;
  }
  .info-row strong {
    text-align: left;
  }
  .pager :deep(.el-pagination__total),
  .pager :deep(.el-pagination__sizes) {
    display: none;
  }
}
</style>
