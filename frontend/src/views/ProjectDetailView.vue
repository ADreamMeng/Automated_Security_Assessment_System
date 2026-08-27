<script setup lang="ts">
import { ref, onMounted, onUnmounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { apiGet, apiPost, ApiError } from '../lib/api'
import { ProjectSocket } from '../lib/ws'
import type { ProjectDetail, Stage, Worker, VulnerabilityListItem, AttackPathListItem } from '../types'
import { STATUS_LABELS, STAGE_LABELS, WORKER_LABELS } from '../types'

const route = useRoute()
const router = useRouter()
const projectId = Number(route.params.id)

const project = ref<ProjectDetail | null>(null)
const stages = ref<Stage[]>([])
const workers = ref<Worker[]>([])
const vulnCount = ref(0)
const pathCount = ref(0)
const reportExists = ref(false)
const loading = ref(true)
const error = ref('')
const actionLoading = ref(false)

let socket: ProjectSocket | null = null

async function loadAll() {
  loading.value = true
  error.value = ''
  try {
    const [p, s, w, vulns, paths] = await Promise.all([
      apiGet<ProjectDetail>(`/projects/${projectId}`),
      apiGet<Stage[]>(`/projects/${projectId}/stages`),
      apiGet<Worker[]>(`/projects/${projectId}/workers`),
      apiGet<VulnerabilityListItem[]>(`/projects/${projectId}/vulnerabilities`),
      apiGet<AttackPathListItem[]>(`/projects/${projectId}/attack-paths`),
    ])
    project.value = p
    stages.value = s
    workers.value = w
    vulnCount.value = vulns.length
    pathCount.value = paths.length
    // Check if report exists
    try {
      await apiGet(`/projects/${projectId}/report`)
      reportExists.value = true
    } catch {
      reportExists.value = false
    }
  } catch (e: unknown) {
    error.value = e instanceof Error ? e.message : '加载失败'
  } finally {
    loading.value = false
  }
}

async function handleStart() {
  actionLoading.value = true
  try {
    await apiPost(`/projects/${projectId}/start`)
    await loadAll()
  } catch (e: unknown) {
    const msg = e instanceof ApiError ? e.detail : '启动失败'
    alert(msg)
  } finally {
    actionLoading.value = false
  }
}

async function handleStop() {
  if (!confirm('确定停止该项目？已有结果将保留。')) return
  actionLoading.value = true
  try {
    await apiPost(`/projects/${projectId}/stop`)
    await loadAll()
  } catch (e: unknown) {
    const msg = e instanceof ApiError ? e.detail : '停止失败'
    alert(msg)
  } finally {
    actionLoading.value = false
  }
}

function stageStatus(name: string) {
  const s = stages.value.find(st => st.stage_name === name)
  return s?.status || 'pending'
}

function formatDate(iso: string | null) {
  if (!iso) return '-'
  return new Date(iso).toLocaleString('zh-CN')
}

onMounted(() => {
  loadAll()
  socket = new ProjectSocket(projectId)
  socket.onEvent((ev) => {
    if (ev.type === 'project_status' || ev.type === 'stage_status' || ev.type === 'worker_status') {
      loadAll()
    }
  })
  socket.connect()
})

onUnmounted(() => {
  socket?.close()
})
</script>

<template>
  <div class="project-detail">
    <div class="page-header">
      <div>
        <h2 v-if="project">{{ project.project_name }}</h2>
        <h2 v-else>项目详情</h2>
      </div>
      <div class="header-actions">
        <button class="btn-secondary" @click="router.back()">返回</button>
        <button
          v-if="project && project.status !== 'running'"
          class="btn-primary"
          :disabled="actionLoading"
          @click="handleStart"
        >
          {{ actionLoading ? '处理中...' : '启动评估' }}
        </button>
        <button
          v-if="project && project.status === 'running'"
          class="btn-danger"
          :disabled="actionLoading"
          @click="handleStop"
        >
          {{ actionLoading ? '处理中...' : '停止' }}
        </button>
      </div>
    </div>

    <!-- Loading -->
    <div v-if="loading" class="state-box">
      <div class="spinner" />
      <p>加载中...</p>
    </div>

    <!-- Error -->
    <div v-else-if="error" class="state-box state-error">
      <p>{{ error }}</p>
      <button class="btn-secondary" @click="loadAll">重试</button>
    </div>

    <template v-else-if="project">
      <!-- Basic Info Card -->
      <div class="info-card">
        <div class="info-row">
          <span class="info-label">状态</span>
          <span :class="['status-tag', `status-${project.status}`]">
            {{ STATUS_LABELS[project.status] }}
          </span>
        </div>
        <div class="info-row">
          <span class="info-label">来源</span>
          <span>{{ project.source_type === 'upload' ? 'ZIP 上传' : 'Git 克隆' }}</span>
        </div>
        <div v-if="project.source_url" class="info-row">
          <span class="info-label">仓库地址</span>
          <span class="mono">{{ project.source_url }}</span>
        </div>
        <div v-if="project.task_content" class="info-row">
          <span class="info-label">任务说明</span>
          <span>{{ project.task_content }}</span>
        </div>
        <div class="info-row">
          <span class="info-label">创建时间</span>
          <span>{{ formatDate(project.created_at) }}</span>
        </div>
        <div class="info-row">
          <span class="info-label">最近启动</span>
          <span>{{ formatDate(project.last_started_at) }}</span>
        </div>
        <div class="info-row">
          <span class="info-label">最近完成</span>
          <span>{{ formatDate(project.last_finished_at) }}</span>
        </div>
      </div>

      <!-- Stages -->
      <div class="card">
        <h3>评估阶段</h3>
        <div class="stage-bar">
          <div
            v-for="name in ['environment_scan', 'code_analysis', 'vulnerability_verify', 'report_generate', 'done']"
            :key="name"
            :class="['stage-step', `stage-${stageStatus(name)}`]"
          >
            <div class="stage-dot" />
            <span class="stage-label">{{ STAGE_LABELS[name as keyof typeof STAGE_LABELS] }}</span>
          </div>
        </div>
      </div>

      <!-- Summary Cards -->
      <div class="summary-grid">
        <div class="summary-card">
          <span class="summary-value">{{ vulnCount }}</span>
          <span class="summary-label">漏洞数</span>
          <router-link :to="`/projects/${projectId}/vulnerabilities`" class="summary-link">
            查看详情 →
          </router-link>
        </div>
        <div class="summary-card">
          <span class="summary-value">{{ pathCount }}</span>
          <span class="summary-label">攻击路径</span>
          <router-link :to="`/projects/${projectId}/attack-paths`" class="summary-link">
            查看详情 →
          </router-link>
        </div>
        <div class="summary-card">
          <span class="summary-value">{{ reportExists ? '已生成' : '未生成' }}</span>
          <span class="summary-label">报告状态</span>
          <router-link
            v-if="reportExists"
            :to="`/projects/${projectId}/report`"
            class="summary-link"
          >
            查看报告 →
          </router-link>
        </div>
      </div>

      <!-- Workers -->
      <div class="card">
        <h3>Agent 状态</h3>
        <div v-if="workers.length === 0" class="empty-text">暂无 Agent 数据</div>
        <div v-else class="worker-grid">
          <div v-for="w in workers" :key="w.id" :class="['worker-card', `worker-${w.status}`]">
            <div class="worker-role">{{ WORKER_LABELS[w.worker_role] }}</div>
            <div class="worker-status">{{ w.status }}</div>
            <div v-if="w.token_count" class="worker-tokens">{{ w.token_count }} tokens</div>
            <div v-if="w.error_message" class="worker-error">{{ w.error_message }}</div>
          </div>
        </div>
      </div>

      <!-- Quick Links -->
      <div class="quick-links">
        <router-link :to="`/projects/${projectId}/monitor`" class="quick-link">
          📊 实时监控
        </router-link>
        <router-link :to="`/projects/${projectId}/vulnerabilities`" class="quick-link">
          🐛 漏洞列表
        </router-link>
        <router-link :to="`/projects/${projectId}/attack-paths`" class="quick-link">
          🗺️ 攻击路径
        </router-link>
        <router-link :to="`/projects/${projectId}/report`" class="quick-link">
          📄 评估报告
        </router-link>
      </div>
    </template>
  </div>
</template>

<style scoped>
.project-detail {
  max-width: 1000px;
}

.page-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 20px;
}

