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
 *
 * Phase 6 改造:
 *  - inject<any>('toast') → useToast()
 *  - 3 处 .field 块 → Input / Textarea 自带 label 槽
 *  - 1 处 .radio-group / .radio-option → RadioGroup(自适应 options)
 *  - 1 处 .kb-picker → 共享 KbPicker
 *  - 1 处 .warning 横幅 → Alert variant=warning
 *  - 自实现 .stepper 保留(项目级装饰)
 *  - 3 处 .btn { .btn--primary, .btn--ghost } → Button
 *  - catch (e: any) → catch (e: unknown) + getApiErrorMessage
 */
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useAgentsStore } from '@/features/agents/store'
import { fetchKnowledgeBases, type KnowledgeBaseItem } from '@/features/knowledge/api'
import { useWorkspaceStore } from '@/features/workspace/store'
import {
  Button, Input, Textarea, RadioGroup, KbPicker, Alert, Spinner,
} from '@/shared/components'
import type { RadioOption } from '@/shared/components'
import { useToast } from '@/shared/composables'
import { getApiErrorMessage } from '@/shared/utils/error'
import AgentKeyDialog from '@/features/agents/AgentKeyDialog.vue'
import type { AgentKeyCreateResponse, KnowledgeScope } from '@/features/agents/api'

const router = useRouter()
const toast = useToast()

const store = useAgentsStore()
const workspace = useWorkspaceStore()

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

const step1Valid = computed(() => form.value.name.trim().length >= 1)
const step2Valid = computed(() => {
  if (form.value.knowledge_scope === 'all') return true
  return form.value.allowed_kb_ids.length > 0
})

