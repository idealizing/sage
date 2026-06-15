<script setup lang="ts">
/**
 * Avatar — Sage user/agent avatar primitive.
 *
 * 行为:无 src 时基于 name 算 deterministic HSL hue 渐变 + initials;
 * 有 src 时优先显示图片;有 `name` 必填用于 alt 与 fallback。
 *
 * 用法:
 *   <Avatar name="Sage" />
 *   <Avatar name="张三" size="lg" />
 *   <Avatar name="Knowledge Base" :src="logoUrl" />
 */
import { computed } from 'vue'

const props = defineProps<{
  name: string
  size?: 'xs' | 'sm' | 'md' | 'lg' | 'xl'
  src?: string
}>()

function hashString(s: string): number {
  let h = 0
  for (let i = 0; i < s.length; i++) {
    h = (h * 31 + s.charCodeAt(i)) | 0
  }
  return Math.abs(h)
}

const initials = computed(() => {
  const trimmed = (props.name || '').trim()
  if (!trimmed) return '?'
  // For CJK names use the first 1-2 chars; for Latin use first letter of first
  // two words.
  const isCJK = /[㐀-鿿]/.test(trimmed[0])
  if (isCJK) return trimmed.slice(0, 2)
  const parts = trimmed.split(/\s+/).filter(Boolean)
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase()
  return (parts[0][0] + parts[1][0]).toUpperCase()
})

const gradient = computed(() => {
  const h = hashString(props.name)
  // Map hash into a small range of sage-leaning hue angles (130-160°).
  const hue = 130 + (h % 30)
  const sat1 = 18
  const sat2 = 12
  const l1 = 32
  const l2 = 24
  return `linear-gradient(135deg, hsl(${hue} ${sat1}% ${l1}%) 0%, hsl(${hue + 8} ${sat2}% ${l2}%) 100%)`
})

const sizePx = computed(() => {
  switch (props.size ?? 'md') {
    case 'xs':
      return 20
    case 'sm':
      return 28
    case 'md':
      return 36
    case 'lg':
      return 48
    case 'xl':
      return 64
    default:
      return 36
  }
})

const fontPx = computed(() => Math.max(10, Math.round(sizePx.value * 0.4)))
</script>

<template>
  <span
    :class="['sage-avatar', `sage-avatar--${size ?? 'md'}`]"
    :style="{
      width: `${sizePx}px`,
      height: `${sizePx}px`,
      background: src ? 'transparent' : gradient,
      fontSize: `${fontPx}px`,
    }"
    :aria-label="name"
    role="img"
  >
    <img
      v-if="src"
      :src="src"
      :alt="name"
      class="sage-avatar__img"
    >
    <span
      v-else
      class="sage-avatar__initials"
      aria-hidden="true"
    >{{ initials }}</span>
  </span>
</template>

<style lang="scss" scoped>
.sage-avatar {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: var(--radius-full);
  color: var(--color-neutral-1000, #f4f5ee);
  font-family: var(--font-body);
  font-weight: var(--font-semibold);
  letter-spacing: 0.02em;
  overflow: hidden;
  flex: 0 0 auto;
  user-select: none;
  border: 1px solid var(--color-hairline);
}

.sage-avatar__img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.sage-avatar__initials {
  display: inline-block;
  line-height: 1;
  text-shadow: 0 1px 0 rgba(0, 0, 0, 0.2);
}
</style>
