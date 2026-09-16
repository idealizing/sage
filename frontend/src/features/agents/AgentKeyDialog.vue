<script setup lang="ts">
/** One-time key reveal; plaintext is never persisted outside memory. */
import { computed, ref, watch } from 'vue'
import { X } from 'lucide-vue-next'
import { useAgentsStore } from '@/features/agents/store'
import { CONFIG_TEMPLATES, type ClientFormat } from '@/features/agents/config-templates'
import CopyButton from '@/features/agents/components/CopyButton.vue'
import {
  Button, Alert, Tabs,
} from '@/shared/components'
import type { TabItem } from '@/shared/components'
import { useBodyScrollLock, useEscape, useFocusTrap, useModal } from '@/shared/composables'

const props = defineProps<{
  open: boolean
  plaintext: string
  keyName?: string
}>()

const emit = defineEmits<{ close: [] }>()

const modal = useModal()
const store = useAgentsStore()
const panelRef = ref<HTMLElement | null>(null)
const isActive = computed(() => props.open)
const titleId = 'agent-key-dialog-title'

useFocusTrap(panelRef, isActive)
useEscape(isActive, () => void onTryClose())
useBodyScrollLock(isActive)

const activeFormat = ref<ClientFormat>('codex')
const confirmed = ref(false)
const mcpUrl = ref<string>('')
const configWarning = ref('')

async function loadMcpConfig() {
  try {
    const cfg = await store.loadConfig()
    if (cfg) {
      mcpUrl.value = cfg.mcp_url
      if (!cfg.mcp_url_configured) {
        configWarning.value = 'MCP 地址尚未配置。'
      }
    }
  } catch (error: unknown) {
    console.warn('Failed to load MCP client configuration.', error)
    configWarning.value = 'MCP 地址读取失败。'
  }
}

watch(() => props.open, (open) => {
  if (open) {
    confirmed.value = false
    void loadMcpConfig()
  }
}, { immediate: true })

const configTabs: TabItem[] = CONFIG_TEMPLATES.map(t => ({
  value: t.format,
  label: t.label,
}))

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
  const ok = await modal.confirm(
    '关闭后无法再次查看此 Key。',
    '关闭确认',
  )
  if (ok) confirmClose()
}
</script>

