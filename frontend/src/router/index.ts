import { createRouter, createWebHistory } from 'vue-router'
import { isAdmin, isLoggedIn } from '../lib/auth'

import LoginView from '../views/LoginView.vue'
import ProjectListView from '../views/ProjectListView.vue'
import ProjectCreateView from '../views/ProjectCreateView.vue'
import ProjectDetailView from '../views/ProjectDetailView.vue'
import MonitorView from '../views/MonitorView.vue'
import VulnerabilityView from '../views/VulnerabilityView.vue'
import AttackPathView from '../views/AttackPathView.vue'
import ReportView from '../views/ReportView.vue'
import ConfigView from '../views/ConfigView.vue'
import AppLayout from '../layouts/AppLayout.vue'

const routes = [
  {
    path: '/login',
    name: 'login',
    component: LoginView,
    meta: { public: true },
  },
  {
    path: '/',
    component: AppLayout,
    children: [
      { path: '', redirect: '/projects' },
      { path: 'projects', name: 'projects', component: ProjectListView },
      { path: 'projects/create', name: 'project-create', component: ProjectCreateView },
      { path: 'projects/:id', name: 'project-detail', component: ProjectDetailView },
      { path: 'projects/:id/monitor', name: 'project-monitor', component: MonitorView },
      { path: 'projects/:id/vulnerabilities', name: 'project-vulns', component: VulnerabilityView },
      { path: 'projects/:id/attack-paths', name: 'project-paths', component: AttackPathView },
      { path: 'projects/:id/report', name: 'project-report', component: ReportView },
      { path: 'config', name: 'config', component: ConfigView, meta: { adminOnly: true } },
    ],
  },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
})

router.beforeEach((to) => {
  if (!to.meta.public && !isLoggedIn()) {
    return { name: 'login' }
  }
  if (to.name === 'login' && isLoggedIn()) {
    return { name: 'projects' }
  }
  if (to.meta.adminOnly && !isAdmin()) {
    return { name: 'projects' }
  }
})

export default router
