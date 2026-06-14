<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useMemoryStore } from '@/features/memory/store'
import MemoryList from '@/features/memory/components/MemoryList.vue'
import MemoryDetailDrawer from '@/features/memory/components/MemoryDetailDrawer.vue'
import MemoryDistribution from '@/features/memory/components/MemoryDistribution.vue'

type TabName = 'list' | 'distribution'
const VALID: TabName[] = ['list', 'distribution']

const route = useRoute()
const router = useRouter()
const memoryStore = useMemoryStore()

const activeTab = ref<TabName>(
  (VALID.includes(route.query.tab as TabName) ? (route.query.tab as TabName) : 'list')
)

const drawerOpen = ref(false)
const drawerKey = ref<string | null>(null)

function setTab(t: TabName) {
  activeTab.value = t
  router.replace({ query: { ...route.query, tab: t } })
}

// 浏览器前进/后退 → 反向同步
watch(() => route.query.tab, (t) => {
  if (t && VALID.includes(t as TabName)) {
    activeTab.value = t as TabName
  } else if (!t) {
    activeTab.value = 'list'
  }
})

onMounted(async () => {
  // Stats are used by the list tab's header; load once on mount.
  await memoryStore.loadStats()
  if (activeTab.value === 'list') {
    void memoryStore.loadList()
  }
})

// 切换到 list tab 时,如果还没加载过,做一次加载
watch(activeTab, (t) => {
  if (t === 'list' && memoryStore.memories.length === 0 && !memoryStore.isLoadingList) {
    void memoryStore.loadList()
  }
})

function openDetail(key: string) {
  drawerKey.value = key
  drawerOpen.value = true
}
function closeDetail() {
  drawerOpen.value = false
  drawerKey.value = null
}

// --- Stats header (driven by /memories/stats) ---
const stats = computed(() => memoryStore.stats)
const TYPE_LABEL: Record<string, string> = {
  preference: '偏好', fact: '事实', entity: '实体', event: '事件',
}
function typeLabel(t: string) { return TYPE_LABEL[t] || t }

// --- "+ 新建记忆" inline form ---
const showCreate = ref(false)
const newContent = ref('')
const newType = ref<'entity' | 'preference' | 'fact' | 'event'>('fact')
const newConfidence = ref(0.8)
const creating = ref(false)
const createError = ref<string | null>(null)

async function onCreate() {
  if (!newContent.value.trim()) return
  creating.value = true
  createError.value = null
  try {
    await memoryStore.createMemory({
      content: newContent.value.trim(),
      type: newType.value,
      confidence: newConfidence.value,
    })
    newContent.value = ''
    showCreate.value = false
  } catch (e: any) {
    createError.value = e?.message || '创建失败'
  } finally {
    creating.value = false
  }
}
</script>

<template>
  <div class="memory-view">
    <header class="head">
      <div>
        <h2>记忆管理</h2>
        <p class="muted">长期记忆跨会话保留。可在此查阅、编辑、删除、或手动新建。</p>
      </div>
      <button class="sage-btn-primary" @click="showCreate = !showCreate">
        {{ showCreate ? '取消' : '+ 新建记忆' }}
      </button>
    </header>

    <!-- Stats strip -->
    <div class="stats-strip" v-if="stats">
      <div class="stat-cell">
        <div class="num">{{ stats.total }}</div>
        <div class="lbl">总记忆数</div>
      </div>
      <div class="stat-cell" v-for="(count, t) in stats.types" :key="t">
        <div class="num">{{ count }}</div>
        <div class="lbl">{{ typeLabel(String(t)) }}</div>
      </div>
      <div class="stat-cell" v-for="(count, s) in stats.sources" :key="s">
        <div class="num">{{ count }}</div>
        <div class="lbl">来源 {{ s }}</div>
      </div>
    </div>

    <!-- Create form -->
    <div v-if="showCreate" class="create-form">
      <h4>新建记忆</h4>
      <textarea v-model="newContent" rows="3" placeholder="内容..."></textarea>
      <div class="form-row">
        <label>
          <span>类型</span>
          <select v-model="newType">
            <option value="fact">事实</option>
            <option value="preference">偏好</option>
            <option value="entity">实体</option>
            <option value="event">事件</option>
          </select>
        </label>
        <label>
          <span>置信度 {{ Math.round(newConfidence * 100) }}%</span>
          <input type="range" min="0" max="1" step="0.05" v-model.number="newConfidence" />
        </label>
        <button class="sage-btn-primary" @click="onCreate" :disabled="creating || !newContent.trim()">
          {{ creating ? '创建中…' : '保存' }}
        </button>
      </div>
      <p v-if="createError" class="form-err">{{ createError }}</p>
    </div>

    <!-- Tabs -->
    <nav class="tabs" role="tablist">
      <button
        v-for="t in (['list', 'distribution'] as TabName[])"
        :key="t"
        role="tab"
        :aria-selected="activeTab === t"
        class="tab"
        :class="{ active: activeTab === t }"
        @click="setTab(t)"
      >{{ t === 'list' ? '记忆列表' : '分布分析' }}</button>
    </nav>

    <div class="tab-content">
      <MemoryList v-if="activeTab === 'list'" @open-detail="openDetail" />
      <MemoryDistribution v-else @open-detail="openDetail" />
    </div>

    <MemoryDetailDrawer
      :open="drawerOpen"
      :memory-key="drawerKey"
      @close="closeDetail"
    />
  </div>
