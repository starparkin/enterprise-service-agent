<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  ArrowDown,
  ChatDotRound,
  Cpu,
  Expand,
  Fold,
  Odometer,
  Reading,
  ShoppingCart,
  Stamp,
  SwitchButton,
  Tickets,
} from '@element-plus/icons-vue'
import { useAuthStore } from '@/stores/auth'
import { ROLE_LABELS } from '@/utils/constants'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const collapsed = ref(false)
const mobileOpen = ref(false)
const isMobile = ref(false)

const iconMap = { Odometer, ShoppingCart, Tickets, Stamp, Reading, ChatDotRound, Cpu }

const navGroups = computed(() => {
  const groups = [
    {
      label: '工作台',
      items: [{ name: 'dashboard', title: '运营总览', icon: Odometer, path: '/dashboard' }],
    },
    {
      label: '业务办理',
      items: [
        { name: 'orders', title: '订单管理', icon: ShoppingCart, path: '/orders' },
        { name: 'tickets', title: '工单中心', icon: Tickets, path: '/tickets' },
        ...(auth.hasRole(['admin', 'approver'])
          ? [{ name: 'approvals', title: '退款审批', icon: Stamp, path: '/approvals' }]
          : []),
        { name: 'knowledge', title: '知识库', icon: Reading, path: '/knowledge' },
      ],
    },
    {
      label: '智能服务',
      items: [
        { name: 'assistant', title: '智能客服', icon: ChatDotRound, path: '/assistant' },
        ...(auth.hasRole(['admin', 'agent'])
          ? [{ name: 'agent-runs', title: 'Agent 执行记录', icon: Cpu, path: '/agent-runs' }]
          : []),
      ],
    },
  ]
  return groups
})

const currentGroup = computed(() => route.meta.group || '工作台')
const roleLabel = computed(() => ROLE_LABELS[auth.role] || auth.role)
const avatarText = computed(() => (auth.displayName || 'U').trim().slice(0, 1).toUpperCase())

function syncViewport() {
  isMobile.value = window.innerWidth <= 960
  if (!isMobile.value) mobileOpen.value = false
}

function toggleSidebar() {
  if (isMobile.value) mobileOpen.value = !mobileOpen.value
  else collapsed.value = !collapsed.value
}

async function handleUserCommand(command) {
  if (command !== 'logout') return
  try {
    await ElMessageBox.confirm('退出后需要重新登录才能继续访问管理后台。', '确认退出登录？', {
      confirmButtonText: '退出登录',
      cancelButtonText: '取消',
      type: 'warning',
    })
  } catch {
    return
  }
  auth.logout()
  ElMessage.success('已安全退出')
  router.replace({ name: 'login' })
}

watch(
  () => route.fullPath,
  () => {
    mobileOpen.value = false
  },
)

onMounted(() => {
  syncViewport()
  window.addEventListener('resize', syncViewport)
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', syncViewport)
})
</script>

<template>
  <div class="admin-shell">
    <aside
      class="sidebar"
      :class="{ 'is-collapsed': collapsed && !isMobile, 'is-open': mobileOpen }"
      aria-label="管理后台导航"
    >
      <div class="brand">
        <div class="brand__mark" aria-hidden="true">
          <svg viewBox="0 0 32 32" width="26" height="26" fill="none">
            <path d="M9 21.5 16 8l7 13.5" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" />
            <path d="M11.8 18h8.4" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" />
            <circle cx="23.5" cy="9.5" r="2" fill="currentColor" />
          </svg>
        </div>
        <div v-if="!collapsed || isMobile" class="brand__copy">
          <strong>Service Agent</strong>
          <span>企业智能运营平台</span>
        </div>
      </div>

      <nav class="nav">
        <div v-for="group in navGroups" :key="group.label" class="nav-group">
          <div v-if="!collapsed || isMobile" class="nav-group__label">{{ group.label }}</div>
          <div v-else class="nav-group__divider" aria-hidden="true"></div>
          <router-link
            v-for="item in group.items"
            :key="item.name"
            :to="item.path"
            class="nav-item"
            :class="{ 'is-active': route.name === item.name }"
            :title="(collapsed && !isMobile ? item.title : '') || (item.hint ? `${item.title}（${item.hint}）` : '')"
            :aria-current="route.name === item.name ? 'page' : undefined"
          >
            <el-icon :size="18"><component :is="iconMap[item.icon?.name] || item.icon || iconMap.Odometer" /></el-icon>
            <span v-if="!collapsed || isMobile" class="nav-item__text">{{ item.title }}</span>
            <span v-if="item.hint && (!collapsed || isMobile)" class="nav-item__hint">{{ item.hint }}</span>
          </router-link>
        </div>
      </nav>

      <div class="sidebar__foot">
        <div v-if="!collapsed || isMobile" class="sidebar__foot-card">
          <span class="sidebar__foot-dot"></span>
          <div>
            <strong>管理后台</strong>
            <span>仅限内部服务人员使用</span>
          </div>
        </div>
      </div>
    </aside>

    <div v-if="mobileOpen" class="sidebar-mask" aria-hidden="true" @click="mobileOpen = false"></div>

    <div class="workspace">
      <header class="topbar">
        <div class="topbar__left">
          <button
            type="button"
            class="icon-button"
            :aria-label="isMobile ? '打开导航菜单' : collapsed ? '展开侧边栏' : '收起侧边栏'"
            @click="toggleSidebar"
          >
            <el-icon :size="19"><component :is="isMobile ? (mobileOpen ? Fold : Expand) : (collapsed ? Expand : Fold)" /></el-icon>
          </button>
          <div class="topbar__trail">
            <span class="topbar__group">{{ currentGroup }}</span>
            <span class="topbar__slash" aria-hidden="true">/</span>
            <span class="topbar__title">{{ route.meta.title || '管理后台' }}</span>
          </div>
        </div>
        <div class="topbar__right">
          <span class="topbar__badge"><span></span>内部管理端</span>
          <el-dropdown trigger="click" @command="handleUserCommand">
            <button type="button" class="user-button" aria-label="打开账号菜单">
              <span class="user-button__avatar">{{ avatarText }}</span>
              <span class="user-button__meta">
                <strong>{{ auth.displayName }}</strong>
                <small>{{ roleLabel }}</small>
              </span>
              <el-icon><ArrowDown /></el-icon>
            </button>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item disabled>
                  <div class="account-menu__summary">
                    <strong>{{ auth.user?.display_name || auth.user?.username }}</strong>
                    <span>{{ auth.user?.username }} · {{ roleLabel }}</span>
                  </div>
                </el-dropdown-item>
                <el-dropdown-item divided command="logout" :icon="SwitchButton">退出登录</el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
        </div>
      </header>

      <main class="content">
        <router-view />
      </main>
    </div>
  </div>
