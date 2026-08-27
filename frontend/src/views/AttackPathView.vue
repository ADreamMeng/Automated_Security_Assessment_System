<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { apiGet } from '../lib/api'
import type { AttackPathListItem, AttackPathDetail } from '../types'

const route = useRoute()
const projectId = Number(route.params.id)

const paths = ref<AttackPathListItem[]>([])
const loading = ref(true)
const error = ref('')
const selected = ref<AttackPathDetail | null>(null)
const detailLoading = ref(false)

async function loadPaths() {
  loading.value = true
  error.value = ''
  try {
    paths.value = await apiGet<AttackPathListItem[]>(`/projects/${projectId}/attack-paths`)
  } catch (e: unknown) {
    error.value = e instanceof Error ? e.message : '加载失败'
  } finally {
    loading.value = false
  }
}

async function showDetail(pathId: number) {
  detailLoading.value = true
  try {
    selected.value = await apiGet<AttackPathDetail>(`/projects/${projectId}/attack-paths/${pathId}`)
  } finally {
    detailLoading.value = false
  }
}

function closeDetail() {
  selected.value = null
}

function scoreColor(score: number | null) {
  if (score == null) return '#6B7280'
  if (score >= 8) return '#DC2626'
  if (score >= 5) return '#D97706'
  return '#16A34A'
}

onMounted(loadPaths)
</script>

<template>
  <div class="attack-path-page">
    <div class="page-header">
      <h2>攻击路径</h2>
    </div>

    <!-- Loading -->
    <div v-if="loading" class="state-box">
      <div class="spinner" />
      <p>加载中...</p>
    </div>

    <!-- Error -->
    <div v-else-if="error" class="state-box state-error">
      <p>{{ error }}</p>
      <button class="btn-secondary" @click="loadPaths">重试</button>
    </div>

    <!-- Empty -->
    <div v-else-if="paths.length === 0" class="state-box state-empty">
      <p>暂无攻击路径数据</p>
    </div>

    <!-- Path Cards -->
    <div v-else class="path-grid">
      <div
        v-for="ap in paths"
        :key="ap.id"
        class="path-card"
        @click="showDetail(ap.id)"
      >
        <div class="path-header">
          <span class="path-id">#{{ ap.id }}</span>
          <span
            class="path-score"
            :style="{ color: scoreColor(ap.risk_score) }"
          >
            {{ ap.risk_score != null ? ap.risk_score.toFixed(1) : '-' }}
          </span>
        </div>
        <h3 class="path-name">{{ ap.path_name }}</h3>
        <p v-if="ap.description" class="path-desc">{{ ap.description }}</p>
        <div class="path-meta">
          <span>{{ ap.items_count }} 个步骤</span>
        </div>
      </div>
    </div>

    <!-- Detail Drawer -->
    <div v-if="selected" class="drawer-overlay" @click.self="closeDetail">
      <div class="drawer">
        <div class="drawer-header">
          <h3>{{ selected.path_name }}</h3>
          <button class="btn-close" @click="closeDetail">&times;</button>
        </div>
        <div class="drawer-body">
          <div v-if="detailLoading" class="drawer-loading">
            <div class="spinner" />
          </div>
          <template v-else>
            <div class="detail-meta">
              <span
                class="path-score-lg"
                :style="{ color: scoreColor(selected.risk_score) }"
              >
                风险评分: {{ selected.risk_score != null ? selected.risk_score.toFixed(1) : '-' }}
              </span>
            </div>

            <div v-if="selected.description" class="detail-section">
              <h4>描述</h4>
              <p>{{ selected.description }}</p>
            </div>

            <div class="detail-section">
              <h4>攻击步骤</h4>
              <div class="step-timeline">
                <div v-for="(item, idx) in selected.items" :key="idx" class="step-item">
                  <div class="step-number">{{ item.step_order }}</div>
                  <div class="step-content">
                    <p class="step-desc">{{ item.description || '步骤 ' + item.step_order }}</p>
                    <span class="step-vuln">关联漏洞 #{{ item.vuln_id }}</span>
                  </div>
                </div>
              </div>
            </div>
          </template>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.attack-path-page {
  max-width: 1200px;
}

.page-header {
  margin-bottom: 20px;
}

.page-header h2 {
  font-size: 20px;
  color: #111827;
  margin: 0;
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

.path-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 16px;
}

.path-card {
  background: #fff;
  border: 1px solid #E5E7EB;
  border-radius: 8px;
  padding: 16px 20px;
  cursor: pointer;
  transition: border-color 0.15s, box-shadow 0.15s;
}

.path-card:hover {
  border-color: #0F766E;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.06);
}

.path-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 8px;
}

.path-id {
  font-size: 12px;
  color: #9CA3AF;
}

.path-score {
  font-size: 18px;
  font-weight: 600;
}

.path-name {
  font-size: 15px;
  color: #111827;
  margin: 0 0 8px;
}

.path-desc {
  font-size: 13px;
  color: #6B7280;
  margin: 0 0 8px;
  line-height: 1.5;
}

.path-meta {
  font-size: 12px;
  color: #9CA3AF;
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

/* Drawer */
.drawer-overlay {
  position: fixed;
  top: 0; left: 0; right: 0; bottom: 0;
  background: rgba(0, 0, 0, 0.3);
  z-index: 200;
  display: flex;
  justify-content: flex-end;
}

.drawer {
  width: 480px;
  background: #fff;
  height: 100%;
  display: flex;
  flex-direction: column;
  box-shadow: -2px 0 8px rgba(0, 0, 0, 0.1);
}

.drawer-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 16px 20px;
  border-bottom: 1px solid #E5E7EB;
}

.drawer-header h3 {
  font-size: 16px;
  color: #111827;
  margin: 0;
}

.btn-close {
  background: none;
  border: none;
  font-size: 20px;
  color: #6B7280;
  cursor: pointer;
}

.drawer-body {
  flex: 1;
  overflow-y: auto;
  padding: 20px;
}

.drawer-loading {
  text-align: center;
  padding: 40px;
}

.detail-meta {
  margin-bottom: 16px;
}

.path-score-lg {
  font-size: 16px;
  font-weight: 600;
}

.detail-section {
  margin-bottom: 16px;
}

.detail-section h4 {
  font-size: 13px;
  color: #6B7280;
  margin: 0 0 8px;
}

.detail-section p {
  font-size: 14px;
  color: #374151;
  margin: 0;
  line-height: 1.6;
}

.step-timeline {
  display: flex;
  flex-direction: column;
  gap: 0;
}

.step-item {
  display: flex;
  gap: 12px;
  position: relative;
  padding-bottom: 16px;
}

.step-item:not(:last-child)::after {
  content: '';
  position: absolute;
  left: 11px;
  top: 24px;
  bottom: 0;
  width: 2px;
  background: #E5E7EB;
}

.step-number {
  width: 24px;
  height: 24px;
  border-radius: 50%;
  background: #0F766E;
  color: #fff;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 12px;
  font-weight: 600;
  flex-shrink: 0;
}

.step-desc {
  font-size: 14px;
  color: #374151;
  margin: 0 0 4px;
}

.step-vuln {
  font-size: 12px;
  color: #0F766E;
}
</style>
