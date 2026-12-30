<script setup>
import { RefreshRight, WarningFilled } from '@element-plus/icons-vue'

defineProps({
  title: { type: String, default: '数据加载失败' },
  message: { type: String, default: '暂时无法取得数据，请稍后重试。' },
  retryText: { type: String, default: '重新加载' },
  canRetry: { type: Boolean, default: true },
})
defineEmits(['retry'])
</script>

<template>
  <div class="error-state" role="alert">
    <div class="error-state__icon">
      <el-icon :size="28"><WarningFilled /></el-icon>
    </div>
    <h3>{{ title }}</h3>
    <p>{{ message }}</p>
    <el-button v-if="canRetry" type="primary" plain :icon="RefreshRight" @click="$emit('retry')">
      {{ retryText }}
    </el-button>
  </div>
</template>

<style scoped>
.error-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 8px;
  padding: 46px 20px;
  text-align: center;
}
.error-state__icon {
  display: grid;
  place-items: center;
  width: 60px;
  height: 60px;
  margin-bottom: 4px;
  border-radius: 18px;
  color: #d9485f;
  background: #fff1f3;
}
h3 {
  margin: 0;
  color: #26324a;
  font-size: 16px;
  font-weight: 700;
}
p {
  max-width: 460px;
  margin: 0 0 10px;
  color: #7a8498;
  font-size: 13px;
  line-height: 1.7;
  white-space: pre-line;
}
</style>
