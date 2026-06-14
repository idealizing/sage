<script setup lang="ts">
/**
 * AgentCard — single card on the AgentsView grid.
 *
 * Shows: name, description, status, KB scope (count or "全部"),
 * key counts, last used, and a "管理接入" button → detail page.
 */
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import type { AgentListItem } from '@/features/agents/api'

const props = defineProps<{ agent: AgentListItem }>()
const router = useRouter()

const statusLabel = computed(() =>
  props.agent.status === 'active' ? '已启用' : '已停用',
)

const scopeLabel = computed(() => {
  if (props.agent.allowed_kb_ids === null) return '全部知识库'
  return `${props.agent.allowed_kb_ids.length} 个知识库`
})

const lastUsedLabel = computed(() => {
  if (!props.agent.last_used_at) return '从未使用'
  const d = new Date(props.agent.last_used_at)
  return `最近使用：${d.toLocaleString('zh-CN')}`
})

function gotoDetail() {
  router.push(`/agents/${props.agent.id}`)
}
</script>

<template>
  <article class="agent-card" @click="gotoDetail">
    <header class="agent-card__head">
      <div class="agent-card__title-row">
        <h3 class="agent-card__name">{{ agent.name }}</h3>
        <span
          class="agent-card__status"
          :class="['agent-card__status--' + agent.status]"
        >
          <span class="agent-card__status-dot" />
          {{ statusLabel }}
        </span>
      </div>
      <p v-if="agent.description" class="agent-card__desc">{{ agent.description }}</p>
    </header>

    <dl class="agent-card__meta">
      <div class="agent-card__meta-row">
        <dt>范围</dt>
        <dd>{{ scopeLabel }}</dd>
      </div>
      <div class="agent-card__meta-row">
        <dt>密钥</dt>
        <dd>{{ agent.active_key_count }} 个有效</dd>
      </div>
      <div class="agent-card__meta-row">
        <dt>最近活动</dt>
        <dd>{{ lastUsedLabel }}</dd>
      </div>
    </dl>

    <footer class="agent-card__footer">
      <button class="agent-card__cta" @click.stop="gotoDetail">
        管理接入 →
      </button>
    </footer>
  </article>
</template>

<style lang="scss" scoped>
.agent-card {
  background: var(--sage-surface);
  border: 1px solid var(--sage-surface-active);
  border-radius: var(--radius-lg);
  padding: var(--space-lg);
  cursor: pointer;
  transition: background 0.15s, border-color 0.15s, transform 0.15s;

  &:hover {
    background: var(--sage-surface-hover);
    border-color: var(--sage-accent);
    transform: translateY(-1px);
  }

  &__head {
    margin-bottom: var(--space-md);
  }

  &__title-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: var(--space-xs);
  }

  &__name {
    font-size: var(--text-lg);
    font-weight: 600;
    margin: 0;
  }

  &__desc {
    color: var(--sage-text-secondary);
    font-size: var(--text-sm);
    margin: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    display: -webkit-box;
    -webkit-line-clamp: 2;
    -webkit-box-orient: vertical;
  }

  &__status {
    display: inline-flex;
    align-items: center;
    gap: var(--space-xs);
    font-size: var(--text-xs);
    padding: 2px var(--space-sm);
    border-radius: var(--radius-full);
    background: var(--sage-bg);

    &--active { color: var(--sage-success); }
    &--suspended { color: var(--sage-text-tertiary); }
  }

  &__status-dot {
    width: 6px;
    height: 6px;
    border-radius: 50%;
    background: currentColor;
  }

  &__meta {
    display: flex;
    flex-direction: column;
    gap: var(--space-xs);
    margin: 0 0 var(--space-md);
    padding: var(--space-sm) 0;
    border-top: 1px solid var(--sage-surface-active);
    border-bottom: 1px solid var(--sage-surface-active);
  }

  &__meta-row {
    display: flex;
    justify-content: space-between;
    font-size: var(--text-sm);

    dt {
      color: var(--sage-text-tertiary);
      margin: 0;
    }

    dd {
      margin: 0;
      color: var(--sage-text-primary);
    }
  }

  &__footer {
    display: flex;
    justify-content: flex-end;
  }

  &__cta {
    background: transparent;
    border: 1px solid var(--sage-accent);
    color: var(--sage-accent-light);
    padding: var(--space-xs) var(--space-md);
    border-radius: var(--radius-md);
    cursor: pointer;
    font-size: var(--text-sm);

    &:hover {
      background: var(--sage-accent);
      color: white;
    }
  }
}
</style>
