<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { apiGet, apiPut, apiPost, ApiError } from '../lib/api'
import type { SystemConfig } from '../types'

const config = ref<SystemConfig | null>(null)
const loading = ref(true)
const saving = ref(false)
const testing = ref(false)
const error = ref('')
const success = ref('')
const testResult = ref('')

// Editable fields
const modelName = ref('')
const timeoutSeconds = ref('')
const concurrency = ref('')
const retainDays = ref('')

async function loadConfig() {
  loading.value = true
  error.value = ''
  try {
    config.value = await apiGet<SystemConfig>('/system/config')
    modelName.value = config.value.model_name
    timeoutSeconds.value = config.value.timeout_seconds
    concurrency.value = config.value.concurrency
    retainDays.value = config.value.retain_days
  } catch (e: unknown) {
    error.value = e instanceof Error ? e.message : '加载失败'
  } finally {
    loading.value = false
  }
}

async function handleSave() {
  saving.value = true
  error.value = ''
  success.value = ''
  try {
    config.value = await apiPut<SystemConfig>('/system/config', {
      model_name: modelName.value,
      timeout_seconds: timeoutSeconds.value,
      concurrency: concurrency.value,
      retain_days: retainDays.value,
    })
    success.value = '配置已保存'
  } catch (e: unknown) {
    const msg = e instanceof ApiError ? e.detail : '保存失败'
    error.value = msg
  } finally {
    saving.value = false
  }
}

async function handleTest() {
  testing.value = true
  testResult.value = ''
  try {
    const res = await apiPost<{ success: boolean; message: string }>('/system/config/test')
    testResult.value = res.message
  } catch (e: unknown) {
    testResult.value = e instanceof Error ? e.message : '测试失败'
  } finally {
    testing.value = false
  }
}

onMounted(loadConfig)
</script>

<template>
  <div class="config-page">
    <div class="page-header">
      <h2>系统配置</h2>
    </div>

    <!-- Loading -->
    <div v-if="loading" class="state-box">
      <div class="spinner" />
      <p>加载中...</p>
    </div>

    <!-- Error -->
    <div v-else-if="error && !config" class="state-box state-error">
      <p>{{ error }}</p>
      <button class="btn-secondary" @click="loadConfig">重试</button>
    </div>

    <template v-else-if="config">
      <div class="config-card">
        <!-- Environment -->
        <div class="config-section">
          <h3>运行环境</h3>
          <div class="config-row">
            <span class="config-label">环境类型</span>
            <span class="config-value">本地受限工作区</span>
          </div>
          <div class="config-row">
            <span class="config-label">DeepSeek API Key</span>
            <span :class="['config-value', config.deepseek_configured ? 'val-ok' : 'val-warn']">
              {{ config.deepseek_configured ? '已配置 (通过 .env)' : '未配置' }}
            </span>
          </div>
        </div>

        <!-- Model Settings -->
        <div class="config-section">
          <h3>模型设置</h3>
          <div class="form-group">
            <label>模型名称</label>
            <input v-model="modelName" type="text" />
          </div>
          <div class="config-row">
            <span class="config-label">Base URL</span>
            <span class="config-value mono">https://api.deepseek.com</span>
          </div>
        </div>

        <!-- Runtime Settings -->
        <div class="config-section">
          <h3>运行参数</h3>
          <div class="form-row">
            <div class="form-group">
              <label>默认超时 (秒)</label>
              <input v-model="timeoutSeconds" type="number" min="10" max="600" />
            </div>
            <div class="form-group">
              <label>并发数</label>
              <input v-model="concurrency" type="number" min="1" max="4" />
            </div>
            <div class="form-group">
              <label>保留天数</label>
              <input v-model="retainDays" type="number" min="1" max="90" />
            </div>
          </div>
        </div>

        <!-- Messages -->
        <div v-if="error" class="form-error">{{ error }}</div>
        <div v-if="success" class="form-success">{{ success }}</div>

        <!-- Actions -->
        <div class="config-actions">
          <button class="btn-secondary" @click="handleTest" :disabled="testing">
            {{ testing ? '测试中...' : '测试连接' }}
          </button>
          <button class="btn-primary" @click="handleSave" :disabled="saving">
            {{ saving ? '保存中...' : '保存配置' }}
          </button>
        </div>

        <!-- Test Result -->
        <div v-if="testResult" class="test-result">
          <p>{{ testResult }}</p>
        </div>
      </div>
    </template>
  </div>
</template>

<style scoped>
.config-page {
  max-width: 700px;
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

.config-card {
  background: #fff;
  border: 1px solid #E5E7EB;
  border-radius: 8px;
}

.config-section {
  padding: 16px 20px;
  border-bottom: 1px solid #F3F4F6;
}

.config-section:last-of-type {
  border-bottom: none;
}

.config-section h3 {
  font-size: 14px;
  color: #111827;
  margin: 0 0 12px;
}

.config-row {
  display: flex;
  align-items: center;
  padding: 6px 0;
  font-size: 14px;
}

.config-label {
  width: 140px;
  color: #6B7280;
  flex-shrink: 0;
}

.config-value {
  color: #374151;
}

.val-ok { color: #16A34A; }
.val-warn { color: #D97706; }
.mono { font-family: monospace; font-size: 13px; }

.form-group {
  margin-bottom: 12px;
}

.form-group label {
  display: block;
  font-size: 13px;
  color: #374151;
  font-weight: 500;
  margin-bottom: 4px;
}

.form-group input {
  width: 100%;
  padding: 8px 12px;
  border: 1px solid #E5E7EB;
  border-radius: 6px;
  font-size: 14px;
  outline: none;
  box-sizing: border-box;
}

.form-group input:focus {
  border-color: #0F766E;
  box-shadow: 0 0 0 2px rgba(15, 118, 110, 0.1);
}

.form-row {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 12px;
}

.form-error {
  background: #FEF2F2;
  color: #DC2626;
  padding: 8px 12px;
  border-radius: 6px;
  font-size: 13px;
  margin: 0 20px 12px;
}

.form-success {
  background: #F0FDF4;
  color: #16A34A;
  padding: 8px 12px;
  border-radius: 6px;
  font-size: 13px;
  margin: 0 20px 12px;
}

.config-actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  padding: 16px 20px;
  border-top: 1px solid #F3F4F6;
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

.btn-secondary {
  background: #fff;
  color: #374151;
  border: 1px solid #E5E7EB;
  padding: 8px 16px;
  border-radius: 6px;
  font-size: 14px;
  cursor: pointer;
}

.btn-secondary:hover:not(:disabled) { background: #F9FAFB; }
.btn-secondary:disabled { opacity: 0.6; cursor: not-allowed; }

.test-result {
  margin: 0 20px 16px;
  padding: 10px 14px;
  background: #F9FAFB;
  border: 1px solid #E5E7EB;
  border-radius: 6px;
  font-size: 13px;
  color: #374151;
}

.test-result p {
  margin: 0;
}
</style>
