import { defineStore } from 'pinia'
import { ref } from 'vue'
import { fetchMemoryStats, fetchMemoryVisualization, fetchDeleteMemory } from '@/features/memory/api'
import type { MemoryStats, MemoryPoint } from '@/features/memory/api'

export const useMemoryStore = defineStore('memory', () => {
  const stats = ref<MemoryStats | null>(null)
  const memories = ref<MemoryPoint[]>([])
  const isLoading = ref(false)

  async function loadStats() {
    isLoading.value = true
    try {
      stats.value = await fetchMemoryStats()
    } finally {
      isLoading.value = false
    }
  }

  async function loadVisualization(method: 'pca' | 'umap' | 'tsne' = 'pca') {
    isLoading.value = true
    try {
      const res = await fetchMemoryVisualization(method)
      memories.value = res?.points || []
    } finally {
      isLoading.value = false
    }
  }

  async function deleteMemory(memoryKey: string) {
    await fetchDeleteMemory(memoryKey)
    memories.value = memories.value.filter(m => m.memory_key !== memoryKey)
    if (stats.value) stats.value.total = Math.max(0, stats.value.total - 1)
  }

  function getTypeStats() {
    return stats.value?.types || {}
  }

  return { stats, memories, isLoading, loadStats, loadVisualization, deleteMemory, getTypeStats }
})
