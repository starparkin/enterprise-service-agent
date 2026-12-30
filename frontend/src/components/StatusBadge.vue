<script setup>
import { computed } from 'vue'

const props = defineProps({
  label: { type: String, default: '未知' },
  tone: { type: String, default: 'neutral' },
})

const allowedTones = ['primary', 'success', 'warning', 'danger', 'info', 'violet', 'neutral']
const safeTone = computed(() => (allowedTones.includes(props.tone) ? props.tone : 'neutral'))
</script>

<template>
  <span class="status-badge" :class="`status-badge--${safeTone}`">
    {{ label }}
  </span>
</template>
