<script setup lang="ts">
import { ref, onMounted, onUnmounted, inject } from 'vue'
import { useKnowledgeStore } from '@/features/knowledge/store'
import { useWorkspaceStore } from '@/features/workspace/store'

const knowledgeStore = useKnowledgeStore()
const workspaceStore = useWorkspaceStore()
const toastRef = inject<any>('toast')

const showCreateForm = ref(false)
const newKbName = ref('')
const newKbDesc = ref('')
const uploadingDocId = ref<string | null>(null)

onMounted(async () => {
  await workspaceStore.fetchWorkspaces()
  if (workspaceStore.currentWorkspace) {
    await knowledgeStore.fetchKnowledgeBases(workspaceStore.currentWorkspace.id)
  }
})

onUnmounted(() => { knowledgeStore.stopStatusPolling() })

async function handleCreateKB() {
  if (!newKbName.value.trim() || !workspaceStore.currentWorkspace) return
  try {
    await knowledgeStore.createKnowledgeBase(workspaceStore.currentWorkspace.id, newKbName.value, newKbDesc.value)
    toastRef?.value?.success('知识库已创建')
    showCreateForm.value = false
    newKbName.value = ''
    newKbDesc.value = ''
  } catch (e: any) { toastRef?.value?.error(e.message) }
}

async function handleDeleteKB(_id: string) {
  toastRef?.value?.info('后端暂不支持删除知识库')
}

async function handleUploadDoc(kbId: string, event: Event) {
  const file = (event.target as HTMLInputElement).files?.[0]
  if (!file) return
  uploadingDocId.value = kbId
  try {
    await knowledgeStore.uploadDocument(kbId, file)
    toastRef?.value?.success('文档已上传，处理中...')
  } catch (e: any) { toastRef?.value?.error(e.message) }
  finally { uploadingDocId.value = null }
}

async function handleDeleteDoc(docId: string) {
  await knowledgeStore.deleteDocument(docId)
  toastRef?.value?.success('文档已删除')
}

function getStatusClass(status: string) {
  return { uploading: 'status-uploading', queued: 'status-queued', processing: 'status-processing', ready: 'status-ready', failed: 'status-failed' }[status] || ''
}
</script>

<template>
  <div class="kb-view">
    <div class="kb-header">
      <h2>知识库管理</h2>
      <button class="sage-btn-primary" @click="showCreateForm = true">+ 创建知识库</button>
    </div>

    <!-- Workspace selector -->
    <div v-if="workspaceStore.workspaces.length > 0" class="workspace-selector">
      <label>当前工作空间:</label>
      <select :value="workspaceStore.currentWorkspace?.id" @change="(e) => { const id = (e.target as HTMLSelectElement).value; workspaceStore.setCurrentWorkspace(id); knowledgeStore.fetchKnowledgeBases(id) }">
        <option v-for="ws in workspaceStore.workspaces" :key="ws.id" :value="ws.id">{{ ws.name }} ({{ ws.role }})</option>
      </select>
      <button class="sage-btn-ghost" @click="workspaceStore.createWorkspace('新工作空间', `ws-${Date.now()}`).then(() => toastRef?.value?.success('已创建'))">+ 新建</button>
    </div>

    <!-- Create form -->
    <div v-if="showCreateForm" class="kb-form-card">
      <h3>创建知识库</h3>
      <div class="form-group"><label>名称</label><input v-model="newKbName" placeholder="知识库名称" /></div>
      <div class="form-group"><label>描述</label><textarea v-model="newKbDesc" rows="2" placeholder="可选描述" /></div>
      <div class="form-actions">
        <button class="sage-btn-secondary" @click="showCreateForm = false">取消</button>
        <button class="sage-btn-primary" @click="handleCreateKB">创建</button>
      </div>
    </div>

    <!-- Knowledge base list -->
    <div class="kb-list">
      <div v-for="kb in knowledgeStore.knowledgeBases" :key="kb.id" class="kb-card" :class="{ expanded: knowledgeStore.currentKB?.id === kb.id }">
        <div class="kb-header" @click="knowledgeStore.selectKB(kb)">
          <div class="kb-info">
            <div class="kb-name">{{ kb.name }}</div>
            <div class="kb-meta">
              <span>{{ kb.description || '暂无描述' }}</span>
              <span class="divider">•</span>
              <span>{{ kb.document_count || 0 }} 文档</span>
            </div>
          </div>
          <div class="kb-actions" @click.stop>
            <button class="action-btn danger" @click="handleDeleteKB(kb.id)">删除</button>
          </div>
        </div>
        <div v-if="knowledgeStore.currentKB?.id === kb.id" class="kb-body">
          <div class="upload-section">
            <label class="upload-btn">
              <input type="file" accept=".pdf,.docx,.txt,.md,.html" @change="handleUploadDoc(kb.id, $event)" :disabled="uploadingDocId === kb.id" />
              {{ uploadingDocId === kb.id ? '上传中...' : '+ 上传文档' }}
            </label>
            <span class="upload-hint">支持 PDF, DOCX, TXT, MD, HTML</span>
          </div>
          <div v-if="knowledgeStore.documents.length > 0" class="doc-list">
            <div v-for="doc in knowledgeStore.documents" :key="doc.id" class="doc-item">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/></svg>
              <span class="doc-name">{{ doc.filename }}</span>
              <span class="doc-status" :class="getStatusClass(doc.status)">{{ { uploading: '上传中', queued: '排队中', processing: '处理中', ready: '就绪', failed: '失败' }[doc.status] || doc.status }}</span>
              <div v-if="doc.status === 'processing' && doc.job_progress" class="doc-progress">{{ doc.job_progress }}%</div>
              <button v-if="doc.status === 'failed'" class="action-btn sm" @click="knowledgeStore.reindexDocument(doc.id)">重试</button>
              <button class="action-btn danger sm" @click="handleDeleteDoc(doc.id)">删除</button>
            </div>
          </div>
          <div v-else class="doc-empty">暂无文档，点击上方按钮上传</div>
        </div>
      </div>
      <div v-if="knowledgeStore.knowledgeBases.length === 0" class="kb-empty">暂无知识库</div>
    </div>
  </div>
