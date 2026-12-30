<script setup>
import PageHeader from '@/components/PageHeader.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import UnavailablePanel from '@/components/UnavailablePanel.vue'

const notes = [
  '后端尚未挂载会话创建、消息发送与会话历史查询接口，前端无法加载真实的客服对话。',
  '为避免误导，本页不提供模拟回复或预设对话记录。接口就绪后将在此接入真实会话与引用来源展示。',
]
</script>

<template>
  <div class="page assistant-page">
    <PageHeader title="智能客服" description="面向客户的智能问答与人工转接入口，当前暂未接入后端能力。">
      <StatusBadge label="待接入" tone="warning" />
    </PageHeader>
    <UnavailablePanel
      title="智能客服会话尚未接入"
      description="当前后端只提供知识库文档与检索接口，尚未提供完整的多轮对话能力，因此暂不能在此发起真实的客服会话。"
      :notes="notes"
    />
  </div>
</template>
