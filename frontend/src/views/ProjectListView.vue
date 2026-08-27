<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { apiGet, apiDelete, ApiError } from '../lib/api'
import type { ProjectListItem, ProjectStatus } from '../types'
import { STATUS_LABELS } from '../types'

const router = useRouter()
const projects = ref<ProjectListItem[]>([])
const loading = ref(true)
const error = ref('')
const filterStatus = ref<ProjectStatus | ''>('')
const deletingId = ref<number | null>(null)

const statusOptions: { value: ProjectStatus | ''; label: string }[] = [
  { value: '', label: '全部' },
  { value: 'created', label: '已创建' },
  { value: 'running', label: '运行中' },
  { value: 'completed', label: '已完成' },
  { value: 'failed', label: '失败' },
  { value: 'stopped', label: '已停止' },
]

const filteredProjects = computed(() => {
  if (!filterStatus.value) return projects.value
  return projects.value.filter(p => p.status === filterStatus.value)
})

async function loadProjects() {
  loading.value = true
  error.value = ''
  try {
    projects.value = await apiGet<ProjectListItem[]>('/projects')
  } catch (e: unknown) {
    error.value = e instanceof Error ? e.message : '加载失败'
  } finally {
    loading.value = false
  }
}

async function handleDelete(id: number) {
  if (!confirm('确定删除该项目？此操作不可撤销。')) return
  deletingId.value = id
  try {
    await apiDelete(`/projects/${id}`)
    projects.value = projects.value.filter(p => p.id !== id)
  } catch (e: unknown) {
    const msg = e instanceof ApiError ? e.detail : '删除失败'
    alert(msg)
  } finally {
    deletingId.value = null
  }
}

function statusClass(s: ProjectStatus) {
  return `status-tag status-${s}`
}

function formatDate(iso: string | null) {
  if (!iso) return '-'
  return new Date(iso).toLocaleString('zh-CN')
}

onMounted(loadProjects)
</script>

<template>
  <div class="project-list">
    <div class="page-header">
      <h2>项目列表</h2>
      <div class="header-actions">
        <select v-model="filterStatus" class="filter-select">
          <option v-for="opt in statusOptions" :key="opt.value" :value="opt.value">
            {{ opt.label }}
          </option>
        </select>
        <button class="btn-primary" @click="router.push('/projects/create')">
          + 新建项目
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
      <button class="btn-secondary" @click="loadProjects">重试</button>
    </div>

    <!-- Empty -->
    <div v-else-if="filteredProjects.length === 0" class="state-box state-empty">
      <p>暂无项目</p>
      <button class="btn-primary" @click="router.push('/projects/create')">创建第一个项目</button>
    </div>

    <!-- Table -->
    <div v-else class="table-wrap">
      <table class="data-table">
        <thead>
          <tr>
            <th>ID</th>
            <th>项目名称</th>
            <th>来源</th>
            <th>状态</th>
            <th>创建时间</th>
            <th>操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="p in filteredProjects" :key="p.id">
            <td>{{ p.id }}</td>
            <td>
              <router-link :to="`/projects/${p.id}`" class="link-name">
                {{ p.project_name }}
              </router-link>
            </td>
            <td>{{ p.source_type === 'upload' ? 'ZIP 上传' : 'Git 克隆' }}</td>
            <td><span :class="statusClass(p.status)">{{ STATUS_LABELS[p.status] }}</span></td>
            <td>{{ formatDate(p.created_at) }}</td>
            <td class="actions">
              <router-link :to="`/projects/${p.id}`" class="btn-link">查看</router-link>
              <button
                class="btn-link btn-danger"
                :disabled="deletingId === p.id"
                @click="handleDelete(p.id)"
              >
                {{ deletingId === p.id ? '删除中...' : '删除' }}
              </button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>

<style scoped>
.project-list {
  max-width: 1200px;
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
  gap: 12px;
  align-items: center;
}

.filter-select {
  padding: 6px 10px;
  border: 1px solid #E5E7EB;
  border-radius: 6px;
  font-size: 13px;
  background: #fff;
  color: #374151;
  outline: none;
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

.btn-primary:hover {
  background: #115E59;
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

.state-box {
  text-align: center;
  padding: 60px 20px;
  color: #6B7280;
}

.state-error {
  color: #DC2626;
}

.state-empty p {
  margin-bottom: 12px;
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

.table-wrap {
  background: #fff;
  border-radius: 8px;
  border: 1px solid #E5E7EB;
  overflow: hidden;
}

.data-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 14px;
}

.data-table th {
  background: #F9FAFB;
  padding: 10px 16px;
  text-align: left;
  color: #6B7280;
  font-weight: 500;
  font-size: 12px;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  border-bottom: 1px solid #E5E7EB;
}

.data-table td {
  padding: 12px 16px;
  border-bottom: 1px solid #F3F4F6;
  color: #374151;
}

.data-table tr:last-child td {
  border-bottom: none;
}

.link-name {
  color: #0F766E;
  text-decoration: none;
  font-weight: 500;
}

.link-name:hover {
  text-decoration: underline;
}

.status-tag {
  display: inline-block;
  padding: 2px 8px;
  border-radius: 4px;
  font-size: 12px;
  font-weight: 500;
}

.status-created {
  background: #F3F4F6;
  color: #6B7280;
}

.status-running {
  background: #EFF6FF;
  color: #2563EB;
}

.status-completed {
  background: #F0FDF4;
  color: #16A34A;
}

.status-failed {
  background: #FEF2F2;
  color: #DC2626;
}

.status-stopped {
  background: #FFFBEB;
  color: #D97706;
}

.actions {
  display: flex;
  gap: 8px;
}

.btn-link {
  background: none;
  border: none;
  color: #0F766E;
  cursor: pointer;
  font-size: 13px;
  padding: 0;
  text-decoration: none;
}

.btn-link:hover {
  text-decoration: underline;
}

.btn-danger {
  color: #DC2626;
}

.btn-danger:hover {
  color: #B91C1C;
}
</style>