<template>
  <Teleport to="body">
    <Transition name="fade">
      <div
        v-if="open"
        class="agent-key-dialog"
        @click.self="onTryClose"
      >
        <div
          ref="panelRef"
          class="agent-key-dialog__panel"
          role="dialog"
          aria-modal="true"
          :aria-labelledby="titleId"
          tabindex="-1"
          @click.stop
        >
          <header class="agent-key-dialog__head">
            <h2 :id="titleId">
              API Key 已创建
            </h2>
            <button
              type="button"
              class="agent-key-dialog__close"
              aria-label="关闭"
              @click="onTryClose"
            >
              <X
                :size="16"
                aria-hidden="true"
              />
            </button>
          </header>

          <Alert
            v-if="configWarning"
            variant="warning"
          >
            {{ configWarning }}
          </Alert>

          <p class="agent-key-dialog__intro">
            此 Key 仅显示一次，请立即保存。
          </p>

          <div class="agent-key-dialog__key-block">
            <div class="agent-key-dialog__key-label">
              API Key
              <span
                v-if="keyName"
                class="agent-key-dialog__key-name"
              >({{ keyName }})</span>
            </div>
            <pre class="agent-key-dialog__key-text">{{ plaintext }}</pre>
            <CopyButton
              :text="plaintext"
              label="复制 Key"
              size="md"
            />
          </div>

          <div class="agent-key-dialog__url-block">
            <div class="agent-key-dialog__key-label">
              MCP 地址
            </div>
            <div class="agent-key-dialog__url-row">
              <code class="agent-key-dialog__url-text">{{ mcpUrl || '加载中…' }}</code>
              <CopyButton
                v-if="mcpUrl"
                :text="mcpUrl"
                label="复制 URL"
                size="sm"
              />
            </div>
          </div>

          <div class="agent-key-dialog__config">
            <div class="agent-key-dialog__key-label">
              客户端配置
            </div>
            <Tabs
              v-model="activeFormat"
              :items="configTabs"
              aria-label="配置方式"
            />
            <pre class="agent-key-dialog__config-text"><code>{{ currentConfigText }}</code></pre>
            <CopyButton
              :text="currentConfigText"
              label="复制配置"
              size="sm"
            />
          </div>

          <div class="agent-key-dialog__confirm">
            <label class="agent-key-dialog__checkbox">
              <input
                v-model="confirmed"
                type="checkbox"
              >
              <span>我已保存此 Key</span>
            </label>
            <div class="agent-key-dialog__actions">
              <Button
                variant="primary"
                :disabled="!confirmed"
                @click="confirmClose"
              >
                完成
              </Button>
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
  background: var(--color-overlay-scrim);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: var(--z-modal);
  padding: var(--space-xl);
  overflow-y: auto;

  &__panel {
    background: var(--color-bg-elevated);
    border: 1px solid var(--color-border-default);
    border-radius: var(--radius-lg);
    box-shadow: var(--shadow-md);
    max-width: 640px;
    width: 100%;
    max-height: 90vh;
    overflow-y: auto;
    padding: var(--space-lg);
    display: flex;
    flex-direction: column;
    gap: var(--space-md);
  }

  &__head {
    display: flex;
    align-items: center;
    justify-content: space-between;

    h2 {
      font-size: var(--text-xl);
      margin: 0;
      font-family: var(--font-display);
      color: var(--color-text-heading);
    }
  }

  &__close {
    width: 32px;
    height: 32px;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    border: 0;
    border-radius: var(--radius-xs);
    color: var(--color-text-secondary);
    background: transparent;
    cursor: pointer;

    &:hover { background: var(--color-bg-hover); }
  }

  &__intro {
    color: var(--color-text-secondary);
    font-size: var(--text-sm);
    margin: 0;
  }

  &__key-block,
  &__url-block,
  &__config {
    background: var(--color-bg-surface);
    border: 1px solid var(--color-border-default);
    border-radius: var(--radius-md);
    padding: var(--space-md);
    display: flex;
    flex-direction: column;
    gap: var(--space-sm);
  }

  &__key-label {
    color: var(--color-text-tertiary);
    font-size: var(--text-xs);
    text-transform: uppercase;
    letter-spacing: 0.05em;
    margin-bottom: var(--space-xs);
  }

  &__key-name {
    color: var(--color-text-secondary);
    text-transform: none;
    letter-spacing: 0;
    font-size: var(--text-sm);
  }

  &__key-text {
    font-family: var(--font-mono);
    font-size: var(--text-base);
    color: var(--color-text-primary);
    background: var(--color-bg-elevated);
    padding: var(--space-sm) var(--space-md);
    border-radius: var(--radius-sm);
    word-break: break-all;
    user-select: all;
    margin: 0;
    border: 1px solid var(--color-border-default);
  }

  &__url-row {
    display: flex;
    align-items: center;
    gap: var(--space-sm);
  }

  &__url-text {
    flex: 1;
    font-family: var(--font-mono);
    color: var(--color-accent);
    background: var(--color-bg-elevated);
    padding: var(--space-sm) var(--space-md);
    border-radius: var(--radius-sm);
    border: 1px solid var(--color-border-default);
    word-break: break-all;
  }

  &__config-text {
    font-family: var(--font-mono);
    font-size: var(--text-sm);
    color: var(--color-text-primary);
    background: var(--color-bg-elevated);
    padding: var(--space-md);
    border-radius: var(--radius-sm);
    border: 1px solid var(--color-border-default);
    overflow-x: auto;
    margin: 0;

    code {
      color: inherit;
    }
  }

  &__confirm {
    display: flex;
    flex-direction: column;
    gap: var(--space-md);
  }

  &__checkbox {
    display: flex;
    align-items: center;
    gap: var(--space-sm);
    width: fit-content;
    color: var(--color-text-secondary);
    font-size: var(--text-sm);
    cursor: pointer;

    input { accent-color: var(--color-accent); }
  }

  &__actions {
    display: flex;
    justify-content: flex-end;
  }
}

.fade-enter-active, .fade-leave-active { transition: opacity 0.2s; }
.fade-enter-from, .fade-leave-to { opacity: 0; }
</style>
