<script setup lang="ts">
import { ref, computed } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { createTask, fetchTaskDetail, confirmKeywords } from '../api/tasks'

const router = useRouter()

const form = ref({
  topic: '',
  agent_type: 'public_opinion',
  platforms: [] as string[],
  max_notes: 50,
})

const allPlatforms = [
  { value: 'bilibili', label: 'B站' },
  { value: 'douyin', label: '抖音' },
  { value: 'kuaishou', label: '快手' },
  { value: 'xiaohongshu', label: '小红书' },
  { value: 'weibo', label: '微博' },
  { value: 'tieba', label: '贴吧' },
  { value: 'zhihu', label: '知乎' },
]

const selectAll = computed({
  get: () => form.value.platforms.length === allPlatforms.length,
  set: (val: boolean) => {
    form.value.platforms = val ? allPlatforms.map((p) => p.value) : []
  },
})

const isIndeterminate = computed(
  () => form.value.platforms.length > 0 && form.value.platforms.length < allPlatforms.length,
)

const submitting = ref(false)
const showKeywordDialog = ref(false)
const pollingTaskId = ref('')
const generatedKeywords = ref<string[]>([])
const newKeyword = ref('')
const analysisLoading = ref(false)

const rules = {
  topic: [{ required: true, message: '请输入任务主题', trigger: 'blur' }],
  platforms: [{ required: true, message: '请选择至少一个平台', trigger: 'change', type: 'array' as const }],
}

const formRef = ref()

async function handleSubmit() {
  try {
    await formRef.value?.validate()
  } catch {
    return
  }

  submitting.value = true
  try {
    const res = await createTask({
      topic: form.value.topic,
      agent_type: form.value.agent_type,
      platforms: form.value.platforms,
      config: { max_notes: form.value.max_notes },
    })
    pollingTaskId.value = res.task_id
    analysisLoading.value = true
    showKeywordDialog.value = true
    pollForKeywords()
  } catch {
    ElMessage.error('任务创建失败，请检查后端服务是否正常运行')
    submitting.value = false
  }
}

async function pollForKeywords() {
  const taskId = pollingTaskId.value
  const MAX_ATTEMPTS = 90
  let attempts = 0
  const poll = async () => {
    if (++attempts > MAX_ATTEMPTS) {
      ElMessage.error('分析超时，请稍后在任务监控中查看状态')
      analysisLoading.value = false
      submitting.value = false
      showKeywordDialog.value = false
      router.push('/tasks/monitor')
      return
    }
    try {
      const data = await fetchTaskDetail(taskId)
      if (data.task.status === 'awaiting_keywords') {
        generatedKeywords.value = data.task.keywords || []
        analysisLoading.value = false
        submitting.value = false
        return
      }
      if (data.task.status === 'failed') {
        ElMessage.error('分析失败: ' + (data.task.error_message || '未知错误'))
        analysisLoading.value = false
        submitting.value = false
        showKeywordDialog.value = false
        return
      }
      setTimeout(poll, 2000)
    } catch {
      setTimeout(poll, 3000)
    }
  }
  setTimeout(poll, 2000)
}

function removeKeyword(index: number) {
  generatedKeywords.value.splice(index, 1)
}

function addKeyword() {
  const kw = newKeyword.value.trim()
  if (kw && !generatedKeywords.value.includes(kw)) {
    generatedKeywords.value.push(kw)
    newKeyword.value = ''
  }
}

async function confirmAndStart() {
  if (generatedKeywords.value.length === 0) {
    ElMessage.warning('请至少保留一个关键词')
    return
  }
  try {
    await confirmKeywords(pollingTaskId.value, generatedKeywords.value)
    ElMessage.success('任务已开始执行')
    showKeywordDialog.value = false
    router.push('/tasks/monitor')
  } catch {
    ElMessage.error('启动任务失败')
  }
}
</script>

<template>
  <div class="task-create">
    <h2 class="page-title">创建爬取任务</h2>

    <el-card>
      <el-form
        ref="formRef"
        :model="form"
        :rules="rules"
        label-width="120px"
        label-position="right"
        size="large"
      >
        <el-form-item label="任务主题" prop="topic">
          <el-input
            v-model="form.topic"
            placeholder="请输入要监测的主题，如：日自卫队舰艇进台湾海峡"
            maxlength="200"
            show-word-limit
          />
        </el-form-item>

        <el-form-item label="Agent类型" prop="agent_type">
          <el-radio-group v-model="form.agent_type">
            <el-radio value="public_opinion">舆情检测</el-radio>
            <el-radio value="rumor">谣言检测</el-radio>
            <el-radio value="cyberbullying">网暴检测</el-radio>
          </el-radio-group>
        </el-form-item>

        <el-form-item label="目标平台" prop="platforms">
          <div>
            <el-checkbox
              v-model="selectAll"
              :indeterminate="isIndeterminate"
              @change="(val: boolean) => (selectAll = val)"
            >
              全选
            </el-checkbox>
            <el-divider direction="vertical" />
            <el-checkbox-group v-model="form.platforms">
              <el-checkbox
                v-for="platform in allPlatforms"
                :key="platform.value"
                :value="platform.value"
              >
                {{ platform.label }}
              </el-checkbox>
            </el-checkbox-group>
          </div>
        </el-form-item>

        <el-form-item label="最大采集数">
          <el-slider v-model="form.max_notes" :min="10" :max="200" :step="10" show-stops />
          <span class="slider-value">{{ form.max_notes }} 条</span>
        </el-form-item>

        <el-form-item>
          <el-button type="primary" :loading="submitting" @click="handleSubmit">
            {{ submitting ? '正在分析...' : '开始分析' }}
          </el-button>
          <el-button @click="$router.back()">取消</el-button>
        </el-form-item>
      </el-form>
    </el-card>

    <el-dialog v-model="showKeywordDialog" title="关键词确认" width="600px" :close-on-click-modal="false">
      <div v-if="analysisLoading" style="text-align: center; padding: 30px;">
        <el-icon class="is-loading" :size="32"><Loading /></el-icon>
        <p style="margin-top: 12px; color: #909399;">AI 正在分析主题并生成搜索关键词...</p>
      </div>
      <div v-else>
        <p style="margin-bottom: 12px; color: #606266;">
          系统已根据主题分析生成以下关键词，您可以添加或删除后确认开始爬取：
        </p>
        <div class="keyword-tags">
          <el-tag
            v-for="(kw, index) in generatedKeywords"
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
      </div>
      <template #footer>
        <el-button @click="showKeywordDialog = false">取消任务</el-button>
        <el-button type="primary" :disabled="analysisLoading || generatedKeywords.length === 0" @click="confirmAndStart">
          确认开始爬取
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.task-create {
  max-width: 800px;
  margin: 0 auto;
}

.page-title {
  font-size: 22px;
  color: #303133;
  margin-bottom: 20px;
}

.slider-value {
  margin-left: 15px;
  color: #909399;
  font-size: 14px;
}

.keyword-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}
</style>
