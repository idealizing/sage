import { defineStore } from 'pinia'
import { ref } from 'vue'
import { fetchWorkspaces, fetchCreateWorkspace, fetchWorkspaceMembers, fetchAddMember, fetchRemoveMember } from '@/features/workspace/api'
import type { WorkspaceItem } from '@/features/workspace/api'

export type Workspace = WorkspaceItem

const STORAGE_KEY = 'sage_current_workspace'

export const useWorkspaceStore = defineStore('workspace', () => {
  const workspaces = ref<Workspace[]>([])
  const currentWorkspace = ref<Workspace | null>(null)
  const isLoading = ref(false)

  async function fetchAll() {
    isLoading.value = true
    try {
      workspaces.value = await fetchWorkspaces()
      const savedId = localStorage.getItem(STORAGE_KEY)
      if (savedId) {
        const ws = workspaces.value.find(w => w.id === savedId)
        if (ws) currentWorkspace.value = ws
      }
      if (!currentWorkspace.value && workspaces.value.length > 0) {
        currentWorkspace.value = workspaces.value[0]
        localStorage.setItem(STORAGE_KEY, currentWorkspace.value.id)
      }
    } finally {
      isLoading.value = false
    }
  }

  async function createWorkspace(name: string, slug: string) {
    const ws = await fetchCreateWorkspace({ name, slug })
    await fetchAll()
    if (ws?.id) setCurrentWorkspace(ws.id)
    return ws
  }

  function setCurrentWorkspace(id: string) {
    const ws = workspaces.value.find(w => w.id === id)
    if (ws) {
      currentWorkspace.value = ws
      localStorage.setItem(STORAGE_KEY, id)
    }
  }

  function canManage() {
    const role = currentWorkspace.value?.role
    return role === 'owner' || role === 'admin'
  }

  async function getMembers(workspaceId: string) {
    return await fetchWorkspaceMembers(workspaceId)
  }

  async function addMember(workspaceId: string, username: string, role: string) {
    return await fetchAddMember(workspaceId, { username, role })
  }

  async function removeMember(workspaceId: string, userId: string) {
    return await fetchRemoveMember(workspaceId, userId)
  }

  return {
    workspaces, currentWorkspace, isLoading,
    fetchWorkspaces: fetchAll, createWorkspace, setCurrentWorkspace, canManage,
    getMembers, addMember, removeMember
  }
})
