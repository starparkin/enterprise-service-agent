<script setup>
import { onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import {
  Check,
  Connection,
  Headset,
  Lock,
  Reading,
  User,
} from '@element-plus/icons-vue'
import { useAuthStore } from '@/stores/auth'
import { checkHealth } from '@/api/system'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const formRef = ref(null)
const loading = ref(false)
const errorMessage = ref('')
const backendStatus = ref('checking')
const form = reactive({ username: '', password: '' })
const rules = {
  username: [{ required: true, message: '请输入登录账号', trigger: 'blur' }],
  password: [{ required: true, message: '请输入登录密码', trigger: 'blur' }],
}

function safeRedirect() {
  const target = typeof route.query.redirect === 'string' ? route.query.redirect : ''
  if (!target.startsWith('/') || target.startsWith('//') || target.startsWith('/login')) return '/dashboard'
  return target
}

async function handleSubmit() {
  if (loading.value) return
  errorMessage.value = ''
  try {
    await formRef.value.validate()
  } catch {
    return
  }
  loading.value = true
  try {
    const user = await auth.login({ username: form.username.trim(), password: form.password })
    ElMessage.success(`欢迎回来，${user.display_name || user.username}`)
    await router.replace(safeRedirect())
  } catch (error) {
    errorMessage.value = error?.message || '登录失败，请稍后重试'
    form.password = ''
  } finally {
    loading.value = false
  }
}

onMounted(async () => {
  try {
    await checkHealth()
    backendStatus.value = 'online'
  } catch {
    backendStatus.value = 'offline'
  }
})
</script>

<template>
  <div class="login-page">
    <section class="login-story" aria-label="平台介绍">
      <div class="login-story__glow login-story__glow--one"></div>
      <div class="login-story__glow login-story__glow--two"></div>
      <div class="login-story__grid" aria-hidden="true"></div>

      <div class="story-top">
        <div class="story-brand">
          <span class="story-brand__mark" aria-hidden="true">
            <svg viewBox="0 0 32 32" width="27" height="27" fill="none">
              <path d="M9 21.5 16 8l7 13.5" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" />
              <path d="M11.8 18h8.4" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" />
              <circle cx="23.5" cy="9.5" r="2" fill="currentColor" />
            </svg>
          </span>
          <span class="story-brand__name">Service Agent</span>
        </div>
        <span class="story-top__tag">企业智能运营平台</span>
      </div>

      <div class="story-main">
        <span class="story-eyebrow"><span></span>INTELLIGENT SERVICE OPERATIONS</span>
        <h1>让每一次服务，<br />都成为值得信赖的体验。</h1>
        <p class="story-lead">
          把订单、工单、退款审批与知识库放在同一个工作台，
          让服务团队更从容地回应每一个真实需求。
        </p>
        <div class="story-features">
          <div class="story-feature">
            <span class="story-feature__icon"><el-icon><Headset /></el-icon></span>
            <div>
              <strong>服务协同</strong>
              <span>线索清晰，处理过程有迹可循</span>
            </div>
          </div>
          <div class="story-feature">
            <span class="story-feature__icon"><el-icon><Check /></el-icon></span>
            <div>
              <strong>流程可控</strong>
              <span>审批与工单按真实业务状态流转</span>
            </div>
          </div>
          <div class="story-feature">
            <span class="story-feature__icon"><el-icon><Reading /></el-icon></span>
            <div>
              <strong>知识沉淀</strong>
              <span>把可靠答案沉淀为团队共同资产</span>
            </div>
          </div>
        </div>
      </div>

      <div class="story-foot">
        <span>Service Agent · Admin Console</span>
        <span>为内部服务人员打造</span>
      </div>
    </section>

    <section class="login-panel">
      <div class="login-card">
        <div class="login-card__mobile-brand">
          <span class="story-brand__mark" aria-hidden="true">SA</span>
          <strong>Service Agent</strong>
        </div>
        <div class="login-card__heading">
          <span class="login-card__kicker">管理后台</span>
          <h2>欢迎回来</h2>
          <p>请使用内部服务人员账号登录，开始处理今天的服务任务。</p>
        </div>

        <el-alert
          v-if="route.query.expired"
          class="login-alert"
          title="登录状态已失效，请重新登录。"
          type="warning"
          :closable="false"
          show-icon
        />
        <div v-if="errorMessage" class="login-error" role="alert">
          <el-icon><Lock /></el-icon>
          <span>{{ errorMessage }}</span>
        </div>

        <el-form
          ref="formRef"
          :model="form"
          :rules="rules"
          label-position="top"
          class="login-form"
          @submit.prevent
        >
          <el-form-item label="登录账号" prop="username">
            <el-input
              v-model="form.username"
              size="large"
              placeholder="请输入账号"
              :prefix-icon="User"
              autocomplete="username"
              aria-label="登录账号"
              @keyup.enter="handleSubmit"
            />
          </el-form-item>
          <el-form-item label="登录密码" prop="password">
            <el-input
              v-model="form.password"
              size="large"
              type="password"
              placeholder="请输入密码"
              :prefix-icon="Lock"
              show-password
              autocomplete="current-password"
              aria-label="登录密码"
              @keyup.enter="handleSubmit"
            />
          </el-form-item>
          <el-button
            type="primary"
            size="large"
            class="login-submit"
            :loading="loading"
            @click="handleSubmit"
          >
            {{ loading ? '正在登录…' : '登录' }}
          </el-button>
        </el-form>

        <div class="login-card__hint">
          <el-icon><Lock /></el-icon>
          <span>仅限管理员、客服专员与审批专员使用，账号由系统管理员分配。</span>
        </div>
        <div class="login-card__status" :class="`is-${backendStatus}`">
          <el-icon><Connection /></el-icon>
          <span v-if="backendStatus === 'checking'">正在检测后端服务…</span>
          <span v-else-if="backendStatus === 'online'">后端服务已连接</span>
          <span v-else>暂时无法确认后端连接，登录时如失败请稍后重试</span>
        </div>
      </div>
      <footer class="login-panel__foot">© {{ new Date().getFullYear() }} Service Agent · 企业智能运营平台</footer>
    </section>
  </div>
</template>

<style scoped>
.login-page {
  display: flex;
  min-height: 100vh;
  background: #f6f8fc;
}
.login-story {
  position: relative;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  width: 52%;
  min-height: 100vh;
  padding: 38px 52px 30px;
  overflow: hidden;
  color: #fff;
  background:
    linear-gradient(145deg, rgba(13, 26, 57, 0.2), transparent 48%),
    linear-gradient(160deg, #13234a 0%, #0d1b39 52%, #0b1631 100%);
}
.login-story__glow {
  position: absolute;
  border-radius: 50%;
  pointer-events: none;
  filter: blur(6px);
}
.login-story__glow--one {
  top: -140px;
  right: -110px;
  width: 520px;
  height: 520px;
  background: radial-gradient(circle, rgba(70, 102, 245, 0.44), transparent 67%);
}
.login-story__glow--two {
  bottom: -220px;
  left: -150px;
  width: 540px;
  height: 540px;
  background: radial-gradient(circle, rgba(70, 164, 235, 0.2), transparent 67%);
}
.login-story__grid {
  position: absolute;
  inset: 0;
  opacity: 0.25;
  background-image:
    linear-gradient(rgba(133, 159, 230, 0.13) 1px, transparent 1px),
    linear-gradient(90deg, rgba(133, 159, 230, 0.13) 1px, transparent 1px);
  background-size: 62px 62px;
  mask-image: linear-gradient(to bottom, transparent, black 30%, black 72%, transparent);
  pointer-events: none;
}
.story-top,
.story-main,
.story-foot {
  position: relative;
  z-index: 1;
}
.story-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 20px;
}
.story-brand {
  display: flex;
  align-items: center;
  gap: 11px;
}
.story-brand__mark {
  display: grid;
  place-items: center;
  width: 38px;
  height: 38px;
  border-radius: 11px;
  color: #fff;
  background: linear-gradient(135deg, #5873f5, #3651d5);
  box-shadow: 0 9px 22px rgba(42, 69, 212, 0.4);
  font-size: 15px;
  font-weight: 800;
  flex: none;
}
.story-brand__name {
  font-size: 17px;
  font-weight: 700;
  letter-spacing: -0.02em;
}
.story-top__tag {
  padding: 7px 12px;
  border: 1px solid rgba(186, 203, 246, 0.15);
  border-radius: 999px;
  color: rgba(214, 225, 250, 0.7);
  background: rgba(255, 255, 255, 0.035);
  font-size: 11px;
  letter-spacing: 0.06em;
}
.story-main {
  max-width: 590px;
  padding: 40px 0 30px;
}
.story-eyebrow {
  display: inline-flex;
  align-items: center;
  gap: 9px;
  margin-bottom: 24px;
  color: #9cb2ff;
  font-size: 10px;
  font-weight: 600;
  letter-spacing: 0.14em;
}
.story-eyebrow span {
  width: 18px;
  height: 1px;
  background: #7f99ff;
}
.story-main h1 {
  margin: 0;
  font-size: clamp(34px, 3.7vw, 54px);
  font-weight: 650;
  line-height: 1.3;
  letter-spacing: -0.035em;
  text-wrap: balance;
}
.story-lead {
  max-width: 470px;
  margin: 25px 0 0;
  color: rgba(205, 219, 247, 0.69);
  font-size: 14px;
  line-height: 1.9;
}
.story-features {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 14px;
  margin-top: 46px;
}
.story-feature {
  min-width: 0;
}
.story-feature__icon {
  display: grid;
  place-items: center;
  width: 35px;
  height: 35px;
  margin-bottom: 10px;
  border: 1px solid rgba(152, 174, 244, 0.18);
  border-radius: 9px;
  color: #a9bcff;
  background: rgba(110, 137, 234, 0.1);
  font-size: 17px;
}
.story-feature strong,
.story-feature span {
  display: block;
}
.story-feature strong {
  margin-bottom: 4px;
  color: #edf2ff;
  font-size: 13px;
  font-weight: 600;
}
.story-feature div span {
  color: rgba(189, 206, 240, 0.59);
  font-size: 11px;
  line-height: 1.65;
}
.story-foot {
  display: flex;
  justify-content: space-between;
  gap: 16px;
  color: rgba(166, 185, 226, 0.4);
  font-size: 10px;
  letter-spacing: 0.04em;
}
.login-panel {
  display: flex;
  flex: 1;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 26px;
  min-width: 0;
  padding: 40px 36px 28px;
  background:
    radial-gradient(500px 300px at 100% 0%, rgba(76, 104, 238, 0.07), transparent 70%),
    #f6f8fc;
}
.login-card {
  width: 100%;
  max-width: 400px;
  padding: 38px 38px 30px;
  border: 1px solid rgba(222, 229, 242, 0.86);
  border-radius: 20px;
  background: #fff;
  box-shadow: 0 20px 54px rgba(31, 48, 87, 0.08), 0 2px 6px rgba(31, 48, 87, 0.03);
}
.login-card__mobile-brand {
  display: none;
  align-items: center;
  gap: 10px;
  margin-bottom: 28px;
  color: #17233d;
  font-size: 16px;
}
.login-card__kicker {
  display: inline-block;
  margin-bottom: 10px;
  color: #4964e6;
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.12em;
}
.login-card__heading h2 {
  margin: 0;
  color: #18243d;
  font-size: 28px;
  font-weight: 700;
  letter-spacing: -0.035em;
}
.login-card__heading p {
  margin: 10px 0 0;
  color: #7a869b;
  font-size: 13px;
  line-height: 1.75;
}
.login-alert {
  margin-top: 20px;
}
.login-error {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  margin-top: 18px;
  padding: 10px 12px;
  border: 1px solid #ffd6db;
  border-radius: 9px;
  color: #bc3147;
  background: #fff4f5;
  font-size: 12px;
  line-height: 1.6;
}
.login-error .el-icon {
  flex: none;
  margin-top: 2px;
}
.login-form {
  margin-top: 24px;
}
.login-form :deep(.el-form-item) {
  margin-bottom: 19px;
}
.login-form :deep(.el-form-item__label) {
  padding-bottom: 7px;
  color: #41506a;
  font-size: 12px;
  font-weight: 600;
  line-height: 1.3;
}
.login-form :deep(.el-input__wrapper) {
  min-height: 44px;
  padding: 0 13px;
  border-radius: 10px;
  background: #f9fbfe;
  box-shadow: 0 0 0 1px #dfe6f1 inset;
  transition: background 0.18s, box-shadow 0.18s;
}
.login-form :deep(.el-input__wrapper:hover) {
  box-shadow: 0 0 0 1px #b8c7ef inset;
}
.login-form :deep(.el-input__wrapper.is-focus) {
  background: #fff;
  box-shadow: 0 0 0 1px #536ee8 inset, 0 0 0 3px rgba(83, 110, 232, 0.1);
}
.login-form :deep(.el-input__inner) {
  color: #26324a;
  font-size: 13px;
}
.login-submit {
  width: 100%;
  height: 44px;
  margin-top: 5px;
  border: 0;
  border-radius: 10px;
  font-size: 14px;
  font-weight: 600;
  letter-spacing: 0.04em;
  background: linear-gradient(135deg, #4965e8, #3450d0);
  box-shadow: 0 9px 20px rgba(61, 87, 219, 0.23);
}
.login-submit:hover,
.login-submit:focus {
  background: linear-gradient(135deg, #5570ee, #3d59d8);
}
.login-submit:active {
  transform: translateY(1px);
}
.login-card__hint {
  display: flex;
  align-items: flex-start;
  gap: 7px;
  margin-top: 23px;
  padding-top: 17px;
  border-top: 1px solid #edf0f6;
  color: #8a95a8;
  font-size: 11px;
  line-height: 1.7;
}
.login-card__hint .el-icon {
  flex: none;
  margin-top: 2px;
}
.login-card__status {
  display: flex;
  align-items: flex-start;
  gap: 7px;
  margin-top: 16px;
  font-size: 11px;
  line-height: 1.65;
}
.login-card__status .el-icon {
  flex: none;
  margin-top: 2px;
}
.login-card__status.is-checking {
  color: #8994a8;
}
.login-card__status.is-online {
  color: #2e8b6a;
}
.login-card__status.is-offline {
  color: #b27a2a;
}
.login-panel__foot {
  color: #99a3b6;
  font-size: 10px;
  letter-spacing: 0.03em;
  text-align: center;
}
@media (max-width: 1100px) {
  .login-story {
    width: 47%;
    padding: 32px 36px 26px;
  }
  .story-features {
    grid-template-columns: 1fr;
    gap: 15px;
    margin-top: 34px;
  }
  .story-feature {
    display: flex;
    align-items: flex-start;
    gap: 11px;
  }
  .story-feature__icon {
    margin-bottom: 0;
    flex: none;
  }
}
@media (max-width: 860px) {
  .login-page {
    display: block;
  }
  .login-story {
    display: none;
  }
  .login-panel {
    min-height: 100vh;
    padding: 30px 20px 24px;
  }
  .login-card {
    padding: 32px 28px 26px;
  }
  .login-card__mobile-brand {
    display: flex;
  }
}
@media (max-width: 400px) {
  .login-card {
    padding: 28px 21px 24px;
  }
  .login-card__heading h2 {
    font-size: 25px;
  }
}
</style>
