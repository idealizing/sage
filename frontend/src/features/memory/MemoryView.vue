<script setup lang="ts">
/**
 * MemoryView — 记忆管理主路由页。
 *
 * Phase 4 改造:
 *  - TYPE_LABEL 内联 → shared/utils/labels 的 typeLabel
 *  - "新建记忆" 按钮改 Button variant=primary size=sm
 *  - Tabs 改 Tabs 原语
 *  - inline sage-btn-primary / select / input 全部走 Input/Select 原语
 *  - 新建 / 错误用 Alert variant=info|error
 *  - getApiErrorMessage 统一错误归一
 *
 * rc.2 改造:
 *  - stats strip 加 active/forgotten/pinned 拆分
 *  - 新建表单加 lifecycle 区(永久 / TTL / 目标三种)
 */
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useMemoryStore } from '@/features/memory/store'
import type { MemoryType } from '@/features/memory/api'
import { typeLabel } from '@/shared/utils/labels'
import { Button, Tabs, Select, Alert } from '@/shared/components'
import type { TabItem } from '@/shared/components'
import { useToast } from '@/shared/composables/useToast'
import { getApiErrorMessage } from '@/shared/utils/error'
import type { SelectOption } from '@/shared/components'
import MemoryList from '@/features/memory/components/MemoryList.vue'
import MemoryDetailDrawer from '@/features/memory/components/MemoryDetailDrawer.vue'
import MemoryDistribution from '@/features/memory/components/MemoryDistribution.vue'

const route = useRoute()
const router = useRouter()
const memoryStore = useMemoryStore()
const toast = useToast()

type TabName = 'list' | 'distribution'
const VALID: TabName[] = ['list', 'distribution']

const activeTab = ref<TabName>(
  (VALID.includes(route.query.tab as TabName) ? (route.query.tab as TabName) : 'list')
)

const drawerOpen = ref(false)
const drawerKey = ref<string | null>(null)

watch(() => route.query.tab, (t) => {
  if (t && VALID.includes(t as TabName)) {
    activeTab.value = t as TabName
  } else if (!t) {
    activeTab.value = 'list'
  }
})

onMounted(async () => {
  await memoryStore.loadStats()
  if (activeTab.value === 'list') {
    void memoryStore.loadList()
  }
})

