<script setup lang="ts">
/**
 * AgentCreateView — 3-step wizard to create an Agent and issue a Key.
 *
 * Steps:
 *   1. 身份: name, description
 *   2. 访问范围: knowledge_scope = 'all' | 'subset' (with allowed_kb_ids[])
 *   3. 能力确认: static list of 8 tools + warning about memory access
 *
 * Submit: POST /agents → POST /agents/{id}/keys → open AgentKeyDialog.
 *
 * P0 #3 failure handling: if the second call fails after the first
 * succeeded, navigate to the detail page with ?failed_key=1 and a
 * prominent red banner.
 */
import { computed, inject, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useAgentsStore } from '@/features/agents/store'
import { fetchKnowledgeBases } from '@/features/knowledge/api'
import { useWorkspaceStore } from '@/features/workspace/store'
import AgentKeyDialog from '@/features/agents/AgentKeyDialog.vue'
import type { AgentKeyCreateResponse, KnowledgeScope } from '@/features/agents/api'

const router = useRouter()
const toastRef = inject<any>('toast')

const store = useAgentsStore()
const workspace = useWorkspaceStore()

// Knowledge base list (loaded directly via API to avoid Pinia typing quirks).
interface KnowledgeBaseItem {
  id: string
  workspace_id: string
  name: string
  description?: string
  status: string
  role: string
  created_at: string
}
const knowledgeBases = ref<KnowledgeBaseItem[]>([])

const step = ref<1 | 2 | 3>(1)
const isSubmitting = ref(false)

const form = ref({
  name: '',
  description: '',
  knowledge_scope: 'subset' as KnowledgeScope,
  allowed_kb_ids: [] as string[],
})

const keyDialogOpen = ref(false)
const issuedKey = ref<AgentKeyCreateResponse | null>(null)
const issuedAgentId = ref<string | null>(null)
const issuedAgentName = ref('')

onMounted(async () => {
  if (workspace.currentWorkspace) {
    knowledgeBases.value = await fetchKnowledgeBases(workspace.currentWorkspace.id)
  }
})

const kbOptions = computed(() => {
  // Filter out archived KBs (defensive).
  return knowledgeBases.value.filter((kb) => kb.status !== 'archived')
})

const step1Valid = computed(() => form.value.name.trim().length >= 1)
const step2Valid = computed(() => {
  if (form.value.knowledge_scope === 'all') return true
  return form.value.allowed_kb_ids.length > 0
})

function toggleKb(kbId: string) {
  const idx = form.value.allowed_kb_ids.indexOf(kbId)
  if (idx >= 0) form.value.allowed_kb_ids.splice(idx, 1)
  else form.value.allowed_kb_ids.push(kbId)
}

async function submit() {
  if (!workspace.currentWorkspace) return
  isSubmitting.value = true
  let createdAgentId: string | null = null
  try {
    // Step 1: create agent.
    const agent = await store.createAgent({
      name: form.value.name.trim(),
      description: form.value.description.trim() || null,
      workspace_id: workspace.currentWorkspace.id,
      knowledge_scope: form.value.knowledge_scope,
      ...(form.value.knowledge_scope === 'subset' ? {
        allowed_kb_ids: form.value.allowed_kb_ids,
      } : {}),
    })
    createdAgentId = agent.id

    // Step 2: issue first key.
    const keyName = `${form.value.name.trim()} initial key`
    const keyResp = await store.issueKey(agent.id, keyName)
    issuedKey.value = keyResp
    issuedAgentId.value = agent.id
    issuedAgentName.value = agent.name
    keyDialogOpen.value = true
  } catch (e: any) {
    if (createdAgentId) {
      // First call succeeded, second failed (P0 #3).
      toastRef?.value?.error('Key 签发失败，请到详情页重试')
      router.push({ path: `/agents/${createdAgentId}`, query: { failed_key: '1' } })
    } else {
      toastRef?.value?.error(e.detail || e.message || '创建失败')
    }
  } finally {
    isSubmitting.value = false
  }
}

