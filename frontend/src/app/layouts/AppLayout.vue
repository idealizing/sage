<script setup lang="ts">
/**
 * AppLayout — 三段式布局壳(顶栏 + 侧栏 + 主区)。
 *
 * Phase 1.5 微调:
 *  - 改用 useBreakpoint('md') 替代手写 resize listener
 *  - 内部 z-index 走 token(--z-main 不存在,这里只调 spacing 即可)
 */
import { ref, watch } from 'vue'
import AppHeader from '@/shared/components/AppHeader.vue'
import AppSidebar from '@/shared/components/AppSidebar.vue'
import { useBreakpoint } from '@/shared/composables'

const sidebarOpen = ref(true)
const isMobile = useBreakpoint('md', 'down')

watch(isMobile, (m) => {
  if (!m) sidebarOpen.value = true
})
</script>

<template>
  <div
    class="sage-layout"
    :class="{ 'sidebar-open': sidebarOpen }"
  >
    <AppHeader />
    <div class="sage-layout__body">
      <AppSidebar
        :open="sidebarOpen"
      />
      <main class="sage-main">
        <router-view />
      </main>
    </div>
  </div>
</template>

<style lang="scss" scoped>
.sage-layout {
  display: flex;
  flex-direction: column;
  height: 100vh;
  background: var(--color-bg-app);
}

.sage-layout__body {
  display: flex;
  flex: 1;
  overflow: hidden;
}

.sage-main {
  flex: 1;
  overflow-y: auto;
  padding: var(--space-lg);
}

@media (max-width: 768px) {
  .sage-main {
    padding: var(--space-md);
  }
}
</style>
