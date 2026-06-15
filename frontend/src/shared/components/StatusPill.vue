<script setup lang="ts">
/**
 * StatusPill — Sage semantic status pill, the single source for the audit's
 * 5+ near-identical pill implementations.
 *
 * status 跨 feature(KB doc, agent, mcp server)语义不同;采用 discriminated
 * union 强制穷举;映射到 Badge 的 6 个 variant + 1 个 neutral fallback。
 */
import { computed } from 'vue'

export type KbDocStatus =
  | 'uploading'
  | 'queued'
  | 'parsing'
  | 'chunking'
  | 'embedding'
  | 'ready'
  | 'failed'
  | 'deleted'

export type AgentStatus = 'active' | 'suspended' | 'revoked' | 'draft'
export type McpStatus = 'running' | 'stopped' | 'error' | 'pending'
export type GenericStatus = 'active' | 'pending' | 'failed' | 'archived'

export type StatusPillStatus =
  | { kind: 'kb-doc'; status: KbDocStatus }
  | { kind: 'agent'; status: AgentStatus }
  | { kind: 'mcp'; status: McpStatus }
  | { kind: 'generic'; status: GenericStatus }

const props = defineProps<{
  status: StatusPillStatus
  label?: string
}>()

type Variant = 'neutral' | 'accent' | 'success' | 'warning' | 'error' | 'info'

interface Resolved {
  variant: Variant
  text: string
  dot: boolean
}

const KB_DOC_MAP: Record<KbDocStatus, Omit<Resolved, never>> = {
  uploading: { variant: 'info', text: '上传中', dot: true },
  queued: { variant: 'neutral', text: '排队中', dot: true },
  parsing: { variant: 'info', text: '解析中', dot: true },
  chunking: { variant: 'info', text: '切片中', dot: true },
  embedding: { variant: 'info', text: '向量化', dot: true },
  ready: { variant: 'success', text: '就绪', dot: true },
  failed: { variant: 'error', text: '失败', dot: true },
  deleted: { variant: 'neutral', text: '已删除', dot: false },
}

const AGENT_MAP: Record<AgentStatus, Omit<Resolved, never>> = {
  active: { variant: 'success', text: '活跃', dot: true },
  suspended: { variant: 'warning', text: '已暂停', dot: true },
  revoked: { variant: 'error', text: '已吊销', dot: false },
  draft: { variant: 'neutral', text: '草稿', dot: false },
}

const MCP_MAP: Record<McpStatus, Omit<Resolved, never>> = {
  running: { variant: 'success', text: '运行中', dot: true },
  stopped: { variant: 'neutral', text: '已停止', dot: false },
  error: { variant: 'error', text: '异常', dot: true },
  pending: { variant: 'info', text: '启动中', dot: true },
}

const GENERIC_MAP: Record<GenericStatus, Omit<Resolved, never>> = {
  active: { variant: 'success', text: '活跃', dot: true },
  pending: { variant: 'info', text: '待处理', dot: true },
  failed: { variant: 'error', text: '失败', dot: true },
  archived: { variant: 'neutral', text: '已归档', dot: false },
}

function resolve(s: StatusPillStatus): Resolved {
  switch (s.kind) {
    case 'kb-doc':
      return KB_DOC_MAP[s.status]
    case 'agent':
      return AGENT_MAP[s.status]
    case 'mcp':
      return MCP_MAP[s.status]
    case 'generic':
      return GENERIC_MAP[s.status]
  }
}

const resolved = computed(() => resolve(props.status))
</script>

<template>
  <span :class="['sage-status-pill', `sage-status-pill--${resolved.variant}`]">
    <span
      v-if="resolved.dot"
      class="sage-status-pill__dot"
      :aria-hidden="true"
    />
    <span class="sage-status-pill__text">{{ label ?? resolved.text }}</span>
  </span>
</template>

<style lang="scss" scoped>
.sage-status-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-family: var(--font-body);
  font-size: var(--text-xs);
  font-weight: var(--font-medium);
  letter-spacing: var(--tracking-normal);
  line-height: 1;
  padding: 4px 8px;
  border-radius: var(--radius-full);
  border: 1px solid transparent;
  white-space: nowrap;
  user-select: none;
}

.sage-status-pill__dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: currentColor;
}

.sage-status-pill--neutral {
  background: var(--color-bg-active);
  color: var(--color-text-secondary);
  border-color: var(--color-hairline);
}
.sage-status-pill--accent {
  background: var(--color-accent-subtle);
  color: var(--color-accent);
  border-color: var(--color-accent-200);
}
.sage-status-pill--success {
  background: var(--color-status-success-bg);
  color: var(--color-status-success-fg);
  border-color: var(--color-status-success-border);
}
.sage-status-pill--warning {
  background: var(--color-status-warning-bg);
  color: var(--color-status-warning-fg);
  border-color: var(--color-status-warning-border);
}
.sage-status-pill--error {
  background: var(--color-status-error-bg);
  color: var(--color-status-error-fg);
  border-color: var(--color-status-error-border);
}
.sage-status-pill--info {
  background: var(--color-status-info-bg);
  color: var(--color-status-info-fg);
  border-color: var(--color-status-info-border);
}
</style>
