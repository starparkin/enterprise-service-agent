<script setup>
import PageHeader from '@/components/PageHeader.vue'
import UnavailablePanel from '@/components/UnavailablePanel.vue'

const notes = [
  '后端尚未提供 Agent 执行记录、运行详情与工具调用轨迹的查询接口。',
  '本页仅说明能力边界，不展示虚构的运行数据、耗时或成功率。接口就绪后将接入运行列表、状态与执行步骤。',
]
</script>

<template>
  <div class="page agent-runs-page">
    <PageHeader title="Agent 执行记录" description="查看智能体每一次运行的任务、步骤与结果，当前暂未接入后端能力。">
      <span class="pending-pill">待接入</span>
    </PageHeader>
    <UnavailablePanel
      title="Agent 执行记录尚未接入"
      description="当前后端尚未提供智能体运行记录的查询能力，无法在此展示真实的执行状态、耗时与工具调用轨迹。"
      :notes="notes"
    />
  </div>
</template>

<style scoped>
.pending-pill {
  display: inline-flex;
  align-items: center;
  padding: 5px 10px;
  border-radius: 7px;
  color: #9b712b;
  background: #fff6e5;
  font-size: 11px;
  font-weight: 600;
}
</style>