function cancel() {
  router.push('/agents')
}

function onKeyDialogClose() {
  keyDialogOpen.value = false
  store.clearCurrentKey()
  // P0 #3: navigate to detail on success (no failed_key query); the dialog
  // closing is the success signal.
  if (issuedAgentId.value) {
    router.push(`/agents/${issuedAgentId.value}`)
  }
}
</script>

<template>
  <div class="agent-create">
    <header class="agent-create__header">
      <button class="agent-create__back" @click="cancel">← 返回 Agent 列表</button>
      <h1>连接新 Agent</h1>
    </header>

    <!-- Step indicator (P2 #5: inlined, 10 lines of template) -->
    <ol class="stepper">
      <li :class="{ 'stepper__item--active': step === 1, 'stepper__item--done': step > 1 }">
        <span class="stepper__dot">1</span>
        <span class="stepper__label">身份</span>
      </li>
      <li class="stepper__line" :class="{ 'stepper__line--done': step > 1 }"></li>
      <li :class="{ 'stepper__item--active': step === 2, 'stepper__item--done': step > 2 }">
        <span class="stepper__dot">2</span>
        <span class="stepper__label">访问范围</span>
      </li>
      <li class="stepper__line" :class="{ 'stepper__line--done': step > 2 }"></li>
      <li :class="{ 'stepper__item--active': step === 3 }">
        <span class="stepper__dot">3</span>
        <span class="stepper__label">能力确认</span>
      </li>
    </ol>

    <!-- Step 1: 身份 -->
    <section v-if="step === 1" class="agent-create__step">
      <h2>第 1 步 · Agent 身份</h2>
      <p class="agent-create__hint">给 Agent 起一个能让你想起它在哪里用的名字。</p>

      <label class="field">
        <span class="field__label">名称 *</span>
        <input
          v-model="form.name"
          class="field__input"
          placeholder="例如：Codex Laptop"
          maxlength="120"
        />
      </label>
      <label class="field">
        <span class="field__label">描述（选填）</span>
        <textarea
          v-model="form.description"
          class="field__input"
          rows="3"
          placeholder="这个 Agent 用在哪里、由谁使用"
          maxlength="2000"
        />
      </label>
      <div class="field">
        <span class="field__label">工作空间</span>
        <div class="field__readonly">{{ workspace.currentWorkspace?.name || '加载中…' }}</div>
      </div>

      <div class="agent-create__nav">
        <button class="btn btn--ghost" @click="cancel">取消</button>
        <button class="btn btn--primary" :disabled="!step1Valid" @click="step = 2">
          下一步 →
        </button>
      </div>
    </section>

    <!-- Step 2: 访问范围 -->
    <section v-else-if="step === 2" class="agent-create__step">
      <h2>第 2 步 · 访问范围</h2>
      <p class="agent-create__hint">决定这个 Agent 能访问哪些知识库。</p>

      <div class="radio-group">
        <label class="radio-option">
          <input type="radio" v-model="form.knowledge_scope" value="subset" />
          <div>
            <div class="radio-option__title">仅选择的知识库（推荐）</div>
            <div class="radio-option__desc">Agent 只能访问你勾选的知识库。</div>
          </div>
        </label>
        <label class="radio-option">
          <input type="radio" v-model="form.knowledge_scope" value="all" />
          <div>
            <div class="radio-option__title">当前及未来的全部知识库</div>
            <div class="radio-option__desc">
              Agent 将自动获得此工作空间中新创建的知识库权限。
            </div>
          </div>
        </label>
      </div>

      <div v-if="form.knowledge_scope === 'subset'" class="kb-picker">
        <div v-if="kbOptions.length === 0" class="kb-picker__empty">
          当前工作空间没有可选的知识库。请先创建一个知识库，或切回"全部"。
        </div>
        <label v-for="kb in kbOptions" :key="kb.id" class="kb-picker__item">
          <input
            type="checkbox"
            :checked="form.allowed_kb_ids.includes(kb.id)"
            @change="toggleKb(kb.id)"
          />
          <span>{{ kb.name }}</span>
        </label>
      </div>

      <div class="agent-create__nav">
        <button class="btn btn--ghost" @click="step = 1">← 上一步</button>
        <button class="btn btn--primary" :disabled="!step2Valid" @click="step = 3">
          下一步 →
        </button>
      </div>
    </section>

    <!-- Step 3: 能力确认 -->
    <section v-else class="agent-create__step">
      <h2>第 3 步 · 能力确认</h2>
      <p class="agent-create__hint">该 Agent 将获得以下能力：</p>

      <div class="capabilities">
        <h3>知识库（只读）</h3>
        <ul>
          <li>✓ 搜索知识库</li>
          <li>✓ 查看知识库列表</li>
          <li>✓ 读取文档与文档片段</li>
        </ul>
        <h3>记忆（读写）</h3>
        <ul>
          <li>✓ 搜索和查看你的记忆</li>
          <li>✓ 写入你的记忆</li>
          <li>✓ 删除你的记忆</li>
        </ul>
      </div>

      <div class="warning">
        ⚠️ 该 Agent 与你绑定，可读写你的个人记忆。连接受信任的 Agent。
      </div>

      <div class="agent-create__nav">
        <button class="btn btn--ghost" @click="step = 2">← 上一步</button>
        <button class="btn btn--primary" :disabled="isSubmitting" @click="submit">
          {{ isSubmitting ? '创建中…' : '创建并签发 Key' }}
        </button>
      </div>
    </section>

    <AgentKeyDialog
      v-if="keyDialogOpen && issuedKey"
      :open="keyDialogOpen"
      :agent-name="issuedAgentName"
      :plaintext="issuedKey.plaintext"
      :key-name="issuedKey.name"
      @close="onKeyDialogClose"
    />
  </div>
</template>

<style lang="scss" scoped>
.agent-create {
  max-width: 720px;
  margin: 0 auto;

  &__header {
    margin-bottom: var(--space-xl);

    h1 {
      font-size: var(--text-2xl);
    }
  }

  &__back {
    background: transparent;
    border: none;
    color: var(--sage-text-secondary);
    cursor: pointer;
    font-size: var(--text-sm);
    margin-bottom: var(--space-sm);
    padding: 0;

    &:hover { color: var(--sage-text-primary); }
  }

  &__step {
    background: var(--sage-surface);
    border: 1px solid var(--sage-surface-active);
    border-radius: var(--radius-lg);
    padding: var(--space-xl);
  }

  &__step h2 {
    font-size: var(--text-xl);
    margin-bottom: var(--space-sm);
  }

  &__hint {
    color: var(--sage-text-secondary);
    margin-bottom: var(--space-lg);
  }

  &__nav {
    display: flex;
    justify-content: space-between;
    margin-top: var(--space-xl);
  }
}

.stepper {
  display: flex;
  align-items: center;
  list-style: none;
  padding: 0;
  margin: 0 0 var(--space-xl);

  li {
    display: flex;
    align-items: center;
    gap: var(--space-sm);
  }

  &__dot {
    width: 28px;
    height: 28px;
    border-radius: 50%;
    background: var(--sage-surface);
    border: 1px solid var(--sage-surface-active);
    color: var(--sage-text-tertiary);
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: var(--text-sm);
  }

  &__label {
    color: var(--sage-text-secondary);
    font-size: var(--text-sm);
  }

  &__line {
    flex: 1;
    height: 1px;
    background: var(--sage-surface-active);
    margin: 0 var(--space-md);
    min-width: 40px;
  }

  &__item--active {
    .stepper__dot {
      background: var(--sage-accent);
      border-color: var(--sage-accent);
      color: white;
    }
    .stepper__label {
      color: var(--sage-text-primary);
      font-weight: 600;
    }
  }

  &__item--done {
    .stepper__dot {
      background: var(--sage-success);
      border-color: var(--sage-success);
      color: white;
    }
  }

  &__line--done {
    background: var(--sage-success);
  }
}

.field {
  display: block;
  margin-bottom: var(--space-md);

  &__label {
    display: block;
    color: var(--sage-text-secondary);
    font-size: var(--text-sm);
    margin-bottom: var(--space-xs);
  }

  &__input,
  &__readonly {
    width: 100%;
    padding: var(--space-sm) var(--space-md);
    background: var(--sage-bg);
    color: var(--sage-text-primary);
    border: 1px solid var(--sage-surface-active);
    border-radius: var(--radius-md);
    font-size: var(--text-base);
    font-family: inherit;

    &:focus {
      outline: none;
      border-color: var(--sage-accent);
    }
  }

  &__readonly {
    color: var(--sage-text-tertiary);
    background: transparent;
  }

  textarea.field__input {
    resize: vertical;
    min-height: 80px;
  }
}

.radio-group {
  margin-bottom: var(--space-lg);
}

.radio-option {
  display: flex;
  align-items: flex-start;
  gap: var(--space-md);
  padding: var(--space-md);
  border: 1px solid var(--sage-surface-active);
  border-radius: var(--radius-md);
  margin-bottom: var(--space-sm);
  cursor: pointer;

  &:has(input:checked) {
    border-color: var(--sage-accent);
    background: var(--sage-bg);
  }

  input[type="radio"] {
    margin-top: 2px;
  }

  &__title {
    font-weight: 600;
    margin-bottom: var(--space-xs);
  }

  &__desc {
    color: var(--sage-text-secondary);
    font-size: var(--text-sm);
  }
}

.kb-picker {
  display: flex;
  flex-direction: column;
  gap: var(--space-xs);
  padding: var(--space-md);
  background: var(--sage-bg);
  border: 1px solid var(--sage-surface-active);
  border-radius: var(--radius-md);
  margin-bottom: var(--space-lg);
  max-height: 240px;
  overflow-y: auto;

  &__item {
    display: flex;
    align-items: center;
    gap: var(--space-sm);
    padding: var(--space-xs) 0;
    cursor: pointer;
  }

  &__empty {
    color: var(--sage-text-tertiary);
    text-align: center;
    padding: var(--space-md);
  }
}

.capabilities {
  margin-bottom: var(--space-lg);

  h3 {
    font-size: var(--text-base);
    color: var(--sage-text-secondary);
    margin: var(--space-md) 0 var(--space-sm);
  }

  ul {
    list-style: none;
    padding: 0;
    margin: 0;

    li {
      padding: var(--space-xs) 0;
      color: var(--sage-text-primary);
    }
  }
}

.warning {
  background: rgba(245, 158, 11, 0.1);
  border-left: 3px solid var(--sage-warning);
  padding: var(--space-md);
  border-radius: 0 var(--radius-md) var(--radius-md) 0;
  color: var(--sage-warning);
  font-size: var(--text-sm);
  margin-bottom: var(--space-md);
}

.btn {
  padding: var(--space-sm) var(--space-xl);
  border: 1px solid var(--sage-surface-active);
  border-radius: var(--radius-md);
  font-size: var(--text-base);
  cursor: pointer;
  background: transparent;
  color: var(--sage-text-primary);

  &--primary {
    background: var(--sage-accent);
    color: white;
    border-color: var(--sage-accent);

    &:hover { background: var(--sage-accent-light); }
    &:disabled { opacity: 0.5; cursor: not-allowed; }
  }

  &--ghost {
    border-color: transparent;
    color: var(--sage-text-secondary);

    &:hover { color: var(--sage-text-primary); }
  }
}
</style>
