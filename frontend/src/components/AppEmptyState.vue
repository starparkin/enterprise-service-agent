<script setup>
import { Box } from '@element-plus/icons-vue'

defineProps({
  title: { type: String, default: '暂无数据' },
  description: { type: String, default: '当前条件下没有可显示的内容。' },
  compact: { type: Boolean, default: false },
})
</script>

<template>
  <div class="empty-state" :class="{ 'empty-state--compact': compact }">
    <div class="empty-state__icon">
      <slot name="icon">
        <el-icon :size="26"><Box /></el-icon>
      </slot>
    </div>
    <h3>{{ title }}</h3>
    <p v-if="description">{{ description }}</p>
    <div v-if="$slots.default" class="empty-state__action"><slot /></div>
  </div>
</template>

<style scoped>
.empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 48px 20px;
  text-align: center;
}
.empty-state--compact {
  padding: 28px 16px;
}
.empty-state__icon {
  display: grid;
  place-items: center;
  width: 60px;
  height: 60px;
  margin-bottom: 14px;
  border-radius: 18px;
  color: #7483a0;
  background: #edf1f8;
}
h3 {
  margin: 0;
  color: #26324a;
  font-size: 15px;
  font-weight: 700;
}
p {
  max-width: 420px;
  margin: 6px 0 0;
  color: #7b869a;
  font-size: 13px;
  line-height: 1.7;
}
.empty-state__action {
  margin-top: 16px;
}
</style>
