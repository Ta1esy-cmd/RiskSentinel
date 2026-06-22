<script setup lang="ts">
import type { Task, SubTask } from '../api/tasks'
import PlatformIcon from './PlatformIcon.vue'

defineProps<{
  task: Task
  subtasks: SubTask[]
}>()

const statusMap: Record<string, { label: string; type: string }> = {
  pending: { label: '等待中', type: 'info' },
  running: { label: '运行中', type: 'warning' },
  completed: { label: '已完成', type: 'success' },
  failed: { label: '失败', type: 'danger' },
  login_wait: { label: '待登录', type: 'warning' },
}

const agentTypeMap: Record<string, string> = {
  public_opinion: '舆情检测',
  rumor: '谣言检测',
  cyberbullying: '网暴检测',
}
</script>

<template>
  <el-card shadow="hover" class="progress-card">
    <div class="card-header-row">
      <span class="topic">{{ task.topic }}</span>
      <el-tag :type="(statusMap[task.status]?.type as any)" size="small">
        {{ statusMap[task.status]?.label || task.status }}
      </el-tag>
    </div>
    <div class="agent-type">{{ agentTypeMap[task.agent_type] || task.agent_type }}</div>
    <el-progress :percentage="task.progress" :stroke-width="10" style="margin: 10px 0" />
    <div class="subtask-list">
      <div v-for="sub in subtasks" :key="sub.platform" class="subtask-item">
        <PlatformIcon :platform="sub.platform" />
        <el-progress
          :percentage="sub.progress"
          :status="sub.status === 'completed' ? 'success' : sub.status === 'failed' ? 'exception' : undefined"
          :stroke-width="14"
          :text-inside="true"
          style="flex: 1"
        />
      </div>
    </div>
  </el-card>
</template>

<style scoped>
.progress-card { margin-bottom: 12px; }
.card-header-row { display: flex; justify-content: space-between; align-items: center; }
.topic { font-weight: 600; color: #303133; }
.agent-type { font-size: 12px; color: #909399; margin: 4px 0; }
.subtask-list { display: flex; flex-direction: column; gap: 6px; margin-top: 8px; }
.subtask-item { display: flex; align-items: center; gap: 8px; }
</style>
