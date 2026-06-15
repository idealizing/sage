<script setup lang="ts">
/**
 * Pagination — Sage 分页器。
 *
 * 用法:
 *   <Pagination :page="page" :total="total" :page-size="size" @update:page="onChange" />
 */
import { computed } from 'vue'

const props = withDefaults(
  defineProps<{
    page: number
    total: number
    pageSize: number
    siblings?: number
  }>(),
  {
    siblings: 1,
  }
)

const emit = defineEmits<{
  'update:page': [page: number]
}>()

const totalPages = computed(() => Math.max(1, Math.ceil(props.total / props.pageSize)))

const pages = computed<(number | '…')[]>(() => {
  const total = totalPages.value
  const cur = props.page
  const sib = props.siblings

  if (total <= 7) {
    return Array.from({ length: total }, (_, i) => i + 1)
  }

  const result: (number | '…')[] = [1]
  const left = Math.max(2, cur - sib)
  const right = Math.min(total - 1, cur + sib)
  if (left > 2) result.push('…')
  for (let i = left; i <= right; i++) result.push(i)
  if (right < total - 1) result.push('…')
  result.push(total)
  return result
})

function go(p: number) {
  if (p < 1 || p > totalPages.value || p === props.page) return
  emit('update:page', p)
}
</script>

<template>
  <nav
    v-if="totalPages > 1"
    class="sage-pagination"
    aria-label="分页"
  >
    <button
      type="button"
      :class="['sage-pagination__step', { 'sage-pagination__step--disabled': page <= 1 }]"
      :disabled="page <= 1"
      aria-label="上一页"
      @click="go(page - 1)"
    >
      <svg
        width="10"
        height="10"
        viewBox="0 0 10 10"
        fill="none"
        aria-hidden="true"
      >
        <path
          d="M6.5 2L3 5l3.5 3"
          stroke="currentColor"
          stroke-width="1.4"
          stroke-linecap="round"
          stroke-linejoin="round"
        />
      </svg>
    </button>
    <button
      v-for="(p, i) in pages"
      :key="i"
      type="button"
      :class="['sage-pagination__page', { 'sage-pagination__page--active': p === page, 'sage-pagination__page--ellipsis': p === '…' }]"
      :disabled="p === '…'"
      :aria-current="p === page ? 'page' : undefined"
      @click="typeof p === 'number' && go(p)"
    >
      {{ p }}
    </button>
    <button
      type="button"
      :class="['sage-pagination__step', { 'sage-pagination__step--disabled': page >= totalPages }]"
      :disabled="page >= totalPages"
      aria-label="下一页"
      @click="go(page + 1)"
    >
      <svg
        width="10"
        height="10"
        viewBox="0 0 10 10"
        fill="none"
        aria-hidden="true"
      >
        <path
          d="M3.5 2L7 5l-3.5 3"
          stroke="currentColor"
          stroke-width="1.4"
          stroke-linecap="round"
          stroke-linejoin="round"
        />
      </svg>
    </button>
  </nav>
</template>

<style lang="scss" scoped>
.sage-pagination {
  display: flex;
  align-items: center;
  gap: 2px;
}

.sage-pagination__page,
.sage-pagination__step {
  appearance: none;
  background: transparent;
  border: 1px solid transparent;
  color: var(--color-text-secondary);
  font-family: var(--font-mono);
  font-size: var(--text-xs);
  font-feature-settings: 'tnum' 1;
  min-width: 28px;
  height: 28px;
  padding: 0 var(--space-sm);
  border-radius: var(--radius-xs);
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  transition: background var(--transition-fast), color var(--transition-fast);

  &:hover:not(:disabled) {
    background: var(--color-bg-hover);
    color: var(--color-text-primary);
  }

  &--active {
    background: var(--color-accent-subtle);
    color: var(--color-accent);
    border-color: var(--color-accent-200);
  }

  &--ellipsis {
    cursor: default;
  }

  &:disabled {
    cursor: not-allowed;
    opacity: var(--opacity-disabled);
  }
}
</style>
