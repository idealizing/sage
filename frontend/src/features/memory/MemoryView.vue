<script setup lang="ts">
import { onMounted, ref, nextTick } from 'vue'
import { useMemoryStore } from '@/features/memory/store'

const memoryStore = useMemoryStore()
const method = ref<'pca' | 'umap' | 'tsne'>('pca')
const loading = ref(false)
const canvasRef = ref<HTMLCanvasElement>()
const tooltip = ref<{ x: number; y: number; content: string } | null>(null)

onMounted(async () => {
  await memoryStore.loadStats()
})

async function loadViz() {
  loading.value = true
  try {
    await memoryStore.loadVisualization(method.value)
    await nextTick()
    drawScatter()
  } finally {
    loading.value = false
  }
}

const CLUSTER_COLORS = [
  '#5470c6', '#91cc75', '#fac858', '#ee6666', '#73c0de',
  '#3ba272', '#fc8452', '#9a60b4', '#ea7ccc', '#48b8d0'
]

function drawScatter() {
  const c = canvasRef.value
  if (!c || !memoryStore.memories.length) return
  const ctx = c.getContext('2d')!
  const W = c.width = c.offsetWidth * 2
  const H = c.height = c.offsetHeight * 2
  ctx.scale(2, 2)
  ctx.clearRect(0, 0, W, H)

  const pad = 30
  const pw = c.offsetWidth - pad * 2
  const ph = c.offsetHeight - pad * 2

  // 坐标轴
  ctx.strokeStyle = '#444'
  ctx.lineWidth = 0.5
  ctx.beginPath()
  ctx.moveTo(pad, pad); ctx.lineTo(pad, pad + ph)
  ctx.lineTo(pad + pw, pad + ph)
  ctx.stroke()

  // 画点
  const pts = memoryStore.memories
  for (const p of pts) {
    const cx = pad + p.x * pw
    const cy = pad + (1 - p.y) * ph
    const color = CLUSTER_COLORS[p.cluster % CLUSTER_COLORS.length] || '#999'
    ctx.fillStyle = color
    ctx.beginPath()
    ctx.arc(cx, cy, 4, 0, Math.PI * 2)
    ctx.fill()
    ctx.strokeStyle = 'rgba(0,0,0,0.3)'
    ctx.lineWidth = 0.5
    ctx.stroke()
  }
}

function onCanvasHover(e: MouseEvent) {
  const c = canvasRef.value
  if (!c) return
  const rect = c.getBoundingClientRect()
  const mx = (e.clientX - rect.left) / rect.width
  const my = 1 - (e.clientY - rect.top) / rect.height
  let closest = ''
  let minDist = 0.05
  for (const p of memoryStore.memories) {
    const dx = p.x - mx; const dy = p.y - my
    const d = Math.sqrt(dx * dx + dy * dy)
    if (d < minDist) { minDist = d; closest = p.content }
  }
  if (closest) {
    tooltip.value = { x: e.clientX - rect.left, y: e.clientY - rect.top, content: closest.slice(0, 80) }
  } else {
    tooltip.value = null
  }
}

function getTypeLabel(t: string) {
  const map: Record<string, string> = {
    entity: '实体', preference: '偏好', fact: '事实',
    event: '事件', unknown: '其他'
  }
  return map[t] || t
}
</script>

<template>
  <div class="memory-view">
    <div class="memory-header">
      <h2>记忆管理</h2>
    </div>

    <!-- Stats -->
    <div class="stats-cards" v-if="memoryStore.stats">
      <div class="stat-card">
        <div class="stat-value">{{ memoryStore.stats.total }}</div>
        <div class="stat-label">总记忆数</div>
      </div>
      <div class="stat-card" v-for="(count, type) in memoryStore.stats.types" :key="type">
        <div class="stat-value">{{ count }}</div>
        <div class="stat-label">{{ getTypeLabel(type) }}</div>
      </div>
    </div>
    <div v-else class="stats-loading">
      <p>加载记忆统计中...</p>
      <button class="sage-btn-primary" @click="memoryStore.loadStats()">重新加载</button>
    </div>

    <!-- Visualization -->
    <div class="viz-section" v-if="memoryStore.stats && memoryStore.stats.total > 0">
      <h3>记忆可视化</h3>
      <div class="viz-controls">
        <select v-model="method">
          <option value="pca">PCA (最快)</option>
          <option value="umap">UMAP (效果好)</option>
          <option value="tsne">t-SNE (小数据)</option>
        </select>
        <button class="sage-btn-primary" @click="loadViz" :disabled="loading">
          {{ loading ? '加载中...' : '加载可视化' }}
        </button>
      </div>

      <!-- Scatter plot -->
      <div class="scatter-container" v-if="memoryStore.memories.length > 0" @mousemove="onCanvasHover" @mouseleave="tooltip = null">
        <canvas ref="canvasRef" class="scatter-canvas" />
        <div v-if="tooltip" class="scatter-tooltip" :style="{ left: tooltip.x + 12 + 'px', top: tooltip.y - 8 + 'px' }">{{ tooltip.content }}</div>
      </div>

      <!-- Memory list -->
      <div class="memory-list" v-if="memoryStore.memories.length > 0">
        <div class="memory-count">共 {{ memoryStore.memories.length }} 条记忆</div>
        <div v-for="m in memoryStore.memories.slice(0, 50)" :key="m.memory_key" class="memory-item">
          <div class="memory-header">
            <span class="memory-type">{{ getTypeLabel(m.type) }}</span>
            <span class="memory-keyword" v-if="m.keyword">{{ m.keyword }}</span>
            <span class="memory-confidence">{{ (m.confidence * 100).toFixed(0) }}%</span>
          </div>
          <div class="memory-content">{{ m.content }}</div>
          <button class="memory-delete" @click="memoryStore.deleteMemory(m.memory_key)">删除</button>
        </div>
      </div>
      <div v-else-if="!loading" class="memory-empty">
        点击「加载可视化」查看记忆分布
      </div>
    </div>
  </div>
