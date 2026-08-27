<script setup lang="ts">
import { ref, onMounted, onUnmounted, nextTick, computed } from 'vue'
import { useRoute } from 'vue-router'
import { apiGet } from '../lib/api'
import { ProjectSocket } from '../lib/ws'
import type { ProjectDetail, Stage, Worker, ChatMessage, RuntimeLog, ResourceUsage, WSEvent } from '../types'
import { WORKER_LABELS, STAGE_LABELS } from '../types'

const route = useRoute()
const projectId = Number(route.params.id)

const stages = ref<Stage[]>([])
const workers = ref<Worker[]>([])
const messages = ref<ChatMessage[]>([])
const logs = ref<RuntimeLog[]>([])
const resources = ref<ResourceUsage[]>([])
const connected = ref(false)
const loading = ref(true)
const error = ref('')
const projectStatus = ref('')

const logContainer = ref<HTMLElement | null>(null)
const msgContainer = ref<HTMLElement | null>(null)
let socket: ProjectSocket | null = null

const STAGE_ORDER = ['environment_scan', 'code_analysis', 'vulnerability_verify', 'report_generate', 'done'] as const

const latestResource = computed(() => resources.value[resources.value.length - 1] || null)

const totalTokens = computed(() => {
  return workers.value.reduce((sum, w) => sum + (w.token_count || 0), 0)
})

async function loadData(showLoading = true) {
  if (showLoading) loading.value = true
  error.value = ''
  try {
    const [p, s, w, m, l, r] = await Promise.all([
      apiGet<ProjectDetail>(`/projects/${projectId}`),
      apiGet<Stage[]>(`/projects/${projectId}/stages`),
      apiGet<Worker[]>(`/projects/${projectId}/workers`),
      apiGet<ChatMessage[]>(`/projects/${projectId}/messages`),
      apiGet<RuntimeLog[]>(`/projects/${projectId}/logs`),
      apiGet<ResourceUsage[]>(`/projects/${projectId}/resources`),
    ])
    projectStatus.value = p.status
    stages.value = s
    workers.value = w
    messages.value = m
    logs.value = l
    resources.value = r
    await nextTick()
    scrollToBottom()
  } catch (e: unknown) {
    error.value = e instanceof Error ? e.message : '加载失败'
  } finally {
    if (showLoading) loading.value = false
  }
}

function scrollToBottom() {
  if (logContainer.value) {
    logContainer.value.scrollTop = logContainer.value.scrollHeight
  }
  if (msgContainer.value) {
    msgContainer.value.scrollTop = msgContainer.value.scrollHeight
  }
}

function onWSEvent(ev: WSEvent) {
  switch (ev.type) {
    case 'project_status': {
      const d = ev.data as { status?: string }
      if (d.status) projectStatus.value = d.status
      break
    }
    case 'stage_status': {
      const d = ev.data as { stage_name?: string; status?: string; started_at?: string; finished_at?: string }
      if (!d.stage_name) break
      const idx = stages.value.findIndex(s => s.stage_name === d.stage_name)
      if (idx >= 0) {
        stages.value[idx] = {
          ...stages.value[idx],
          status: d.status as Stage['status'],
          started_at: d.started_at ?? stages.value[idx].started_at,
          finished_at: d.finished_at ?? stages.value[idx].finished_at,
        }
      } else {
        stages.value.push({
          id: Date.now(),
          stage_name: d.stage_name as Stage['stage_name'],
          status: d.status as Stage['status'],
          started_at: d.started_at ?? null,
          finished_at: d.finished_at ?? null,
        })
      }
      break
    }
    case 'worker_status': {
      const d = ev.data as { worker_role?: string; status?: string; error_message?: string; token_count?: number }
      const idx = workers.value.findIndex(w => w.worker_role === d.worker_role)
      if (idx >= 0) {
        workers.value[idx] = { ...workers.value[idx], status: d.status as Worker['status'], error_message: d.error_message ?? null, token_count: d.token_count ?? null }
      } else if (d.worker_role) {
        workers.value.push({
          id: Date.now(),
          worker_role: d.worker_role as Worker['worker_role'],
          status: d.status as Worker['status'],
          started_at: null,
          finished_at: null,
          error_message: d.error_message ?? null,
          token_count: d.token_count ?? null,
        })
      }
      break
    }
    case 'chat_message': {
      const d = ev.data as unknown as ChatMessage
      messages.value.push(d)
      nextTick(scrollToBottom)
      break
    }
    case 'runtime_log': {
      const d = ev.data as unknown as RuntimeLog
      logs.value.push(d)
      nextTick(scrollToBottom)
      break
    }
    case 'resource_usage': {
      const d = ev.data as unknown as ResourceUsage
      resources.value.push(d)
      if (resources.value.length > 100) resources.value.shift()
      break
    }
    case 'vulnerability_found': {
      // Handled via project detail page; monitor shows it via worker messages
      break
    }
    case 'report_ready': {
      // Report page will pick this up; monitor shows the chat message
      break
    }
  }
}

