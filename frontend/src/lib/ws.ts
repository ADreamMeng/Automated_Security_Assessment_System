import { auth } from './auth'
import type { WSEvent } from '../types'

type EventCallback = (event: WSEvent) => void
type ConnectionCallback = (connected: boolean) => void

/**
 * Minimal WebSocket wrapper with exponential-backoff reconnect
 * and event callbacks.
 */
export class ProjectSocket {
  ws: WebSocket | null = null
  listeners: EventCallback[] = []
  connectionListeners: ConnectionCallback[] = []
  reconnectDelay = 1000
  maxDelay = 30000
  closed = false
  projectId: number

  constructor(projectId: number) {
    this.projectId = projectId
  }

  connect() {
    this.closed = false
    const protocol = location.protocol === 'https:' ? 'wss:' : 'ws:'
    const url = `${protocol}//${location.host}/api/projects/${this.projectId}/stream?token=${auth.token}`
    this.ws = new WebSocket(url)

    this.ws.onmessage = (ev) => {
      try {
        const event: WSEvent = JSON.parse(ev.data)
        for (const fn of this.listeners) fn(event)
      } catch { /* ignore malformed messages */ }
    }

    this.ws.onclose = () => {
      for (const fn of this.connectionListeners) fn(false)
      if (!this.closed) {
        setTimeout(() => {
          this.reconnectDelay = Math.min(this.reconnectDelay * 2, this.maxDelay)
          this.connect()
        }, this.reconnectDelay)
      }
    }

    this.ws.onerror = () => {
      this.ws?.close()
    }

    this.ws.onopen = () => {
      this.reconnectDelay = 1000
      for (const fn of this.connectionListeners) fn(true)
    }
  }

  onEvent(fn: EventCallback) {
    this.listeners.push(fn)
  }

  onConnectionChange(fn: ConnectionCallback) {
    this.connectionListeners.push(fn)
  }

  close() {
    this.closed = true
    this.ws?.close()
    this.ws = null
    this.listeners = []
    this.connectionListeners = []
  }
}
