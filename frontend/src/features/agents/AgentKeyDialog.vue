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
 *
 * Phase 6 改造:
 *  - inject<any>('modal') → useModal()
 *  - 自实现 .config-tab / .confirm-row → 共享 Checkbox / Button
 *  - .btn 块 → Button variant=primary
 *  - .warning 横幅 → Alert variant=warning
 *  - 关闭按钮 → IconButton label="关闭"
 *  - 颜色 / 间距 / 圆角 / 字体 token 化
 *  - 死 CSS(.btn 块)清掉
 */
import { computed, onMounted, ref, watch } from 'vue'
import { useAgentsStore } from '@/features/agents/store'
import { CONFIG_TEMPLATES, type ClientFormat } from '@/features/agents/config-templates'
import CopyButton from '@/features/agents/components/CopyButton.vue'
import {
  Button, Checkbox, Alert, IconButton, Tabs, Spinner,
} from '@/shared/components'
import type { TabItem } from '@/shared/components'
import { useModal } from '@/shared/composables'

const props = defineProps<{
  open: boolean
  agentName: string
  plaintext: string
  keyName?: string
}>()

const emit = defineEmits<{ close: [] }>()

const modal = useModal()

const store = useAgentsStore()

const activeFormat = ref<ClientFormat>('codex')
const confirmed = ref(false)
const mcpUrl = ref<string>('')
const mcpUrlConfigured = ref(true)
const configWarning = ref('')
const isLoadingConfig = ref(false)

async function loadMcpConfig() {
  isLoadingConfig.value = true
  try {
    const cfg = await store.loadConfig()
    if (cfg) {
      mcpUrl.value = cfg.mcp_url
      mcpUrlConfigured.value = cfg.mcp_url_configured
      if (!cfg.mcp_url_configured) {
        configWarning.value = '管理员尚未配置 MCP 公共地址,复制配置后可能无法连接。请联系管理员后再使用。'
      }
    }
  } finally {
    isLoadingConfig.value = false
  }
}

watch(() => props.open, (open) => {
  if (open) {
    confirmed.value = false
    loadMcpConfig()
  }
}, { immediate: true })

onMounted(() => { if (props.open) loadMcpConfig() })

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
    '确定关闭?关闭后无法再次查看此 Key。',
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
          class="agent-key-dialog__panel"
          @click.stop
        >
          <header class="agent-key-dialog__head">
            <h2>连接凭证已创建</h2>
            <IconButton
              label="关闭"
              variant="ghost"
              size="md"
              @click="onTryClose"
            >
              <svg
                width="14"
                height="14"
                viewBox="0 0 14 14"
                fill="none"
                aria-hidden="true"
              >
                <path
                  d="M3 3l8 8M11 3L3 11"
                  stroke="currentColor"
                  stroke-width="1.5"
                  stroke-linecap="round"
                />
              </svg>
            </IconButton>
          </header>

          <!-- P1 #5: unconfigured public URL warning -->
          <Alert
            v-if="configWarning"
            variant="warning"
          >
            {{ configWarning }}
          </Alert>

          <!-- Section 1: warning to save the key -->
          <p class="agent-key-dialog__intro">
            <strong>请立即保存此 Key。</strong>关闭后将无法再次查看。
          </p>

          <!-- Section 2: full key (P2 #3: never masked) + copy -->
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

          <!-- Section 3: MCP URL from /config -->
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

          <!-- Section 4: client config templates -->
          <div class="agent-key-dialog__config">
            <div class="agent-key-dialog__key-label">
              配置方式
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
            <p class="agent-key-dialog__hint">
              💡 Key 已自动填入配置;URL 取自服务端配置。
            </p>
          </div>

          <!-- Section 5: confirmation checkbox + close button -->
          <div class="agent-key-dialog__confirm">
            <Checkbox
              v-model="confirmed"
              label="我已安全保存此 Key(此为 UX 提醒,真正的安全边界是 plaintext 不被持久化)"
            />
            <div class="agent-key-dialog__actions">
              <Button
                variant="primary"
                :disabled="!confirmed"
                @click="confirmClose"
              >
                <template v-if="isLoadingConfig">
                  <Spinner size="sm" />
                  加载中…
                </template>
                <template v-else>
                  完成
                </template>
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
      font-family: var(--font-display);
      color: var(--color-text-heading);
    }
  }

  &__intro {
    color: var(--color-text-secondary);
    font-size: var(--text-base);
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

  &__hint {
    color: var(--color-text-tertiary);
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

.fade-enter-active, .fade-leave-active { transition: opacity 0.2s; }
.fade-enter-from, .fade-leave-to { opacity: 0; }
</style>
