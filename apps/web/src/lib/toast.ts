/** Toast notification store — lightweight global pub/sub for toasts.
 *
 * Uses a simple observer pattern (no React context required) so that any
 * module — store actions, error boundaries, components — can call
 * `toast.error(...)` without prop-drilling or hooks. The ToastContainer
 * subscribes via `useSyncExternalStore` and re-renders on changes.
 */

export type ToastType = 'success' | 'error' | 'warning' | 'info'

export interface ToastItem {
  id: string
  type: ToastType
  message: string
  /** Auto-dismiss after this many ms. Default 4000. 0 = sticky. */
  duration: number
}

export interface ToastOptions {
  duration?: number
}

const DEFAULT_DURATION = 4000

/** Generate a reasonably-unique id without a crypto dependency. */
function makeId(): string {
  return `toast-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`
}

type Listener = () => void

class ToastStore {
  private toasts: ToastItem[] = []
  private listeners = new Set<Listener>()
  /** Active auto-dismiss timers keyed by toast id. */
  private timers = new Map<string, ReturnType<typeof setTimeout>>()

  /** Subscribe to store changes. Returns an unsubscribe function. */
  subscribe = (listener: Listener): (() => void) => {
    this.listeners.add(listener)
    return () => {
      this.listeners.delete(listener)
    }
  }

  /** Snapshot for useSyncExternalStore. Must return a stable reference
   * when nothing changed — we keep the same array until mutation. */
  getSnapshot = (): ToastItem[] => {
    return this.toasts
  }

  private emit() {
    // Replace the array reference so useSyncExternalStore detects a change.
    this.toasts = [...this.toasts]
    for (const l of this.listeners) l()
  }

  private clearTimer(id: string) {
    const t = this.timers.get(id)
    if (t) {
      clearTimeout(t)
      this.timers.delete(id)
    }
  }

  /** Show a toast of the given type. */
  show(type: ToastType, message: string, duration?: number): string {
    const id = makeId()
    const item: ToastItem = {
      id,
      type,
      message,
      duration: duration ?? DEFAULT_DURATION,
    }
    // Newest on top.
    this.toasts = [item, ...this.toasts]
    this.emit()
    if (item.duration > 0) {
      const timer = setTimeout(() => this.dismiss(id), item.duration)
      this.timers.set(id, timer)
    }
    return id
  }

  success(message: string, duration?: number): string {
    return this.show('success', message, duration)
  }

  error(message: string, duration?: number): string {
    return this.show('error', message, duration)
  }

  warning(message: string, duration?: number): string {
    return this.show('warning', message, duration)
  }

  info(message: string, duration?: number): string {
    return this.show('info', message, duration)
  }

  /** Dismiss a single toast by id. */
  dismiss(id: string): void {
    this.clearTimer(id)
    if (this.toasts.some((t) => t.id === id)) {
      this.toasts = this.toasts.filter((t) => t.id !== id)
      this.emit()
    }
  }

  /** Remove all toasts. */
  clear(): void {
    for (const id of [...this.timers.keys()]) this.clearTimer(id)
    if (this.toasts.length > 0) {
      this.toasts = []
      this.emit()
    }
  }
}

/** Singleton toast store used across the app. */
export const toast = new ToastStore()
