<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import {
  ArrowRight,
  Checked,
  Document,
  Refresh,
  ShoppingCart,
  Stamp,
  Tickets,
} from '@element-plus/icons-vue'
import PageHeader from '@/components/PageHeader.vue'
import BaseChart from '@/components/BaseChart.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import AppEmptyState from '@/components/AppEmptyState.vue'
import ErrorState from '@/components/ErrorState.vue'
import { listOrders } from '@/api/orders'
import { listTickets } from '@/api/tickets'
import { listApprovals } from '@/api/approvals'
import { listKnowledgeBases } from '@/api/knowledge'
import { getErrorMessage } from '@/api/http'
import { useAuthStore } from '@/stores/auth'
import {
  infoOf,
  ORDER_STATUS,
  TICKET_PRIORITY,
  TICKET_STATUS,
  TICKET_TYPES,
} from '@/utils/constants'
import { formatDateTime, formatNumber, shortId } from '@/utils/format'

const auth = useAuthStore()
const router = useRouter()

const PAGE_SIZE = 100
const MAX_PAGES = 10

const loading = ref(false)
const loaded = ref(false)
const fatalError = ref('')
const partialError = ref('')
const lastUpdated = ref(null)

const summary = reactive({
  orders: null,
  tickets: null,
  approvals: null,
  knowledgeBases: null,
  documents: null,
})
const orderItems = ref([])
const ticketItems = ref([])
const ordersTruncated = ref(false)
const ticketsTruncated = ref(false)
const canApprove = computed(() => auth.hasRole(['admin', 'approver']))

const greeting = computed(() => {
  const hour = new Date().getHours()
  if (hour < 6) return '夜深了'
  if (hour < 12) return '上午好'
  if (hour < 14) return '中午好'
  if (hour < 18) return '下午好'
  return '晚上好'
})

const todayText = computed(() =>
  new Intl.DateTimeFormat('zh-CN', { year: 'numeric', month: 'long', day: 'numeric', weekday: 'long' }).format(new Date()),
)

const helloLine = computed(() => {
  if (!loaded.value) return '正在汇总今天的服务数据…'
  if (fatalError.value) return '暂时无法读取运营数据，请稍后重试。'
  const pending = ticketItems.value.filter((item) => item.status === 'pending').length
  const approvalText = canApprove.value ? `，${summary.approvals ?? 0} 条退款待审批` : ''
  return `当前工单池中有 ${pending} 张待处理工单${approvalText}。`
})

const orderStatusSummary = computed(() => {
  const counts = new Map()
  for (const item of orderItems.value) counts.set(item.status, (counts.get(item.status) || 0) + 1)
  return Object.keys(ORDER_STATUS)
    .map((key) => ({ key, label: ORDER_STATUS[key].label, value: counts.get(key) || 0 }))
    .filter((item) => item.value > 0)
})

const ticketStatusSummary = computed(() => {
  const counts = new Map()
  for (const item of ticketItems.value) counts.set(item.status, (counts.get(item.status) || 0) + 1)
  return Object.keys(TICKET_STATUS)
    .map((key) => ({ key, label: TICKET_STATUS[key].label, value: counts.get(key) || 0 }))
    .filter((item) => item.value > 0)
    .sort((a, b) => b.value - a.value)
})

const chartPalette = ['#4f6bea', '#36b58b', '#f0a63a', '#e8657a', '#8a6be8', '#5b9bd5', '#2ea7a0', '#b6bfd0']

const orderChartOption = computed(() => ({
  color: chartPalette,
  tooltip: { trigger: 'item', formatter: '{b}<br/>{c} 笔 · {d}%' },
  legend: {
    bottom: 0,
    left: 'center',
    icon: 'circle',
    itemWidth: 8,
    itemHeight: 8,
    itemGap: 16,
    textStyle: { color: '#68758a', fontSize: 12 },
  },
  series: [
    {
      name: '订单状态',
      type: 'pie',
      radius: ['52%', '72%'],
      center: ['50%', '43%'],
      avoidLabelOverlap: true,
      itemStyle: { borderColor: '#fff', borderWidth: 3, borderRadius: 5 },
      label: { show: false },
      emphasis: { scale: true, scaleSize: 4 },
      data: orderStatusSummary.value.map((item) => ({ name: item.label, value: item.value })),
    },
  ],
}))

