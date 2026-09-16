<script setup lang="ts">
import { onScopeDispose, ref, watch } from 'vue'
import { useMarkdown } from '@/shared/composables/useMarkdown'

const props = defineProps<{ source: string }>()
const { render } = useMarkdown()
const renderedHtml = ref('')
let timer: ReturnType<typeof setTimeout> | undefined
let lastRendered = ''
function update() {
  timer = undefined
  lastRendered = props.source
  renderedHtml.value = render(lastRendered)
}
watch(() => props.source, () => {
  if (!lastRendered) update()
  else if (!timer) timer = setTimeout(update, 50)
}, { immediate: true })
onScopeDispose(() => { if (timer) clearTimeout(timer) })
</script>

<template>
  <!-- Sanitized centrally by useMarkdown before this render boundary. -->
  <!-- eslint-disable vue/no-v-html -->
  <div
    class="markdown"
    v-html="renderedHtml"
  />
  <!-- eslint-enable vue/no-v-html -->
</template>

<style scoped>
.markdown { line-height: var(--lh-loose); overflow-wrap: anywhere; }
.markdown :deep(p) { margin: 0 0 var(--space-md); }
.markdown :deep(p:last-child) { margin-bottom: 0; }
.markdown :deep(h1), .markdown :deep(h2), .markdown :deep(h3) { margin: var(--space-xl) 0 var(--space-sm); line-height: var(--lh-snug); }
.markdown :deep(h1) { font-size: var(--text-xl); }
.markdown :deep(h2) { font-size: var(--text-lg); }
.markdown :deep(h3) { font-size: var(--text-md); }
.markdown :deep(ul), .markdown :deep(ol) { margin: var(--space-sm) 0; padding-left: var(--space-xl); }
.markdown :deep(pre) { margin: var(--space-md) 0; padding: var(--space-md); overflow: auto; border: 1px solid var(--color-border-subtle); border-radius: var(--radius-md); color: var(--sage-code-fg); background: var(--sage-code-bg); }
.markdown :deep(code) { font-family: var(--font-mono); font-size: var(--text-sm); }
.markdown :deep(:not(pre) > code) { padding: 2px 5px; border-radius: var(--radius-xs); background: var(--sage-code-bg); }
.markdown :deep(a) { color: var(--color-accent); text-decoration: underline; text-underline-offset: 2px; }
.markdown :deep(blockquote) { margin: var(--space-md) 0; padding-left: var(--space-md); border-left: 3px solid var(--color-border-default); color: var(--color-text-secondary); }
.markdown :deep(img) { max-width: 100%; height: auto; }
.markdown :deep(table) { display: block; overflow-x: auto; width: 100%; border-collapse: collapse; }
.markdown :deep(th), .markdown :deep(td) { padding: var(--space-sm); border: 1px solid var(--color-border-subtle); text-align: left; }
</style>