function stageIcon(status: string) {
  switch (status) {
    case 'success': return '✅'
    case 'running': return '⏳'
    case 'failed': return '❌'
    case 'stopped': return '⏹'
    default: return '⬜'
  }
}

function logLevelClass(level: string) {
  return `log-${level}`
}

function formatTime(iso: string | null) {
  if (!iso) return ''
  return new Date(iso).toLocaleTimeString('zh-CN')
}

onMounted(async () => {
  await loadData()
  socket = new ProjectSocket(projectId)
  socket.onEvent(onWSEvent)
  socket.onConnectionChange((value) => {
    connected.value = value
    if (value) void loadData(false)
  })
  socket.connect()
})

onUnmounted(() => {
  socket?.close()
})
</script>

<template>
  <div class="monitor-page">
    <div class="page-header">
      <h2>实时监控</h2>
      <div class="header-right">
        <span v-if="projectStatus" class="status-badge" :class="`status-${projectStatus}`">
          {{ projectStatus }}
        </span>
        <span :class="['conn-dot', { online: connected }]">
          {{ connected ? '已连接' : '未连接' }}
        </span>
      </div>
    </div>

    <div v-if="loading" class="state-box">
      <div class="spinner" />
      <p>加载中...</p>
    </div>

    <div v-else-if="error" class="state-box state-error">
      <p>{{ error }}</p>
      <button class="btn-secondary" @click="loadData()">重试</button>
    </div>

    <template v-else>
      <!-- Pipeline Stages -->
      <div class="stages-section">
        <div v-for="stageName in STAGE_ORDER" :key="stageName" class="stage-item">
          <div class="stage-icon">{{ stageIcon(stages.find(s => s.stage_name === stageName)?.status || 'pending') }}</div>
          <div class="stage-label">{{ STAGE_LABELS[stageName] }}</div>
          <div v-if="stageName !== 'done'" class="stage-arrow">→</div>
        </div>
      </div>

      <!-- Workers Grid -->
      <div class="workers-section">
        <div v-for="w in workers" :key="w.id" :class="['worker-card', `worker-${w.status}`]">
          <div class="worker-icon">🤖</div>
          <div class="worker-info">
            <div class="worker-role">{{ WORKER_LABELS[w.worker_role] }}</div>
            <div class="worker-status">{{ w.status }}</div>
          </div>
          <div v-if="w.token_count" class="worker-tokens">{{ w.token_count }} tok</div>
        </div>
      </div>

      <!-- Main Content -->
      <div class="monitor-body">
        <!-- Messages -->
        <div class="panel messages-panel">
          <div class="panel-header">💬 Agent 消息</div>
          <div ref="msgContainer" class="panel-body scroll-area">
            <div v-if="messages.length === 0" class="empty-text">暂无消息</div>
            <div v-for="m in messages" :key="m.id" class="msg-bubble">
              <span class="msg-sender">{{ m.sender }}</span>
              <span class="msg-time">{{ formatTime(m.created_at) }}</span>
              <p class="msg-content">{{ m.content }}</p>
            </div>
          </div>
        </div>

        <!-- Logs -->
        <div class="panel logs-panel">
          <div class="panel-header">📋 运行日志</div>
          <div ref="logContainer" class="panel-body scroll-area log-terminal">
            <div v-if="logs.length === 0" class="empty-text">暂无日志</div>
            <div v-for="l in logs" :key="l.id" :class="['log-line', logLevelClass(l.level)]">
              <span class="log-time">{{ formatTime(l.created_at) }}</span>
              <span class="log-level">[{{ l.level.toUpperCase() }}]</span>
              <span class="log-msg">{{ l.message }}</span>
            </div>
          </div>
        </div>
      </div>

      <!-- Resources -->
      <div class="resources-bar">
        <div class="resource-item">
          <span class="res-label">CPU</span>
          <span class="res-value">{{ latestResource?.cpu_percent?.toFixed(1) ?? '-' }}%</span>
          <div class="res-bar">
            <div class="res-fill" :style="{ width: (latestResource?.cpu_percent ?? 0) + '%' }" />
          </div>
        </div>
        <div class="resource-item">
          <span class="res-label">内存</span>
          <span class="res-value">{{ latestResource?.memory_mb?.toFixed(0) ?? '-' }} MB</span>
          <div class="res-bar">
            <div class="res-fill mem" :style="{ width: Math.min((latestResource?.memory_mb ?? 0) / 10, 100) + '%' }" />
          </div>
        </div>
        <div class="resource-item">
          <span class="res-label">Token 总量</span>
          <span class="res-value">{{ totalTokens.toLocaleString() }}</span>
          <div class="res-bar">
            <div class="res-fill tokens" :style="{ width: Math.min(totalTokens / 5000, 100) + '%' }" />
          </div>
        </div>
      </div>
    </template>
  </div>
</template>

<style scoped>
.monitor-page {
  max-width: 1200px;
}

.page-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 16px;
}

.page-header h2 {
  font-size: 20px;
  color: #111827;
  margin: 0;
}

.header-right {
  display: flex;
  align-items: center;
  gap: 12px;
}

