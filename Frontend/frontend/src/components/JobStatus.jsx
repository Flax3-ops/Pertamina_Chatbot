import React from 'react'
import { AlertCircle, Loader2, RotateCcw } from 'lucide-react'

const formatElapsed = (ms = 0) => {
  const s = Math.floor(ms / 1000)
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`
}

/** Tampilan progres job: tahap, persentase (bila ada), dan waktu berjalan. */
export function JobProgress({ info }) {
  if (!info) return null
  return (
    <div
      role="status"
      aria-live="polite"
      className="my-3 flex items-center gap-2.5 rounded-xl border border-blue-200/80 bg-blue-50/75 px-3.5 py-2.5 text-sm text-blue-800 dark:border-blue-500/30 dark:bg-blue-500/10 dark:text-sky-200"
    >
      <Loader2 className="h-4 w-4 shrink-0 animate-spin text-blue-600 dark:text-sky-400" />
      <span className="flex-1">
        {info.message || 'Sedang diproses…'}
        {typeof info.pct === 'number' ? ` (${Math.round(info.pct)}%)` : ''}
      </span>
      <span className="tabular-nums opacity-80">{formatElapsed(info.elapsedMs)}</span>
    </div>
  )
}

/** Banner error dengan tombol Coba lagi. */
export function JobError({ message, onRetry, disabled }) {
  if (!message) return null
  return (
    <div
      role="alert"
      className="my-3 flex items-center gap-2.5 rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-sm text-rose-700 dark:border-rose-500/30 dark:bg-rose-500/10 dark:text-rose-300"
    >
      <AlertCircle className="h-4 w-4 shrink-0" />
      <span className="flex-1">{message}</span>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          disabled={disabled}
          className="inline-flex items-center gap-1.5 rounded-lg border border-rose-300 bg-white px-2.5 py-1 text-xs font-semibold text-rose-700 transition-colors hover:bg-rose-50 disabled:cursor-not-allowed disabled:opacity-50 dark:border-rose-500/40 dark:bg-rose-950/50 dark:text-rose-200 dark:hover:bg-rose-900/50"
        >
          <RotateCcw className="h-3.5 w-3.5" />
          Coba lagi
        </button>
      )}
    </div>
  )
}