</template>

<style scoped>
.admin-shell {
  display: flex;
  min-height: 100vh;
  background: #f3f5f9;
}
.sidebar {
  position: sticky;
  top: 0;
  z-index: 20;
  display: flex;
  flex-direction: column;
  flex: none;
  width: 238px;
  height: 100vh;
  color: #fff;
  background:
    radial-gradient(280px 220px at 0% 0%, rgba(67, 96, 232, 0.3), transparent 70%),
    linear-gradient(180deg, #142039, #0d172b 75%);
  transition: width 0.22s ease, transform 0.22s ease;
  overflow: hidden;
}
.sidebar.is-collapsed {
  width: 76px;
}
.brand {
  display: flex;
  align-items: center;
  gap: 11px;
  height: 74px;
  padding: 0 20px;
  flex: none;
}
.brand__mark {
  display: grid;
  place-items: center;
  flex: none;
  width: 36px;
  height: 36px;
  border-radius: 11px;
  color: #fff;
  background: linear-gradient(135deg, #4e6cf0, #3653d9);
  box-shadow: 0 8px 18px rgba(58, 86, 226, 0.38);
}
.brand__copy {
  display: flex;
  flex-direction: column;
  gap: 3px;
  min-width: 0;
  white-space: nowrap;
}
.brand__copy strong {
  font-size: 15px;
  font-weight: 700;
  letter-spacing: -0.01em;
}
.brand__copy span {
  color: rgba(211, 222, 248, 0.55);
  font-size: 10px;
  letter-spacing: 0.05em;
}
.nav {
  flex: 1;
  padding: 16px 12px;
  overflow-y: auto;
  scrollbar-width: none;
}
.nav-group {
  margin-bottom: 20px;
}
.nav-group__label {
  padding: 0 12px 8px;
  color: rgba(180, 198, 233, 0.46);
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.14em;
  white-space: nowrap;
}
.nav-group__divider {
  height: 1px;
  margin: 0 13px 12px;
  background: rgba(255, 255, 255, 0.08);
}
.nav-item {
  position: relative;
  display: flex;
  align-items: center;
  gap: 11px;
  height: 42px;
  margin-bottom: 4px;
  padding: 0 12px;
  border-radius: 10px;
  color: #aab7d1;
  font-size: 13px;
  font-weight: 500;
  text-decoration: none;
  white-space: nowrap;
  transition: color 0.18s, background 0.18s;
}
.nav-item:hover {
  color: #eef2ff;
  background: rgba(255, 255, 255, 0.055);
}
.nav-item.is-active {
  color: #fff;
  background: linear-gradient(90deg, rgba(80, 109, 242, 0.34), rgba(80, 109, 242, 0.12));
}
.nav-item.is-active::before {
  content: '';
  position: absolute;
  left: 0;
  top: 10px;
  bottom: 10px;
  width: 3px;
  border-radius: 0 4px 4px 0;
  background: #7189ff;
}
.nav-item__text {
  flex: 1;
  overflow: hidden;
  text-overflow: ellipsis;
}
.nav-item__hint {
  flex: none;
  padding: 2px 5px;
  border-radius: 4px;
  color: #a8b6cf;
  background: rgba(255, 255, 255, 0.08);
  font-size: 9px;
  font-weight: 500;
}
.nav-item.is-active .nav-item__hint {
  color: #dfe5ff;
  background: rgba(255, 255, 255, 0.15);
}
.is-collapsed .nav-item {
  justify-content: center;
  padding: 0;
}
.sidebar__foot {
  padding: 0 12px 18px;
  flex: none;
}
.sidebar__foot-card {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  padding: 12px;
  border: 1px solid rgba(255, 255, 255, 0.06);
  border-radius: 10px;
  background: rgba(255, 255, 255, 0.035);
}
.sidebar__foot-dot {
  width: 6px;
  height: 6px;
  margin-top: 4px;
  border-radius: 50%;
  background: #6d8aff;
  box-shadow: 0 0 0 3px rgba(109, 138, 255, 0.14);
  flex: none;
}
.sidebar__foot-card div {
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.sidebar__foot-card strong {
  color: #dbe4fa;
  font-size: 11px;
  font-weight: 600;
}
.sidebar__foot-card div span {
  color: rgba(182, 199, 232, 0.52);
  font-size: 10px;
  white-space: nowrap;
}
.sidebar-mask {
  position: fixed;
  inset: 0;
  z-index: 15;
  background: rgba(10, 20, 42, 0.5);
  backdrop-filter: blur(2px);
}
.workspace {
  display: flex;
  flex-direction: column;
  flex: 1;
  min-width: 0;
}
.topbar {
  position: sticky;
  top: 0;
  z-index: 10;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  height: 64px;
  padding: 0 28px;
  border-bottom: 1px solid rgba(222, 228, 240, 0.8);
  background: rgba(255, 255, 255, 0.88);
  backdrop-filter: blur(16px);
  flex: none;
}
.topbar__left,
.topbar__right {
  display: flex;
  align-items: center;
  gap: 14px;
  min-width: 0;
}
.icon-button {
  display: grid;
  place-items: center;
  width: 34px;
  height: 34px;
  border: 1px solid transparent;
  border-radius: 9px;
  color: #6c7a92;
  background: transparent;
  cursor: pointer;
  transition: background 0.18s, color 0.18s;
}
.icon-button:hover {
  color: #3853d8;
  background: #edf1ff;
}
.topbar__trail {
  display: flex;
  align-items: center;
  gap: 9px;
  min-width: 0;
  font-size: 13px;
}
.topbar__group {
  color: #8893a7;
  white-space: nowrap;
}
.topbar__slash {
  color: #c3cbd9;
}
.topbar__title {
  overflow: hidden;
  color: #26324a;
  font-weight: 600;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.topbar__badge {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 5px 10px;
  border: 1px solid #e2e8f5;
  border-radius: 999px;
  color: #6d7a93;
  background: #f9fbff;
  font-size: 11px;
  white-space: nowrap;
}
.topbar__badge span {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: #4f6bea;
}
.user-button {
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 3px 5px 3px 3px;
  border: 0;
  border-radius: 12px;
  color: inherit;
  background: transparent;
  cursor: pointer;
}
.user-button:hover {
  background: #f3f6fc;
}
.user-button__avatar {
  display: grid;
  place-items: center;
  width: 34px;
  height: 34px;
  border-radius: 10px;
  color: #fff;
  background: linear-gradient(135deg, #4e6cf0, #314bc9);
  font-size: 13px;
  font-weight: 700;
  flex: none;
}
.user-button__meta {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 1px;
  max-width: 150px;
  line-height: 1.3;
}
.user-button__meta strong {
  max-width: 100%;
  overflow: hidden;
  color: #26324a;
  font-size: 12px;
  font-weight: 600;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.user-button__meta small {
  color: #8a94a8;
  font-size: 10px;
}
.user-button > .el-icon {
  color: #9aa4b6;
  font-size: 12px;
}
.account-menu__summary {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 2px 0;
  line-height: 1.5;
}
.account-menu__summary strong {
  color: #26324a;
  font-size: 12px;
}
.account-menu__summary span {
  color: #7f8a9e;
  font-size: 11px;
}
.content {
  flex: 1;
  width: 100%;
  max-width: 1600px;
  margin: 0 auto;
  padding: 24px 28px 40px;
  min-width: 0;
}
@media (max-width: 960px) {
  .sidebar {
    position: fixed;
    left: 0;
    top: 0;
    width: 244px;
    transform: translateX(-100%);
  }
  .sidebar.is-open {
    transform: translateX(0);
    box-shadow: 18px 0 40px rgba(8, 17, 34, 0.24);
  }
  .topbar {
    padding: 0 16px;
  }
  .content {
    padding: 20px 16px 32px;
  }
  .topbar__badge {
    display: none;
  }
}
@media (max-width: 520px) {
  .user-button__meta {
    display: none;
  }
  .topbar__group,
  .topbar__slash {
    display: none;
  }
  .topbar__left {
    gap: 8px;
  }
}
</style>
