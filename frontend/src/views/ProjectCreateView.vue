<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { apiPostForm, ApiError } from '../lib/api'
import type { SourceType } from '../types'

const router = useRouter()
const projectName = ref('')
const taskContent = ref('')
const sourceType = ref<SourceType>('upload')
const gitUrl = ref('')
const zipFile = ref<File | null>(null)
const loading = ref(false)
const error = ref('')
const dragOver = ref(false)

function onFileSelect(e: Event) {
  const input = e.target as HTMLInputElement
  if (input.files && input.files.length > 0) {
    zipFile.value = input.files[0]
  }
}

function onDrop(e: DragEvent) {
  e.preventDefault()
  dragOver.value = false
  const files = e.dataTransfer?.files
  if (files && files.length > 0) {
    const f = files[0]
    if (f.name.toLowerCase().endsWith('.zip')) {
      zipFile.value = f
    } else {
      error.value = '仅支持 .zip 文件'
    }
  }
}

function onDragOver(e: DragEvent) {
  e.preventDefault()
  dragOver.value = true
}

function onDragLeave() {
  dragOver.value = false
}

function removeFile() {
  zipFile.value = null
}

async function handleSubmit() {
  if (!projectName.value.trim()) {
    error.value = '请输入项目名称'
    return
  }
  if (sourceType.value === 'upload' && !zipFile.value) {
    error.value = '请选择 ZIP 文件'
    return
  }
  if (sourceType.value === 'git' && !gitUrl.value.trim()) {
    error.value = '请输入 Git 地址'
    return
  }

  loading.value = true
  error.value = ''
  try {
    const form = new FormData()
    form.append('project_name', projectName.value.trim())
    form.append('source_type', sourceType.value)
    form.append('task_content', taskContent.value)
    if (sourceType.value === 'upload' && zipFile.value) {
      form.append('source_archive', zipFile.value)
    }
    if (sourceType.value === 'git') {
      form.append('source_path', gitUrl.value.trim())
    }
    const res = await apiPostForm<{ id: number }>('/projects', form)
    router.push(`/projects/${res.id}`)
  } catch (e: unknown) {
    const msg = e instanceof ApiError ? e.detail : '创建失败'
    error.value = msg
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="project-create">
    <div class="page-header">
      <h2>新建项目</h2>
    </div>

    <div class="create-card">
      <div v-if="error" class="form-error">{{ error }}</div>

      <div class="form-group">
        <label>项目名称 <span class="required">*</span></label>
        <input v-model="projectName" type="text" placeholder="输入项目名称" maxlength="200" />
      </div>

      <div class="form-group">
        <label>任务说明</label>
        <textarea v-model="taskContent" rows="3" placeholder="可选：描述评估目标和关注点" />
      </div>

      <div class="form-group">
        <label>来源方式</label>
        <div class="source-switch">
          <button
            :class="['switch-btn', { active: sourceType === 'upload' }]"
            @click="sourceType = 'upload'"
          >
            ZIP 上传
          </button>
          <button
            :class="['switch-btn', { active: sourceType === 'git' }]"
            @click="sourceType = 'git'"
          >
            Git 克隆
          </button>
        </div>
      </div>

      <!-- Upload mode -->
      <div v-if="sourceType === 'upload'" class="form-group">
        <label>项目文件 <span class="required">*</span></label>
        <div
          class="drop-zone"
          :class="{ dragover: dragOver, 'has-file': zipFile }"
          @drop="onDrop"
          @dragover="onDragOver"
          @dragleave="onDragLeave"
          @click="($refs.fileInput as HTMLInputElement).click()"
        >
          <input
            ref="fileInput"
            type="file"
            accept=".zip"
            style="display: none"
            @change="onFileSelect"
          />
          <template v-if="zipFile">
            <span class="file-icon">📦</span>
            <span class="file-name">{{ zipFile.name }}</span>
            <span class="file-size">{{ (zipFile.size / 1024 / 1024).toFixed(1) }} MB</span>
            <button class="btn-remove" @click.stop="removeFile">移除</button>
          </template>
          <template v-else>
            <span class="drop-icon">📁</span>
            <p>拖放 .zip 文件到此处，或点击选择</p>
            <p class="drop-hint">最大 20 MB</p>
          </template>
        </div>
      </div>

      <!-- Git mode -->
      <div v-if="sourceType === 'git'" class="form-group">
        <label>Git 仓库地址 <span class="required">*</span></label>
        <input v-model="gitUrl" type="url" placeholder="https://github.com/user/repo.git" />
        <p class="field-hint">仅支持公开 HTTPS 地址</p>
      </div>

      <div class="form-group">
        <label>隔离环境</label>
        <div class="env-display">本地受限工作区</div>
      </div>

      <div class="form-actions">
        <button class="btn-secondary" @click="router.back()">取消</button>
        <button class="btn-primary" :disabled="loading" @click="handleSubmit">
          {{ loading ? '创建中...' : '创建项目' }}
        </button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.project-create {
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

.create-card {
  background: #fff;
  border: 1px solid #E5E7EB;
  border-radius: 8px;
  padding: 24px;
}

.form-error {
  background: #FEF2F2;
  color: #DC2626;
  padding: 8px 12px;
  border-radius: 6px;
  font-size: 13px;
  margin-bottom: 16px;
}

.form-group {
  margin-bottom: 16px;
}

.form-group label {
  display: block;
  font-size: 13px;
  color: #374151;
  font-weight: 500;
  margin-bottom: 4px;
}

.required {
  color: #DC2626;
}

.form-group input,
.form-group textarea {
  width: 100%;
  padding: 8px 12px;
  border: 1px solid #E5E7EB;
  border-radius: 6px;
  font-size: 14px;
  outline: none;
  font-family: inherit;
  box-sizing: border-box;
}

.form-group input:focus,
.form-group textarea:focus {
  border-color: #0F766E;
  box-shadow: 0 0 0 2px rgba(15, 118, 110, 0.1);
}

.source-switch {
  display: flex;
  gap: 0;
  border: 1px solid #E5E7EB;
  border-radius: 6px;
  overflow: hidden;
}

.switch-btn {
  flex: 1;
  padding: 8px;
  border: none;
  background: #F9FAFB;
  color: #6B7280;
  font-size: 13px;
  cursor: pointer;
  transition: background 0.15s, color 0.15s;
}

.switch-btn.active {
  background: #0F766E;
  color: #fff;
}

.drop-zone {
  border: 2px dashed #E5E7EB;
  border-radius: 8px;
  padding: 40px 20px;
  text-align: center;
  cursor: pointer;
  transition: border-color 0.15s, background 0.15s;
}

.drop-zone:hover,
.drop-zone.dragover {
  border-color: #0F766E;
  background: #F0FDFA;
}

.drop-zone.has-file {
  border-style: solid;
  border-color: #0F766E;
  background: #F0FDFA;
  padding: 16px 20px;
  display: flex;
  align-items: center;
  gap: 12px;
  justify-content: center;
}

.drop-icon {
  font-size: 36px;
  display: block;
  margin-bottom: 8px;
}

.drop-zone p {
  margin: 4px 0;
  color: #6B7280;
  font-size: 14px;
}

.drop-hint {
  font-size: 12px !important;
  color: #9CA3AF !important;
}

.file-icon {
  font-size: 24px;
}

.file-name {
  font-weight: 500;
  color: #111827;
}

.file-size {
  color: #6B7280;
  font-size: 13px;
}

.btn-remove {
  background: none;
  border: 1px solid #FECACA;
  color: #DC2626;
  padding: 4px 10px;
  border-radius: 4px;
  font-size: 12px;
  cursor: pointer;
}

.btn-remove:hover {
  background: #FEF2F2;
}

.field-hint {
  font-size: 12px;
  color: #9CA3AF;
  margin: 4px 0 0;
}

.env-display {
  padding: 8px 12px;
  background: #F9FAFB;
  border: 1px solid #E5E7EB;
  border-radius: 6px;
  color: #6B7280;
  font-size: 14px;
}

.form-actions {
  display: flex;
  justify-content: flex-end;
  gap: 12px;
  margin-top: 24px;
  padding-top: 16px;
  border-top: 1px solid #F3F4F6;
}

.btn-primary {
  background: #0F766E;
  color: #fff;
  border: none;
  padding: 8px 20px;
  border-radius: 6px;
  font-size: 14px;
  cursor: pointer;
}

.btn-primary:hover:not(:disabled) {
  background: #115E59;
}

.btn-primary:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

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
