<script setup lang="ts">
defineProps<{
  platform: string
  size?: 'small' | 'default' | 'large'
}>()

const platformMap: Record<string, { label: string; color: string }> = {
  bilibili: { label: 'B站', color: '#00a1d6' },
  douyin: { label: '抖音', color: '#161823' },
  kuaishou: { label: '快手', color: '#ff4906' },
  xiaohongshu: { label: '小红书', color: '#fe2c55' },
  weibo: { label: '微博', color: '#e6162d' },
  tieba: { label: '贴吧', color: '#4879bd' },
  zhihu: { label: '知乎', color: '#0066ff' },
}

function getInfo(p: string) {
  return platformMap[p] || { label: p, color: '#909399' }
}
</script>

<template>
  <el-tag
    :color="getInfo(platform).color"
    effect="dark"
    :size="size || 'small'"
    style="border: none"
  >
    {{ getInfo(platform).label }}
  </el-tag>
</template>
