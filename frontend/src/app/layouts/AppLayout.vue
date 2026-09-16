<script setup lang="ts">
import { ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { PanelLeftOpen } from 'lucide-vue-next'
import AppSidebar from '@/shared/components/AppSidebar.vue'
import { useBreakpoint } from '@/shared/composables'

const sidebarOpen = ref(true)
const isNarrow = useBreakpoint('md')
const route = useRoute()
watch(isNarrow, (narrow) => { sidebarOpen.value = !narrow }, { immediate: true })
watch(() => route.fullPath, () => { if (isNarrow.value) sidebarOpen.value = false })
</script>

<template>
  <div class="app-shell">
    <AppSidebar
      :open="sidebarOpen"
      @close="sidebarOpen = false"
    />
    <section class="app-shell__content">
      <header
        v-if="!sidebarOpen"
        class="app-shell__header"
      >
        <div class="app-shell__breadcrumb">
          <button
            v-if="!sidebarOpen"
            type="button"
            class="app-shell__sidebar-open"
            aria-label="展开侧栏"
            @click="sidebarOpen = true"
          >
            <PanelLeftOpen
              :size="18"
              aria-hidden="true"
            />
          </button>
        </div>
      </header>
      <main class="app-shell__main">
        <router-view />
      </main>
    </section>
    <button
      v-if="sidebarOpen"
      type="button"
      class="app-shell__scrim"
      aria-label="关闭侧栏"
      @click="sidebarOpen = false"
    />
  </div>
</template>

<style scoped>
.app-shell {
  display: flex;
  width: 100%;
  height: 100dvh;
  overflow: hidden;
  background: var(--color-bg-app);
}

.app-shell__content {
  position: relative;
  min-width: 0;
  flex: 1;
  display: flex;
  flex-direction: column;
  background: var(--color-bg-app);
}

.app-shell__header { height: 64px; flex: 0 0 64px; display: flex; align-items: center; justify-content: space-between; gap: var(--space-md); padding: 0 var(--page-gutter); }
.app-shell__breadcrumb { display: flex; align-items: center; gap: 12px; color: var(--color-text-secondary); font-size: var(--text-xs); }
.app-shell__breadcrumb > svg, .app-shell__workspace { color: var(--color-text-muted); }
.app-shell__badge { display: inline-flex; align-items: center; gap: 7px; padding: 5px 9px; color: var(--color-text-muted); font-size: 14px; }
.app-shell__badge svg { color: var(--color-accent); }

.app-shell__sidebar-open {
  width: 32px;
  height: 32px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border: 0;
  border-radius: var(--radius-sm);
  color: var(--color-text-secondary);
  background: transparent;
  cursor: pointer;
}

.app-shell__sidebar-open:hover { background: var(--color-bg-hover); }

.app-shell__main {
  min-height: 0;
  flex: 1;
  overflow: auto;
}

.app-shell__scrim { display: none; }

@media (max-width: 767px) {
  .app-shell__header { height: 56px; flex-basis: 56px; }
  .app-shell__breadcrumb { gap: 8px; }

  .app-shell__scrim {
    position: fixed;
    inset: 0;
    display: block;
    border: 0;
    background: var(--color-overlay-scrim);
    z-index: calc(var(--z-sidebar) - 1);
  }
}
</style>
