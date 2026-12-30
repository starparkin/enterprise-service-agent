<script setup>
import { useRouter } from 'vue-router'
import { ArrowLeft, House } from '@element-plus/icons-vue'

const router = useRouter()
</script>

<template>
  <div class="page not-found-page">
    <section class="not-found-card">
      <div class="not-found-code" aria-hidden="true">404</div>
      <span class="not-found-kicker">页面不存在</span>
      <h1>没有找到这个页面</h1>
      <p>页面地址可能已变更，或者链接输入有误。请检查地址后重试，或返回工作台继续处理业务。</p>
      <div class="not-found-actions">
        <el-button :icon="ArrowLeft" @click="router.back()">返回上一页</el-button>
        <el-button type="primary" :icon="House" @click="router.push('/dashboard')">返回工作台</el-button>
      </div>
    </section>
  </div>
</template>

<style scoped>
.not-found-page {
  display: grid;
  place-items: center;
  min-height: calc(100vh - 180px);
}
.not-found-card {
  width: min(560px, 100%);
  padding: 42px 32px 38px;
  border: 1px solid #e3e9f3;
  border-radius: 20px;
  background:
    radial-gradient(420px 210px at 100% 0%, rgba(103, 124, 245, 0.11), transparent 72%),
    #fff;
  box-shadow: 0 16px 40px rgba(29, 44, 76, 0.06);
  text-align: center;
}
.not-found-code {
  color: #dfe6fb;
  font-size: clamp(72px, 15vw, 116px);
  font-weight: 800;
  letter-spacing: -0.07em;
  line-height: 0.95;
  user-select: none;
}
.not-found-kicker {
  display: inline-block;
  margin-top: 8px;
  color: #5b71dd;
  font-size: 11px;
  font-weight: 650;
  letter-spacing: 0.1em;
}
.not-found-card h1 {
  margin: 9px 0 0;
  color: #1d2c47;
  font-size: 22px;
  font-weight: 680;
  letter-spacing: -0.02em;
}
.not-found-card p {
  max-width: 410px;
  margin: 11px auto 0;
  color: #77859c;
  font-size: 13px;
  line-height: 1.8;
}
.not-found-actions {
  display: flex;
  justify-content: center;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 24px;
}
@media (max-width: 520px) {
  .not-found-card {
    padding: 34px 20px 30px;
  }
}
</style>
