<script setup lang="ts">
import { useRouter, useRoute } from 'vue-router'

const router = useRouter()
const route = useRoute()

const menuItems = [
  { path: '/', label: '仪表盘', icon: 'Monitor' },
  { path: '/tasks/create', label: '创建任务', icon: 'Plus' },
  { path: '/tasks/monitor', label: '任务监控', icon: 'View' },
  { path: '/data', label: '数据浏览', icon: 'Document' },
  { path: '/login', label: '登录管理', icon: 'User' },
  { path: '/export', label: '数据导出', icon: 'Download' },
]

function handleSelect(path: string) {
  router.push(path)
}
</script>

<template>
  <el-container class="app-container">
    <el-header class="app-header">
      <div class="header-left">
        <h1 class="app-title">MindSpider</h1>
        <span class="app-subtitle">社交媒体舆情监控系统</span>
      </div>
      <el-menu
        :default-active="route.path"
        mode="horizontal"
        class="header-menu"
        @select="handleSelect"
        background-color="#1d1e1f"
        text-color="#bfcbd9"
        active-text-color="#409eff"
      >
        <el-menu-item
          v-for="item in menuItems"
          :key="item.path"
          :index="item.path"
        >
          <el-icon><component :is="item.icon" /></el-icon>
          <span>{{ item.label }}</span>
        </el-menu-item>
      </el-menu>
    </el-header>
    <el-main class="app-main">
      <router-view />
    </el-main>
  </el-container>
</template>

<style>
* {
  margin: 0;
  padding: 0;
  box-sizing: border-box;
}

html, body, #app {
  height: 100%;
  font-family: 'Helvetica Neue', Helvetica, 'PingFang SC', 'Hiragino Sans GB',
    'Microsoft YaHei', SimSun, sans-serif;
}

.app-container {
  height: 100%;
}

.app-header {
  background-color: #1d1e1f;
  display: flex;
  align-items: center;
  padding: 0 20px;
  height: 60px !important;
}

.header-left {
  display: flex;
  align-items: baseline;
  margin-right: 30px;
  flex-shrink: 0;
}

.app-title {
  color: #409eff;
  font-size: 20px;
  font-weight: 700;
  letter-spacing: 1px;
}

.app-subtitle {
  color: #909399;
  font-size: 12px;
  margin-left: 10px;
}

.header-menu {
  flex: 1;
  border-bottom: none !important;
}

.app-main {
  background-color: #f0f2f5;
  padding: 20px;
  overflow-y: auto;
}
</style>
