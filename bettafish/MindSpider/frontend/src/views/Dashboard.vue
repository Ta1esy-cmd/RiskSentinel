<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { useTaskStore } from '../stores/task'
import { fetchTasks } from '../api/tasks'

interface SubTask {
  platform: string
  status: string
  progress: number
}

interface Task {
  id: string
  topic: string
  agent_type: string
  status: string
  created_at: string
  subtasks: SubTask[]
}

const taskStore = useTaskStore()

const stats = ref({
  total: 0,
  active: 0,
  completed: 0,
  todayNew: 0,
})

const recentTasks = ref<Task[]>([])
const loading = ref(false)

const agentTypeMap: Record<string, string> = {
  public_opinion: '舆情检测',
  rumor: '谣言检测',
  cyberbullying: '网暴检测',
}

const statusMap: Record<string, { label: string; type: string }> = {
  pending: { label: '等待中', type: 'info' },
  running: { label: '运行中', type: 'warning' },
  completed: { label: '已完成', type: 'success' },
  failed: { label: '失败', type: 'danger' },
}

async function fetchDashboardData() {
  loading.value = true
  try {
    const [allRes, runningRes, completedRes] = await Promise.allSettled([
      fetchTasks({ page: 1, page_size: 1 }),
      fetchTasks({ status: 'running', page: 1, page_size: 10 }),
      fetchTasks({ status: 'completed', page: 1, page_size: 1 }),
    ])

    if (allRes.status === 'fulfilled') {
      stats.value.total = allRes.value.total || 0
    }
    if (runningRes.status === 'fulfilled') {
      stats.value.active = runningRes.value.total || 0
      recentTasks.value = (runningRes.value.tasks || []) as any
    }
    if (completedRes.status === 'fulfilled') {
      stats.value.completed = completedRes.value.total || 0
    }
  } catch {
    // Backend may not be running - use placeholder data
    stats.value = { total: 12, active: 3, completed: 8, todayNew: 2 }
    recentTasks.value = [
      {
        id: '1',
        topic: '人工智能教育',
        agent_type: 'public_opinion',
        status: 'running',
        created_at: '2026-04-17T10:00:00',
        subtasks: [
          { platform: 'bilibili', status: 'running', progress: 45 },
          { platform: 'weibo', status: 'completed', progress: 100 },
        ],
      },
      {
        id: '2',
        topic: '新能源汽车安全',
        agent_type: 'rumor',
        status: 'running',
        created_at: '2026-04-17T09:30:00',
        subtasks: [
          { platform: 'douyin', status: 'running', progress: 60 },
        ],
      },
    ]
  } finally {
    loading.value = false
  }
}

function formatDate(dateStr: string) {
  return new Date(dateStr).toLocaleString('zh-CN')
}

onMounted(() => {
  fetchDashboardData()
})
</script>

<template>
  <div class="dashboard">
    <h2 class="page-title">仪表盘</h2>

    <!-- Stats cards -->
    <el-row :gutter="20" class="stats-row">
      <el-col :span="6">
        <el-card shadow="hover" class="stat-card">
          <div class="stat-content">
            <div class="stat-number">{{ stats.total }}</div>
            <div class="stat-label">总任务数</div>
          </div>
          <el-icon class="stat-icon" :size="40" color="#409eff"><DataAnalysis /></el-icon>
        </el-card>
      </el-col>
      <el-col :span="6">
        <el-card shadow="hover" class="stat-card">
          <div class="stat-content">
            <div class="stat-number active">{{ stats.active }}</div>
            <div class="stat-label">活跃任务</div>
          </div>
          <el-icon class="stat-icon" :size="40" color="#e6a23c"><Loading /></el-icon>
        </el-card>
      </el-col>
      <el-col :span="6">
        <el-card shadow="hover" class="stat-card">
          <div class="stat-content">
            <div class="stat-number completed">{{ stats.completed }}</div>
            <div class="stat-label">已完成</div>
          </div>
          <el-icon class="stat-icon" :size="40" color="#67c23a"><CircleCheck /></el-icon>
        </el-card>
      </el-col>
      <el-col :span="6">
        <el-card shadow="hover" class="stat-card">
          <div class="stat-content">
            <div class="stat-number today">{{ stats.todayNew }}</div>
            <div class="stat-label">今日新增</div>
          </div>
          <el-icon class="stat-icon" :size="40" color="#f56c6c"><TrendCharts /></el-icon>
        </el-card>
      </el-col>
    </el-row>

    <!-- Active tasks table -->
    <el-card class="table-card">
      <template #header>
        <div class="card-header">
          <span>活跃任务</span>
          <el-button type="primary" size="small" @click="$router.push('/tasks/monitor')">
            查看全部
          </el-button>
        </div>
      </template>
      <el-table :data="recentTasks" stripe v-loading="loading" empty-text="暂无活跃任务">
        <el-table-column prop="topic" label="主题" min-width="150" />
        <el-table-column prop="agent_type" label="Agent类型" width="120">
          <template #default="{ row }">
            <el-tag size="small">{{ agentTypeMap[row.agent_type] || row.agent_type }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="status" label="状态" width="100">
          <template #default="{ row }">
            <el-tag :type="(statusMap[row.status]?.type as any)" size="small">
              {{ statusMap[row.status]?.label || row.status }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="created_at" label="创建时间" width="180">
          <template #default="{ row }">{{ formatDate(row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="120">
          <template #default="{ row }">
            <el-button type="primary" link size="small" @click="$router.push('/tasks/monitor')">
              详情
            </el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>
  </div>
</template>

<style scoped>
.dashboard {
  max-width: 1200px;
  margin: 0 auto;
}

.page-title {
  font-size: 22px;
  color: #303133;
  margin-bottom: 20px;
}

.stats-row {
  margin-bottom: 20px;
}

.stat-card {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 10px;
}

.stat-card :deep(.el-card__body) {
  display: flex;
  align-items: center;
  justify-content: space-between;
  width: 100%;
}

.stat-content {
  flex: 1;
}

.stat-number {
  font-size: 32px;
  font-weight: 700;
  color: #409eff;
}

.stat-number.active {
  color: #e6a23c;
}

.stat-number.completed {
  color: #67c23a;
}

.stat-number.today {
  color: #f56c6c;
}

.stat-label {
  font-size: 14px;
  color: #909399;
  margin-top: 4px;
}

.stat-icon {
  opacity: 0.6;
}

.table-card {
  margin-bottom: 20px;
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
</style>
