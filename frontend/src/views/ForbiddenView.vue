<script setup>
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import { Lock, SwitchButton, House } from '@element-plus/icons-vue'
import { useAuthStore } from '@/stores/auth'
import { ROLE_LABELS } from '@/utils/constants'

const auth = useAuthStore()
const router = useRouter()
const leaving = ref(false)

const roleLabel = computed(() => ROLE_LABELS[auth.role] || auth.role || '未知角色')
const canUseConsole = computed(() => auth.isStaff && auth.role)

async function switchAccount() {
  leaving.value = true
  try {
    await auth.logout()
    await router.replace('/login')
  } finally {
    leaving.value = false
  }
}
</script>

<template>
  <main class="forbidden-page">
    <div class="forbidden-glow forbidden-glow--one" aria-hidden="true"></div>
    <div class="forbidden-glow forbidden-glow--two" aria-hidden="true"></div>

    <section class="forbidden-card">
      <div class="forbidden-brand">
        <span class="forbidden-brand__mark" aria-hidden="true">
          <svg viewBox="0 0 32 32" width="24" height="24" fill="none">
            <path d="M16 4.5 26 9.8v10.4L16 25.5 6 20.2V9.8L16 4.5Z" stroke="currentColor" stroke-width="1.8" />
            <path d="m11 19.8 7.4-9.1M11 10.7h7.4v9.1" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" />
          </svg>
        </span>
        <span class="forbidden-brand__name">Service Agent</span>
        <span class="forbidden-brand__tag">企业服务工作台</span>
      </div>

      <div class="forbidden-icon">
        <el-icon :size="30"><Lock /></el-icon>
      </div>
      <span class="forbidden-kicker">403 · 访问受限</span>
      <h1>当前账号没有访问权限</h1>
      <template v-if="auth.role === 'customer'">
        <p>管理后台仅对内部员工开放。你当前登录的是客户账号，无法查看企业订单、工单和知识库数据。</p>
      </template>
      <template v-else>
        <p>你已登录管理后台，但当前角色无权查看这个页面或使用这项功能。如需访问，请联系系统管理员调整权限。</p>
      </template>

      <div v-if="auth.user" class="forbidden-account">
        <span class="forbidden-account__avatar">{{ (auth.displayName || auth.username || 'U').slice(0, 1).toUpperCase() }}</span>
        <div>
          <strong>{{ auth.displayName || auth.username }}</strong>
          <small>{{ roleLabel }} · {{ auth.username }}</small>
        </div>
        <span class="forbidden-account__role">{{ roleLabel }}</span>
      </div>

      <div class="forbidden-actions">
        <el-button
          v-if="canUseConsole"
          type="primary"
          size="large"
          :icon="House"
          @click="router.push('/dashboard')"
        >
          返回工作台
        </el-button>
        <el-button
          :type="canUseConsole ? 'default' : 'primary'"
          size="large"
          :icon="SwitchButton"
          :loading="leaving"
          @click="switchAccount"
        >
          退出并切换账号
        </el-button>
      </div>
      <p class="forbidden-foot">当前登录状态有效，仅因角色权限限制而无法打开目标页面。</p>
    </section>
  </main>
</template>

<style scoped>
.forbidden-page {
  position: relative;
  display: grid;
  place-items: center;
  min-height: 100vh;
  padding: 28px 20px;
  overflow: hidden;
  background: #f3f6fc;
}
.forbidden-glow {
  position: fixed;
  border-radius: 50%;
  pointer-events: none;
  filter: blur(10px);
}
.forbidden-glow--one {
  top: -250px;
  right: -200px;
  width: 620px;
  height: 620px;
  background: radial-gradient(circle, rgba(96, 121, 237, 0.16), transparent 68%);
}
.forbidden-glow--two {
  bottom: -290px;
  left: -230px;
  width: 620px;
  height: 620px;
  background: radial-gradient(circle, rgba(115, 160, 241, 0.13), transparent 68%);
}
.forbidden-card {
  position: relative;
  z-index: 1;
  width: min(560px, 100%);
  padding: 30px 36px 26px;
  border: 1px solid #e1e8f2;
  border-radius: 22px;
  background: rgba(255, 255, 255, 0.95);
  box-shadow: 0 24px 60px rgba(36, 50, 86, 0.09);
  text-align: center;
}
.forbidden-brand {
  display: flex;
  align-items: center;
  justify-content: center;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 24px;
}
.forbidden-brand__mark {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 34px;
  height: 34px;
  border-radius: 10px;
  color: #fff;
  background: linear-gradient(145deg, #6079ed, #3f56cc);
  box-shadow: 0 6px 14px rgba(79, 98, 209, 0.25);
}
.forbidden-brand__name {
  color: #22314e;
  font-size: 14px;
  font-weight: 700;
  letter-spacing: -0.01em;
}
.forbidden-brand__tag {
  margin-left: 2px;
  padding-left: 10px;
  border-left: 1px solid #e2e7f0;
  color: #9ba6b8;
  font-size: 10px;
  letter-spacing: 0.03em;
}
.forbidden-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 66px;
  height: 66px;
  border-radius: 19px;
  color: #5065da;
  background: #eaf0ff;
  box-shadow: 0 0 0 8px #f5f7ff;
}
.forbidden-kicker {
  display: block;
  margin-top: 24px;
  color: #5e71db;
  font-size: 10px;
  font-weight: 650;
  letter-spacing: 0.1em;
}
.forbidden-card h1 {
  margin: 8px 0 0;
  color: #1b2b46;
  font-size: 24px;
  font-weight: 700;
  letter-spacing: -0.03em;
  line-height: 1.4;
}
.forbidden-card > p {
  max-width: 410px;
  margin: 11px auto 0;
  color: #718097;
  font-size: 12px;
  line-height: 1.9;
}
.forbidden-account {
  display: flex;
  align-items: center;
  gap: 11px;
  margin: 22px 0 0;
  padding: 11px 13px;
  border: 1px solid #e9eef6;
  border-radius: 12px;
  background: #f8faff;
  text-align: left;
}
.forbidden-account__avatar {
  flex: none;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 35px;
  height: 35px;
  border-radius: 10px;
  color: #526ad8;
  background: #e5ecff;
  font-size: 13px;
  font-weight: 700;
}
.forbidden-account > div {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.forbidden-account strong {
  overflow: hidden;
  color: #33445f;
  font-size: 12px;
  font-weight: 600;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.forbidden-account small {
  overflow: hidden;
  color: #8c99ad;
  font-size: 10px;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.forbidden-account__role {
  flex: none;
  padding: 4px 8px;
  border-radius: 6px;
  color: #6a7891;
  background: #eef1f7;
  font-size: 10px;
}
.forbidden-actions {
  display: flex;
  justify-content: center;
  flex-wrap: wrap;
  gap: 9px;
  margin-top: 24px;
}
.forbidden-card .forbidden-foot {
  margin-top: 18px;
  color: #a0aabd;
  font-size: 10px;
  line-height: 1.6;
}
@media (max-width: 520px) {
  .forbidden-card {
    padding: 24px 19px 22px;
  }
  .forbidden-card h1 {
    font-size: 21px;
  }
  .forbidden-actions {
    flex-direction: column;
  }
  .forbidden-actions .el-button {
    width: 100%;
    margin-left: 0;
  }
}
</style>
