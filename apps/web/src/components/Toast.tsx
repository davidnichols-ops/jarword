/** Toast notification UI — renders the global toast store as a stack.
 *
 * The ToastContainer subscribes to the singleton `toast` store via
 * useSyncExternalStore and renders each ToastItem with a type-specific
 * icon, color border, and close button. Toasts auto-dismiss after their
 * duration and can be dismissed manually.
 */

import { useSyncExternalStore } from 'react'
import { CheckCircle2, XCircle, AlertTriangle, Info, X } from 'lucide-react'
import { toast, type ToastItem, type ToastType } from '../lib/toast'

const ICONS: Record<ToastType, typeof CheckCircle2> = {
  success: CheckCircle2,
  error: XCircle,
  warning: AlertTriangle,
  info: Info,
}

const ARIA_LABELS: Record<ToastType, string> = {
  success: 'Success',
  error: 'Error',
  warning: 'Warning',
  info: 'Information',
}

/** A single toast row. */
function ToastRow({ item }: { item: ToastItem }) {
  const Icon = ICONS[item.type]
  return (
    <div
      className={`toast toast-${item.type} toast-enter`}
      role="alert"
      aria-live="polite"
      aria-label={ARIA_LABELS[item.type]}
    >
      <Icon className="toast-icon" size={18} aria-hidden="true" />
      <span className="toast-message">{item.message}</span>
      <button
        className="toast-close"
        onClick={() => toast.dismiss(item.id)}
        aria-label="Dismiss notification"
        type="button"
      >
        <X size={14} aria-hidden="true" />
      </button>
    </div>
  )
}

/** Fixed-position container that renders the current toast stack.
 *
 * Place once at the app root. Subscribes to the global toast store so any
 * module can fire toasts via `toast.success(...)` etc.
 */
export function ToastContainer() {
  const toasts = useSyncExternalStore(toast.subscribe, toast.getSnapshot, toast.getSnapshot)
  if (toasts.length === 0) return null
  return (
    <div className="toast-container" role="region" aria-label="Notifications">
      {toasts.map((t) => (
        <ToastRow key={t.id} item={t} />
      ))}
    </div>
  )
}
