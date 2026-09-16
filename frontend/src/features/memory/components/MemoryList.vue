<script setup lang="ts">
import { useDebounceFn } from '@vueuse/core'
import { computed } from 'vue'
import { useMemoryStore } from '@/features/memory/store'
import type { LifecycleFilter, MemoryDetail } from '@/features/memory/api'
import { Alert, Button, EmptyState, Input, Pagination, Tabs } from '@/shared/components'
import type { TabItem } from '@/shared/components'

const emit = defineEmits<{
  openDetail: [key: string]
}>()

const memoryStore = useMemoryStore()

const lifecycleTabs: TabItem[] = [
  { value: 'active', label: '当前' },
  { value: 'forgotten', label: '已遗忘' },
]

const lifecycle = computed<LifecycleFilter>(() => memoryStore.filters.lifecycle)

const reloadFromQuery = useDebounceFn((query: string) => {
  void memoryStore.setFilterAndLoad('query', query)
}, 250)

function updateQuery(value: string | number) {
  const query = String(value)
  memoryStore.setFilter('query', query)
  reloadFromQuery(query)
}

function updateLifecycle(value: string | number) {
  void memoryStore.setFilterAndLoad('lifecycle', value as LifecycleFilter)
}

function ttlDaysLeft(memory: MemoryDetail): number | null {
  if (memory.forget_policy?.kind !== 'ttl') return null
  return Math.round((new Date(memory.forget_policy.expires_at).getTime() - Date.now()) / 86_400_000)
}

function lifecycleLabel(memory: MemoryDetail): string | null {
  if (memory.lifecycle === 'forgotten') return '已遗忘'
  if (memory.is_pinned) return '已钉选'
  if (memory.forget_policy?.kind === 'ttl') {
    const days = ttlDaysLeft(memory)
    return days != null && days >= 0 ? `${days} 天后遗忘` : '即将遗忘'
  }
  if (memory.forget_policy?.kind === 'goal') return '目标记忆'
  return null
}
</script>

<template>
  <div class="memory-list">
    <Tabs
      :model-value="lifecycle"
      :items="lifecycleTabs"
      aria-label="记忆状态"
      @update:model-value="updateLifecycle"
    />

    <Input
      v-if="memoryStore.total > 0 || memoryStore.filters.query"
      :model-value="memoryStore.filters.query"
      type="search"
      inputmode="search"
      placeholder="搜索记忆"
      @update:model-value="updateQuery"
    />

    <div
      v-if="memoryStore.isLoadingList"
      class="memory-list__status"
    >
      加载中…
    </div>
    <Alert
      v-else-if="memoryStore.listError"
      variant="error"
      title="加载失败"
    >
      {{ memoryStore.listError }}
      <template #footer>
        <Button
          variant="secondary"
          size="sm"
          @click="memoryStore.loadList()"
        >
          重试
        </Button>
      </template>
    </Alert>
    <ul
      v-else-if="memoryStore.memories.length"
      class="memory-list__items"
    >
      <li
        v-for="memory in memoryStore.memories"
        :key="memory.key"
      >
        <button
          type="button"
          :class="['memory-list__item', { 'memory-list__item--forgotten': memory.lifecycle === 'forgotten' }]"
          @click="emit('openDetail', memory.key)"
        >
          <span class="memory-list__content">{{ memory.content }}</span>
          <span
            v-if="lifecycleLabel(memory)"
            class="memory-list__meta"
          >
            <span v-if="lifecycleLabel(memory)">{{ lifecycleLabel(memory) }}</span>
          </span>
        </button>
      </li>
    </ul>
    <EmptyState
      v-else
      :title="memoryStore.filters.lifecycle === 'forgotten' ? '没有已遗忘的记忆' : '暂无记忆'"
    />

    <Pagination
      v-if="memoryStore.total > memoryStore.pageSize"
      class="memory-list__pagination"
      :page="memoryStore.page"
      :total="memoryStore.total"
      :page-size="memoryStore.pageSize"
      @update:page="(page) => memoryStore.setPageAndLoad(page)"
    />
  </div>
</template>

<style scoped>
.memory-list { display: flex; flex-direction: column; gap: var(--space-md); }
.memory-list__items { margin: 0; padding: 0; display: grid; gap: 12px; list-style: none; }

.memory-list__item { width: 100%; display: flex; flex-direction: column; gap: 16px; padding: 20px; border: 1px solid var(--color-border-default); border-radius: var(--radius-md); color: var(--color-text-primary); background: var(--color-bg-surface); text-align: left; cursor: pointer; }
.memory-list__item:hover { background: var(--color-bg-elevated); border-color: var(--color-border-strong); }
.memory-list__meta > span { padding: 2px 7px; border-radius: var(--radius-xs); background: var(--color-bg-elevated); }
.memory-list__content { display: -webkit-box; overflow: hidden; -webkit-box-orient: vertical; -webkit-line-clamp: 2; line-height: var(--lh-base); }
.memory-list__meta { display: flex; align-items: center; gap: var(--space-md); color: var(--color-text-muted); font-size: var(--text-xs); }
.memory-list__meta time { margin-left: auto; }
.memory-list__item--forgotten .memory-list__content { color: var(--color-text-muted); text-decoration: line-through; }
.memory-list__status { padding: var(--space-3xl) var(--space-lg); color: var(--color-text-muted); text-align: center; }
.memory-list__pagination { align-self: flex-end; }
</style>