const ticketChartOption = computed(() => {
  const rows = [...ticketStatusSummary.value].reverse()
  return {
    color: ['#5a70ee'],
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' }, formatter: (params) => `${params[0].name}<br/>${params[0].value} 张工单` },
    grid: { left: 6, right: 22, top: 8, bottom: 6, containLabel: true },
    xAxis: {
      type: 'value',
      minInterval: 1,
      axisLabel: { color: '#93a0b6', fontSize: 11 },
      splitLine: { lineStyle: { color: '#edf1f7' } },
    },
    yAxis: {
      type: 'category',
      data: rows.map((item) => item.label),
      axisTick: { show: false },
      axisLine: { lineStyle: { color: '#dfe6f1' } },
      axisLabel: { color: '#4e5e78', fontSize: 12 },
    },
    series: [
      {
        name: '工单数',
        type: 'bar',
        barWidth: 15,
        data: rows.map((item) => item.value),
        itemStyle: { borderRadius: [0, 6, 6, 0], color: '#5a70ee' },
        label: { show: true, position: 'right', color: '#4d5d78', fontSize: 11 },
      },
    ],
  }
})

const recentTickets = computed(() =>
  [...ticketItems.value]
    .sort((a, b) => String(b.created_at || '').localeCompare(String(a.created_at || '')))
    .slice(0, 5),
)

const documentCount = computed(() => summary.documents ?? 0)

async function fetchAll(fetcher, page = 1, collected = []) {
  const data = await fetcher({ page, page_size: PAGE_SIZE })
  const next = Array.isArray(data?.items) ? data.items : []
  const items = collected.concat(next)
  const total = Number(data?.total ?? items.length) || 0
  if (!next.length || items.length >= total || page >= MAX_PAGES) return { items, total }
  return fetchAll(fetcher, page + 1, items)
}

async function load() {
  if (loading.value) return
  loading.value = true
  fatalError.value = ''
  partialError.value = ''
  const requests = [
    { key: 'orders', label: '订单', run: () => fetchAll(listOrders) },
    { key: 'tickets', label: '工单', run: () => fetchAll(listTickets) },
    { key: 'knowledge', label: '知识库', run: () => listKnowledgeBases() },
  ]
  if (canApprove.value) {
    requests.push({ key: 'approvals', label: '审批', run: () => listApprovals({ page: 1, page_size: PAGE_SIZE }) })
  }

  const settled = await Promise.allSettled(requests.map((item) => item.run()))
  const warnings = []
  let successCount = 0

  settled.forEach((result, index) => {
    const { key, label } = requests[index]
    if (result.status === 'rejected') {
      warnings.push(label)
      if (key === 'orders') {
        summary.orders = null
        orderItems.value = []
      } else if (key === 'tickets') {
        summary.tickets = null
        ticketItems.value = []
      } else if (key === 'knowledge') {
        summary.knowledgeBases = null
        summary.documents = null
      } else if (key === 'approvals') {
        summary.approvals = null
      }
      return
    }
    successCount += 1
    const data = result.value
    if (key === 'orders') {
      const items = data.items || []
      orderItems.value = items
      summary.orders = data.total ?? items.length
      ordersTruncated.value = (data.total ?? items.length) > items.length
    } else if (key === 'tickets') {
      const items = data.items || []
      ticketItems.value = items
      summary.tickets = data.total ?? items.length
      ticketsTruncated.value = (data.total ?? items.length) > items.length
    } else if (key === 'knowledge') {
      const items = data.items || []
      summary.knowledgeBases = data.total ?? items.length
      summary.documents = items.reduce((sum, item) => sum + (Number(item.document_count) || 0), 0)
    } else if (key === 'approvals') {
      const items = data.items || []
      summary.approvals = items.filter((item) => item.status === 'pending').length
    }
  })

  if (successCount === 0) {
    fatalError.value = '运营数据加载失败，请确认后端服务与网络连接后重试。'
  } else if (warnings.length) {
    partialError.value = `${warnings.join('、')}数据暂时无法加载，其余数据已更新。`
  }
  loaded.value = true
  loading.value = false
  if (successCount > 0) lastUpdated.value = new Date()
}

