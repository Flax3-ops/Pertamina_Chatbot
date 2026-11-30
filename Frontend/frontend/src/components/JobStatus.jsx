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
    <div className="form-hint-box" role="status" aria-live="polite"
         style={{ display: 'flex', alignItems: 'center', gap: 8, padding: '10px 14px', margin: '12px 0',
                  borderRadius: 8, border: '1px solid rgba(128,128,128,0.35)' }}>
      <Loader2 size={15} className="spin" />
      <span style={{ flex: 1 }}>
        {info.message || 'Sedang diproses…'}
        {typeof info.pct === 'number' ? ` (${Math.round(info.pct)}%)` : ''}
      </span>
      <span style={{ fontVariantNumeric: 'tabular-nums', opacity: 0.8 }}>{formatElapsed(info.elapsedMs)}</span>
    </div>
  )
}

/** Banner error dengan tombol Coba lagi. */
export function JobError({ message, onRetry, disabled }) {
  if (!message) return null
  return (
    <div className="form-error">
      <AlertCircle size={15} />
      <span style={{ flex: 1 }}>{message}</span>
      {onRetry && (
        <button type="button" className="secondary-btn" onClick={onRetry} disabled={disabled}
                style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
          <RotateCcw size={13} /> Coba lagi
        </button>
      )}
    </div>
  )
}
