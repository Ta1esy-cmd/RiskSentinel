<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { useFilterStore } from '../stores/filter'
import { fetchContentList, fetchContentDetail, fetchWordCloud, type ContentItem } from '../api/data'
import FilterPanel from '../components/FilterPanel.vue'
import PlatformIcon from '../components/PlatformIcon.vue'

const route = useRoute()
const filterStore = useFilterStore()

if (route.query.task_id) {
  filterStore.taskId = route.query.task_id as string
}

const contentList = ref<ContentItem[]>([])
const loading = ref(false)
const currentPage = ref(1)
const pageSize = ref(12)
const total = ref(0)

// Detail dialog state
const detailVisible = ref(false)
const detailLoading = ref(false)
const detailContent = ref<any>(null)
const detailComments = ref<any[]>([])

// Word cloud dialog state
const wcVisible = ref(false)
const wcLoading = ref(false)
const wcTitle = ref('')
const wcImageSrc = ref('')

async function fetchContent() {
  loading.value = true
  try {
    const params: Record<string, any> = {
      page: currentPage.value,
      page_size: pageSize.value,
    }
    if (filterStore.platforms.length > 0) {
      params.platform = filterStore.platforms.join(',')
    }
    if (filterStore.keyword) {
      params.keyword = filterStore.keyword
    }
    if (filterStore.taskId) {
      params.task_id = filterStore.taskId
    }
    const data = await fetchContentList(params)
    contentList.value = data.data || []
    total.value = data.total || 0
  } catch {
    contentList.value = []
    total.value = 0
  } finally {
    loading.value = false
  }
}

function handleSearch() {
  currentPage.value = 1
  fetchContent()
}

function handlePageChange() {
  fetchContent()
}

async function openDetail(item: ContentItem) {
  detailVisible.value = true
  detailLoading.value = true
  detailContent.value = null
  detailComments.value = []
  try {
    const table = item.content_table || ''
    const id = item.id
    if (!table) return
    const data = await fetchContentDetail(table, id)
    if (data.success) {
      detailContent.value = data.content
      detailComments.value = data.comments || []
    }
  } catch {
    // ignore
  } finally {
    detailLoading.value = false
  }
}

function formatDate(dateStr: string | number) {
  if (!dateStr) return ''
  let ts: number
  if (typeof dateStr === 'number') {
    ts = dateStr > 1e12 ? dateStr : dateStr * 1000
  } else {
    ts = new Date(dateStr).getTime()
  }
  if (isNaN(ts)) return ''
  return new Date(ts).toLocaleString('zh-CN')
}

function truncate(text: string, max: number) {
  if (!text) return ''
  return text.length > max ? text.slice(0, max) + '...' : text
}

// Word cloud
async function showWordCloud(scope: 'all' | 'comments' | 'content', item?: Partial<ContentItem> & { content_table?: string }) {
  wcVisible.value = true
  wcLoading.value = true
  wcImageSrc.value = ''
  if (scope === 'comments' && item) {
    wcTitle.value = `评论词云 - ${truncate(item.title || '', 20)}`
  } else if (scope === 'comments') {
    wcTitle.value = '全部评论词云'
  } else if (scope === 'content') {
    wcTitle.value = '帖子内容词云'
  } else {
    wcTitle.value = '全部数据词云'
  }

  try {
    const params: Record<string, any> = { scope, top_n: 300 }
    if (filterStore.platforms.length > 0) {
      params.platform = filterStore.platforms.join(',')
    }
    if (filterStore.keyword) {
      params.keyword = filterStore.keyword
    }
    if (item?.content_table && item?.id) {
      params.content_table = item.content_table
      params.content_id = item.id
    }
    const data = await fetchWordCloud(params)
    if (data.success && data.image) {
      wcImageSrc.value = `data:image/png;base64,${data.image}`
    }
  } catch {
    // ignore
  } finally {
    wcLoading.value = false
  }
}

onMounted(() => {
  fetchContent()
})
</script>

