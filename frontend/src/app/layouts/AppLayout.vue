<script setup lang="ts">
import { ref, onMounted, onUnmounted } from 'vue'
import AppHeader from '@/shared/components/AppHeader.vue'
import AppSidebar from '@/shared/components/AppSidebar.vue'

const sidebarOpen = ref(true)
const isMobile = ref(window.innerWidth < 768)

function onResize() {
  isMobile.value = window.innerWidth < 768
  if (!isMobile.value) sidebarOpen.value = true
}
onMounted(() => window.addEventListener('resize', onResize))
onUnmounted(() => window.removeEventListener('resize', onResize))

function toggleSidebar() {
  sidebarOpen.value = !sidebarOpen.value
}

function closeSidebarOnMobile() {
  if (isMobile.value) {
    sidebarOpen.value = false
  }
}
</script>

<template>
  <div class="sage-layout" :class="{ 'sidebar-open': sidebarOpen }">
    <AppHeader @toggle-sidebar="toggleSidebar" />
    <div class="sage-layout-body">
      <AppSidebar
        :open="sidebarOpen"
        @close="closeSidebarOnMobile"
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
  background: var(--sage-bg);
}

.sage-layout-body {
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