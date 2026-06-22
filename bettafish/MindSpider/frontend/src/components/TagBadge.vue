<script setup lang="ts">
defineProps<{
  tag: string
  category?: string
}>()

const categoryColors: Record<string, string> = {
  emotion: '#409eff',
  stance: '#e6a23c',
  rhetoric: '#f56c6c',
  interaction: '#67c23a',
  information: '#909399',
}
</script>

<template>
  <el-tag
    :type="(categoryColors[category || ''] ? undefined : 'info') as any"
    :color="category ? categoryColors[category] : undefined"
    :effect="category ? 'dark' : 'light'"
    size="small"
    style="border: none"
  >
    {{ tag }}
  </el-tag>
</template>