</template>

<style lang="scss" scoped>
.kb-view { max-width: 900px; margin: 0 auto; }
.kb-header { display: flex; align-items: center; justify-content: space-between; margin-bottom: var(--space-xl); h2 { margin: 0; font-size: var(--text-2xl); } }
.sage-btn-primary { padding: var(--space-sm) var(--space-lg); background: var(--sage-accent); color: white; border-radius: var(--radius-md); font-size: var(--text-sm); cursor: pointer; &:hover { background: var(--sage-accent-light); } }
.sage-btn-secondary { padding: var(--space-sm) var(--space-lg); background: var(--sage-surface-active); color: var(--sage-text-primary); border-radius: var(--radius-md); font-size: var(--text-sm); cursor: pointer; }
.sage-btn-ghost { padding: var(--space-xs) var(--space-sm); background: transparent; color: var(--sage-accent-light); font-size: var(--text-sm); cursor: pointer; }

.workspace-selector { display: flex; align-items: center; gap: var(--space-sm); margin-bottom: var(--space-lg); padding: var(--space-md); background: var(--sage-surface); border-radius: var(--radius-md);
  label { font-size: var(--text-sm); color: var(--sage-text-secondary); }
  select { flex: 1; padding: var(--space-xs) var(--space-sm); background: var(--sage-surface-hover); border: 1px solid var(--sage-surface-active); border-radius: var(--radius-sm); color: var(--sage-text-primary); }
}

.kb-form-card { background: var(--sage-surface); border: 1px solid var(--sage-surface-active); border-radius: var(--radius-lg); padding: var(--space-xl); margin-bottom: var(--space-xl);
  h3 { margin: 0 0 var(--space-lg); }
}
.form-group { margin-bottom: var(--space-md);
  label { display: block; font-size: var(--text-sm); color: var(--sage-text-secondary); margin-bottom: var(--space-xs); }
  input, textarea { width: 100%; padding: var(--space-sm) var(--space-md); background: var(--sage-surface-hover); border: 1px solid var(--sage-surface-active); border-radius: var(--radius-md); color: var(--sage-text-primary); font-family: inherit;
    &:focus { outline: none; border-color: var(--sage-accent); }
  }
}
.form-actions { display: flex; gap: var(--space-sm); justify-content: flex-end; }

.kb-card { background: var(--sage-surface); border: 1px solid var(--sage-surface-active); border-radius: var(--radius-lg); margin-bottom: var(--space-md); overflow: hidden;
  &:hover { border-color: var(--sage-accent); }
  &.expanded { border-color: var(--sage-accent); }
}
.kb-header { display: flex; justify-content: space-between; align-items: center; padding: var(--space-lg); cursor: pointer; }
.kb-name { font-weight: var(--font-semibold); margin-bottom: 4px; }
.kb-meta { display: flex; align-items: center; gap: var(--space-xs); font-size: var(--text-xs); color: var(--sage-text-tertiary); }
.divider { color: var(--sage-text-muted); }
.kb-actions { display: flex; gap: var(--space-sm); }
.action-btn { padding: 4px 10px; border-radius: var(--radius-sm); font-size: var(--text-xs); cursor: pointer; background: var(--sage-surface-active); color: var(--sage-text-primary); &:hover { background: var(--sage-surface-hover); } &.danger { color: var(--sage-error); &:hover { background: rgba(239, 68, 68, 0.1); } } &.sm { padding: 2px 8px; font-size: 11px; } }

.kb-body { border-top: 1px solid var(--sage-surface-active); padding: var(--space-lg); }
.upload-section { display: flex; align-items: center; gap: var(--space-md); margin-bottom: var(--space-lg); }
.upload-btn { display: inline-flex; padding: var(--space-sm) var(--space-md); background: var(--sage-accent); color: white; border-radius: var(--radius-md); font-size: var(--text-sm); cursor: pointer;
  input { display: none; }
  &:hover { background: var(--sage-accent-light); }
  &:has(input:disabled) { opacity: 0.6; cursor: not-allowed; }
}
.upload-hint { font-size: var(--text-xs); color: var(--sage-text-muted); }

.doc-list { display: flex; flex-direction: column; gap: var(--space-sm); }
.doc-item { display: flex; align-items: center; gap: var(--space-sm); padding: var(--space-sm); background: var(--sage-surface-hover); border-radius: var(--radius-sm);
  svg { color: var(--sage-text-muted); flex-shrink: 0; }
}
.doc-name { flex: 1; font-size: var(--text-sm); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.doc-status { font-size: var(--text-xs); padding: 2px 8px; border-radius: var(--radius-full);
  &.status-uploading, &.status-queued { background: var(--sage-info); color: white; }
  &.status-processing { background: var(--sage-warning); color: #1a1a1f; }
  &.status-ready { background: var(--sage-success); color: white; }
  &.status-failed { background: var(--sage-error); color: white; }
}
.doc-progress { font-size: var(--text-xs); color: var(--sage-accent-light); min-width: 40px; }

.doc-empty { text-align: center; color: var(--sage-text-muted); font-size: var(--text-sm); padding: var(--space-lg); }
.kb-empty { text-align: center; color: var(--sage-text-muted); padding: var(--space-3xl); }
</style>