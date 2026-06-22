import client from './client'

export interface Task {
  task_id: string
  topic: string
  agent_type: string
  platforms: string[]
  status: string
  progress: number
  keywords?: string[]
  error_message?: string
  created_at?: string
  started_at?: string
  completed_at?: string
}

export interface SubTask {
  platform: string
  status: string
  progress: number
  items_crawled: number
  comments_crawled: number
  error_message?: string
  started_at?: string
  completed_at?: string
}

export interface TaskListResponse {
  success: boolean
  total: number
  page: number
  page_size: number
  tasks: Task[]
}

export interface TaskDetailResponse {
  success: boolean
  task: Task
  subtasks: SubTask[]
}

export async function createTask(data: {
  topic: string
  agent_type: string
  platforms: string[]
  keywords?: string[]
  config?: Record<string, any>
}) {
  const res = await client.post('/tasks', data)
  return res.data
}

export async function fetchTasks(params?: {
  page?: number
  page_size?: number
  status?: string
}) {
  const res = await client.get<TaskListResponse>('/tasks', { params })
  return res.data
}

export async function fetchTaskDetail(taskId: string) {
  const res = await client.get<TaskDetailResponse>(`/tasks/${taskId}`)
  return res.data
}

export function createSSEConnection(taskId: string): EventSource {
  return new EventSource(`/api/v1/tasks/${taskId}/stream`)
}

export async function cancelTask(taskId: string) {
  const res = await client.post(`/tasks/${taskId}/cancel`)
  return res.data
}

export async function deleteTask(taskId: string) {
  const res = await client.delete(`/tasks/${taskId}`)
  return res.data
}

export async function confirmKeywords(taskId: string, keywords: string[]) {
  const res = await client.post(`/tasks/${taskId}/confirm-keywords`, { keywords })
  return res.data
}
