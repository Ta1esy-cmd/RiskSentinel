<script setup lang="ts">
import { ref, onMounted, onUnmounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  fetchPlatformStatuses,
  importCookie as apiImportCookie,
  verifyCookie,
  clearLogin as apiClearLogin,
  startLogin,
  getLoginStatus,
  sendSms,
  verifySms,
  cancelLogin,
  type PlatformStatus,
} from '../api/auth'

interface LocalPlatformStatus {
  platform: string
  logged_in: boolean
  expired: boolean
  last_verified: string | null
  username: string | null
}

const platforms = ref<LocalPlatformStatus[]>([])
const loading = ref(false)
const cookieDialogVisible = ref(false)
const currentPlatform = ref('')
const cookieInput = ref('')

// Login dialog state
const loginDialogVisible = ref(false)
const loginPlatform = ref('')
const loginMethod = ref<'qrcode' | 'sms'>('qrcode')
const loginStatus = ref('none')  // none | launching | qr_ready | sms_form_ready | sms_sent | logged_in | failed
const loginQrCode = ref('')
const loginError = ref('')
const loginPollTimer = ref<ReturnType<typeof setInterval> | null>(null)
const smsPhone = ref('')
const smsCode = ref('')

// Platforms that support SMS login
const SMS_PLATFORMS = ['douyin', 'xiaohongshu']

const platformInfo: Record<string, { label: string; color: string; icon: string }> = {
  bilibili: { label: 'B站', color: '#00a1d6', icon: 'VideoPlay' },
  douyin: { label: '抖音', color: '#161823', icon: 'VideoCamera' },
  kuaishou: { label: '快手', color: '#ff4906', icon: 'Film' },
  xiaohongshu: { label: '小红书', color: '#fe2c55', icon: 'Notebook' },
  weibo: { label: '微博', color: '#e6162d', icon: 'ChatLineSquare' },
  tieba: { label: '贴吧', color: '#4879bd', icon: 'ChatDotSquare' },
  zhihu: { label: '知乎', color: '#0066ff', icon: 'Reading' },
}

const defaultPlatforms: LocalPlatformStatus[] = Object.keys(platformInfo).map((key) => ({
  platform: key,
  logged_in: false,
  expired: false,
  last_verified: null,
  username: null,
}))

function getStatusBadge(platform: LocalPlatformStatus) {
  if (platform.logged_in && !platform.expired) return { label: '已登录', type: 'success' }
  if (platform.expired) return { label: '已过期', type: 'warning' }
  return { label: '未登录', type: 'info' }
}

async function fetchPlatforms() {
  loading.value = true
  try {
    const data = await fetchPlatformStatuses()
    platforms.value = (data.platforms || []).map((p: PlatformStatus) => ({
      platform: p.platform,
      logged_in: p.status === 'active',
      expired: p.status === 'expired',
      last_verified: p.last_verified_at,
      username: null,
    }))
    for (const key of Object.keys(platformInfo)) {
      if (!platforms.value.find((p) => p.platform === key)) {
        platforms.value.push({
          platform: key,
          logged_in: false,
          expired: false,
          last_verified: null,
          username: null,
        })
      }
    }
  } catch {
    platforms.value = [...defaultPlatforms]
  } finally {
    loading.value = false
  }
}

// Cookie import
function openCookieDialog(platform: string) {
  currentPlatform.value = platform
  cookieInput.value = ''
  cookieDialogVisible.value = true
}

async function importCookie() {
  if (!cookieInput.value.trim()) {
    ElMessage.warning('请输入Cookie内容')
    return
  }
  try {
    await apiImportCookie(currentPlatform.value, cookieInput.value, 'manual')
    ElMessage.success('Cookie导入成功')
    cookieDialogVisible.value = false
    await fetchPlatforms()
  } catch {
    ElMessage.error('Cookie导入失败')
  }
}

// Verify / Clear
async function verifyPlatform(platform: string) {
  try {
    await verifyCookie(platform)
    ElMessage.success('验证成功')
    await fetchPlatforms()
  } catch {
    ElMessage.error('验证失败')
  }
}

async function clearLoginInfo(platform: string) {
  try {
    await ElMessageBox.confirm('确定要清除该平台的登录信息吗？', '确认', {
      confirmButtonText: '确定',
      cancelButtonText: '取消',
      type: 'warning',
    })
    await apiClearLogin(platform)
    ElMessage.success('登录信息已清除')
    await fetchPlatforms()
  } catch {
    // cancelled or error
  }
}

// Login dialog
function openLoginDialog(platform: string) {
  loginPlatform.value = platform
  loginMethod.value = 'qrcode'
  loginStatus.value = 'none'
  loginQrCode.value = ''
  loginError.value = ''
  smsPhone.value = ''
  smsCode.value = ''
  loginDialogVisible.value = true
  startLoginFlow('qrcode')
}

async function startLoginFlow(method: 'qrcode' | 'sms') {
  stopPolling()
  loginMethod.value = method
  loginStatus.value = 'none'
  loginQrCode.value = ''
  loginError.value = ''

  try {
    await startLogin(loginPlatform.value, method)
    loginStatus.value = 'launching'
    startPolling()
  } catch (e: any) {
    loginStatus.value = 'failed'
    loginError.value = e?.response?.data?.error || '启动登录失败'
  }
}