<template>
  <div class="data-browser">
    <div class="page-header">
      <h2 class="page-title">数据浏览</h2>
      <el-button type="primary" plain @click="showWordCloud('all')">
        <el-icon><DataAnalysis /></el-icon> 生成词云
      </el-button>
    </div>

    <el-container>
      <!-- Filter sidebar -->
      <el-aside width="260px" class="filter-aside">
        <FilterPanel @search="handleSearch" />
      </el-aside>

      <!-- Content area -->
      <el-main class="content-main">
        <div v-loading="loading" class="content-list">
          <el-empty v-if="contentList.length === 0 && !loading" description="暂无数据" />

          <el-row :gutter="16">
            <el-col
              v-for="item in contentList"
              :key="`${item.content_table}-${item.id}`"
              :span="12"
              class="content-col"
            >
              <el-card shadow="hover" class="content-card" @click="openDetail(item)">
                <div class="card-header-row">
                  <PlatformIcon :platform="item.platform" />
                  <span class="card-date">{{ formatDate(item.publish_ts || item.add_ts || '') }}</span>
                </div>
                <h4 class="card-title">{{ item.title }}</h4>
                <p class="card-summary">{{ truncate(item.content || item.desc || '', 100) }}</p>
                <div class="card-footer">
                  <span class="card-author">{{ item.nickname || '' }}</span>
                  <div class="card-stats">
                    <span><el-icon><Star /></el-icon> {{ item.liked_count || 0 }}</span>
                    <span><el-icon><ChatDotRound /></el-icon> {{ item.comments_count || 0 }}</span>
                    <span><el-icon><Share /></el-icon> {{ item.share_count || 0 }}</span>
                  </div>
                </div>
              </el-card>
            </el-col>
          </el-row>
        </div>

        <div class="pagination-wrapper">
          <el-pagination
            v-model:current-page="currentPage"
            v-model:page-size="pageSize"
            :total="total"
            :page-sizes="[12, 24, 48]"
            layout="total, sizes, prev, pager, next"
            @current-change="handlePageChange"
            @size-change="handlePageChange"
          />
        </div>
      </el-main>
    </el-container>

    <!-- Detail dialog -->
    <el-dialog
      v-model="detailVisible"
      :title="detailContent?.title || '详情'"
      width="700px"
      top="5vh"
      destroy-on-close
    >
      <div v-loading="detailLoading">
        <template v-if="detailContent">
          <div class="detail-meta">
            <PlatformIcon :platform="detailContent.platform" />
            <span class="detail-author">{{ detailContent.nickname || '' }}</span>
            <span class="detail-date">{{ formatDate(detailContent.publish_ts || detailContent.add_ts || '') }}</span>
            <div class="detail-stats-inline">
              <span><el-icon><Star /></el-icon> {{ detailContent.liked_count || 0 }}</span>
              <span><el-icon><ChatDotRound /></el-icon> {{ detailComments.length }}</span>
              <span><el-icon><Share /></el-icon> {{ detailContent.share_count || 0 }}</span>
            </div>
          </div>

          <div class="detail-content">
            <p v-if="detailContent.title && detailContent.content !== detailContent.title">
              <strong>{{ detailContent.title }}</strong>
            </p>
            <p>{{ detailContent.content || detailContent.desc || '无内容' }}</p>
          </div>

          <el-divider>
            <span class="comment-divider">评论 ({{ detailComments.length }})</span>
          </el-divider>

          <div class="detail-actions">
            <el-button size="small" type="primary" plain @click.stop="showWordCloud('comments', { content_table: detailContent.content_table || '', id: detailContent.id, title: detailContent.title })">
              <el-icon><DataAnalysis /></el-icon> 评论词云
            </el-button>
          </div>

          <div class="comments-list">
            <el-empty v-if="detailComments.length === 0" description="暂无评论" />
            <div v-for="comment in detailComments" :key="comment.id || comment.comment_id" class="comment-item">
              <div class="comment-header">
                <span class="comment-nickname">{{ comment.nickname || comment.user_nickname || '匿名' }}</span>
                <span class="comment-date">{{ formatDate(comment.create_time || comment.add_ts || '') }}</span>
              </div>
              <p class="comment-text">{{ comment.content }}</p>
              <div class="comment-meta">
                <span v-if="comment.like_count"><el-icon><Star /></el-icon> {{ comment.like_count }}</span>
                <span v-if="comment.ip_location">IP: {{ comment.ip_location }}</span>
              </div>
            </div>
          </div>
        </template>
      </div>
    </el-dialog>

    <!-- Word cloud dialog -->
    <el-dialog
      v-model="wcVisible"
      :title="wcTitle"
      width="800px"
      top="5vh"
      destroy-on-close
    >
      <div v-loading="wcLoading" class="wc-container">
        <img v-if="wcImageSrc" :src="wcImageSrc" class="wc-image" alt="词云图" />
        <el-empty v-else-if="!wcLoading" description="无法生成词云" />
      </div>
    </el-dialog>
  </div>
