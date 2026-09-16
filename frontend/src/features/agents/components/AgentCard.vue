<script setup lang="ts">
import { useRouter } from 'vue-router'
import { Bot } from 'lucide-vue-next'
import { Card } from '@/shared/components'
import type { AgentListItem } from '@/features/agents/api'

const props = defineProps<{ agent: AgentListItem }>()
const router = useRouter()

function gotoDetail() {
  router.push(`/agents/${props.agent.id}`)
}
</script>

<template>
  <Card
    class="agent-card"
    interactive
    padding="md"
    @click="gotoDetail"
  >
    <template #default>
      <div class="agent-card__title-row">
        <span class="agent-card__icon"><Bot
          :size="21"
          aria-hidden="true"
        /></span>
        <h3 class="agent-card__name">
          {{ agent.name }}
        </h3>
        <span
          class="agent-card__status"
          :class="{ 'agent-card__status--active': agent.status === 'active' }"
        >
          {{ agent.status === 'active' ? '已启用' : '已停用' }}
        </span>
      </div>
    </template>
  </Card>
</template>

<style lang="scss" scoped>
.agent-card {
  background: var(--color-bg-surface);
  border-radius: var(--radius-lg);
  :deep(.sage-card__header) { padding: 20px; }
  :deep(.sage-card__body) { padding: 20px; }
  &__icon { display: flex; align-items: center; justify-content: center; width: 42px; height: 42px; flex-shrink: 0; border: 1px solid var(--color-border-default); border-radius: var(--radius-sm); color: var(--color-accent); background: var(--color-accent-subtle); }
  &__title-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: var(--space-sm);
  }

  &__name {
    flex: 1;
    overflow-wrap: anywhere;
    font-size: var(--text-base);
    font-weight: var(--font-semibold);
    margin: 0;
    color: var(--color-text-heading);
  }

  &__desc {
    color: var(--color-text-tertiary);
    font-size: var(--text-sm);
    margin: 16px 0 0;
    overflow: hidden;
    text-overflow: ellipsis;
    display: -webkit-box;
    -webkit-line-clamp: 2;
    -webkit-box-orient: vertical;
  }

  &__status {
    padding: 2px 7px;
    border-radius: var(--radius-full);
    color: var(--color-status-warning-fg);
    background: var(--color-status-warning-bg);
    font-size: var(--text-xs);
    white-space: nowrap;

    &--active {
      color: var(--color-status-success-fg);
      background: var(--color-status-success-bg);
    }
  }

  &__meta {
    display: flex;
    flex-direction: column;
    gap: var(--space-xs);
    padding: var(--space-xs) 0 0;
    margin: 0;

    &-row {
      display: flex;
      justify-content: space-between;
      gap: 12px;
      font-size: var(--text-base);

      dt {
        color: var(--color-text-tertiary);
        margin: 0;
      }

      dd {
        margin: 0;
        color: var(--color-text-primary);
        text-align: right;
      }
    }
  }
}
</style>
