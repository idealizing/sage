<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useMemoryStore } from '@/features/memory/store'

const emit = defineEmits<{
  openDetail: [key: string]
}>()

const memoryStore = useMemoryStore()
const method = ref<'pca' | 'umap' | 'tsne'>('pca')
const loading = ref(false)
const canvasRef = ref<HTMLCanvasElement>()
const tooltip = ref<{ x: number; y: number; content: string; key: string } | null>(null)
const selectedKey = ref<string | null>(null)

const CLUSTER_COLORS = [
  '#5470c6', '#91cc75', '#fac858', '#ee6666', '#73c0de',
  '#3ba272', '#fc8452', '#9a60b4', '#ea7ccc', '#48b8d0',
]

const points = computed(() => memoryStore.points)

async function loadViz() {
  loading.value = true
  selectedKey.value = null
  try {
    await memoryStore.loadVisualization(method.value)
    await nextTick()
    drawScatter()
  } finally {
    loading.value = false
  }
}

onMounted(loadViz)
watch(method, loadViz)

function drawScatter() {
  const c = canvasRef.value
  if (!c || !points.value.length) return
  const ctx = c.getContext('2d')!
  const W = c.width = c.offsetWidth * 2
  const H = c.height = c.offsetHeight * 2
  ctx.scale(2, 2)
  ctx.clearRect(0, 0, W, H)

  const pad = 30
  const pw = c.offsetWidth - pad * 2
  const ph = c.offsetHeight - pad * 2

  ctx.strokeStyle = 'rgba(127,127,127,0.5)'
  ctx.lineWidth = 0.5
  ctx.beginPath()
  ctx.moveTo(pad, pad); ctx.lineTo(pad, pad + ph)
  ctx.lineTo(pad + pw, pad + ph)
  ctx.stroke()

  for (const p of points.value) {
    const cx = pad + p.x * pw
    const cy = pad + (1 - p.y) * ph
    const color = CLUSTER_COLORS[p.cluster % CLUSTER_COLORS.length] || '#999'
    const isSelected = p.memory_key === selectedKey.value
    ctx.fillStyle = color
    ctx.beginPath()
    ctx.arc(cx, cy, isSelected ? 8 : 4, 0, Math.PI * 2)
    ctx.fill()
    ctx.strokeStyle = isSelected ? 'rgba(0,0,0,0.9)' : 'rgba(0,0,0,0.3)'
    ctx.lineWidth = isSelected ? 2 : 0.5
    ctx.stroke()
  }
}

function onCanvasHover(e: MouseEvent) {
  const c = canvasRef.value
  if (!c) return
  const rect = c.getBoundingClientRect()
  const mx = (e.clientX - rect.left) / rect.width
  const my = 1 - (e.clientY - rect.top) / rect.height
  let closest: typeof points.value[number] | null = null
  let minDist = 0.05
  for (const p of points.value) {
    const dx = p.x - mx; const dy = p.y - my
    const d = Math.sqrt(dx * dx + dy * dy)
    if (d < minDist) { minDist = d; closest = p }
  }
  if (closest) {
    tooltip.value = {
      x: e.clientX - rect.left,
      y: e.clientY - rect.top,
      content: closest.content.slice(0, 80),
      key: closest.memory_key,
    }
  } else {
    tooltip.value = null
  }
}

function onCanvasClick() {
  if (tooltip.value) {
    selectedKey.value = tooltip.value.key
    drawScatter()
  }
}

function openSelected() {
  if (selectedKey.value) emit('openDetail', selectedKey.value)
}

const TYPE_LABEL: Record<string, string> = {
  entity: '实体', preference: '偏好', fact: '事实',
  event: '事件', unknown: '其他',
}
function typeLabel(t: string) { return TYPE_LABEL[t] || t }
</script>

