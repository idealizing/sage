<script setup lang="ts">
/**
 * Lightbox — 全屏图片预览。
 *
 * Phase 3 改造:
 *  - 基于 shared/components/Overlay(原生的 scrim + body scroll lock)
 *  - `role="dialog" aria-modal="true" aria-label="图片预览"` —— 屏阅读器能识别
 *  - useFocusTrap 把焦点圈在 dialog 内(Tab / Shift+Tab 不跑出去)
 *  - useEscape 处理 Esc 关闭
 *  - 关闭按钮改 IconButton(`label` 必填,自带 aria-label)
 *  - 背景 `rgba(0, 0, 0, 0.85)` → `var(--color-overlay-strong)`(token 控制)
 *  - 暴露 show / close 给父组件,保持 ChatView 的 `lightboxRef.value?.show(url)` 用法
 *  - z-index 用 `var(--z-lightbox)`
 */
import { ref } from 'vue'
import Overlay from '@/shared/components/Overlay.vue'
import IconButton from '@/shared/components/IconButton.vue'
import { useEscape } from '@/shared/composables/useEscape'
import { useFocusTrap } from '@/shared/composables/useFocusTrap'

const visible = ref(false)
const imageUrl = ref('')
const dialogRef = ref<HTMLElement | null>(null)

function show(url: string) {
  imageUrl.value = url
  visible.value = true
}

function close() {
  visible.value = false
}

useEscape(visible, close)
useFocusTrap(dialogRef, visible)

defineExpose({ show, close })
</script>

<template>
  <Overlay
    :open="visible"
    :transparent="false"
    :scrim="true"
    :lock-scroll="true"
    @close="close"
  >
    <div
      ref="dialogRef"
      class="sage-lightbox"
      role="dialog"
      aria-modal="true"
      aria-label="图片预览"
    >
      <img
        v-if="imageUrl"
        :src="imageUrl"
        alt="预览大图"
        class="sage-lightbox__img"
      >
      <IconButton
        class="sage-lightbox__close"
        label="关闭预览"
        variant="ghost"
        size="lg"
        @click="close"
      >
        <svg
          width="20"
          height="20"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          stroke-width="1.8"
          stroke-linecap="round"
        >
          <path d="M6 6l12 12M6 18L18 6" />
        </svg>
      </IconButton>
    </div>
  </Overlay>
</template>

<style lang="scss" scoped>
.sage-lightbox {
  position: relative;
  z-index: var(--z-lightbox);
  display: flex;
  align-items: center;
  justify-content: center;
  max-width: 92vw;
  max-height: 92vh;
  outline: none;
}

.sage-lightbox__img {
  display: block;
  max-width: 92vw;
  max-height: 92vh;
  border-radius: var(--radius-md);
  box-shadow: var(--shadow-lg);
}

.sage-lightbox__close {
  position: fixed;
  top: var(--space-lg);
  right: var(--space-lg);
  color: var(--color-text-inverse);
  background: var(--color-overlay-strong);
  border: 1px solid var(--color-hairline);

  &:hover {
    color: var(--color-text-inverse);
    background: var(--color-overlay-strong);
    border-color: var(--color-accent);
  }
}
</style>
