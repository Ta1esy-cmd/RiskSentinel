<script setup lang="ts">
import { ref, onMounted, onUnmounted } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { useTaskStore } from '../stores/task'
import { fetchTasks, fetchTaskDetail, confirmKeywords, cancelTask as apiCancelTask, type Task as CrawlTask } from '../api/tasks'
import PlatformIcon from '../components/PlatformIcon.vue'

const router = useRouter()
const taskStore = useTaskStore()

interface SubTask {
  platform: string
  status: string
  progress: number
  items_crawled?: number
  comments_crawled?: number
  error_message?: string
  started_at?: string
  completed_at?: string
}

interface Task {
  task_id: string
  topic: string
  agent_type: string
  status: string
  progress: number
  keywords?: string[]
  created_at: string
  subtasks: SubTask[]
}

const tasks = ref<Task[]>([])
const loading = ref(false)
const expandedRows = ref<string[]>([])
const currentPage = ref(1)
const pageSize = ref(10)
const total = ref(0)
const statusFilter = ref('')

let eventSource: EventSource | null = null

const agentTypeMap: Record<string, string> = {
  public_opinion: '舆情检测',
  rumor: '谣言检测',
  cyberbullying: '网暴检测',
}

const statusMap: Record<string, { label: string; type: string }> = {
  pending: { label: '等待中', type: 'info' },
  analyzing: { label: 'AI分析中', type: 'warning' },
  awaiting_keywords: { label: '待确认关键词', type: 'warning' },
  confirmed_keywords: { label: '已确认', type: 'info' },
  running: { label: '运行中', type: 'warning' },
  completed: { label: '已完成', type: 'success' },
  failed: { label: '失败', type: 'danger' },
  cancelled: { label: '已取消', type: 'info' },
}

async function loadTasks() {
  loading.value = true
  try {
    const params: Record<string, any> = {
      page: currentPage.value,
      page_size: pageSize.value,
    }
    if (statusFilter.value) {
      params.status = statusFilter.value
    }
    const data = await fetchTasks(params)
    tasks.value = (data.tasks || []) as any
    total.value = data.total || 0
  } catch {
    // Use placeholder data when backend is unavailable
    tasks.value = [
      {
        id: 'task-001',
        topic: '人工智能教育',
        agent_type: 'public_opinion',
        status: 'running',
        progress: 45,
        created_at: '2026-04-17T10:00:00',
        subtasks: [
          { platform: 'bilibili', status: 'running', progress: 60, notes_count: 30 },
          { platform: 'weibo', status: 'completed', progress: 100, notes_count: 50 },
          { platform: 'zhihu', status: 'pending', progress: 0 },
        ],
      },
      {
        id: 'task-002',
        topic: '新能源汽车安全',
        agent_type: 'rumor',
        status: 'completed',
        progress: 100,
        created_at: '2026-04-16T14:00:00',
        subtasks: [
          { platform: 'douyin', status: 'completed', progress: 100, notes_count: 45 },
          { platform: 'xiaohongshu', status: 'completed', progress: 100, notes_count: 38 },
        ],
      },
      {
        id: 'task-003',
        topic: '网络暴力案例',
        agent_type: 'cyberbullying',
        status: 'failed',
        progress: 30,
        created_at: '2026-04-16T09:00:00',
        subtasks: [
          { platform: 'weibo', status: 'failed', progress: 30, error: 'Cookie已过期' },
        ],
      },
    ]
    total.value = 3
  } finally {
    loading.value = false
  }
}

function connectSSE(taskId: string) {
  if (eventSource) {
    eventSource.close()
  }
  eventSource = taskStore.connectSSE(taskId)
  eventSource.onmessage = (event) => {
    try {
      const payload = JSON.parse(event.data)
      const task = tasks.value.find((t) => t.task_id === taskId)
      if (task) {
        if (payload.task) {
          task.status = payload.task.status || task.status
          task.progress = payload.task.progress ?? task.progress
        }
        if (payload.subtasks) {
          task.subtasks = payload.subtasks
        }
      }
    } catch {
      // ignore parse errors
    }
  }
  eventSource.onerror = () => {
    eventSource?.close()
    eventSource = null
  }
}

async function cancelTaskHandler(taskId: string) {
  try {
    await ElMessageBox.confirm('确定要取消该任务吗？', '确认取消', {
      confirmButtonText: '确定',
      cancelButtonText: '取消',
      type: 'warning',
    })
    await apiCancelTask(taskId)
    ElMessage.success('任务已取消')
    await loadTasks()
  } catch {
    // cancelled or error
  }
}

