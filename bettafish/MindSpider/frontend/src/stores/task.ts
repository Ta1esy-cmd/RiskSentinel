import { defineStore } from 'pinia'
import { ref } from 'vue'
import {
  fetchTasks,
  fetchTaskDetail,
  createTask as apiCreateTask,
  cancelTask as apiCancelTask,
  deleteTask as apiDeleteTask,
  createSSEConnection,
  type Task,
  type SubTask,
} from '../api/tasks'

export const useTaskStore = defineStore('task', () => {
  const tasks = ref<Task[]>([])
  const total = ref(0)
  const currentPage = ref(1)
  const pageSize = ref(20)
  const statusFilter = ref('')
  const loading = ref(false)
  const activeSSE = ref<EventSource | null>(null)
  const activeTaskDetail = ref<{ task: Task; subtasks: SubTask[] } | null>(null)

  async function loadTasks() {
    loading.value = true
    try {
      const params: Record<string, any> = {
        page: currentPage.value,
        page_size: pageSize.value,
      }
      if (statusFilter.value) params.status = statusFilter.value
      const data = await fetchTasks(params)
      tasks.value = data.tasks || []
      total.value = data.total || 0
    } catch {
      // Backend unavailable
    } finally {
      loading.value = false
    }
  }

  async function loadTaskDetail(taskId: string) {
    try {
      const data = await fetchTaskDetail(taskId)
      activeTaskDetail.value = { task: data.task, subtasks: data.subtasks }
    } catch {
      // Backend unavailable
    }
  }

  async function createTask(params: {
    topic: string
    agent_type: string
    platforms: string[]
    keywords?: string[]
    config?: Record<string, any>
  }) {
    return await apiCreateTask(params)
  }

  async function cancelTask(taskId: string) {
    return await apiCancelTask(taskId)
  }

  async function deleteTask(taskId: string) {
    return await apiDeleteTask(taskId)
  }

  function connectSSE(taskId: string) {
    disconnectSSE()
    activeSSE.value = createSSEConnection(taskId)
    return activeSSE.value
  }

  function disconnectSSE() {
    if (activeSSE.value) {
      activeSSE.value.close()
      activeSSE.value = null
    }
  }

  return {
    tasks, total, currentPage, pageSize, statusFilter, loading,
    activeTaskDetail, activeSSE,
    loadTasks, loadTaskDetail, createTask, cancelTask, deleteTask,
    connectSSE, disconnectSSE,
  }
})