const SCOPE_OPTIONS: RadioOption[] = [
  {
    value: 'subset',
    label: '仅选择的知识库(推荐)',
    description: 'Agent 只能访问你勾选的知识库。',
  },
  {
    value: 'all',
    label: '当前及未来的全部知识库',
    description: 'Agent 将自动获得此工作空间中新创建的知识库权限。',
  },
]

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
  } catch (e: unknown) {
    if (createdAgentId) {
      // First call succeeded, second failed (P0 #3).
      toast.error('Key 签发失败,请到详情页重试')
      router.push({ path: `/agents/${createdAgentId}`, query: { failed_key: '1' } })
    } else {
      toast.error(getApiErrorMessage(e, '创建失败'))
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
      <Button
        variant="ghost"
        size="sm"
        @click="cancel"
      >
        ← 返回 Agent 列表
      </Button>
      <h1>连接新 Agent</h1>
    </header>

    <!-- Step indicator (project-level decoration; not a generic primitive) -->
    <ol class="stepper">
      <li :class="{ 'stepper__item--active': step === 1, 'stepper__item--done': step > 1 }">
        <span class="stepper__dot">1</span>
        <span class="stepper__label">身份</span>
      </li>
      <li
        class="stepper__line"
        :class="{ 'stepper__line--done': step > 1 }"
      />
      <li :class="{ 'stepper__item--active': step === 2, 'stepper__item--done': step > 2 }">
        <span class="stepper__dot">2</span>
        <span class="stepper__label">访问范围</span>
      </li>
      <li
        class="stepper__line"
        :class="{ 'stepper__line--done': step > 2 }"
      />
      <li :class="{ 'stepper__item--active': step === 3 }">
        <span class="stepper__dot">3</span>
        <span class="stepper__label">能力确认</span>
      </li>
    </ol>

    <!-- Step 1: 身份 -->
    <section
      v-if="step === 1"
      class="agent-create__step"
    >
      <h2>第 1 步 · Agent 身份</h2>
      <p class="agent-create__hint">
        给 Agent 起一个能让你想起它在哪里用的名字。
      </p>

      <label class="agent-create__field">
        <span class="agent-create__field-label">名称 *</span>
        <Input
          v-model="form.name"
          placeholder="例如:Codex Laptop"
          :maxlength="120"
        />
      </label>
      <label class="agent-create__field">
        <span class="agent-create__field-label">描述(选填)</span>
        <Textarea
          v-model="form.description"
          :rows="3"
          placeholder="这个 Agent 用在哪里、由谁使用"
          :maxlength="2000"
        />
      </label>
      <div class="agent-create__field">
        <span class="agent-create__field-label">工作空间</span>
        <div class="agent-create__readonly">
          {{ workspace.currentWorkspace?.name || '加载中…' }}
        </div>
      </div>

      <div class="agent-create__nav">
        <Button
          variant="ghost"
          @click="cancel"
        >
          取消
        </Button>
        <Button
          variant="primary"
          :disabled="!step1Valid"
          @click="step = 2"
        >
          下一步 →
        </Button>
      </div>
    </section>

    <!-- Step 2: 访问范围 -->
    <section
      v-else-if="step === 2"
      class="agent-create__step"
    >
      <h2>第 2 步 · 访问范围</h2>
      <p class="agent-create__hint">
        决定这个 Agent 能访问哪些知识库。
      </p>

      <RadioGroup
        v-model="form.knowledge_scope"
        :options="SCOPE_OPTIONS"
        orientation="stack"
      />

      <div
        v-if="form.knowledge_scope === 'subset'"
        class="agent-create__kb-section"
      >
        <KbPicker
          v-model="form.allowed_kb_ids"
          :kbs="knowledgeBases"
        />
      </div>

      <div class="agent-create__nav">
        <Button
          variant="ghost"
          @click="step = 1"
        >
          ← 上一步
        </Button>
        <Button
          variant="primary"
          :disabled="!step2Valid"
          @click="step = 3"
        >
          下一步 →
        </Button>
      </div>
    </section>

    <!-- Step 3: 能力确认 -->
    <section
      v-else
      class="agent-create__step"
    >
      <h2>第 3 步 · 能力确认</h2>
      <p class="agent-create__hint">
        该 Agent 将获得以下能力:
      </p>

      <div class="capabilities">
        <h3>知识库(只读)</h3>
        <ul>
          <li>✓ 搜索知识库</li>
          <li>✓ 查看知识库列表</li>
          <li>✓ 读取文档与文档片段</li>
        </ul>
        <h3>记忆(读写)</h3>
        <ul>
          <li>✓ 搜索和查看你的记忆</li>
          <li>✓ 写入你的记忆</li>
          <li>✓ 删除你的记忆</li>
        </ul>
      </div>

      <Alert variant="warning">
        该 Agent 与你绑定,可读写你的个人记忆。连接受信任的 Agent。
      </Alert>

      <div class="agent-create__nav">
        <Button
          variant="ghost"
          @click="step = 2"
        >
          ← 上一步
        </Button>
        <Button
          variant="primary"
          :disabled="isSubmitting"
          @click="submit"
        >
          <template v-if="isSubmitting">
            <Spinner size="sm" />
            创建中…
          </template>
          <template v-else>
            创建并签发 Key
          </template>
        </Button>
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
    display: flex;
    flex-direction: column;
    align-items: flex-start;
    gap: var(--space-sm);

    h1 {
      font-size: var(--text-2xl);
      margin: 0;
      font-family: var(--font-display);
      color: var(--color-text-heading);
    }
  }

  &__step {
    background: var(--color-bg-surface);
    border: 1px solid var(--color-border-default);
    border-radius: var(--radius-lg);
    padding: var(--space-xl);

    h2 {
      font-size: var(--text-xl);
      margin: 0 0 var(--space-sm);
      font-family: var(--font-display);
      color: var(--color-text-heading);
    }
  }

  &__hint {
    color: var(--color-text-tertiary);
    margin: 0 0 var(--space-lg);
  }

  &__field {
    display: block;
    margin-bottom: var(--space-md);
  }

  &__field-label {
    display: block;
    color: var(--color-text-secondary);
    font-size: var(--text-sm);
    font-weight: var(--font-medium);
    margin-bottom: var(--space-xs);
  }

  &__readonly {
    padding: 8px 12px;
    background: var(--color-bg-elevated);
    border: 1px solid var(--color-border-default);
    border-radius: var(--radius-sm);
    color: var(--color-text-tertiary);
    font-size: var(--text-sm);
  }

  &__kb-section {
    margin-top: var(--space-md);
    margin-bottom: var(--space-md);
  }

  &__nav {
    display: flex;
    justify-content: space-between;
    margin-top: var(--space-xl);
  }
}

/* Stepper — project-level decoration, kept in scoped style. */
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
    background: var(--color-bg-elevated);
    border: 1px solid var(--color-border-default);
    color: var(--color-text-tertiary);
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: var(--text-sm);
  }

  &__label {
    color: var(--color-text-secondary);
    font-size: var(--text-sm);
  }

  &__line {
    flex: 1;
    height: 1px;
    background: var(--color-border-default);
    margin: 0 var(--space-md);
    min-width: 40px;
  }

  &__item--active {
    .stepper__dot {
      background: var(--color-accent);
      border-color: var(--color-accent);
      color: var(--color-text-on-accent);
    }
    .stepper__label {
      color: var(--color-text-primary);
      font-weight: var(--font-semibold);
    }
  }

  &__item--done {
    .stepper__dot {
      background: var(--color-status-success-bg);
      border-color: var(--color-status-success-border);
      color: var(--color-status-success-fg);
    }
  }

  &__line--done {
    background: var(--color-status-success-border);
  }
}

.capabilities {
  margin-bottom: var(--space-lg);

  h3 {
    font-size: var(--text-base);
    color: var(--color-text-secondary);
    margin: var(--space-md) 0 var(--space-sm);
  }

  ul {
    list-style: none;
    padding: 0;
    margin: 0;

    li {
      padding: var(--space-xs) 0;
      color: var(--color-text-primary);
    }
  }
}
</style>
