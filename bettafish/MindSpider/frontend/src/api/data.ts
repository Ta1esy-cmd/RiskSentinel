import client from './client'

export interface ContentItem {
  id: string | number
  platform: string
  title: string
  content: string
  content_table?: string
  nickname?: string
  liked_count?: number
  comments_count?: number
  share_count?: number
  add_ts?: string | number
  publish_ts?: string | number
  [key: string]: any
}

export interface ContentListResponse {
  success: boolean
  data: ContentItem[]
  total: number
}

export interface TaskOption {
  task_id: string
  topic: string
  label: string
}

export async function fetchTaskOptions() {
  const res = await client.get<{ success: boolean; tasks: TaskOption[] }>('/data/task-options')
  return res.data
}

export async function fetchContentList(params?: {
  platform?: string
  task_id?: string
  keyword?: string
  page?: number
  page_size?: number
}) {
  const res = await client.get<ContentListResponse>('/data', { params })
  return res.data
}

export async function fetchContentDetail(table: string, id: string | number) {
  const res = await client.get(`/data/${table}/${id}`)
  return res.data
}

export interface WordCloudWord {
  name: string
  value: number
}

export interface WordCloudResponse {
  success: boolean
  image?: string
  total_texts: number
}

export async function fetchWordCloud(params?: {
  scope?: string
  content_table?: string
  content_id?: number
  platform?: string
  keyword?: string
  top_n?: number
}) {
  const res = await client.get<WordCloudResponse>('/data/wordcloud', { params })
  return res.data
}
