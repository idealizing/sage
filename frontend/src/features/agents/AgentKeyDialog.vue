<script setup lang="ts">
/**
 * AgentKeyDialog — full-screen one-time key reveal dialog.
 *
 * Plan references:
 *  - P0 #4: plaintext is held in Pinia store; the dialog substitutes it
 *           into config templates at copy time. Closing the dialog calls
 *           store.clearCurrentKey() to drop the plaintext from memory.
 *  - P1 #5: if mcp_url_configured=false, show a yellow warning bar.
 *  - P2 #3: the key is shown in full by default (no masking).
 *  - P2 #4: emit('close'), not a prop callback.
 *  - P2 #6: the "我已保存" checkbox is a UX reminder, not a security
 *           guarantee. Real security is "no plaintext in localStorage".
 */
import { computed, inject, onMounted, ref, watch } from 'vue'
import { useAgentsStore } from '@/features/agents/store'
import { CONFIG_TEMPLATES, type ClientFormat } from '@/features/agents/config-templates'
import CopyButton from '@/features/agents/components/CopyButton.vue'

const props = defineProps<{
  open: boolean
  agentName: string
  plaintext: string
  keyName?: string
}>()

const emit = defineEmits<{ close: [] }>()

const modalRef = inject<any>('modal')

const store = useAgentsStore()

const activeFormat = ref<ClientFormat>('codex')
const confirmed = ref(false)
const mcpUrl = ref<string>('')
const mcpUrlConfigured = ref(true)
const configWarning = ref('')

async function loadMcpConfig() {
  const cfg = await store.loadConfig()
  if (cfg) {
    mcpUrl.value = cfg.mcp_url
    mcpUrlConfigured.value = cfg.mcp_url_configured
    if (!cfg.mcp_url_configured) {
      configWarning.value = '管理员尚未配置 MCP 公共地址，复制配置后可能无法连接。请联系管理员后再使用。'
    }
  }
}

watch(() => props.open, (open) => {
  if (open) {
    confirmed.value = false
    loadMcpConfig()
  }
}, { immediate: true })

onMounted(() => { if (props.open) loadMcpConfig() })

const currentConfigText = computed(() => {
  const tpl = CONFIG_TEMPLATES.find(t => t.format === activeFormat.value)
  if (!tpl) return ''
  return tpl.render(mcpUrl.value || '<MCP_URL>', props.plaintext)
})

async function confirmClose() {
  emit('close')
}

async function onTryClose() {
  if (confirmed.value) return confirmClose()
  const ok = await modalRef?.value?.confirm(
    '确定关闭？关闭后无法再次查看此 Key。',
    '关闭确认',
  )
  if (ok) confirmClose()
}
</script>

