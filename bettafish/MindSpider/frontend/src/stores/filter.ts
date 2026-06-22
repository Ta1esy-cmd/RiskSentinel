import { defineStore } from 'pinia'
import { ref } from 'vue'

export const useFilterStore = defineStore('filter', () => {
  const platforms = ref<string[]>([])
  const keyword = ref('')
  const dateRange = ref<[string, string] | null>(null)
  const taskId = ref('')
  const tags = ref<string[]>([])

  function setFilter(key: string, value: any) {
    switch (key) {
      case 'platforms': platforms.value = value; break
      case 'keyword': keyword.value = value; break
      case 'dateRange': dateRange.value = value; break
      case 'taskId': taskId.value = value; break
      case 'tags': tags.value = value; break
    }
  }

  function resetFilters() {
    platforms.value = []
    keyword.value = ''
    dateRange.value = null
    taskId.value = ''
    tags.value = []
  }

  return { platforms, keyword, dateRange, taskId, tags, setFilter, resetFilters }
})
