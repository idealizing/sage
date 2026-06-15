<script setup lang="ts">
/**
 * AccessTab — KB 访问权限 tab(成员管理 + Agent 授权)。
 *
 * Phase 5 改造:
 *  - .section-header h3 / .hint 颜色 token 替换
 *  - .empty 留作占位(权限被完全屏蔽的场景,语义上不该渲染 tab 内容)
 */
import { computed } from 'vue'
import { useWorkspaceStore } from '@/features/workspace/store'
import { useKnowledgeStore } from '@/features/knowledge/store'
import KBMembersSection from '@/features/knowledge/components/KBMembersSection.vue'
import AgentAuthSection from '@/features/knowledge/components/AgentAuthSection.vue'

defineProps<{
  kbId: string
}>()

const workspaceStore = useWorkspaceStore()
const knowledgeStore = useKnowledgeStore()

const canManageMembers = computed(() => {
  const r = knowledgeStore.currentKB?.role
  return r === 'owner' || r === 'editor'
})
const isWorkspaceAdmin = computed(() => {
  const r = workspaceStore.currentWorkspace?.role
  return r === 'owner' || r === 'admin'
})
</script>

<template>
  <div class="access-tab">
    <section
      v-if="canManageMembers"
      class="access-section"
    >
      <header class="section-header">
        <h3>成员管理</h3>
        <p class="hint">
          可邀请工作空间内的用户,授予不同角色。
        </p>
      </header>
      <KBMembersSection
        :kb-id="kbId"
        :can-manage="canManageMembers"
      />
    </section>

    <section
      v-if="isWorkspaceAdmin"
      class="access-section"
    >
      <header class="section-header">
        <h3>Agent 授权</h3>
        <p class="hint">
          查看此 KB 对哪些 Agent 可见。授权/取消授权为只读视图(Phase 1 范围内)。
        </p>
      </header>
      <AgentAuthSection
        v-if="workspaceStore.currentWorkspace"
        :kb-id="kbId"
        :workspace-id="workspaceStore.currentWorkspace.id"
      />
    </section>

    <p
      v-if="!canManageMembers && !isWorkspaceAdmin"
      class="empty"
    >
      你的角色没有访问权限设置能力。
    </p>
  </div>
</template>

<style lang="scss" scoped>
.access-tab { display: flex; flex-direction: column; gap: var(--space-xl); }
.access-section { display: flex; flex-direction: column; gap: var(--space-md); }
.section-header h3 {
  margin: 0 0 4px;
  font-family: var(--font-display);
  font-size: var(--text-lg);
  line-height: var(--lh-snug);
  color: var(--color-text-heading);
}
.hint { margin: 0; font-size: var(--text-xs); color: var(--color-text-tertiary); }
.empty { padding: var(--space-3xl); text-align: center; color: var(--color-text-tertiary); font-size: var(--text-sm); }
</style>