function openTicket(id) {
  router.push({ path: '/tickets', query: { open: id } })
}

onMounted(load)
</script>

<template>
  <div class="dashboard">
    <PageHeader title="运营总览" description="从订单到服务，一屏掌握当前运营状态。">
      <el-button :icon="Refresh" :loading="loading" @click="load">刷新数据</el-button>
    </PageHeader>

    <section class="welcome-banner">
      <div class="welcome-banner__copy">
        <span class="welcome-banner__date">{{ todayText }}</span>
        <h2>{{ greeting }}，{{ auth.displayName }}</h2>
        <p>{{ helloLine }}</p>
      </div>
      <div class="welcome-banner__art" aria-hidden="true">
        <span class="welcome-banner__ring ring-one"></span>
        <span class="welcome-banner__ring ring-two"></span>
        <span class="welcome-banner__dot dot-one"></span>
        <span class="welcome-banner__dot dot-two"></span>
      </div>
      <div v-if="lastUpdated" class="welcome-banner__updated">
        数据更新于 {{ formatDateTime(lastUpdated, { seconds: true }) }}
      </div>
    </section>

    <el-alert
      v-if="partialError"
      class="dashboard-alert"
      :title="partialError"
      type="warning"
      show-icon
      :closable="false"
    />

    <ErrorState
      v-if="fatalError && !loading"
      title="运营数据加载失败"
      :message="fatalError"
      @retry="load"
    />

    <template v-else>
      <section class="stat-grid" v-loading="loading && !loaded">
        <article class="stat-card stat-card--indigo">
          <div class="stat-card__top">
            <span class="stat-card__label">{{ auth.role === 'admin' ? '订单总数' : '我的订单' }}</span>
            <span class="stat-card__icon"><el-icon :size="20"><ShoppingCart /></el-icon></span>
          </div>
          <strong class="stat-card__value">{{ summary.orders === null ? '—' : formatNumber(summary.orders) }}</strong>
          <p class="stat-card__sub">
            {{ summary.orders === null ? '订单数据暂不可用' : `已支付 ${orderItems.filter((item) => ['paid', 'shipped', 'delivered', 'completed'].includes(item.status)).length} 笔` }}
          </p>
        </article>
        <article class="stat-card stat-card--teal">
          <div class="stat-card__top">
            <span class="stat-card__label">工单总数</span>
            <span class="stat-card__icon"><el-icon :size="20"><Tickets /></el-icon></span>
          </div>
          <strong class="stat-card__value">{{ summary.tickets === null ? '—' : formatNumber(summary.tickets) }}</strong>
          <p class="stat-card__sub">
            {{ summary.tickets === null ? '工单数据暂不可用' : `待处理 ${ticketItems.filter((item) => item.status === 'pending').length} 张 · 处理中 ${ticketItems.filter((item) => ['agent_processing', 'awaiting_info', 'manual_processing'].includes(item.status)).length} 张` }}
          </p>
        </article>
        <article v-if="canApprove" class="stat-card stat-card--amber">
          <div class="stat-card__top">
            <span class="stat-card__label">待审批退款</span>
            <span class="stat-card__icon"><el-icon :size="20"><Stamp /></el-icon></span>
          </div>
          <strong class="stat-card__value">{{ summary.approvals === null ? '—' : formatNumber(summary.approvals) }}</strong>
          <p class="stat-card__sub">
            {{ summary.approvals === null ? '审批数据暂不可用' : summary.approvals > 0 ? '存在待处理审批，请及时跟进' : '当前没有待处理的审批任务' }}
          </p>
        </article>
        <article v-else class="stat-card stat-card--amber">
          <div class="stat-card__top">
            <span class="stat-card__label">待处理工单</span>
            <span class="stat-card__icon"><el-icon :size="20"><Checked /></el-icon></span>
          </div>
          <strong class="stat-card__value">{{ summary.tickets === null ? '—' : formatNumber(ticketItems.filter((item) => item.status === 'pending').length) }}</strong>
          <p class="stat-card__sub">等待客服接手的工单数量</p>
        </article>
        <article class="stat-card stat-card--violet">
          <div class="stat-card__top">
            <span class="stat-card__label">知识库</span>
            <span class="stat-card__icon"><el-icon :size="20"><Document /></el-icon></span>
          </div>
          <strong class="stat-card__value">{{ summary.knowledgeBases === null ? '—' : formatNumber(summary.knowledgeBases) }}</strong>
          <p class="stat-card__sub">
            {{ summary.knowledgeBases === null ? '知识库数据暂不可用' : `合计 ${formatNumber(documentCount)} 篇文档` }}
          </p>
        </article>
      </section>

      <section class="chart-grid">
        <article class="panel-card">
          <div class="panel-card__head">
            <div>
              <h3>订单状态分布</h3>
              <p>按当前可见订单的状态汇总{{ ordersTruncated ? '（基于最近加载的订单）' : '' }}</p>
            </div>
            <router-link class="panel-card__link" to="/orders">查看订单 <el-icon><ArrowRight /></el-icon></router-link>
          </div>
          <div v-if="summary.orders === null" class="panel-card__placeholder">
            <AppEmptyState compact title="订单数据暂不可用" description="请稍后刷新重试。" />
          </div>
          <AppEmptyState
            v-else-if="loaded && !orderStatusSummary.length"
            compact
            title="还没有订单"
            description="创建订单后，这里会显示各状态的数量分布。"
          />
          <div v-else class="panel-card__chart" v-loading="loading && !loaded">
            <BaseChart :option="orderChartOption" height="286px" aria-label="订单状态分布环形图" />
          </div>
        </article>

        <article class="panel-card">
          <div class="panel-card__head">
            <div>
              <h3>工单状态分布</h3>
              <p>各状态工单数量{{ ticketsTruncated ? '（基于最近加载的工单）' : '' }}</p>
            </div>
            <router-link class="panel-card__link" to="/tickets">查看工单 <el-icon><ArrowRight /></el-icon></router-link>
          </div>
          <div v-if="summary.tickets === null" class="panel-card__placeholder">
            <AppEmptyState compact title="工单数据暂不可用" description="请稍后刷新重试。" />
          </div>
          <AppEmptyState
            v-else-if="loaded && !ticketStatusSummary.length"
            compact
            title="还没有工单"
            description="客户提交服务请求后，这里会显示处理状态分布。"
          />
          <div v-else class="panel-card__chart" v-loading="loading && !loaded">
            <BaseChart :option="ticketChartOption" height="286px" aria-label="工单状态分布条形图" />
          </div>
        </article>
      </section>

      <section class="panel-card recent-card">
        <div class="panel-card__head">
          <div>
            <h3>最近工单</h3>
            <p>最新创建的 5 张工单</p>
          </div>
          <router-link class="panel-card__link" to="/tickets">全部工单 <el-icon><ArrowRight /></el-icon></router-link>
        </div>
        <div v-if="summary.tickets === null" class="panel-card__placeholder">
          <AppEmptyState compact title="工单数据暂不可用" description="请稍后刷新重试。" />
        </div>
        <AppEmptyState
          v-else-if="loaded && !recentTickets.length"
          compact
          title="暂无工单记录"
          description="客户提交的服务请求会出现在这里。"
        />
        <div v-else class="recent-table-wrap">
          <table class="recent-table">
            <thead>
              <tr>
                <th>工单号</th>
                <th>问题摘要</th>
                <th>类型</th>
                <th>优先级</th>
                <th>状态</th>
                <th>处理人</th>
                <th>创建时间</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="ticket in recentTickets" :key="ticket.id">
                <td><span class="mono">{{ shortId(ticket.ticket_no || ticket.id, 12) }}</span></td>
                <td class="recent-table__reason">{{ ticket.reason || '未填写事由' }}</td>
                <td>{{ infoOf(TICKET_TYPES, ticket.type).label }}</td>
                <td>{{ infoOf(TICKET_PRIORITY, ticket.priority).label }}</td>
                <td><StatusBadge :label="infoOf(TICKET_STATUS, ticket.status).label" :tone="infoOf(TICKET_STATUS, ticket.status).tone" /></td>
                <td>{{ ticket.assignee_name || '未分配' }}</td>
                <td class="recent-table__date">{{ formatDateTime(ticket.created_at) }}</td>
                <td>
                  <button type="button" class="text-button" @click="openTicket(ticket.id)">详情</button>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      <div v-if="!loaded && loading" class="dashboard-skeleton-note">正在加载运营数据…</div>
    </template>
  </div>