function viewData(taskId: string) {
  router.push({ path: '/data', query: { task_id: taskId } })
}

function formatDate(dateStr: string) {
  return new Date(dateStr).toLocaleString('zh-CN')
}

function handlePageChange() {
  loadTasks()
}

// Keyword confirmation dialog
const showKeywordDialog = ref(false)
const keywordTaskId = ref('')
const editableKeywords = ref<string[]>([])
const newKeyword = ref('')

async function openKeywordDialog(taskId: string) {
  try {
    const data = await fetchTaskDetail(taskId)
    keywordTaskId.value = taskId
    editableKeywords.value = [...(data.task.keywords || [])]
    newKeyword.value = ''
    showKeywordDialog.value = true
  } catch {
    ElMessage.error('获取关键词失败')
  }
}

function removeKeyword(index: number) {
  editableKeywords.value.splice(index, 1)
}

function addKeyword() {
  const kw = newKeyword.value.trim()
  if (kw && !editableKeywords.value.includes(kw)) {
    editableKeywords.value.push(kw)
    newKeyword.value = ''
  }
}

async function confirmAndStart() {
  if (editableKeywords.value.length === 0) {
    ElMessage.warning('请至少保留一个关键词')
    return
  }
  try {
    await confirmKeywords(keywordTaskId.value, editableKeywords.value)
    ElMessage.success('任务已开始执行')
    showKeywordDialog.value = false
    await loadTasks()
  } catch {
    ElMessage.error('启动任务失败')
  }
}

onMounted(() => {
  loadTasks()
})

onUnmounted(() => {
  eventSource?.close()
  taskStore.disconnectSSE()
})
</script>

