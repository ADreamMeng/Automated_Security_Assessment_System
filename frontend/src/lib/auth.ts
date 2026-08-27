import { reactive } from 'vue'
import type { User } from '../types'

interface AuthState {
  token: string | null
  user: User | null
}

const STORAGE_KEY = 'asa_token'
const USER_KEY = 'asa_user'

function loadInitial(): AuthState {
  const token = localStorage.getItem(STORAGE_KEY)
  const userRaw = localStorage.getItem(USER_KEY)
  let user: User | null = null
  if (userRaw) {
    try { user = JSON.parse(userRaw) } catch { /* ignore */ }
  }
  return { token, user }
}

export const auth = reactive<AuthState>(loadInitial())

export function setAuth(token: string, user: User) {
  auth.token = token
  auth.user = user
  localStorage.setItem(STORAGE_KEY, token)
  localStorage.setItem(USER_KEY, JSON.stringify(user))
}

export function clearAuth() {
  auth.token = null
  auth.user = null
  localStorage.removeItem(STORAGE_KEY)
  localStorage.removeItem(USER_KEY)
}

export function isLoggedIn(): boolean {
  return auth.token !== null
}

export function isAdmin(): boolean {
  return auth.user?.role === 'admin'
}
