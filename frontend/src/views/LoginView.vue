<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { apiPost } from '../lib/api'
import { setAuth } from '../lib/auth'
import type { LoginResponse } from '../types'

const router = useRouter()
const username = ref('')
const password = ref('')
const loading = ref(false)
const error = ref('')

async function handleLogin() {
  if (!username.value || !password.value) {
    error.value = '请输入用户名和密码'
    return
  }
  loading.value = true
  error.value = ''
  try {
    const res = await apiPost<LoginResponse>('/system/login', {
      username: username.value,
      password: password.value,
    })
    setAuth(res.access_token, res.user)
    router.push('/projects')
  } catch (e: unknown) {
    const msg = e instanceof Error ? e.message : '登录失败'
    error.value = msg
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="login-page">
    <div class="login-card">
      <div class="login-brand">
        <span class="brand-icon">🛡️</span>
        <h1>自动化安全评估系统</h1>
        <p class="subtitle">Automated Security Assessment System</p>
      </div>

      <form class="login-form" @submit.prevent="handleLogin">
        <div class="form-group">
          <label for="username">用户名</label>
          <input
            id="username"
            v-model="username"
            type="text"
            placeholder="请输入用户名"
            autocomplete="username"
          />
        </div>
        <div class="form-group">
          <label for="password">密码</label>
          <input
            id="password"
            v-model="password"
            type="password"
            placeholder="请输入密码"
            autocomplete="current-password"
          />
        </div>

        <div v-if="error" class="login-error">
          {{ error }}
        </div>

        <button type="submit" class="btn-login" :disabled="loading">
          {{ loading ? '登录中...' : '登 录' }}
        </button>
      </form>

      <div class="demo-hint">
        <p>演示账号：</p>
        <p><strong>管理员</strong> admin / Admin@123</p>
        <p><strong>普通用户</strong> demo / Demo@123</p>
      </div>
    </div>
  </div>
</template>

<style scoped>
.login-page {
  min-height: 100vh;
  display: flex;
  align-items: center;
  justify-content: center;
  background: #F6F8FA;
}

.login-card {
  width: 400px;
  background: #ffffff;
  border-radius: 8px;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.1);
  padding: 40px;
}

.login-brand {
  text-align: center;
  margin-bottom: 32px;
}

.brand-icon {
  font-size: 40px;
  display: block;
  margin-bottom: 12px;
}

.login-brand h1 {
  font-size: 20px;
  color: #111827;
  margin: 0 0 4px;
}

.subtitle {
  color: #6B7280;
  font-size: 13px;
  margin: 0;
}

.login-form {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.form-group {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.form-group label {
  font-size: 13px;
  color: #374151;
  font-weight: 500;
}

.form-group input {
  padding: 10px 12px;
  border: 1px solid #E5E7EB;
  border-radius: 6px;
  font-size: 14px;
  outline: none;
  transition: border-color 0.15s;
}

.form-group input:focus {
  border-color: #0F766E;
  box-shadow: 0 0 0 2px rgba(15, 118, 110, 0.1);
}

.login-error {
  background: #FEF2F2;
  color: #DC2626;
  padding: 8px 12px;
  border-radius: 6px;
  font-size: 13px;
}

.btn-login {
  background: #0F766E;
  color: #ffffff;
  border: none;
  padding: 10px;
  border-radius: 6px;
  font-size: 15px;
  font-weight: 500;
  cursor: pointer;
  transition: background 0.15s;
}

.btn-login:hover:not(:disabled) {
  background: #115E59;
}

.btn-login:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.demo-hint {
  margin-top: 24px;
  padding: 12px;
  background: #F9FAFB;
  border-radius: 6px;
  font-size: 12px;
  color: #6B7280;
}

.demo-hint p {
  margin: 2px 0;
}
</style>