<template>
  <div class="task-monitor">
    <div class="page-header">
      <h2 class="page-title">任务监控</h2>
      <div class="header-actions">
        <el-select
          v-model="statusFilter"
          placeholder="状态筛选"
          clearable
          style="width: 150px"
          @change="loadTasks"
        >
          <el-option label="等待中" value="pending" />
          <el-option label="AI分析中" value="analyzing" />
          <el-option label="待确认关键词" value="awaiting_keywords" />
          <el-option label="运行中" value="running" />
          <el-option label="已完成" value="completed" />
          <el-option label="失败" value="failed" />
        </el-select>
        <el-button type="primary" @click="loadTasks" :icon="'Refresh'">刷新</el-button>
        <el-button type="success" @click="$router.push('/tasks/create')">
          <el-icon><Plus /></el-icon> 新建任务
        </el-button>
      </div>
    </div>

    <el-card>
      <el-table
        :data="tasks"
        stripe
        v-loading="loading"
        row-key="task_id"
        empty-text="暂无任务数据"
        @expand-change="(row: CrawlTask) => connectSSE(row.task_id)"
      >
        <el-table-column type="expand">
          <template #default="{ row }">
            <div class="expand-content">
              <h4>子任务进度</h4>
              <div class="subtask-list">
                <div
                  v-for="sub in row.subtasks"
                  :key="sub.platform"
                  class="subtask-item"
                >
                  <span class="subtask-platform">
                    <PlatformIcon :platform="sub.platform" />
                  </span>
                  <el-tag
                    :type="sub.status === 'completed' ? 'success' : sub.status === 'running' ? 'warning' : sub.status === 'failed' ? 'danger' : sub.status === 'login_wait' ? 'warning' : 'info'"
                    size="small"
                    style="min-width: 70px; text-align: center;"
                  >
                    {{ sub.status === 'login_wait' ? '需登录' : sub.status === 'running' ? '运行中' : sub.status === 'completed' ? '已完成' : sub.status === 'failed' ? '失败' : sub.status === 'pending' ? '等待中' : sub.status }}
                  </el-tag>
                  <el-progress
                    :percentage="sub.progress"
                    :status="sub.status === 'completed' ? 'success' : sub.status === 'failed' || sub.status === 'login_wait' ? 'exception' : undefined"
                    :stroke-width="18"
                    :text-inside="true"
                    style="flex: 1"
                  />
                  <span class="subtask-count" v-if="sub.items_crawled">
                    {{ sub.items_crawled }} 条
                  </span>
                  <span class="subtask-error" v-if="sub.error_message && sub.status !== 'login_wait'">
                    <el-text type="danger" size="small">{{ sub.error_message }}</el-text>
                  </span>
                  <el-button
                    v-if="sub.status === 'login_wait'"
                    type="warning"
                    size="small"
                    plain
                    @click.stop="$router.push('/login')"
                  >
                    去登录
                  </el-button>
                  <span class="subtask-labels" v-if="sub.label_summary">
                    <el-tag type="warning" size="small" v-if="sub.label_summary.rumor_high">
                      谣言{{ sub.label_summary.rumor_high }}
                    </el-tag>
                    <el-tag type="danger" size="small" v-if="sub.label_summary.bullying">
                      网暴{{ sub.label_summary.bullying }}
                    </el-tag>
                    <el-tag type="info" size="small" v-if="sub.label_summary.sarcastic">
                      反讽{{ sub.label_summary.sarcastic }}
                    </el-tag>
                  </span>
                </div>
              </div>
            </div>
          </template>
        </el-table-column>
        <el-table-column prop="topic" label="主题" min-width="150" />
        <el-table-column prop="agent_type" label="Agent类型" width="120">
          <template #default="{ row }">
            {{ agentTypeMap[row.agent_type] || row.agent_type }}
          </template>
        </el-table-column>
        <el-table-column prop="status" label="状态" width="100">
          <template #default="{ row }">
            <el-tag :type="(statusMap[row.status]?.type as any)" size="small">
              {{ statusMap[row.status]?.label || row.status }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="progress" label="进度" width="160">
          <template #default="{ row }">
            <el-progress
              :percentage="row.progress"
              :stroke-width="14"
              :text-inside="true"
            />
          </template>
        </el-table-column>
        <el-table-column prop="created_at" label="创建时间" width="180">
          <template #default="{ row }">{{ formatDate(row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="240" fixed="right">
          <template #default="{ row }">
            <el-button
              v-if="row.status === 'awaiting_keywords'"
              type="warning"
              link
              size="small"
              @click="openKeywordDialog(row.task_id)"
            >
              确认关键词
            </el-button>
            <el-button
              v-if="row.status === 'running' || row.status === 'pending'"
              type="danger"
              link
              size="small"
              @click="cancelTaskHandler(row.task_id)"
            >
              取消
            </el-button>
            <el-button type="primary" link size="small" @click="viewData(row.task_id)">
              查看数据
            </el-button>
          </template>
        </el-table-column>
      </el-table>

      <div class="pagination-wrapper">
        <el-pagination
          v-model:current-page="currentPage"
          v-model:page-size="pageSize"
          :total="total"
          :page-sizes="[10, 20, 50]"
          layout="total, sizes, prev, pager, next"
          @current-change="handlePageChange"
          @size-change="handlePageChange"
        />
      </div>
    </el-card>

    <el-dialog v-model="showKeywordDialog" title="确认搜索关键词" width="600px" :close-on-click-modal="false">
      <p style="margin-bottom: 12px; color: #606266;">
        AI 已根据主题分析生成以下搜索关键词，您可以添加或删除后确认开始爬取：
      </p>
      <div class="keyword-tags">
        <el-tag
          v-for="(kw, index) in editableKeywords"
          :key="index"
          closable
          @close="removeKeyword(index)"
          size="large"
          style="margin: 4px;"
        >
          {{ kw }}
        </el-tag>
      </div>
      <div style="margin-top: 16px; display: flex; gap: 8px;">
        <el-input
          v-model="newKeyword"
          placeholder="添加新关键词"
          @keyup.enter="addKeyword"
          style="flex: 1;"
        />
        <el-button @click="addKeyword">添加</el-button>
      </div>
      <template #footer>
        <el-button @click="showKeywordDialog = false">取消</el-button>
        <el-button type="primary" :disabled="editableKeywords.length === 0" @click="confirmAndStart">
          确认开始爬取
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.task-monitor {
  max-width: 1200px;
  margin: 0 auto;
}

.page-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 20px;
}

.page-title {
  font-size: 22px;
  color: #303133;
}

.header-actions {
  display: flex;
  gap: 10px;
  align-items: center;
}

.expand-content {
  padding: 15px 30px;
}

.expand-content h4 {
  margin-bottom: 12px;
  color: #606266;
}

.subtask-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.subtask-item {
  display: flex;
  align-items: center;
  gap: 12px;
}

.subtask-platform {
  width: 80px;
}

.subtask-count {
  color: #909399;
  font-size: 12px;
  white-space: nowrap;
}

.subtask-error {
  white-space: nowrap;
}

.subtask-labels {
  display: flex;
  gap: 4px;
  white-space: nowrap;
}

.pagination-wrapper {
  display: flex;
  justify-content: flex-end;
  margin-top: 20px;
}
</style>