<template>
  <div class="distribution-pane">
    <div class="viz-controls">
      <label class="method-pick">
        <span>降维方法</span>
        <select v-model="method">
          <option value="pca">PCA (最快)</option>
          <option value="umap">UMAP (效果好)</option>
          <option value="tsne">t-SNE (小数据)</option>
        </select>
      </label>
      <button class="sage-btn-primary" @click="loadViz" :disabled="loading">
        {{ loading ? '加载中…' : '重新计算' }}
      </button>
      <span class="hint">点击散点选中 → 详情面板出现 → 可跳转到完整详情</span>
    </div>

    <div v-if="points.length > 0" class="viz-layout">
      <div class="scatter-container" @mousemove="onCanvasHover" @mouseleave="tooltip = null" @click="onCanvasClick">
        <canvas ref="canvasRef" class="scatter-canvas" />
        <div
          v-if="tooltip"
          class="scatter-tooltip"
          :style="{ left: tooltip.x + 12 + 'px', top: tooltip.y - 8 + 'px' }"
        >{{ tooltip.content }}</div>
      </div>

      <aside class="node-panel">
        <h4>节点详情</h4>
        <div v-if="!selectedKey" class="placeholder">
          <p>点击左侧散点查看记忆内容。</p>
        </div>
        <div v-else class="node-body">
          <template v-for="p in points" :key="p.memory_key">
            <div v-if="p.memory_key === selectedKey">
              <div class="node-row">
                <span class="type-pill" :data-type="p.type">{{ typeLabel(p.type) }}</span>
                <span class="conf">{{ Math.round(p.confidence * 100) }}%</span>
              </div>
              <p class="node-content">{{ p.content }}</p>
              <p v-if="p.keyword" class="node-kw">关键词:{{ p.keyword }}</p>
              <button class="open-btn" @click="openSelected">查看完整详情 →</button>
            </div>
          </template>
        </div>
      </aside>
    </div>

    <div v-else-if="loading" class="empty-state"><p>计算中…</p></div>
    <div v-else class="empty-state">
      <p>暂无记忆可视化数据</p>
      <p class="muted">记忆列表有数据后,这里会展示分布散点。</p>
    </div>
  </div>
</template>

<style lang="scss" scoped>
.distribution-pane { display: flex; flex-direction: column; gap: var(--space-md); }

.viz-controls {
  display: flex; gap: var(--space-sm); align-items: center; flex-wrap: wrap;
  padding: var(--space-sm) var(--space-md);
  background: var(--sage-surface); border: 1px solid var(--sage-surface-active);
  border-radius: var(--radius-md);
}
.method-pick {
  display: flex; gap: var(--space-sm); align-items: center; font-size: var(--text-sm);
  select { padding: 6px 10px; background: var(--sage-bg);
    border: 1px solid var(--sage-surface-active); border-radius: var(--radius-sm);
    color: var(--sage-text-primary); font-size: var(--text-sm); }
}
.hint { font-size: var(--text-xs); color: var(--sage-text-tertiary); margin-left: auto; }

.viz-layout {
  display: grid; grid-template-columns: minmax(0, 1fr) 320px; gap: var(--space-md);
  @media (max-width: 920px) { grid-template-columns: 1fr; }
}

.scatter-container {
  position: relative; background: var(--sage-surface);
  border: 1px solid var(--sage-surface-active); border-radius: var(--radius-lg);
  overflow: hidden; min-height: 400px;
}
.scatter-canvas { width: 100%; height: 400px; display: block; cursor: crosshair; }
.scatter-tooltip {
  position: absolute; background: rgba(0, 0, 0, 0.85); color: #fff;
  padding: 4px 10px; border-radius: 4px; font-size: 12px; pointer-events: none; max-width: 300px;
}

.node-panel {
  background: var(--sage-surface); border: 1px solid var(--sage-surface-active);
  border-radius: var(--radius-md); padding: var(--space-md);
  h4 { margin: 0 0 var(--space-sm); font-size: var(--text-sm); color: var(--sage-text-tertiary); }
}
.placeholder { color: var(--sage-text-tertiary); font-size: var(--text-sm); }
.node-row { display: flex; align-items: center; gap: var(--space-sm); }
.conf { font-size: var(--text-xs); color: var(--sage-text-tertiary); margin-left: auto; }
.type-pill {
  font-size: var(--text-xs); padding: 2px 8px; border-radius: var(--radius-full);
  background: var(--sage-accent); color: white;
}
.node-content { margin: var(--space-sm) 0; font-size: var(--text-sm); color: var(--sage-text-primary); line-height: 1.5; }
.node-kw { font-size: var(--text-xs); color: var(--sage-accent-light); margin: 0 0 var(--space-sm); }
.open-btn {
  padding: 6px 12px; background: transparent; color: var(--sage-accent-light);
  border: 1px solid var(--sage-accent); border-radius: var(--radius-sm);
  font-size: var(--text-xs); cursor: pointer;
  &:hover { background: var(--sage-accent); color: white; }
}

.empty-state {
  padding: var(--space-3xl); text-align: center; color: var(--sage-text-tertiary);
  p { margin: 0 0 var(--space-xs); }
  p.muted { font-size: var(--text-xs); color: var(--sage-text-muted); }
}

.sage-btn-primary {
  padding: 6px 14px; background: var(--sage-accent); color: white;
  border-radius: var(--radius-md); font-size: var(--text-sm); cursor: pointer; border: none;
  &:hover:not(:disabled) { background: var(--sage-accent-light); }
  &:disabled { opacity: 0.5; cursor: not-allowed; }
}
</style>
