import React, { useState, useEffect, useCallback } from 'react'
import { AlertCircle } from 'lucide-react'
import MessageList from '../components/chat/MessageList'
import ChatInput from '../components/chat/ChatInput'
import { chatService, getErrorMessage } from '../services/api'

/**
 * Normalises the raw message array returned by the backend
 * into the shape our ChatMessage component expects:
 *   { role: 'human' | 'ai', content: string, tool_calls: [] }
 */
function isToolErrorOutput(output) {
  if (!output) return false
  if (typeof output === 'object') {
    return output.status === 'gagal' || output.status === 'error' || Boolean(output.error)
  }
  const str = String(output)
  return /"status"\s*:\s*"(?:gagal|error)"/i.test(str) || /"error"\s*:/i.test(str)
}

function normaliseMessages(raw = []) {
  return raw.map(msg => {
    const role = msg.role ?? (msg.type === 'human' ? 'human' : 'ai')
    const content = msg.content ?? ''
    const tool_calls = (msg.tool_calls ?? []).map(tc => {
      const output = tc.output ?? null
      let status = tc.status ?? (output != null ? 'done' : 'running')
      if (isToolErrorOutput(output)) {
        status = 'error'
      }
      return {
        name: tc.name ?? tc.tool ?? '',
        input: tc.args ?? tc.input ?? {},
        output,
        status,
      }
    })
    return { role, content, tool_calls }
  })
}

export default function ChatPage({ activeThreadId, onThreadChange }) {
  const [messages, setMessages] = useState([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)

  // Load messages when thread changes
  useEffect(() => {
    if (!activeThreadId) {
      setMessages([])
      setError(null)
      return
    }
    setLoading(true)
    setError(null)
    chatService.getMessages(activeThreadId)
      .then(data => setMessages(normaliseMessages(data.messages ?? [])))
      .catch((err) => {
        setMessages([])
        setError(getErrorMessage(err, 'Gagal memuat pesan percakapan.'))
      })
      .finally(() => setLoading(false))
  }, [activeThreadId])

  const sendMessage = useCallback(async (text) => {
    if (!text || !text.trim() || loading) return
    setError(null)

    // Optimistic UI: add human message immediately
    const humanMsg = { role: 'human', content: text, tool_calls: [] }
    setMessages(prev => [...prev, humanMsg])
    setLoading(true)

    try {
      const data = await chatService.sendMessage(activeThreadId ?? null, text)

      // Notify parent if a new thread was created
      if (data.thread_id && data.thread_id !== activeThreadId) {
        onThreadChange(data.thread_id)
      }

      setMessages(normaliseMessages(data.messages ?? []))
    } catch (err) {
      let errMsg = getErrorMessage(err, 'Terjadi kesalahan.')
      if (err.code === 'ECONNABORTED' || errMsg.includes('timeout')) {
        errMsg = 'Permintaan membutuhkan waktu lebih lama dari batas waktu (timeout). Server sedang memproses tugas berat atau LLM sedang sibuk. Silakan coba kembali.'
      }
      setError(errMsg)
      // Remove optimistic human message on failure
      setMessages(prev => prev.slice(0, -1))
    } finally {
      setLoading(false)
    }
  }, [activeThreadId, loading, onThreadChange])

  return (
    <div className="flex flex-col h-full min-h-0">
      {error && (
        <div
          role="alert"
          className="mx-4 mt-3 flex shrink-0 items-center gap-2.5 rounded-xl border border-red-200 bg-red-50 px-4 py-2.5 text-sm font-medium text-red-700 shadow-2xs dark:border-red-500/30 dark:bg-red-500/15 dark:text-red-300 sm:mx-6 lg:mx-8"
        >
          <AlertCircle className="h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}
      <MessageList
        messages={messages}
        loading={loading}
        onSelectSuggestion={sendMessage}
      />
      <ChatInput onSend={sendMessage} disabled={loading} />
    </div>
  )
}