watch(activeTab, (t) => {
  if (t === 'list' && memoryStore.memories.length === 0 && !memoryStore.isLoadingList) {
    void memoryStore.loadList()
  }
  if (route.query.tab !== t) {
    router.replace({ query: { ...route.query, tab: t } })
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

const stats = computed(() => memoryStore.stats)

// "+ 新建记忆" inline form
const showCreate = ref(false)
const newContent = ref('')
const newType = ref<MemoryType>('fact')
const newConfidence = ref(0.8)
// rc.2:lifecycle 区 — 三选一
type LifecycleMode = 'permanent' | 'ttl' | 'goal'
const newLifecycleMode = ref<LifecycleMode>('permanent')
const newExpiresInDays = ref(7)
const newGoalDescription = ref('')
const newGoalMaxAgeDays = ref(90)
const creating = ref(false)
const createError = ref<string | null>(null)

const TYPE_OPTIONS: SelectOption[] = [
  { value: 'fact', label: '事实' },
  { value: 'preference', label: '偏好' },
  { value: 'entity', label: '实体' },
  { value: 'event', label: '事件' },
]

const LIFECYCLE_MODE_OPTIONS: SelectOption[] = [
  { value: 'permanent', label: '永久(默认)' },
  { value: 'ttl', label: 'TTL 自动遗忘' },
  { value: 'goal', label: '目标完成后遗忘(type=goal)' },
]

const tabs: TabItem[] = [
  { value: 'list', label: '记忆列表' },
  { value: 'distribution', label: '分布分析' },
]

// type=goal 与 lifecycle=goal 互绑定:lifecycle 切到 goal 时,自动改 type;
// type 切到 goal 时,自动改 lifecycle。避免后端 invariant 校验报错。
watch(newLifecycleMode, (m) => {
  if (m === 'goal') {
    newType.value = 'goal' as MemoryType
  } else if (newType.value === ('goal' as MemoryType)) {
    newType.value = 'fact'
  }
})

async function onCreate() {
  if (!newContent.value.trim()) return
  creating.value = true
  createError.value = null
  try {
    const payload: Parameters<typeof memoryStore.createMemory>[0] = {
      content: newContent.value.trim(),
      type: newType.value,
      confidence: newConfidence.value,
    }
    if (newLifecycleMode.value === 'ttl') {
      payload.expires_in_days = newExpiresInDays.value
    } else if (newLifecycleMode.value === 'goal') {
      if (!newGoalDescription.value.trim()) {
        throw new Error('目标记忆必须填写完成条件')
      }
      payload.forget_policy = {
        kind: 'goal',
        goal_description: newGoalDescription.value.trim(),
        completed: false,
        completed_at: null,
        max_age_days: newGoalMaxAgeDays.value,
      }
    }
    await memoryStore.createMemory(payload)
    // reset form
    newContent.value = ''
    newGoalDescription.value = ''
    newLifecycleMode.value = 'permanent'
    showCreate.value = false
    toast.success('已创建')
  } catch (e: unknown) {
    createError.value = getApiErrorMessage(e, '创建失败')
  } finally {
    creating.value = false
  }
}
</script>

<template>
  <div class="memory-view">
    <header class="memory-view__head">
      <div>
        <h2 class="memory-view__title">
          记忆管理
        </h2>
        <p class="memory-view__lede">
          长期记忆跨会话保留。可在此查阅、编辑、删除、或手动新建。
        </p>
      </div>
      <Button
        :variant="showCreate ? 'secondary' : 'primary'"
        size="sm"
        @click="showCreate = !showCreate"
      >
        {{ showCreate ? '取消' : '+ 新建记忆' }}
      </Button>
    </header>

    <!-- Stats strip(rc.2:加 active/forgotten/pinned 拆分)-->
    <div
      v-if="stats"
      class="memory-view__stats"
    >
      <div class="memory-view__stat">
        <div class="memory-view__stat-num numeric">
          {{ stats.active_total }}
        </div>
        <div class="memory-view__stat-lbl">
          活跃记忆
        </div>
      </div>
      <div
        v-if="stats.forgotten_total > 0"
        class="memory-view__stat memory-view__stat--muted"
      >
        <div class="memory-view__stat-num numeric">
          {{ stats.forgotten_total }}
        </div>
        <div class="memory-view__stat-lbl">
          已遗忘
        </div>
      </div>
      <div
        v-if="stats.pinned_count > 0"
        class="memory-view__stat"
      >
        <div class="memory-view__stat-num numeric">
          {{ stats.pinned_count }}
        </div>
        <div class="memory-view__stat-lbl">
          📌 已钉选
        </div>
      </div>
      <div
        v-for="(count, t) in stats.types"
        :key="t"
        class="memory-view__stat"
      >
        <div class="memory-view__stat-num numeric">
          {{ count }}
        </div>
        <div class="memory-view__stat-lbl">
          {{ typeLabel(String(t)) }}
        </div>
      </div>
      <div
        v-for="(count, s) in stats.sources"
        :key="s"
        class="memory-view__stat"
      >
        <div class="memory-view__stat-num numeric">
          {{ count }}
        </div>
        <div class="memory-view__stat-lbl">
          来源 {{ s }}
        </div>
      </div>
    </div>

    <!-- Create form -->
    <form
      v-if="showCreate"
      class="memory-view__create"
      @submit.prevent="onCreate"
    >
      <h4>新建记忆</h4>
      <textarea
        v-model="newContent"
        rows="3"
        class="memory-view__ta"
        placeholder="内容..."
      />
      <div class="memory-view__form-row">
        <label class="memory-view__field">
          <span class="memory-view__lbl">类型</span>
          <Select
            v-model="newType"
            :options="TYPE_OPTIONS"
            :disabled="newLifecycleMode === 'goal'"
          />
        </label>
        <label class="memory-view__field">
          <span class="memory-view__lbl">置信度 {{ Math.round(newConfidence * 100) }}%</span>
          <input
            v-model.number="newConfidence"
            class="memory-view__range"
            type="range"
            min="0"
            max="1"
            step="0.05"
          >
        </label>
        <label class="memory-view__field memory-view__field--lifecycle">
          <span class="memory-view__lbl">生命周期</span>
          <Select
            v-model="newLifecycleMode"
            :options="LIFECYCLE_MODE_OPTIONS"
          />
        </label>
      </div>

      <!-- TTL 子参数 -->
      <div
        v-if="newLifecycleMode === 'ttl'"
        class="memory-view__form-row"
      >
        <label class="memory-view__field">
          <span class="memory-view__lbl">过期天数</span>
          <input
            v-model.number="newExpiresInDays"
            type="number"
            min="1"
            class="memory-view__num"
          >
        </label>
      </div>

      <!-- Goal 子参数 -->
      <div
        v-if="newLifecycleMode === 'goal'"
        class="memory-view__form-row"
      >
        <label class="memory-view__field memory-view__field--wide">
          <span class="memory-view__lbl">完成条件(描述什么算"任务完成")</span>
          <input
            v-model="newGoalDescription"
            type="text"
            class="memory-view__num memory-view__num--wide"
            placeholder="例如:用户已购买牛奶"
          >
        </label>
        <label class="memory-view__field">
          <span class="memory-view__lbl">兜底天数</span>
          <input
            v-model.number="newGoalMaxAgeDays"
            type="number"
            min="1"
            class="memory-view__num"
          >
        </label>
      </div>

      <div class="memory-view__form-row memory-view__form-row--actions">
        <Button
          type="submit"
          variant="primary"
          size="sm"
          :loading="creating"
          :disabled="!newContent.trim()"
        >
          保存
        </Button>
      </div>
      <Alert
        v-if="createError"
        variant="error"
      >
        {{ createError }}
      </Alert>
    </form>

    <!-- Tabs -->
    <Tabs
      v-model="activeTab"
      :items="tabs"
    />

    <div class="memory-view__tab-content">
      <MemoryList
        v-if="activeTab === 'list'"
        @open-detail="openDetail"
      />
      <MemoryDistribution
        v-else
        @open-detail="openDetail"
      />
    </div>

    <MemoryDetailDrawer
      :open="drawerOpen"
      :memory-key="drawerKey"
      @close="closeDetail"
    />
  </div>
</template>

<style lang="scss" scoped>
.memory-view {
  max-width: 1100px;
  margin: 0 auto;
  padding: var(--space-lg);
  display: flex;
  flex-direction: column;
  gap: var(--space-md);
}

.memory-view__head {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: var(--space-md);
}
.memory-view__title {
  margin: 0 0 4px;
  font-family: var(--font-display);
  font-size: var(--text-2xl);
  line-height: var(--lh-tight);
  color: var(--color-text-heading);
}
.memory-view__lede {
  margin: 0;
  color: var(--color-text-tertiary);
  font-size: var(--text-sm);
}

.memory-view__stats {
  display: flex;
  gap: var(--space-md);
  flex-wrap: wrap;
  padding: var(--space-md);
  background: var(--color-bg-surface);
  border: 1px solid var(--color-hairline);
  border-radius: var(--radius-md);
}
.memory-view__stat {
  min-width: 90px;
  text-align: center;
  padding: 0 var(--space-sm);
}
.memory-view__stat--muted {
  opacity: 0.6;
}
.memory-view__stat-num {
  font-family: var(--font-display);
  font-size: var(--text-xl);
  font-weight: var(--font-bold);
  color: var(--color-text-primary);
}
.memory-view__stat-lbl {
  font-size: var(--text-xs);
  color: var(--color-text-tertiary);
  margin-top: 2px;
}

.memory-view__create {
  background: var(--color-bg-surface);
  border: 1px solid var(--color-hairline);
  border-radius: var(--radius-md);
  padding: var(--space-md);
  display: flex;
  flex-direction: column;
  gap: var(--space-sm);

  h4 {
    margin: 0;
    font-size: var(--text-sm);
    color: var(--color-text-tertiary);
  }
}
.memory-view__ta {
  width: 100%;
  padding: var(--space-sm);
  background: var(--color-bg-app);
  border: 1px solid var(--color-hairline);
  border-radius: var(--radius-sm);
  color: var(--color-text-primary);
  font-size: var(--text-sm);
  font-family: inherit;
  resize: vertical;
}
.memory-view__form-row {
  display: flex;
  gap: var(--space-md);
  align-items: flex-end;
  flex-wrap: wrap;
}
.memory-view__form-row--actions {
  justify-content: flex-end;
}
.memory-view__field {
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: var(--text-xs);
  color: var(--color-text-tertiary);
}
.memory-view__field--lifecycle {
  min-width: 180px;
}
.memory-view__field--wide {
  flex: 1;
  min-width: 240px;
}
.memory-view__lbl {
  font-size: var(--text-xs);
  color: var(--color-text-tertiary);
}
.memory-view__range {
  width: 160px;
}
.memory-view__num {
  padding: var(--space-xs) var(--space-sm);
  background: var(--color-bg-app);
  border: 1px solid var(--color-hairline);
  border-radius: var(--radius-sm);
  color: var(--color-text-primary);
  font-size: var(--text-sm);
  font-family: inherit;
  width: 90px;
}
.memory-view__num--wide {
  width: 100%;
}

.memory-view__tab-content {
  padding-top: var(--space-sm);
}
</style>
