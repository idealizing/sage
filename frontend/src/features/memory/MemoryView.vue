<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { Plus } from 'lucide-vue-next'
import { useMemoryStore } from './store'
import MemoryList from './components/MemoryList.vue'
import MemoryDetailDrawer from './components/MemoryDetailDrawer.vue'
import { useToast } from '@/shared/composables'
import { getApiErrorMessage } from '@/shared/utils/error'

const memory = useMemoryStore()
const toast = useToast()
const creating = ref(false)
const drawerKey = ref<string | null>(null)
const content = ref('')

async function create() {
  if (!content.value.trim()) return
  try {
    await memory.createMemory({
      content: content.value.trim(),
      type: 'fact',
      confidence: 0.8,
    })
    content.value = ''
    creating.value = false
    toast.success('记忆已创建')
  } catch (error: unknown) {
    toast.error(getApiErrorMessage(error, '创建失败'))
  }
}

function cancelCreate() {
  creating.value = false
  content.value = ''
}

onMounted(() => void memory.loadList())
</script>

<template>
  <div class="memory-page">
    <header>
      <div>
        <h1>记忆</h1>
      </div>
      <button
        v-if="!creating"
        type="button"
        class="memory-page__new"
        @click="creating = true"
      >
        <Plus
          :size="16"
          aria-hidden="true"
        />新建
      </button>
    </header>

    <form
      v-if="creating"
      class="memory-page__create"
      @submit.prevent="create"
    >
      <textarea
        v-model="content"
        rows="3"
        required
        aria-label="记忆内容"
        placeholder="写下需要记住的内容"
      />
      <div class="memory-page__create-actions">
        <button
          type="button"
          @click="cancelCreate"
        >
          取消
        </button>
        <button
          type="submit"
          class="primary"
          :disabled="!content.trim()"
        >
          保存
        </button>
      </div>
    </form>

    <MemoryList @open-detail="drawerKey = $event" />
    <MemoryDetailDrawer
      :open="Boolean(drawerKey)"
      :memory-key="drawerKey"
      @close="drawerKey = null"
    />
  </div>
</template>

<style scoped>
.memory-page { width: min(calc(100% - var(--page-inline-offset)), var(--page-detail-width)); margin: 0 auto; padding: 40px 0 var(--space-3xl); }
.memory-page > header { display: flex; align-items: center; justify-content: space-between; gap: var(--space-lg); margin-bottom: var(--space-lg); }
.memory-page h1 { margin: 0; color: var(--color-text-heading); font-size: clamp(22px, 2.4vw, 28px); font-weight: 500; letter-spacing: var(--tracking-heading); }
.memory-page button { min-height: 34px; padding: 0 10px; border: 1px solid var(--color-border-default); border-radius: var(--radius-sm); color: var(--color-text-primary); background: var(--color-bg-app); cursor: pointer; }
.memory-page button.memory-page__new { display: inline-flex; align-items: center; gap: var(--space-xs); padding: 0 14px; min-height: 38px; border-color: var(--color-accent); color: var(--color-accent-fg); background: var(--color-accent); font-size: 14px; white-space: nowrap; }
.memory-page__create { margin-bottom: var(--space-lg); padding-bottom: var(--space-lg); border-bottom: 1px solid var(--color-border-subtle); }
.memory-page__create textarea { width: 100%; min-height: 84px; padding: 10px 12px; border: 1px solid var(--color-border-default); border-radius: var(--radius-sm); color: var(--color-text-primary); background: var(--color-bg-app); resize: vertical; }
.memory-page__create-actions { display: flex; justify-content: flex-end; gap: var(--space-sm); margin-top: var(--space-sm); }
.memory-page__create-actions .primary { border-color: var(--color-accent); color: var(--color-accent-fg); background: var(--color-accent); }
.memory-page__create-actions button:disabled { opacity: var(--opacity-disabled); cursor: not-allowed; }
@media (max-width: 767px) { .memory-page > header { align-items: flex-start; flex-direction: column; } }
</style>