</template>

<style scoped>
.data-browser {
  max-width: 1400px;
  margin: 0 auto;
}

.data-browser :deep(.el-container) {
  align-items: flex-start;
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
  margin: 0;
}

.filter-aside {
  margin-right: 20px;
  position: sticky;
  top: 20px;
  align-self: flex-start;
  max-height: calc(100vh - 40px);
  overflow-y: auto;
}

.content-main {
  padding: 0;
  overflow: visible;
}

.content-list {
  min-height: 400px;
}

.content-col {
  margin-bottom: 16px;
}

.content-card {
  height: 100%;
  cursor: pointer;
  transition: transform 0.2s;
}

.content-card:hover {
  transform: translateY(-2px);
}

.card-header-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 8px;
}

.card-date {
  font-size: 12px;
  color: #909399;
}

.card-title {
  font-size: 15px;
  color: #303133;
  margin-bottom: 8px;
  line-height: 1.4;
}

.card-summary {
  font-size: 13px;
  color: #606266;
  line-height: 1.6;
  margin-bottom: 12px;
}

.card-footer {
  display: flex;
  justify-content: space-between;
  align-items: center;
  border-top: 1px solid #ebeef5;
  padding-top: 10px;
}

.card-author {
  font-size: 12px;
  color: #909399;
}

.card-stats {
  display: flex;
  gap: 15px;
  font-size: 12px;
  color: #909399;
}

.card-stats span {
  display: flex;
  align-items: center;
  gap: 3px;
}

.pagination-wrapper {
  display: flex;
  justify-content: flex-end;
  margin-top: 20px;
}

/* Detail dialog */
.detail-meta {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 16px;
  flex-wrap: wrap;
}

.detail-author {
  font-size: 14px;
  color: #606266;
}

.detail-date {
  font-size: 12px;
  color: #909399;
}

.detail-stats-inline {
  display: flex;
  gap: 14px;
  font-size: 13px;
  color: #909399;
  margin-left: auto;
}

.detail-stats-inline span {
  display: flex;
  align-items: center;
  gap: 3px;
}

.detail-content {
  background: #f5f7fa;
  border-radius: 8px;
  padding: 16px;
  font-size: 14px;
  line-height: 1.8;
  color: #303133;
  white-space: pre-wrap;
  max-height: 300px;
  overflow-y: auto;
}

.comment-divider {
  font-size: 14px;
  color: #909399;
}

.detail-actions {
  margin-bottom: 12px;
}

.comments-list {
  max-height: 400px;
  overflow-y: auto;
}

.comment-item {
  padding: 12px 0;
  border-bottom: 1px solid #f0f0f0;
}

.comment-item:last-child {
  border-bottom: none;
}

.comment-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 6px;
}

.comment-nickname {
  font-size: 13px;
  font-weight: 500;
  color: #409eff;
}

.comment-date {
  font-size: 12px;
  color: #c0c4cc;
}

.comment-text {
  font-size: 14px;
  color: #303133;
  line-height: 1.6;
  margin: 0 0 4px;
}

.comment-meta {
  display: flex;
  gap: 12px;
  font-size: 12px;
  color: #c0c4cc;
}

.comment-meta span {
  display: flex;
  align-items: center;
  gap: 3px;
}

/* Word cloud */
.wc-container {
  min-height: 400px;
  display: flex;
  justify-content: center;
  align-items: center;
  background: white;
  border-radius: 8px;
}

.wc-image {
  max-width: 100%;
  height: auto;
  border-radius: 8px;
}
</style>
