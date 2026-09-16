<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowLeft } from 'lucide-vue-next'
import { useAgentsStore } from './store'
import { useToast } from '@/shared/composables'
import { getApiErrorMessage } from '@/shared/utils/error'

const router = useRouter()
const agents = useAgentsStore()
const toast = useToast()
const name = ref('')
const description = ref('')

async function submit() {
  if (!name.value.trim()) return
  try {
    const agent = await agents.createAgent({
      name: name.value.trim(),
      description: description.value.trim() || null,
    })
    await router.replace(`/agents/${agent.id}`)
  } catch (error: unknown) {
    toast.error(getApiErrorMessage(error, '创建失败'))
  }
}
</script>

<template>
  <div class="agent-create">
    <button
      type="button"
      class="agent-create__back"
      @click="router.push('/agents')"
    >
      <ArrowLeft
        :size="17"
        aria-hidden="true"
      />返回
    </button>
    <header>
      <h1>创建 Agent</h1>
    </header>
    <form @submit.prevent="submit">
      <label>名称<input
        v-model="name"
        required
        maxlength="120"
        placeholder="例如：Codex Laptop"
      ></label>
      <details class="disclosure">
        <summary>添加描述（可选）</summary>
        <label>描述<textarea
          v-model="description"
          rows="4"
          maxlength="2000"
          placeholder="这个 Agent 用来做什么？"
        /></label>
      </details>
      <div class="agent-create__actions">
        <button
          type="button"
          @click="router.push('/agents')"
        >
          取消
        </button><button
          type="submit"
          class="primary"
          :disabled="agents.isMutating || !name.trim()"
        >
          创建 Agent
        </button>
      </div>
    </form>
  </div>
</template>

<style scoped>
.agent-create { width: min(calc(100% - var(--page-inline-offset)), 640px); margin: 0 auto; padding: var(--space-xl) 0; }
.agent-create__back { display: inline-flex; align-items: center; gap: var(--space-xs); padding: 0; border: 0; color: var(--color-text-secondary); background: transparent; cursor: pointer; }
.agent-create > header { margin: var(--space-lg) 0; }
.agent-create h1 { margin: 0; font-size: var(--text-2xl); }
.agent-create form { display: flex; flex-direction: column; gap: var(--space-md); padding: var(--space-lg); border: 1px solid var(--color-border-subtle); border-radius: var(--radius-md); }
.agent-create label { display: flex; flex-direction: column; gap: var(--space-xs); color: var(--color-text-secondary); font-size: var(--text-sm); }
.agent-create input, .agent-create textarea { padding: 10px 12px; border: 1px solid var(--color-border-default); border-radius: var(--radius-sm); color: var(--color-text-primary); background: var(--color-bg-app); resize: vertical; }
.agent-create__actions { display: flex; justify-content: flex-end; gap: var(--space-sm); }
.agent-create__actions button { min-height: 34px; padding: 0 12px; border: 1px solid var(--color-border-default); border-radius: var(--radius-sm); color: var(--color-text-primary); background: var(--color-bg-app); cursor: pointer; }
.agent-create__actions .primary { border-color: var(--color-text-primary); color: var(--color-text-inverse); background: var(--color-text-primary); }
.agent-create__actions button:disabled { opacity: var(--opacity-disabled); }
</style>