.page-header h2 {
  font-size: 20px;
  color: #111827;
  margin: 0;
}

.header-actions {
  display: flex;
  gap: 8px;
}

.state-box {
  text-align: center;
  padding: 60px 20px;
  color: #6B7280;
}

.state-error {
  color: #DC2626;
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

.info-card {
  background: #fff;
  border: 1px solid #E5E7EB;
  border-radius: 8px;
  padding: 16px 20px;
  margin-bottom: 16px;
}

.info-row {
  display: flex;
  padding: 6px 0;
  font-size: 14px;
}

.info-row + .info-row {
  border-top: 1px solid #F3F4F6;
}

.info-label {
  width: 100px;
  color: #6B7280;
  flex-shrink: 0;
}

.mono {
  font-family: monospace;
  font-size: 13px;
  word-break: break-all;
}

.card {
  background: #fff;
  border: 1px solid #E5E7EB;
  border-radius: 8px;
  padding: 16px 20px;
  margin-bottom: 16px;
}

.card h3 {
  font-size: 15px;
  color: #111827;
  margin: 0 0 12px;
}

.status-tag {
  display: inline-block;
  padding: 2px 8px;
  border-radius: 4px;
  font-size: 12px;
  font-weight: 500;
}

.status-created { background: #F3F4F6; color: #6B7280; }
.status-running { background: #EFF6FF; color: #2563EB; }
.status-completed { background: #F0FDF4; color: #16A34A; }
.status-failed { background: #FEF2F2; color: #DC2626; }
.status-stopped { background: #FFFBEB; color: #D97706; }

.stage-bar {
  display: flex;
  gap: 4px;
}

.stage-step {
  flex: 1;
  text-align: center;
  padding: 8px 4px;
}

.stage-dot {
  width: 12px;
  height: 12px;
  border-radius: 50%;
  margin: 0 auto 4px;
  background: #E5E7EB;
}

.stage-pending .stage-dot { background: #E5E7EB; }
.stage-running .stage-dot { background: #2563EB; animation: pulse 1.5s infinite; }
.stage-success .stage-dot { background: #16A34A; }
.stage-failed .stage-dot { background: #DC2626; }
.stage-stopped .stage-dot { background: #D97706; }

.stage-label {
  font-size: 12px;
  color: #6B7280;
}

@keyframes pulse {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.5; }
}

.summary-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 16px;
  margin-bottom: 16px;
}

.summary-card {
  background: #fff;
  border: 1px solid #E5E7EB;
  border-radius: 8px;
  padding: 16px 20px;
  text-align: center;
}

.summary-value {
  display: block;
  font-size: 24px;
  font-weight: 600;
  color: #111827;
}

.summary-label {
  display: block;
  font-size: 13px;
  color: #6B7280;
  margin: 4px 0 8px;
}

.summary-link {
  font-size: 13px;
  color: #0F766E;
  text-decoration: none;
}

.summary-link:hover {
  text-decoration: underline;
}

.worker-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 12px;
}

.worker-card {
  padding: 12px;
  border-radius: 6px;
  border: 1px solid #E5E7EB;
  font-size: 13px;
}

.worker-idle { background: #F9FAFB; }
.worker-running { background: #EFF6FF; border-color: #BFDBFE; }
.worker-success { background: #F0FDF4; border-color: #BBF7D0; }
.worker-failed { background: #FEF2F2; border-color: #FECACA; }

.worker-role {
  font-weight: 500;
  color: #111827;
  margin-bottom: 4px;
}

.worker-status {
  color: #6B7280;
  font-size: 12px;
}

.worker-tokens {
  color: #0F766E;
  font-size: 11px;
  margin-top: 4px;
}

.worker-error {
  color: #DC2626;
  font-size: 11px;
  margin-top: 4px;
}

.empty-text {
  color: #9CA3AF;
  font-size: 14px;
  text-align: center;
  padding: 20px;
}

.quick-links {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 12px;
}

.quick-link {
  background: #fff;
  border: 1px solid #E5E7EB;
  border-radius: 8px;
  padding: 16px;
  text-align: center;
  text-decoration: none;
  color: #374151;
  font-size: 14px;
  font-weight: 500;
  transition: border-color 0.15s, background 0.15s;
}

.quick-link:hover {
  border-color: #0F766E;
  background: #F0FDFA;
  color: #0F766E;
}

.btn-primary {
  background: #0F766E;
  color: #fff;
  border: none;
  padding: 8px 16px;
  border-radius: 6px;
  font-size: 14px;
  cursor: pointer;
}

.btn-primary:hover:not(:disabled) { background: #115E59; }
.btn-primary:disabled { opacity: 0.6; cursor: not-allowed; }

.btn-danger {
  background: #DC2626;
  color: #fff;
  border: none;
  padding: 8px 16px;
  border-radius: 6px;
  font-size: 14px;
  cursor: pointer;
}

.btn-danger:hover:not(:disabled) { background: #B91C1C; }
.btn-danger:disabled { opacity: 0.6; cursor: not-allowed; }

.btn-secondary {
  background: #fff;
  color: #374151;
  border: 1px solid #E5E7EB;
  padding: 8px 16px;
  border-radius: 6px;
  font-size: 14px;
  cursor: pointer;
}
</style>
