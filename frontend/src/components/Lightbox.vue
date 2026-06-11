<script setup lang="ts">
import { ref, watch } from 'vue'

const visible = ref(false)
const imageUrl = ref('')

function show(url: string) {
  imageUrl.value = url
  visible.value = true
}

function close() {
  visible.value = false
}

function handleKeydown(e: KeyboardEvent) {
  if (e.key === 'Escape') close()
}

watch(visible, (v) => {
  if (v) document.addEventListener('keydown', handleKeydown)
  else document.removeEventListener('keydown', handleKeydown)
})

defineExpose({ show })
</script>

<template>
  <Teleport to="body">
    <Transition name="lightbox">
      <div v-if="visible" class="sage-lightbox" @click="close">
        <button class="sage-lightbox-close" @click="close">&times;</button>
        <img :src="imageUrl" alt="Preview" @click.stop />
      </div>
    </Transition>
  </Teleport>
</template>

<style lang="scss" scoped>
.sage-lightbox {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.85);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 9997;
  cursor: pointer;
}

.sage-lightbox-close {
  position: absolute;
  top: 20px;
  right: 20px;
  font-size: 32px;
  color: white;
  background: none;
  cursor: pointer;
  z-index: 1;
}

img {
  max-width: 90%;
  max-height: 90%;
  border-radius: var(--radius-md);
  cursor: default;
}

.lightbox-enter-active, .lightbox-leave-active { transition: opacity 0.2s; }
.lightbox-enter-from, .lightbox-leave-to { opacity: 0; }
</style>