.status-badge {
  font-size: 12px;
  padding: 2px 8px;
  border-radius: 10px;
  font-weight: 500;
}

.status-running { background: #DBEAFE; color: #1D4ED8; }
.status-completed { background: #D1FAE5; color: #065F46; }
.status-failed { background: #FEE2E2; color: #991B1B; }
.status-stopped { background: #FEF3C7; color: #92400E; }

.conn-dot {
  font-size: 12px;
  color: #6B7280;
  display: flex;
  align-items: center;
  gap: 6px;
}

.conn-dot::before {
  content: '';
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: #DC2626;
}

.conn-dot.online::before {
  background: #16A34A;
}

.state-box {
  text-align: center;
  padding: 60px 20px;
  color: #6B7280;
}

.state-error {
  color: #DC2626;
}

.btn-secondary {
  background: #fff;
  color: #374151;
  border: 1px solid #E5E7EB;
  padding: 6px 14px;
  border-radius: 6px;
  font-size: 13px;
  cursor: pointer;
}

.spinner {
  width: 32px;
  height: 32px;
  border: 3px solid #E5E7EB;
  border-top-color: #0F766E;
  border-radius: 50%;
  animation: spin 0.8s linear infinite;
  margin: 0 auto 12px;
}

@keyframes spin {
  to { transform: rotate(360deg); }
}

/* Pipeline stages */
.stages-section {
  display: flex;
  align-items: center;
  gap: 4px;
  background: #fff;
  border: 1px solid #E5E7EB;
  border-radius: 8px;
  padding: 12px 16px;
  margin-bottom: 16px;
  overflow-x: auto;
}

.stage-item {
  display: flex;
  align-items: center;
  gap: 6px;
  white-space: nowrap;
}

.stage-icon {
  font-size: 16px;
}

.stage-label {
  font-size: 12px;
  color: #374151;
  font-weight: 500;
}

.stage-arrow {
  color: #D1D5DB;
  margin: 0 4px;
}

.workers-section {
  display: grid;
  grid-template-columns: repeat(6, 1fr);
  gap: 8px;
  margin-bottom: 16px;
}

.worker-card {
  background: #fff;
  border: 1px solid #E5E7EB;
  border-radius: 6px;
  padding: 10px 12px;
  display: flex;
  align-items: center;
  gap: 8px;
}

.worker-running { border-color: #BFDBFE; background: #EFF6FF; }
.worker-success { border-color: #BBF7D0; background: #F0FDF4; }
.worker-failed { border-color: #FECACA; background: #FEF2F2; }

.worker-icon { font-size: 18px; }
.worker-role { font-size: 12px; font-weight: 500; color: #111827; }
.worker-status { font-size: 11px; color: #6B7280; }
.worker-tokens { font-size: 11px; color: #0F766E; margin-left: auto; }

.monitor-body {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 16px;
  margin-bottom: 16px;
}

.panel {
  background: #fff;
  border: 1px solid #E5E7EB;
  border-radius: 8px;
  overflow: hidden;
}

.panel-header {
  padding: 10px 16px;
  font-size: 13px;
  font-weight: 500;
  color: #374151;
  border-bottom: 1px solid #E5E7EB;
  background: #F9FAFB;
}

.panel-body {
  padding: 12px 16px;
}

.scroll-area {
  height: 320px;
  overflow-y: auto;
}

.empty-text {
  color: #9CA3AF;
  font-size: 13px;
  text-align: center;
  padding: 40px 0;
}

.msg-bubble {
  margin-bottom: 12px;
}

.msg-sender {
  font-size: 12px;
  font-weight: 500;
  color: #0F766E;
  margin-right: 8px;
}

.msg-time {
  font-size: 11px;
  color: #9CA3AF;
}

.msg-content {
  font-size: 13px;
  color: #374151;
  margin: 2px 0 0;
  line-height: 1.5;
}

.log-terminal {
  font-family: 'Consolas', 'Monaco', monospace;
  font-size: 12px;
}

.log-line {
  padding: 2px 0;
  display: flex;
  gap: 8px;
}

.log-time { color: #9CA3AF; white-space: nowrap; }
.log-level { font-weight: 500; white-space: nowrap; }
.log-msg { color: #374151; word-break: break-all; }

.log-info .log-level { color: #2563EB; }
.log-warning .log-level { color: #D97706; }
.log-error .log-level { color: #DC2626; }
.log-debug .log-level { color: #6B7280; }

.resources-bar {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 16px;
  background: #fff;
  border: 1px solid #E5E7EB;
  border-radius: 8px;
  padding: 12px 16px;
}

.resource-item {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.res-label { font-size: 12px; color: #6B7280; }
.res-value { font-size: 14px; font-weight: 500; color: #111827; }

.res-bar {
  height: 4px;
  background: #E5E7EB;
  border-radius: 2px;
  overflow: hidden;
}

.res-fill {
  height: 100%;
  background: #0F766E;
  border-radius: 2px;
  transition: width 0.5s;
}

.res-fill.mem { background: #2563EB; }
.res-fill.tokens { background: #7C3AED; }
</style>
