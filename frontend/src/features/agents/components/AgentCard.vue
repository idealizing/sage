<script setup lang="ts">
/**
 * AgentCard — single card on the AgentsView grid.
 *
 * Phase 6 改造:
 *  - <article @click> → <Card interactive>,自带 role=button tabindex=0 + Enter/Space
 *  - 内联 status 块 → StatusPill { kind: 'agent' } (token-friendly)
 *  - "管理接入" 自实现按钮 → 卡片整体可点击,footer 改用 Button variant=ghost
 *
 * 视觉上保留原 layout,只是把结构换成设计系统原语。
 */
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import { Card, StatusPill, Button } from '@/shared/components'
import type { AgentListItem } from '@/features/agents/api'

const props = defineProps<{ agent: AgentListItem }>()
const router = useRouter()

const scopeLabel = computed(() => {
  if (props.agent.allowed_kb_ids === null) return '全部知识库'
  return `${props.agent.allowed_kb_ids.length} 个知识库`
})

const lastUsedLabel = computed(() => {
  if (!props.agent.last_used_at) return '从未使用'
  const d = new Date(props.agent.last_used_at)
  return `最近使用:${d.toLocaleString('zh-CN')}`
})

function gotoDetail() {
  router.push(`/agents/${props.agent.id}`)
}
</script>

<template>
  <Card
    interactive
    padding="md"
    @click="gotoDetail"
  >
    <template #header>
      <div class="agent-card__title-row">
        <h3 class="agent-card__name">
          {{ agent.name }}
        </h3>
        <StatusPill
          :status="{
            kind: 'agent',
            status: agent.status,
          }"
        />
      </div>
      <p
        v-if="agent.description"
        class="agent-card__desc"
      >
        {{ agent.description }}
      </p>
    </template>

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

    <template #footer>
      <div class="agent-card__footer">
        <Button
          variant="ghost"
          size="sm"
          @click.stop="gotoDetail"
        >
          管理接入 →
        </Button>
      </div>
    </template>
  </Card>
</template>

<style lang="scss" scoped>
.agent-card {
  &__title-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: var(--space-sm);
  }

  &__name {
    font-size: var(--text-lg);
    font-weight: var(--font-semibold);
    margin: 0;
    color: var(--color-text-heading);
  }

  &__desc {
    color: var(--color-text-tertiary);
    font-size: var(--text-sm);
    margin: 4px 0 0;
    overflow: hidden;
    text-overflow: ellipsis;
    display: -webkit-box;
    -webkit-line-clamp: 2;
    -webkit-box-orient: vertical;
  }

  &__meta {
    display: flex;
    flex-direction: column;
    gap: var(--space-xs);
    padding: var(--space-sm) 0;
    margin: 0;

    &-row {
      display: flex;
      justify-content: space-between;
      font-size: var(--text-sm);

      dt {
        color: var(--color-text-tertiary);
        margin: 0;
      }

      dd {
        margin: 0;
        color: var(--color-text-primary);
      }
    }
  }

  &__footer {
    display: flex;
    justify-content: flex-end;
  }
}
</style>