</template>

<style scoped>
.dashboard {
  --indigo: #4d67e8;
}
.dashboard-alert {
  margin-bottom: 16px;
}
.welcome-banner {
  position: relative;
  display: flex;
  align-items: center;
  min-height: 142px;
  margin-bottom: 18px;
  padding: 26px 30px;
  overflow: hidden;
  border-radius: 18px;
  color: #fff;
  background:
    radial-gradient(480px 240px at 86% 20%, rgba(111, 142, 255, 0.5), transparent 70%),
    linear-gradient(118deg, #1c3165 0%, #2d4bbd 57%, #4f6fe8 100%);
  box-shadow: 0 14px 34px rgba(39, 67, 167, 0.18);
}
.welcome-banner__copy {
  position: relative;
  z-index: 2;
  max-width: 720px;
}
.welcome-banner__date {
  display: inline-block;
  margin-bottom: 8px;
  color: rgba(218, 230, 255, 0.72);
  font-size: 11px;
  letter-spacing: 0.03em;
}
.welcome-banner h2 {
  margin: 0;
  font-size: 23px;
  font-weight: 650;
  line-height: 1.35;
  letter-spacing: -0.025em;
}
.welcome-banner p {
  margin: 8px 0 0;
  color: rgba(228, 236, 255, 0.78);
  font-size: 13px;
  line-height: 1.7;
}
.welcome-banner__updated {
  position: absolute;
  right: 26px;
  bottom: 15px;
  z-index: 2;
  color: rgba(224, 234, 255, 0.55);
  font-size: 10px;
}
.welcome-banner__art {
  position: absolute;
  top: 0;
  right: 0;
  width: 320px;
  height: 100%;
  pointer-events: none;
}
.welcome-banner__ring {
  position: absolute;
  border: 1px solid rgba(204, 220, 255, 0.16);
  border-radius: 50%;
}
.ring-one {
  top: -88px;
  right: 26px;
  width: 270px;
  height: 270px;
}
.ring-two {
  top: -28px;
  right: 84px;
  width: 160px;
  height: 160px;
  background: rgba(255, 255, 255, 0.035);
}
.welcome-banner__dot {
  position: absolute;
  border-radius: 50%;
  background: rgba(198, 215, 255, 0.55);
}
.dot-one {
  top: 50px;
  right: 92px;
  width: 7px;
  height: 7px;
}
.dot-two {
  right: 200px;
  bottom: 34px;
  width: 4px;
  height: 4px;
  background: rgba(198, 215, 255, 0.38);
}
.stat-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 16px;
  margin-bottom: 18px;
}
.stat-card {
  position: relative;
  min-width: 0;
  padding: 20px 20px 18px;
  overflow: hidden;
  border: 1px solid #e2e8f2;
  border-radius: 16px;
  background: #fff;
  box-shadow: 0 4px 14px rgba(31, 48, 86, 0.035);
}
.stat-card::after {
  content: '';
  position: absolute;
  right: -34px;
  bottom: -36px;
  width: 110px;
  height: 110px;
  border-radius: 50%;
  opacity: 0.42;
  pointer-events: none;
}
.stat-card--indigo::after { background: #e9edff; }
.stat-card--teal::after { background: #e4f7f1; }
.stat-card--amber::after { background: #fff3df; }
.stat-card--violet::after { background: #f0eaff; }
.stat-card__top {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px;
}
.stat-card__label {
  color: #6f7c92;
  font-size: 12px;
  font-weight: 500;
}
.stat-card__icon {
  display: grid;
  place-items: center;
  flex: none;
  width: 38px;
  height: 38px;
  border-radius: 11px;
}
.stat-card--indigo .stat-card__icon { color: #4f67e5; background: #edf1ff; }
.stat-card--teal .stat-card__icon { color: #2d9d7b; background: #e8f8f3; }
.stat-card--amber .stat-card__icon { color: #d38a25; background: #fff4e3; }
.stat-card--violet .stat-card__icon { color: #7b5edb; background: #f3edff; }
.stat-card__value {
  position: relative;
  z-index: 1;
  display: block;
  margin: 14px 0 7px;
  color: #17233b;
  font-size: 30px;
  font-weight: 700;
  line-height: 1.15;
  letter-spacing: -0.035em;
  font-variant-numeric: tabular-nums;
}
.stat-card__sub {
  position: relative;
  z-index: 1;
  min-height: 18px;
  margin: 0;
  overflow: hidden;
  color: #8b96a9;
  font-size: 11px;
  line-height: 1.6;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.chart-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px;
  margin-bottom: 16px;
}
.panel-card {
  min-width: 0;
  padding: 20px 22px 18px;
  border: 1px solid #e2e8f2;
  border-radius: 16px;
  background: #fff;
  box-shadow: 0 4px 14px rgba(31, 48, 86, 0.035);
}
.panel-card__head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 14px;
  margin-bottom: 6px;
}
.panel-card__head h3 {
  margin: 0;
  color: #1d2b45;
  font-size: 15px;
  font-weight: 650;
  line-height: 1.4;
}
.panel-card__head p {
  margin: 5px 0 0;
  color: #8e99ac;
  font-size: 11px;
  line-height: 1.55;
}
.panel-card__link {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  flex: none;
  padding-top: 2px;
  color: #536be4;
  font-size: 11px;
  font-weight: 500;
  text-decoration: none;
}
.panel-card__link:hover {
  color: #344ec9;
}
.panel-card__chart {
  min-height: 286px;
}
.panel-card__placeholder {
  min-height: 220px;
  display: flex;
  align-items: center;
  justify-content: center;
}
.recent-card {
  padding-bottom: 8px;
}
.recent-table-wrap {
  margin: 12px -22px 0;
  overflow-x: auto;
}
.recent-table {
  width: 100%;
  min-width: 860px;
  border-collapse: collapse;
  font-size: 12px;
}
.recent-table th {
  padding: 10px 18px;
  border-top: 1px solid #edf0f6;
  border-bottom: 1px solid #edf0f6;
  color: #8c97aa;
  background: #fafbfd;
  font-size: 11px;
  font-weight: 500;
  text-align: left;
  white-space: nowrap;
}
.recent-table th:first-child,
.recent-table td:first-child {
  padding-left: 22px;
}
.recent-table th:last-child,
.recent-table td:last-child {
  padding-right: 22px;
}
.recent-table td {
  padding: 12px 18px;
  border-bottom: 1px solid #f0f3f8;
  color: #45546d;
  vertical-align: middle;
  white-space: nowrap;
}
.recent-table tbody tr:last-child td {
  border-bottom: 0;
}
.recent-table tbody tr:hover td {
  background: #fbfcff;
}
.recent-table__reason {
  max-width: 260px;
  overflow: hidden;
  color: #25344f !important;
  font-weight: 500;
  text-overflow: ellipsis;
}
.recent-table__date {
  color: #7c889d !important;
  font-variant-numeric: tabular-nums;
}
.dashboard-skeleton-note {
  margin-top: 20px;
  color: #8a96aa;
  font-size: 12px;
  text-align: center;
}
@media (max-width: 1200px) {
  .stat-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
@media (max-width: 820px) {
  .chart-grid {
    grid-template-columns: 1fr;
  }
}
@media (max-width: 560px) {
  .welcome-banner {
    padding: 22px 20px;
  }
  .welcome-banner h2 {
    font-size: 20px;
  }
  .welcome-banner__updated {
    position: static;
    margin-top: 12px;
  }
  .stat-grid {
    grid-template-columns: 1fr;
    gap: 12px;
  }
  .panel-card {
    padding: 18px 16px 14px;
  }
  .recent-table-wrap {
    margin-left: -16px;
    margin-right: -16px;
  }
}
</style>