</template>

<style lang="scss" scoped>
.memory-view { max-width: 900px; margin: 0 auto; padding: var(--space-lg); }
.memory-header { margin-bottom: var(--space-xl); h2 { margin: 0; font-size: var(--text-2xl); } }

.stats-cards { display: flex; gap: var(--space-md); margin-bottom: var(--space-xl); flex-wrap: wrap; }
.stat-card {
  background: var(--sage-surface); border: 1px solid var(--sage-surface-active);
  border-radius: var(--radius-lg); padding: var(--space-lg); text-align: center;
  min-width: 100px;
  .stat-value { font-size: var(--text-2xl); font-weight: var(--font-bold); }
  .stat-label { font-size: var(--text-xs); color: var(--sage-text-tertiary); margin-top: 4px; }
}
.stats-loading { text-align: center; padding: var(--space-3xl); color: var(--sage-text-muted); }

.viz-section { margin-top: var(--space-xl); h3 { font-size: var(--text-lg); margin-bottom: var(--space-md); } }
.viz-controls { display: flex; gap: var(--space-sm); margin-bottom: var(--space-lg);
  select { padding: var(--space-sm); background: var(--sage-surface); border: 1px solid var(--sage-surface-active); border-radius: var(--radius-md); color: var(--sage-text-primary); }
}

.memory-count { font-size: var(--text-sm); color: var(--sage-text-tertiary); margin-bottom: var(--space-sm); }
.memory-list { display: flex; flex-direction: column; gap: var(--space-sm); }
.memory-item {
  background: var(--sage-surface); border: 1px solid var(--sage-surface-active);
  border-radius: var(--radius-md); padding: var(--space-md);
  position: relative;
}
.memory-header { display: flex; gap: var(--space-sm); align-items: center; margin-bottom: 4px; }
.memory-type { font-size: var(--text-xs); padding: 1px 6px; background: var(--sage-accent); color: white; border-radius: var(--radius-full); }
.memory-keyword { font-size: var(--text-xs); color: var(--sage-accent-light); }
.memory-confidence { font-size: var(--text-xs); color: var(--sage-text-muted); margin-left: auto; }
.memory-content { font-size: var(--text-sm); color: var(--sage-text-secondary); line-height: 1.5; }
.memory-delete {
  position: absolute; top: var(--space-sm); right: var(--space-sm);
  font-size: var(--text-xs); color: var(--sage-error); cursor: pointer;
  opacity: 0; transition: opacity 0.2s;
  &:hover { text-decoration: underline; }
}
.memory-item:hover .memory-delete { opacity: 1; }
.memory-empty { text-align: center; color: var(--sage-text-muted); padding: var(--space-xl); }

.sage-btn-primary {
  padding: var(--space-sm) var(--space-lg); background: var(--sage-accent); color: white;
  border-radius: var(--radius-md); font-size: var(--text-sm); cursor: pointer;
  &:hover:not(:disabled) { background: var(--sage-accent-light); }
  &:disabled { opacity: 0.5; cursor: not-allowed; }
}

.scatter-container { position: relative; margin-bottom: var(--space-lg); background: var(--sage-surface); border: 1px solid var(--sage-surface-active); border-radius: var(--radius-lg); overflow: hidden; }
.scatter-canvas { width: 100%; height: 400px; display: block; cursor: crosshair; }
.scatter-tooltip { position: absolute; background: rgba(0,0,0,0.85); color: #fff; padding: 4px 10px; border-radius: 4px; font-size: 12px; pointer-events: none; max-width: 300px; }
</style>
