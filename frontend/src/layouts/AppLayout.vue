<script setup lang="ts">
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { auth, clearAuth, isAdmin } from '../lib/auth'

const route = useRoute()
const router = useRouter()

const menuItems = computed(() => {
  const items = [
    { path: '/projects', label: '项目列表', icon: '📁' },
  ]
  if (isAdmin()) {
    items.push({ path: '/config', label: '系统配置', icon: '⚙️' })
  }
  return items
})

const isProjectChild = computed(() => {
  return route.path.startsWith('/projects/') && route.path !== '/projects'
})

function handleLogout() {
  clearAuth()
  router.push('/login')
}
</script>

<template>
  <div class="app-layout">
    <aside class="sidebar">
      <div class="sidebar-brand">
        <span class="brand-icon">🛡️</span>
        <span class="brand-text">安全评估系统</span>
      </div>
      <nav class="sidebar-nav">
        <router-link
          v-for="item in menuItems"
          :key="item.path"
          :to="item.path"
          class="nav-item"
          :class="{ active: route.path.startsWith(item.path) }"
        >
          <span class="nav-icon">{{ item.icon }}</span>
          <span>{{ item.label }}</span>
        </router-link>
        <router-link
          v-if="isProjectChild"
          :to="route.path"
          class="nav-item nav-child"
          :class="{ active: true }"
        >
          <span class="nav-icon">📋</span>
          <span>当前项目</span>
        </router-link>
      </nav>
      <div class="sidebar-footer">
        <div class="user-info">
          <span class="user-avatar">{{ auth.user?.username?.[0]?.toUpperCase() || '?' }}</span>
          <span class="user-name">{{ auth.user?.username }}</span>
          <span v-if="isAdmin()" class="user-role">管理员</span>
        </div>
        <button class="btn-logout" @click="handleLogout">退出</button>
      </div>
    </aside>
    <div class="main-area">
      <header class="topbar">
        <slot name="header" />
      </header>
      <main class="content">
        <router-view />
      </main>
    </div>
  </div>
</template>

<style scoped>
.app-layout {
  display: flex;
  min-height: 100vh;
  background: #F6F8FA;
}

.sidebar {
  width: 220px;
  background: #ffffff;
  border-right: 1px solid #E5E7EB;
  display: flex;
  flex-direction: column;
  position: fixed;
  top: 0;
  left: 0;
  bottom: 0;
  z-index: 100;
}

.sidebar-brand {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 20px 16px;
  border-bottom: 1px solid #E5E7EB;
}

.brand-icon {
  font-size: 24px;
}

.brand-text {
  font-size: 15px;
  font-weight: 600;
  color: #111827;
}

.sidebar-nav {
  flex: 1;
  padding: 8px 0;
  overflow-y: auto;
}

.nav-item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 16px;
  color: #6B7280;
  text-decoration: none;
  font-size: 14px;
  transition: background 0.15s, color 0.15s;
}

.nav-item:hover {
  background: #F3F4F6;
  color: #111827;
}

.nav-item.active {
  background: #F0FDFA;
  color: #0F766E;
  font-weight: 500;
  border-right: 3px solid #0F766E;
}

.nav-child {
  padding-left: 42px;
  font-size: 13px;
}

.nav-icon {
  font-size: 16px;
  width: 20px;
  text-align: center;
}

.sidebar-footer {
  padding: 12px 16px;
  border-top: 1px solid #E5E7EB;
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.user-info {
  display: flex;
  align-items: center;
  gap: 8px;
}

.user-avatar {
  width: 28px;
  height: 28px;
  border-radius: 50%;
  background: #0F766E;
  color: #fff;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 12px;
  font-weight: 600;
}

.user-name {
  font-size: 13px;
  color: #111827;
}

.user-role {
  font-size: 11px;
  color: #0F766E;
  background: #F0FDFA;
  padding: 1px 6px;
  border-radius: 4px;
}

.btn-logout {
  background: none;
  border: 1px solid #E5E7EB;
  color: #6B7280;
  padding: 4px 10px;
  border-radius: 4px;
  cursor: pointer;
  font-size: 12px;
}

.btn-logout:hover {
  background: #FEF2F2;
  color: #DC2626;
  border-color: #FECACA;
}

.main-area {
  flex: 1;
  margin-left: 220px;
  display: flex;
  flex-direction: column;
}

.topbar {
  height: 64px;
  background: #ffffff;
  border-bottom: 1px solid #E5E7EB;
  display: flex;
  align-items: center;
  padding: 0 24px;
}

.content {
  flex: 1;
  padding: 24px;
}
</style>
