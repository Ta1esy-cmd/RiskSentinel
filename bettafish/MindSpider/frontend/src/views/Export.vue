<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { fetchTasks } from '../api/tasks'
import { createExport, fetchExportStatus, getExportDownloadUrl } from '../api/export'

interface ExportRecord {
  id: string
  format: string
  status: string
  progress: number
  total_count: number
  created_at: string
  file_size: string | null
}

const exportScope = ref('task')
const selectedTaskId = ref('')
const dateRange = ref<[string, string] | null>(null)
const exportFormat = ref('json')
const filterPlatform = ref('')
const filterKeyword = ref('')
const exporting = ref(false)

const exportHistory = ref<ExportRecord[]>([])
const loading = ref(false)

const tasks = ref<{ id: string; topic: string }[]>([])

const statusMap: Record<string, { label: string; type: string }> = {
  pending: { label: '处理中', type: 'warning' },
  processing: { label: '处理中', type: 'warning' },
  completed: { label: '已完成', type: 'success' },
  failed: { label: '失败', type: 'danger' },
}

async function loadTasks() {
  try {
    const data = await fetchTasks({ page: 1, page_size: 100 })
    tasks.value = (data.tasks || []).map((t: any) => ({ id: t.task_id || t.id, topic: t.topic }))
  } catch {
    tasks.value = [
      { id: 'task-001', topic: '人工智能教育' },
      { id: 'task-002', topic: '新能源汽车安全' },
    ]
  }
}

async function fetchExportHistory() {
  loading.value = true
  try {
    // The export API does not have a list endpoint, so we show placeholder history
    exportHistory.value = [
      {
        id: 'export-001',
        format: 'json',
        status: 'completed',
        progress: 100,
        total_count: 150,
        created_at: '2026-04-17T10:00:00',
        file_size: '2.3 MB',
      },
      {
        id: 'export-002',
        format: 'csv',
        status: 'completed',
        progress: 100,
        total_count: 89,
        created_at: '2026-04-16T14:30:00',
        file_size: '1.1 MB',
      },
      {
        id: 'export-003',
        format: 'excel',
        status: 'processing',
        progress: 65,
        total_count: 0,
        created_at: '2026-04-17T11:00:00',
        file_size: null,
      },
    ]
  } catch {
    exportHistory.value = []
  } finally {
    loading.value = false
  }
}

function buildFilters() {
  const filters: Record<string, any> = {}
  if (exportScope.value === 'task' && selectedTaskId.value) {
    filters.task_id = selectedTaskId.value
  }
  if (exportScope.value === 'date' && dateRange.value) {
    filters.start_date = dateRange.value[0]
    filters.end_date = dateRange.value[1]
  }
  if (exportScope.value === 'filter') {
    if (filterPlatform.value) filters.platform = filterPlatform.value
    if (filterKeyword.value) filters.keyword = filterKeyword.value
  }
  return filters
}

async function handleExport() {
  const filters = buildFilters()
  if (exportScope.value === 'task' && !selectedTaskId.value) {
    ElMessage.warning('请选择要导出的任务')
    return
  }

  exporting.value = true
  try {
    const data = await createExport({
      format: exportFormat.value,
      filters,
    })
    const exportId = data.id || data.export_id
    ElMessage.success('导出任务已创建')
    await pollExportStatus(exportId)
  } catch {
    ElMessage.error('导出失败，请检查后端服务')
  } finally {
    exporting.value = false
  }
}

async function pollExportStatus(exportId: string) {
  try {
    const data = await fetchExportStatus(exportId)
    const record: ExportRecord = {
      id: exportId,
      format: exportFormat.value,
      status: data.status || 'completed',
      progress: data.progress || 100,
      total_count: data.total_count || 0,
      created_at: new Date().toISOString(),
      file_size: data.file_size || null,
    }
    exportHistory.value.unshift(record)
  } catch {
    // ignore
  }
}

function handleDownload(exportId: string) {
  window.open(getExportDownloadUrl(exportId), '_blank')
}

function formatDate(dateStr: string) {
  return new Date(dateStr).toLocaleString('zh-CN')
}

const scopeOptions = [
  { value: 'task', label: '按任务' },
  { value: 'date', label: '按时间范围' },
  { value: 'filter', label: '按筛选条件' },
]

const formatOptions = [
  { value: 'json', label: 'JSON' },
  { value: 'csv', label: 'CSV' },
  { value: 'excel', label: 'Excel' },
]

const allPlatforms = [
  { value: 'bilibili', label: 'B站' },
  { value: 'douyin', label: '抖音' },
  { value: 'kuaishou', label: '快手' },
  { value: 'xiaohongshu', label: '小红书' },
  { value: 'weibo', label: '微博' },
  { value: 'tieba', label: '贴吧' },
  { value: 'zhihu', label: '知乎' },
]

