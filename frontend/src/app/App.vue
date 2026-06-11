<script setup lang="ts">
import { ref, onMounted, provide, computed } from 'vue'
import { useRoute } from 'vue-router'
import { useAuthStore } from '@/features/auth/store'
import { useTheme } from '@/shared/composables/useTheme'
import AppLayout from '@/app/layouts/AppLayout.vue'
import Toast from '@/shared/components/Toast.vue'
import Modal from '@/shared/components/Modal.vue'

const route = useRoute()
const authStore = useAuthStore()
const { current: currentTheme, toggle: toggleTheme } = useTheme()

const toastRef = ref<InstanceType<typeof Toast>>()
const modalRef = ref<InstanceType<typeof Modal>>()

provide('toast', toastRef)
provide('modal', modalRef)
provide('toggleTheme', toggleTheme)
provide('currentTheme', currentTheme)

// 登录页不显示侧边栏/顶栏布局，全屏居中
const isStandalone = computed(() => route.name === 'login')

onMounted(async () => {
  await authStore.checkAuth()
})
</script>

<template>
  <AppLayout v-if="!isStandalone" />
  <router-view v-else />
  <Toast ref="toastRef" />
  <Modal ref="modalRef" />
</template>

<style>
html, body, #app {
  height: 100%;
  margin: 0;
  padding: 0;
}
</style>