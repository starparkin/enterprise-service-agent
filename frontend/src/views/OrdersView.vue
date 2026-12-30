<script setup>
import { computed, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Refresh, Search } from '@element-plus/icons-vue'
import PageHeader from '@/components/PageHeader.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import ErrorState from '@/components/ErrorState.vue'
import AppEmptyState from '@/components/AppEmptyState.vue'
import { getOrder, listOrders, updateOrderStatus, cancelOrder } from '@/api/orders'
import { getErrorMessage } from '@/api/http'
import { usePagedList } from '@/composables/usePagedList'
import { useAuthStore } from '@/stores/auth'
import { infoOf, ORDER_NEXT_STATUS, ORDER_STATUS } from '@/utils/constants'
import { formatDateTime, formatMoney } from '@/utils/format'

const auth = useAuthStore()
const isAdmin = computed(() => auth.role === 'admin')

const { items, total, page, pageSize, loading, error, loaded, filters, search, reset, changePage, changePageSize, refresh } =
  usePagedList(listOrders, { pageSize: 20, initialFilters: () => ({ status: '' }), immediate: true })

const statusLabel = (status) => infoOf(ORDER_STATUS, status).label
const statusTone = (status) => infoOf(ORDER_STATUS, status).tone

const detailOpen = ref(false)
const detailId = ref('')
const detail = ref(null)
const detailLoading = ref(false)
const detailError = ref('')
const actionLoading = ref('')
const nextStep = computed(() => (detail.value ? ORDER_NEXT_STATUS[detail.value.status] : null))