onMounted(() => {
  loadTasks()
  fetchExportHistory()
})
</script>

<template>
  <div class="export-page">
    <h2 class="page-title">数据导出</h2>

    <el-row :gutter="20">
      <!-- Export form -->
      <el-col :span="10">
        <el-card>
          <template #header><span>导出设置</span></template>

          <el-form label-width="100px" label-position="right">
            <el-form-item label="导出范围">
              <el-radio-group v-model="exportScope">
                <el-radio
                  v-for="opt in scopeOptions"
                  :key="opt.value"
                  :value="opt.value"
                >
                  {{ opt.label }}
                </el-radio>
              </el-radio-group>
            </el-form-item>

            <!-- By task -->
            <el-form-item v-if="exportScope === 'task'" label="选择任务">
              <el-select
                v-model="selectedTaskId"
                placeholder="请选择任务"
                filterable
                style="width: 100%"
              >
                <el-option
                  v-for="t in tasks"
                  :key="t.id"
                  :label="`${t.topic} (${t.id})`"
                  :value="t.id"
                />
              </el-select>
            </el-form-item>

            <!-- By date -->
            <el-form-item v-if="exportScope === 'date'" label="时间范围">
              <el-date-picker
                v-model="dateRange"
                type="daterange"
                range-separator="至"
                start-placeholder="开始日期"
                end-placeholder="结束日期"
                value-format="YYYY-MM-DD"
                style="width: 100%"
              />
            </el-form-item>

            <!-- By filter -->
            <template v-if="exportScope === 'filter'">
              <el-form-item label="平台">
                <el-select
                  v-model="filterPlatform"
                  placeholder="全部平台"
                  clearable
                  style="width: 100%"
                >
                  <el-option
                    v-for="p in allPlatforms"
                    :key="p.value"
                    :label="p.label"
                    :value="p.value"
                  />
                </el-select>
              </el-form-item>
              <el-form-item label="关键词">
                <el-input
                  v-model="filterKeyword"
                  placeholder="输入关键词筛选"
                  clearable
                />
              </el-form-item>
            </template>

            <el-form-item label="导出格式">
              <el-radio-group v-model="exportFormat">
                <el-radio-button
                  v-for="opt in formatOptions"
                  :key="opt.value"
                  :value="opt.value"
                >
                  {{ opt.label }}
                </el-radio-button>
              </el-radio-group>
            </el-form-item>

            <el-form-item>
              <el-button
                type="primary"
                :loading="exporting"
                @click="handleExport"
                size="large"
              >
                <el-icon><Download /></el-icon> 开始导出
              </el-button>
            </el-form-item>
          </el-form>
        </el-card>
      </el-col>

      <!-- Export history -->
      <el-col :span="14">
        <el-card>
          <template #header><span>导出历史</span></template>

          <el-table
            :data="exportHistory"
            stripe
            v-loading="loading"
            empty-text="暂无导出记录"
          >
            <el-table-column prop="id" label="导出ID" width="140" />
            <el-table-column prop="format" label="格式" width="80">
              <template #default="{ row }">
                <el-tag size="small" :type="row.format === 'json' ? 'primary' : row.format === 'csv' ? 'success' : 'warning'">
                  {{ row.format?.toUpperCase() }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="status" label="状态" width="100">
              <template #default="{ row }">
                <el-tag :type="(statusMap[row.status]?.type as any)" size="small">
                  {{ statusMap[row.status]?.label || row.status }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="total_count" label="数据量" width="90">
              <template #default="{ row }">
                {{ row.total_count || '-' }} 条
              </template>
            </el-table-column>
            <el-table-column prop="file_size" label="文件大小" width="100">
              <template #default="{ row }">{{ row.file_size || '-' }}</template>
            </el-table-column>
            <el-table-column prop="created_at" label="创建时间" width="170">
              <template #default="{ row }">{{ formatDate(row.created_at) }}</template>
            </el-table-column>
            <el-table-column label="操作" width="100" fixed="right">
              <template #default="{ row }">
                <el-button
                  type="primary"
                  link
                  size="small"
                  :disabled="row.status !== 'completed'"
                  @click="handleDownload(row.id)"
                >
                  下载
                </el-button>
              </template>
            </el-table-column>
          </el-table>
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>

<style scoped>
.export-page {
  max-width: 1200px;
  margin: 0 auto;
}

.page-title {
  font-size: 22px;
  color: #303133;
  margin-bottom: 20px;
}
</style>
