<script setup lang="ts">
/**
 * Breadcrumb — Sage 面包屑。
 *
 * 接受 items 数组,渲染为: Item / Separator / Item / ...
 * 最后一项是当前页(可选 current 高亮)。
 *
 * 用法:
 *   <Breadcrumb :items="[{label:'知识库', to:'/knowledge'}, {label:'当前 KB', current:true}]" />
 */
import { RouterLink } from 'vue-router'

export interface BreadcrumbItem {
  label: string
  to?: string
  current?: boolean
}

defineProps<{
  items: BreadcrumbItem[]
}>()
</script>

<template>
  <nav
    class="sage-breadcrumb"
    aria-label="面包屑导航"
  >
    <ol class="sage-breadcrumb__list">
      <li
        v-for="(item, i) in items"
        :key="i"
        :class="['sage-breadcrumb__item', { 'sage-breadcrumb__item--current': item.current }]"
      >
        <RouterLink
          v-if="item.to && !item.current"
          :to="item.to"
          class="sage-breadcrumb__link"
        >
          {{ item.label }}
        </RouterLink>
        <span
          v-else
          :aria-current="item.current ? 'page' : undefined"
          class="sage-breadcrumb__text"
        >
          {{ item.label }}
        </span>
        <span
          v-if="i < items.length - 1"
          class="sage-breadcrumb__sep"
          aria-hidden="true"
        >/</span>
      </li>
    </ol>
  </nav>
</template>

<style lang="scss" scoped>
.sage-breadcrumb {
  font-size: var(--text-xs);
  color: var(--color-text-tertiary);
}

.sage-breadcrumb__list {
  display: flex;
  align-items: center;
  gap: var(--space-xs);
  margin: 0;
  padding: 0;
  list-style: none;
  flex-wrap: wrap;
}

.sage-breadcrumb__item {
  display: inline-flex;
  align-items: center;
  gap: var(--space-xs);
}

.sage-breadcrumb__link {
  color: var(--color-text-tertiary);
  text-decoration: none;
  transition: color var(--transition-fast);

  &:hover {
    color: var(--color-text-primary);
  }
}

.sage-breadcrumb__text {
  color: var(--color-text-secondary);
}

.sage-breadcrumb__item--current .sage-breadcrumb__text {
  color: var(--color-text-primary);
  font-weight: var(--font-medium);
}

.sage-breadcrumb__sep {
  color: var(--color-text-muted);
  font-family: var(--font-mono);
}
</style>