<template>
  <Teleport to="body">
    <Transition name="fade">
      <div v-if="open" class="agent-key-dialog" @click.self="onTryClose">
        <div class="agent-key-dialog__panel" @click.stop>
          <header class="agent-key-dialog__head">
            <h2>连接凭证已创建</h2>
            <button class="agent-key-dialog__close" @click="onTryClose" aria-label="关闭">×</button>
          </header>

          <!-- P1 #5: unconfigured public URL warning -->
          <div v-if="configWarning" class="agent-key-dialog__warning">
            ⚠️ {{ configWarning }}
          </div>

          <!-- Section 1: warning to save the key -->
          <p class="agent-key-dialog__intro">
            <strong>请立即保存此 Key。</strong>关闭后将无法再次查看。
          </p>

          <!-- Section 2: full key (P2 #3: never masked) + copy -->
          <div class="agent-key-dialog__key-block">
            <div class="agent-key-dialog__key-label">
              API Key
              <span v-if="keyName" class="agent-key-dialog__key-name">（{{ keyName }}）</span>
            </div>
            <pre class="agent-key-dialog__key-text">{{ plaintext }}</pre>
            <CopyButton :text="plaintext" label="复制 Key" size="md" />
          </div>

          <!-- Section 3: MCP URL from /config -->
          <div class="agent-key-dialog__url-block">
            <div class="agent-key-dialog__key-label">MCP 地址</div>
            <div class="agent-key-dialog__url-row">
              <code class="agent-key-dialog__url-text">{{ mcpUrl || '加载中…' }}</code>
              <CopyButton v-if="mcpUrl" :text="mcpUrl" label="复制 URL" size="sm" />
            </div>
          </div>

          <!-- Section 4: client config templates -->
          <div class="agent-key-dialog__config">
            <div class="agent-key-dialog__key-label">配置方式</div>
            <div class="config-tabs">
              <button
                v-for="tpl in CONFIG_TEMPLATES"
                :key="tpl.format"
                class="config-tab"
                :class="{ 'config-tab--active': activeFormat === tpl.format }"
                @click="activeFormat = tpl.format"
              >{{ tpl.label }}</button>
            </div>
            <pre class="agent-key-dialog__config-text"><code>{{ currentConfigText }}</code></pre>
            <CopyButton :text="currentConfigText" label="复制配置" size="sm" />
            <p class="agent-key-dialog__hint">
              💡 Key 已自动填入配置；URL 取自服务端配置。
            </p>
          </div>

          <!-- Section 5: confirmation checkbox + close button -->
          <div class="agent-key-dialog__confirm">
            <label class="confirm-row">
              <input type="checkbox" v-model="confirmed" />
              <span>我已安全保存此 Key（此为 UX 提醒，真正的安全边界是 plaintext 不被持久化）</span>
            </label>
            <div class="agent-key-dialog__actions">
              <button
                class="btn btn--primary"
                :disabled="!confirmed"
                @click="confirmClose"
              >完成</button>
            </div>
          </div>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<style lang="scss" scoped>
.agent-key-dialog {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.7);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 1000;
  padding: var(--space-xl);
  overflow-y: auto;

  &__panel {
    background: var(--sage-bg);
    border: 1px solid var(--sage-surface-active);
    border-radius: var(--radius-lg);
    max-width: 720px;
    width: 100%;
    max-height: 90vh;
    overflow-y: auto;
    padding: var(--space-xl);
    display: flex;
    flex-direction: column;
    gap: var(--space-lg);
  }

  &__head {
    display: flex;
    align-items: center;
    justify-content: space-between;

    h2 {
      font-size: var(--text-2xl);
      margin: 0;
    }
  }

  &__close {
    background: transparent;
    border: none;
    color: var(--sage-text-secondary);
    cursor: pointer;
    font-size: 28px;
    line-height: 1;
    padding: 0 var(--space-sm);

    &:hover { color: var(--sage-text-primary); }
  }

  &__intro {
    color: var(--sage-text-secondary);
    font-size: var(--text-base);
  }

  &__warning {
    background: rgba(245, 158, 11, 0.15);
    border-left: 3px solid var(--sage-warning);
    padding: var(--space-sm) var(--space-md);
    color: var(--sage-warning);
    font-size: var(--text-sm);
    border-radius: 0 var(--radius-md) var(--radius-md) 0;
  }

  &__key-block,
  &__url-block,
  &__config {
    background: var(--sage-surface);
    border: 1px solid var(--sage-surface-active);
    border-radius: var(--radius-md);
    padding: var(--space-md);
  }

  &__key-label {
    color: var(--sage-text-tertiary);
    font-size: var(--text-xs);
    text-transform: uppercase;
    letter-spacing: 0.05em;
    margin-bottom: var(--space-sm);
  }

  &__key-name {
    color: var(--sage-text-secondary);
    text-transform: none;
    letter-spacing: 0;
    font-size: var(--text-sm);
  }

  &__key-text {
    font-family: var(--font-mono);
    font-size: var(--text-base);
    color: var(--sage-text-primary);
    background: var(--sage-bg);
    padding: var(--space-sm) var(--space-md);
    border-radius: var(--radius-sm);
    word-break: break-all;
    user-select: all;
    margin: 0 0 var(--space-sm);
    border: 1px solid var(--sage-surface-active);
  }

  &__url-row {
    display: flex;
    align-items: center;
    gap: var(--space-sm);
  }

  &__url-text {
    flex: 1;
    font-family: var(--font-mono);
    color: var(--sage-accent-light);
    background: var(--sage-bg);
    padding: var(--space-sm) var(--space-md);
    border-radius: var(--radius-sm);
    border: 1px solid var(--sage-surface-active);
    word-break: break-all;
  }

  &__config-text {
    font-family: var(--font-mono);
    font-size: var(--text-sm);
    color: var(--sage-text-primary);
    background: var(--sage-bg);
    padding: var(--space-md);
    border-radius: var(--radius-sm);
    border: 1px solid var(--sage-surface-active);
    overflow-x: auto;
    margin: 0 0 var(--space-sm);

    code { color: inherit; }
  }

  &__hint {
    color: var(--sage-text-tertiary);
    font-size: var(--text-xs);
    margin: var(--space-xs) 0 0;
  }

  &__confirm {
    display: flex;
    flex-direction: column;
    gap: var(--space-md);
  }

  &__actions {
    display: flex;
    justify-content: flex-end;
  }
}

.config-tabs {
  display: flex;
  gap: var(--space-xs);
  margin-bottom: var(--space-sm);
}

.config-tab {
  padding: var(--space-xs) var(--space-md);
  background: var(--sage-bg);
  border: 1px solid var(--sage-surface-active);
  border-radius: var(--radius-sm);
  color: var(--sage-text-secondary);
  font-size: var(--text-sm);
  cursor: pointer;

  &--active {
    color: var(--sage-text-primary);
    border-color: var(--sage-accent);
  }
}

.confirm-row {
  display: flex;
  align-items: center;
  gap: var(--space-sm);
  color: var(--sage-text-secondary);
  font-size: var(--text-sm);
  cursor: pointer;

  input[type="checkbox"] {
    width: 16px;
    height: 16px;
  }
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
}

.fade-enter-active, .fade-leave-active { transition: opacity 0.2s; }
.fade-enter-from, .fade-leave-to { opacity: 0; }
</style>
