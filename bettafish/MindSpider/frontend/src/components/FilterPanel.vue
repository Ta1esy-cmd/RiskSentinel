<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { useFilterStore } from '../stores/filter'
import { fetchTaskOptions, type TaskOption } from '../api/data'

const filterStore = useFilterStore()

const allPlatforms = [
  { value: 'bilibili', label: 'B站' },
  { value: 'douyin', label: '抖音' },
  { value: 'kuaishou', label: '快手' },
  { value: 'xiaohongshu', label: '小红书' },
  { value: 'weibo', label: '微博' },
  { value: 'tieba', label: '贴吧' },
  { value: 'zhihu', label: '知乎' },
]

const taskOptions = ref<TaskOption[]>([])

async function loadTaskOptions() {
  try {
    const data = await fetchTaskOptions()
    taskOptions.value = data.tasks || []
  } catch {
    taskOptions.value = []
  }
}

const emit = defineEmits<{
  search: []
}>()

function handleSearch() {
  emit('search')
}

onMounted(() => {
  loadTaskOptions()
})
</script>

<template>
  <el-card>
    <template #header><span>筛选条件</span></template>
    <el-form label-position="top" size="default">
      <el-form-item label="平台">
        <el-checkbox-group v-model="filterStore.platforms">
          <el-checkbox v-for="p in allPlatforms" :key="p.value" :value="p.value">
            {{ p.label }}
          </el-checkbox>
        </el-checkbox-group>
      </el-form-item>
      <el-form-item label="关键词">
        <el-input v-model="filterStore.keyword" placeholder="搜索关键词" clearable />
      </el-form-item>
      <el-form-item label="时间范围">
        <el-date-picker
          v-model="filterStore.dateRange"
          type="daterange"
          range-separator="至"
          start-placeholder="开始日期"
          end-placeholder="结束日期"
          value-format="YYYY-MM-DD"
          style="width: 100%"
        />
      </el-form-item>
      <el-form-item label="关联任务">
        <el-select v-model="filterStore.taskId" placeholder="选择任务" clearable filterable style="width: 100%">
          <el-option
            v-for="t in taskOptions"
            :key="t.task_id"
            :label="t.label"
            :value="t.task_id"
          />
        </el-select>
      </el-form-item>
      <el-form-item>
        <el-button type="primary" @click="handleSearch" style="width: 100%">
          <el-icon><Search /></el-icon> 搜索
        </el-button>
        <el-button @click="filterStore.resetFilters()" style="width: 100%; margin-top: 8px">
          重置
        </el-button>
      </el-form-item>
    </el-form>
  </el-card>
</template>
