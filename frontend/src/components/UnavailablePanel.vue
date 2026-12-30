<script setup>
import { Connection, Lock } from '@element-plus/icons-vue'

defineProps({
  title: { type: String, default: '该功能暂未接入后端' },
  description: { type: String, default: '当前项目尚未提供这个模块所需的 API，页面不会展示模拟或伪造的数据。' },
  endpoints: { type: Array, default: () => [] },
  notes: { type: Array, default: () => [] },
})
</script>

<template>
  <div class="unavailable">
    <div class="unavailable__main">
      <div class="unavailable__icon">
        <el-icon :size="30"><Connection /></el-icon>
      </div>
      <div class="unavailable__copy">
        <span class="unavailable__kicker">待后端接入</span>
        <h2>{{ title }}</h2>
        <p>{{ description }}</p>
      </div>
    </div>

    <div v-if="endpoints.length" class="unavailable__block">
      <h3>需要后端提供的接口能力</h3>
      <div class="endpoint-list">
        <code v-for="item in endpoints" :key="item">{{ item }}</code>
      </div>
    </div>

    <div v-if="notes.length" class="unavailable__block">
      <h3>接入前说明</h3>
      <ul class="unavailable__notes">
        <li v-for="item in notes" :key="item">{{ item }}</li>
      </ul>
    </div>

    <div class="unavailable__foot">
      <el-icon><Lock /></el-icon>
      <span>本页面是可用性边界说明，不是业务数据。后端路由就绪后，替换本页为真实业务页面即可。</span>
    </div>
  </div>
</template>

<style scoped>
.unavailable {
  overflow: hidden;
  border: 1px solid #dfe5f0;
  border-radius: 18px;
  background: #fff;
  box-shadow: 0 8px 24px rgba(27, 43, 78, 0.04);
}
.unavailable__main {
  display: flex;
  gap: 22px;
  align-items: flex-start;
  padding: 34px 32px 28px;
  background:
    radial-gradient(600px 220px at 90% 0%, rgba(88, 111, 242, 0.11), transparent 70%),
    linear-gradient(135deg, #f8faff, #fff 70%);
}
.unavailable__icon {
  flex: none;
  display: grid;
  place-items: center;
  width: 64px;
  height: 64px;
  border-radius: 18px;
  color: #4e61e7;
  background: #e9edff;
}
.unavailable__kicker {
  display: inline-block;
  margin-bottom: 8px;
  color: #4e61e7;
  font-size: 12px;
  font-weight: 700;
  letter-spacing: 0.08em;
}
h2 {
  margin: 0;
  color: #1a2742;
  font-size: 23px;
  line-height: 1.4;
  letter-spacing: -0.02em;
}
p {
  max-width: 740px;
  margin: 9px 0 0;
  color: #64718a;
  font-size: 14px;
  line-height: 1.75;
}
.unavailable__block {
  padding: 24px 32px 0;
}
.unavailable__block:last-of-type {
  padding-bottom: 26px;
}
h3 {
  margin: 0 0 12px;
  color: #26324a;
  font-size: 14px;
  font-weight: 700;
}
.endpoint-list {
  display: flex;
  flex-wrap: wrap;
  gap: 9px;
}
code {
  padding: 7px 11px;
  border: 1px solid #dce3f0;
  border-radius: 8px;
  color: #31436e;
  background: #f6f8fc;
  font-family: 'JetBrains Mono', Consolas, monospace;
  font-size: 12px;
  overflow-wrap: anywhere;
}
.unavailable__notes {
  display: grid;
  gap: 8px;
  margin: 0;
  padding-left: 19px;
  color: #64718a;
  font-size: 13px;
  line-height: 1.75;
}
.unavailable__foot {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  padding: 14px 32px;
  border-top: 1px solid #edf0f6;
  color: #7b879c;
  background: #fbfcfe;
  font-size: 12px;
  line-height: 1.65;
}
.unavailable__foot .el-icon {
  flex: none;
  margin-top: 2px;
}
@media (max-width: 640px) {
  .unavailable__main {
    flex-direction: column;
    padding: 24px 20px;
  }
  .unavailable__block {
    padding: 20px 20px 0;
  }
  .unavailable__foot {
    padding: 13px 20px;
  }
  h2 {
    font-size: 20px;
  }
}
</style>
