<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { apiGet, apiFetch, ApiError } from '../lib/api'
import type { Report } from '../types'

const route = useRoute()
const projectId = Number(route.params.id)

const report = ref<Report | null>(null)
const loading = ref(true)
const error = ref('')

async function loadReport() {
  loading.value = true
  error.value = ''
  try {
    report.value = await apiGet<Report>(`/projects/${projectId}/report`)
  } catch (e: unknown) {
    if (e instanceof ApiError && e.status === 404) {
      error.value = '报告尚未生成'
    } else {
      error.value = e instanceof Error ? e.message : '加载失败'
    }
  } finally {
    loading.value = false
  }
}

async function handleDownload() {
  try {
    const blob = await apiFetch<Blob>(`/projects/${projectId}/report/download`)
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `report_project_${projectId}.md`
    a.click()
    URL.revokeObjectURL(url)
  } catch (e: unknown) {
    alert(e instanceof Error ? e.message : '下载失败')
  }
}

function formatTime(iso: string | null) {
  if (!iso) return '-'
  return new Date(iso).toLocaleString('zh-CN')
}

onMounted(loadReport)
</script>

<template>
  <div class="report-page">
    <div class="page-header">
      <h2>评估报告</h2>
      <div class="header-actions">
        <button class="btn-secondary" @click="loadReport">刷新</button>
        <button
          v-if="report"
          class="btn-primary"
          @click="handleDownload"
        >
          下载 Markdown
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
      <button class="btn-secondary" @click="loadReport">重试</button>
    </div>

    <!-- Report Content -->
    <div v-else-if="report" class="report-card">
      <div class="report-meta">
        <span>生成时间: {{ formatTime(report.created_at) }}</span>
      </div>
      <div
        class="report-body"
        v-html="report.content_html || ''"
      />
    </div>
  </div>
</template>

<style scoped>
.report-page {
  max-width: 900px;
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

.state-error { color: #DC2626; }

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

.report-card {
  background: #fff;
  border: 1px solid #E5E7EB;
  border-radius: 8px;
  overflow: hidden;
}

.report-meta {
  padding: 12px 20px;
  background: #F9FAFB;
  border-bottom: 1px solid #E5E7EB;
  font-size: 13px;
  color: #6B7280;
}

.report-body {
  padding: 20px;
}

.report-body :deep(pre) {
  background: #F9FAFB;
  border: 1px solid #E5E7EB;
  border-radius: 4px;
  padding: 16px;
  font-family: 'Consolas', 'Monaco', monospace;
  font-size: 13px;
  color: #374151;
  overflow-x: auto;
  white-space: pre-wrap;
  word-break: break-all;
  line-height: 1.6;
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

.btn-primary:hover { background: #115E59; }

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
