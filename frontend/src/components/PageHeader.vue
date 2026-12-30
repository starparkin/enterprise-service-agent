<script setup>
defineProps({
  title: { type: String, required: true },
  description: { type: String, default: '' },
})
</script>

<template>
  <header class="page-header">
    <div class="page-header__copy">
      <div v-if="$slots.eyebrow" class="page-header__eyebrow"><slot name="eyebrow" /></div>
      <h1>{{ title }}</h1>
      <p v-if="description">{{ description }}</p>
    </div>
    <div v-if="$slots.default" class="page-header__actions"><slot /></div>
  </header>
</template>

<style scoped>
.page-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 20px;
  margin-bottom: 20px;
}
.page-header__copy {
  min-width: 0;
}
.page-header__eyebrow {
  margin-bottom: 6px;
  color: var(--el-color-primary);
  font-size: 12px;
  font-weight: 700;
  letter-spacing: 0.14em;
  text-transform: uppercase;
}
h1 {
  margin: 0;
  color: #17233d;
  font-size: 25px;
  line-height: 1.35;
  letter-spacing: -0.025em;
}
p {
  margin: 7px 0 0;
  color: #69758c;
  font-size: 13px;
  line-height: 1.7;
}
.page-header__actions {
  flex: none;
  display: flex;
  align-items: center;
  gap: 10px;
}
@media (max-width: 640px) {
  .page-header {
    flex-direction: column;
    gap: 12px;
  }
  .page-header__actions {
    width: 100%;
    flex-wrap: wrap;
  }
  h1 {
    font-size: 22px;
  }
}
</style>