</template>

<style lang="scss" scoped>
.memory-view { max-width: 1100px; margin: 0 auto; padding: var(--space-lg); display: flex; flex-direction: column; gap: var(--space-md); }
.head {
  display: flex; justify-content: space-between; align-items: flex-start; gap: var(--space-md);
  h2 { margin: 0 0 4px; font-size: var(--text-2xl); }
  .muted { margin: 0; color: var(--sage-text-tertiary); font-size: var(--text-sm); }
}

.stats-strip {
  display: flex; gap: var(--space-md); flex-wrap: wrap;
  padding: var(--space-md);
  background: var(--sage-surface); border: 1px solid var(--sage-surface-active);
  border-radius: var(--radius-md);
}
.stat-cell { min-width: 90px; text-align: center; padding: 0 var(--space-sm); }
.stat-cell .num { font-size: var(--text-xl); font-weight: var(--font-bold); color: var(--sage-text-primary); }
.stat-cell .lbl { font-size: var(--text-xs); color: var(--sage-text-tertiary); margin-top: 2px; }

.create-form {
  background: var(--sage-surface); border: 1px solid var(--sage-surface-active);
  border-radius: var(--radius-md); padding: var(--space-md);
  display: flex; flex-direction: column; gap: var(--space-sm);
  h4 { margin: 0; font-size: var(--text-sm); color: var(--sage-text-tertiary); }
  textarea {
    width: 100%; padding: var(--space-sm); background: var(--sage-bg);
    border: 1px solid var(--sage-surface-active); border-radius: var(--radius-sm);
    color: var(--sage-text-primary); font-size: var(--text-sm); font-family: inherit; resize: vertical;
  }
  .form-row { display: flex; gap: var(--space-md); align-items: center; flex-wrap: wrap; }
  label { display: flex; flex-direction: column; gap: 4px; font-size: var(--text-xs); color: var(--sage-text-tertiary); }
  select, input[type="range"] {
    padding: 4px 8px; background: var(--sage-bg);
    border: 1px solid var(--sage-surface-active); border-radius: var(--radius-sm);
    color: var(--sage-text-primary); font-size: var(--text-sm);
  }
  input[type="range"] { width: 160px; padding: 0; }
  .form-err { color: var(--sage-error); font-size: var(--text-xs); margin: 0; }
}

.tabs {
  display: flex; gap: var(--space-xs);
  border-bottom: 1px solid var(--sage-surface-active);
  margin-top: var(--space-sm);
}
.tab {
  padding: var(--space-sm) var(--space-md);
  background: transparent; border: none; cursor: pointer;
  font-size: var(--text-sm); color: var(--sage-text-tertiary);
  border-bottom: 2px solid transparent; margin-bottom: -1px;
  &:hover { color: var(--sage-text-primary); }
  &.active { color: var(--sage-accent-light); border-bottom-color: var(--sage-accent); }
}
.tab-content { padding-top: var(--space-sm); }

.sage-btn-primary {
  padding: 8px 16px; background: var(--sage-accent); color: white;
  border-radius: var(--radius-md); font-size: var(--text-sm); cursor: pointer; border: none;
  &:hover:not(:disabled) { background: var(--sage-accent-light); }
  &:disabled { opacity: 0.5; cursor: not-allowed; }
}
</style>