function startPolling() {
  stopPolling()
  loginPollTimer.value = setInterval(async () => {
    try {
      const data = await getLoginStatus(loginPlatform.value)
      loginStatus.value = data.status

      if (data.qr_code && !loginQrCode.value) {
        loginQrCode.value = data.qr_code
      }

      if (data.status === 'logged_in') {
        stopPolling()
        ElMessage.success('登录成功！')
        await fetchPlatforms()
        setTimeout(() => {
          loginDialogVisible.value = false
        }, 1500)
      }

      if (data.status === 'failed') {
        stopPolling()
        loginError.value = data.error || '登录失败'
      }
    } catch {
      // polling error, continue
    }
  }, 2000)
}

function stopPolling() {
  if (loginPollTimer.value) {
    clearInterval(loginPollTimer.value)
    loginPollTimer.value = null
  }
}

async function handleSendSms() {
  if (!smsPhone.value.trim()) {
    ElMessage.warning('请输入手机号')
    return
  }
  try {
    await sendSms(loginPlatform.value, smsPhone.value)
    ElMessage.info('验证码发送请求已提交')
    // Polling will detect sms_sent status from the worker
    startPolling()
  } catch {
    ElMessage.error('发送验证码失败')
  }
}

async function handleVerifySms() {
  if (!smsCode.value.trim()) {
    ElMessage.warning('请输入验证码')
    return
  }
  try {
    await verifySms(loginPlatform.value, smsCode.value)
    ElMessage.info('验证码已提交，等待确认...')
    // Polling is already running
  } catch {
    ElMessage.error('验证码验证失败')
  }
}

async function refreshQrCode() {
  await startLoginFlow('qrcode')
}

async function handleLoginDialogClose() {
  stopPolling()
  if (loginStatus.value === 'launching' || loginStatus.value === 'qr_ready' ||
      loginStatus.value === 'sms_form_ready' || loginStatus.value === 'sms_sent') {
    try {
      await cancelLogin(loginPlatform.value)
    } catch {
      // ignore
    }
  }
}

function formatDate(dateStr: string | null) {
  if (!dateStr) return '从未验证'
  return new Date(dateStr).toLocaleString('zh-CN')
}

onMounted(() => {
  fetchPlatforms()
})

onUnmounted(() => {
  stopPolling()
})
</script>