async function loadDetail(id = detailId.value) {
  if (!id) return
  detailLoading.value = true
  detailError.value = ''
  try {
    detail.value = await getOrder(id)
  } catch (err) {
    detailError.value = getErrorMessage(err, '订单详情加载失败，请稍后重试')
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

async function advanceStatus() {
  const next = nextStep.value
  if (!next || !detail.value) return
  try {
    await ElMessageBox.confirm(
      `确认将订单 ${detail.value.order_no} 从“${statusLabel(detail.value.status)}”更新为“${statusLabel(next.value)}”？`,
      '更新订单状态',
      { type: 'warning', confirmButtonText: '确认更新', cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  actionLoading.value = 'advance'
  try {
    await updateOrderStatus(detail.value.id, next.value)
    ElMessage.success(`订单已更新为“${statusLabel(next.value)}”`)
    await Promise.all([refresh(), loadDetail(detail.value.id)])
  } catch (err) {
    ElMessage.error(getErrorMessage(err, '订单状态更新失败，请稍后重试'))
  } finally {
    actionLoading.value = ''
  }
}

async function cancelCurrentOrder() {
  if (!detail.value || detail.value.status !== 'pending') return
  try {
    await ElMessageBox.confirm(
      `取消订单 ${detail.value.order_no} 后将无法继续履约，确认取消？`,
      '取消订单',
      { type: 'warning', confirmButtonText: '确认取消订单', cancelButtonText: '暂不取消' },
    )
  } catch {
    return
  }
  actionLoading.value = 'cancel'
  try {
    await cancelOrder(detail.value.id)
    ElMessage.success('订单已取消')
    await Promise.all([refresh(), loadDetail(detail.value.id)])
  } catch (err) {
    ElMessage.error(getErrorMessage(err, '取消订单失败，请稍后重试'))
  } finally {
    actionLoading.value = ''
  }
}
</script>

<template>
  <div class="page orders-page">
    <PageHeader
      title="订单管理"
      :description="isAdmin ? '查看全部订单，跟进支付、发货与履约状态。' : '查看当前账号权限范围内的订单与履约详情。'"
    >
      <el-button :icon="Refresh" :loading="loading" @click="refresh">刷新</el-button>
    </PageHeader>

    <section class="filter-card surface" aria-label="订单筛选">
      <div class="filter-fields">
        <span class="field-label">订单状态</span>
        <el-select
          v-model="filters.status"
          placeholder="全部状态"
          clearable
          style="width: 180px"
          aria-label="按订单状态筛选"
          @change="search"
        >
          <el-option
            v-for="(item, key) in ORDER_STATUS"
            :key="key"
            :label="item.label"
            :value="key"
          />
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
          <h2 class="data-card__title">订单列表</h2>
          <p class="data-card__sub">
            {{ filters.status ? `已筛选：${statusLabel(filters.status)}` : '按创建时间由近到远排列' }}
          </p>
        </div>
        <span class="record-count">共 {{ total }} 笔</span>
      </div>

      <div v-if="error" class="data-card__body">
        <ErrorState :message="error" @retry="refresh" />
      </div>
      <template v-else>
        <el-table
          v-loading="loading"
          :data="items"
          row-key="id"
          class="orders-table"
          table-layout="auto"
        >
          <el-table-column label="订单编号" min-width="190">
            <template #default="{ row }">
              <span class="mono">{{ row.order_no || row.id }}</span>
            </template>
          </el-table-column>
          <el-table-column label="收货人 / 联系电话" min-width="170">
            <template #default="{ row }">
              <div class="contact-cell">
                <span>{{ row.contact_name || '未填写收货人' }}</span>
                <small>{{ row.contact_phone || '未填写电话' }}</small>
              </div>
            </template>
          </el-table-column>
          <el-table-column label="订单金额" min-width="130" align="right">
            <template #default="{ row }">
              <span class="amount-cell">{{ formatMoney(row.total_amount) }}</span>
            </template>
          </el-table-column>
          <el-table-column label="商品数" min-width="88" align="center">
            <template #default="{ row }">
              {{ (row.items || []).reduce((sum, item) => sum + (Number(item.quantity) || 0), 0) }}
            </template>
          </el-table-column>
          <el-table-column label="订单状态" min-width="110">
            <template #default="{ row }">
              <StatusBadge :label="statusLabel(row.status)" :tone="statusTone(row.status)" />
            </template>
          </el-table-column>
          <el-table-column label="创建时间" min-width="156">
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
              :title="loaded ? '暂无符合条件的订单' : '正在加载订单'"
              :description="loaded ? '可以调整筛选条件，或稍后刷新重试。' : '请稍候…'"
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
      title="订单详情"
      size="min(620px, 100vw)"
      destroy-on-close
      class="order-drawer"
    >
      <div v-if="detailError" class="drawer-state">
        <ErrorState title="订单详情加载失败" :message="detailError" @retry="loadDetail()" />
      </div>
      <div v-else-if="detail" v-loading="detailLoading" class="order-detail">
        <div class="detail-hero">
          <div>
            <span class="detail-hero__eyebrow">订单编号</span>
            <h3 class="mono">{{ detail.order_no || detail.id }}</h3>
          </div>
          <StatusBadge :label="statusLabel(detail.status)" :tone="statusTone(detail.status)" />
        </div>

        <div class="detail-amount">
          <span>订单总额</span>
          <strong>{{ formatMoney(detail.total_amount) }}</strong>
          <small v-if="!isAdmin">仅管理员可以修改订单履约状态</small>
        </div>

        <dl class="info-grid">
          <div>
            <dt>收货人</dt>
            <dd>{{ detail.contact_name || '未填写' }}</dd>
          </div>
          <div>
            <dt>联系电话</dt>
            <dd>{{ detail.contact_phone || '未填写' }}</dd>
          </div>
          <div>
            <dt>创建时间</dt>
            <dd>{{ formatDateTime(detail.created_at, { seconds: true }) }}</dd>
          </div>
          <div>
            <dt>最后更新</dt>
            <dd>{{ formatDateTime(detail.updated_at, { seconds: true }) }}</dd>
          </div>
          <div class="info-grid__wide">
            <dt>收货地址</dt>
            <dd>{{ detail.shipping_address || '未填写收货地址' }}</dd>
          </div>
          <div class="info-grid__wide">
            <dt>订单备注</dt>
            <dd class="pre-wrap">{{ detail.notes || '无备注' }}</dd>
          </div>
        </dl>

        <section class="detail-section">
          <div class="detail-section__head">
            <h4>商品明细</h4>
            <span>{{ (detail.items || []).length }} 种商品</span>
          </div>
          <el-table v-if="detail.items?.length" :data="detail.items" row-key="id" size="small" class="items-table">
            <el-table-column label="商品" prop="product_name" min-width="160">
              <template #default="{ row }">
                <span class="product-name">{{ row.product_name || '未命名商品' }}</span>
              </template>
            </el-table-column>
            <el-table-column label="单价" min-width="92" align="right">
              <template #default="{ row }">{{ formatMoney(row.unit_price) }}</template>
            </el-table-column>
            <el-table-column label="数量" width="62" align="center">
              <template #default="{ row }">× {{ row.quantity }}</template>
            </el-table-column>
            <el-table-column label="小计" min-width="98" align="right">
              <template #default="{ row }">
                <span class="text-strong">{{ formatMoney(row.subtotal) }}</span>
              </template>
            </el-table-column>
          </el-table>
          <div v-else class="items-empty">该订单暂无商品明细。</div>
        </section>

        <div
          v-if="isAdmin && (nextStep || detail.status === 'pending')"
          class="drawer-actions"
        >
          <span class="drawer-actions__note">
            {{ nextStep ? '订单状态只能按流程逐步推进，更新后不可撤销。' : '待支付订单可以取消，取消后不可恢复。' }}
          </span>
          <div class="drawer-actions__buttons">
            <el-button
              v-if="detail.status === 'pending'"
              type="danger"
              plain
              :loading="actionLoading === 'cancel'"
              :disabled="Boolean(actionLoading)"
              @click="cancelCurrentOrder"
            >
              取消订单
            </el-button>
            <el-button
              v-if="nextStep"
              type="primary"
              :loading="actionLoading === 'advance'"
              :disabled="Boolean(actionLoading)"
              @click="advanceStatus"
            >
              {{ nextStep.label }}
            </el-button>
          </div>
        </div>
        <div v-else-if="detail.status === 'completed' || detail.status === 'cancelled'" class="drawer-terminal">
          当前订单已处于终态（{{ statusLabel(detail.status) }}），没有可执行的履约操作。
        </div>
      </div>
      <div v-else class="drawer-state">正在加载订单详情…</div>
    </el-drawer>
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
.orders-table {
  width: 100%;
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
.amount-cell {
  color: #1f2e47;
  font-weight: 650;
  font-variant-numeric: tabular-nums;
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
.order-detail {
  min-height: 220px;
}
.detail-hero {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 14px;
  padding: 18px 18px 16px;
  border-radius: 13px;
  background: linear-gradient(135deg, #f6f8ff, #fbfcff);
  border: 1px solid #e6ebfa;
}
.detail-hero__eyebrow {
  display: block;
  margin-bottom: 6px;
  color: #8b97ad;
  font-size: 10px;
  letter-spacing: 0.08em;
}
.detail-hero h3 {
  margin: 0;
  color: #1f2d47;
  font-size: 15px;
  font-weight: 650;
  word-break: break-all;
}
.detail-amount {
  display: flex;
  align-items: baseline;
  flex-wrap: wrap;
  gap: 7px 12px;
  margin: 22px 2px 20px;
}
.detail-amount span {
  color: #7c899e;
  font-size: 12px;
}
.detail-amount strong {
  color: #16243d;
  font-size: 28px;
  font-weight: 700;
  letter-spacing: -0.035em;
  line-height: 1;
  font-variant-numeric: tabular-nums;
}
.detail-amount small {
  width: 100%;
  color: #8c97aa;
  font-size: 11px;
}
.info-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px 20px;
  margin: 0;
  padding: 0 2px 20px;
}
.info-grid__wide {
  grid-column: 1 / -1;
}
.info-grid dt {
  margin-bottom: 5px;
  color: #8995a9;
  font-size: 11px;
}
.info-grid dd {
  margin: 0;
  color: #33425b;
  font-size: 13px;
  line-height: 1.65;
  word-break: break-word;
}
.pre-wrap {
  white-space: pre-wrap;
}
.detail-section {
  padding-top: 18px;
  border-top: 1px solid #edf0f6;
}
.detail-section__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 10px;
}
.detail-section__head h4 {
  margin: 0;
  color: #26344e;
  font-size: 13px;
  font-weight: 650;
}
.detail-section__head span {
  color: #8d98ab;
  font-size: 11px;
}
.items-table {
  border: 1px solid #edf0f6;
  border-radius: 10px;
  overflow: hidden;
}
.product-name {
  color: #2a3851;
}
.items-empty {
  padding: 20px;
  border-radius: 10px;
  color: #8a96a9;
  background: #f8fafc;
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
@media (max-width: 640px) {
  .info-grid {
    grid-template-columns: 1fr;
  }
  .info-grid__wide {
    grid-column: auto;
  }
  .detail-amount strong {
    font-size: 25px;
  }
  .pager :deep(.el-pagination__total),
  .pager :deep(.el-pagination__sizes) {
    display: none;
  }
}
</style>
