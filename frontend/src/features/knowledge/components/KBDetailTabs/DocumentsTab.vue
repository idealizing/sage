<script setup lang="ts">
import UploadDropzone from '@/features/knowledge/components/UploadDropzone.vue'
import DocumentTable from '@/features/knowledge/components/DocumentTable.vue'

defineProps<{
  kbId: string
}>()
</script>

<template>
  <div class="documents-tab">
    <div class="toolbar">
      <UploadDropzone :kb-id="kbId" />
    </div>
    <DocumentTable :kb-id="kbId" />
  </div>
</template>

<style lang="scss" scoped>
.documents-tab { display: flex; flex-direction: column; gap: var(--space-xl); }
</style>
