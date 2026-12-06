import React, { useState, useRef, useEffect } from 'react'
import { Send } from 'lucide-react'

export default function ChatInput({ onSend, disabled }) {
  const [value, setValue] = useState('')
  const textareaRef = useRef(null)

  // Focus textarea when component mounts and when disabled becomes false
  useEffect(() => {
    if (!disabled && textareaRef.current) {
      textareaRef.current.focus()
    }
  }, [disabled])

  // Auto-resize textarea height up to 180px
  useEffect(() => {
    const ta = textareaRef.current
    if (!ta) return
    ta.style.height = 'auto'
    ta.style.height = Math.min(ta.scrollHeight, 180) + 'px'
  }, [value])

  const handleSend = () => {
    const msg = value.trim()
    if (!msg || disabled) return
    onSend(msg)
    setValue('')
    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto'
    }
  }

  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      handleSend()
    }
  }

  return (
    <div className="shrink-0 bg-gradient-to-t from-[#f2f5fa] via-[#f2f5fa]/95 to-transparent px-4 pt-3 pb-4 dark:from-[#081224] dark:via-[#081224]/95 sm:px-6 lg:px-8">
      <div className="mx-auto w-full max-w-4xl">
        <div
          className={[
            'composer-card flex items-end gap-2 p-2 transition-all focus-within:border-blue-500 focus-within:ring-2 focus-within:ring-blue-500/25',
            disabled ? 'opacity-75' : '',
          ].join(' ')}
        >
          <label htmlFor="chat-message-input" className="sr-only">
            Ketik pesan Anda
          </label>
          <textarea
            ref={textareaRef}
            id="chat-message-input"
            name="chat_message"
            className="max-h-[180px] min-h-[36px] flex-1 resize-none bg-transparent px-2 py-2 text-sm text-slate-800 placeholder:text-slate-400 focus:outline-none disabled:cursor-not-allowed dark:text-slate-100 dark:placeholder:text-slate-400"
            value={value}
            onChange={e => setValue(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Ketik pesan Anda… (Enter untuk kirim, Shift+Enter untuk baris baru)"
            disabled={disabled}
            rows={1}
          />
          <button
            type="button"
            className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-blue-600 text-white shadow-xs transition-all hover:bg-blue-700 disabled:cursor-not-allowed disabled:bg-slate-100 disabled:text-slate-400 focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 dark:disabled:bg-slate-800 dark:disabled:text-slate-500"
            onClick={handleSend}
            disabled={!value.trim() || disabled}
            aria-label="Kirim pesan"
            title="Kirim pesan"
          >
            <Send size={16} />
          </button>
        </div>
        <p className="mt-2.5 text-center text-xs text-slate-500 dark:text-slate-400">
          Asisten AI dapat membuat kesalahan. Verifikasi informasi penting dengan dokumen resmi.
        </p>
      </div>
    </div>
  )
}