<template>
  <div class="login-manager">
    <h2 class="page-title">登录管理</h2>

    <el-row :gutter="20" v-loading="loading">
      <el-col
        v-for="p in platforms"
        :key="p.platform"
        :xs="24"
        :sm="12"
        :md="8"
        :lg="6"
        class="platform-col"
      >
        <el-card shadow="hover" class="platform-card">
          <div class="platform-header">
            <div class="platform-name">
              <el-icon :size="24" :color="platformInfo[p.platform]?.color">
                <component :is="platformInfo[p.platform]?.icon || 'Monitor'" />
              </el-icon>
              <span>{{ platformInfo[p.platform]?.label || p.platform }}</span>
            </div>
            <el-tag
              :type="(getStatusBadge(p).type as any)"
              size="small"
            >
              {{ getStatusBadge(p).label }}
            </el-tag>
          </div>

          <div class="platform-info">
            <div class="info-row">
              <span class="info-label">用户名：</span>
              <span class="info-value">{{ p.username || '未登录' }}</span>
            </div>
            <div class="info-row">
              <span class="info-label">上次验证：</span>
              <span class="info-value">{{ formatDate(p.last_verified) }}</span>
            </div>
          </div>

          <div class="platform-actions">
            <el-button size="small" type="primary" @click="openLoginDialog(p.platform)">
              <el-icon><Connection /></el-icon> 登录
            </el-button>
            <el-button size="small" @click="openCookieDialog(p.platform)">
              <el-icon><Key /></el-icon> 导入
            </el-button>
            <el-button size="small" @click="verifyPlatform(p.platform)">
              <el-icon><CircleCheck /></el-icon> 验证
            </el-button>
            <el-button
              size="small"
              type="danger"
              @click="clearLoginInfo(p.platform)"
              :disabled="!p.logged_in"
            >
              <el-icon><Delete /></el-icon> 清除
            </el-button>
          </div>
        </el-card>
      </el-col>
    </el-row>

    <!-- Cookie import dialog -->
    <el-dialog
      v-model="cookieDialogVisible"
      :title="`导入Cookie - ${platformInfo[currentPlatform]?.label || currentPlatform}`"
      width="500px"
    >
      <el-input
        v-model="cookieInput"
        type="textarea"
        :rows="8"
        placeholder="请粘贴Cookie内容"
      />
      <template #footer>
        <el-button @click="cookieDialogVisible = false">取消</el-button>
        <el-button type="primary" @click="importCookie">确认导入</el-button>
      </template>
    </el-dialog>

    <!-- Login dialog -->
    <el-dialog
      v-model="loginDialogVisible"
      :title="`登录 - ${platformInfo[loginPlatform]?.label || loginPlatform}`"
      width="480px"
      destroy-on-close
      @close="handleLoginDialogClose"
    >
      <el-tabs v-model="loginMethod" @tab-change="(m: any) => startLoginFlow(m)">
        <!-- QR Code Tab -->
        <el-tab-pane label="QR码登录" name="qrcode">
          <div class="qr-section">
            <div v-if="loginStatus === 'launching'" class="qr-loading">
              <el-icon class="is-loading" :size="32"><Loading /></el-icon>
              <p>正在启动浏览器...</p>
            </div>
            <div v-else-if="loginQrCode" class="qr-display">
              <img :src="loginQrCode" alt="QR Code" class="qr-image" />
              <p class="qr-hint">请使用{{ platformInfo[loginPlatform]?.label }}APP扫描二维码登录</p>
            </div>
            <div v-else-if="loginStatus === 'failed'" class="qr-error">
              <el-icon :size="32" color="#f56c6c"><CircleCloseFilled /></el-icon>
              <p>{{ loginError || '登录失败' }}</p>
              <el-button type="primary" size="small" @click="refreshQrCode">重试</el-button>
            </div>
            <div v-else class="qr-loading">
              <p>准备中...</p>
            </div>
          </div>
        </el-tab-pane>

        <!-- SMS Tab (only for douyin + xiaohongshu) -->
        <el-tab-pane
          v-if="SMS_PLATFORMS.includes(loginPlatform)"
          label="手机验证码"
          name="sms"
          :disabled="!SMS_PLATFORMS.includes(loginPlatform)"
        >
          <div class="sms-section">
            <el-form label-width="80px">
              <el-form-item label="手机号">
                <el-input
                  v-model="smsPhone"
                  placeholder="请输入手机号"
                  :disabled="loginStatus === 'sms_sent' || loginStatus === 'logged_in'"
                />
              </el-form-item>
              <el-form-item>
                <el-button
                  type="primary"
                  @click="handleSendSms"
                  :loading="loginStatus === 'launching' || loginStatus === 'sms_form_ready'"
                  :disabled="loginStatus === 'sms_sent' || loginStatus === 'logged_in'"
                >
                  发送验证码
                </el-button>
              </el-form-item>
              <el-form-item v-if="loginStatus === 'sms_sent' || loginStatus === 'logged_in'" label="验证码">
                <el-input
                  v-model="smsCode"
                  placeholder="请输入验证码"
                  :disabled="loginStatus === 'logged_in'"
                />
              </el-form-item>
              <el-form-item v-if="loginStatus === 'sms_sent'">
                <el-button type="primary" @click="handleVerifySms">确认登录</el-button>
              </el-form-item>
            </el-form>
          </div>
        </el-tab-pane>
      </el-tabs>

      <!-- Status bar -->
      <div class="login-status-bar">
        <template v-if="loginStatus === 'logged_in'">
          <el-tag type="success">登录成功</el-tag>
        </template>
        <template v-else-if="loginStatus === 'failed'">
          <el-tag type="danger">{{ loginError || '登录失败' }}</el-tag>
        </template>
        <template v-else-if="loginStatus === 'qr_ready'">
          <el-tag type="warning">等待扫码...</el-tag>
          <el-button size="small" link @click="refreshQrCode">刷新二维码</el-button>
        </template>
        <template v-else-if="loginStatus === 'sms_sent'">
          <el-tag type="warning">等待输入验证码...</el-tag>
        </template>
      </div>
    </el-dialog>
  </div>
</template>

<style scoped>
.login-manager {
  max-width: 1200px;
  margin: 0 auto;
}

.page-title {
  font-size: 22px;
  color: #303133;
  margin-bottom: 20px;
}

.platform-col {
  margin-bottom: 20px;
}

.platform-card :deep(.el-card__body) {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.platform-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.platform-name {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 16px;
  font-weight: 600;
  color: #303133;
}

.platform-info {
  background: #f5f7fa;
  border-radius: 6px;
  padding: 10px;
}

.info-row {
  display: flex;
  justify-content: space-between;
  font-size: 13px;
  line-height: 1.8;
}

.info-label {
  color: #909399;
}

.info-value {
  color: #606266;
}

.platform-actions {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

/* QR Code section */
.qr-section {
  display: flex;
  flex-direction: column;
  align-items: center;
  min-height: 280px;
  justify-content: center;
}

.qr-loading {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 12px;
  color: #909399;
}

.qr-display {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 12px;
}

.qr-image {
  width: 240px;
  height: 240px;
  border: 2px solid #e4e7ed;
  border-radius: 8px;
  object-fit: contain;
}

.qr-hint {
  font-size: 14px;
  color: #606266;
  text-align: center;
}

.qr-error {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 12px;
  color: #f56c6c;
}

/* SMS section */
.sms-section {
  min-height: 200px;
}

/* Login status bar */
.login-status-bar {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-top: 16px;
  padding-top: 12px;
  border-top: 1px solid #ebeef5;
}
</style>
