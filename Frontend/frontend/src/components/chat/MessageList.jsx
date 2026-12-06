import React, { useRef, useEffect } from 'react'
import {
  Bot,
  CheckCircle2,
  Database,
  ShieldCheck,
  Sparkles,
  Scale,
  FileText,
  FilePen,
  ChevronRight,
} from 'lucide-react'
import ChatMessage, { TypingIndicator } from './ChatMessage'

const SUGGESTIONS = [
  {
    category: 'Regulasi Tender',
    prompt: 'Berapa lama masa sanggah tender konstruksi?',
    icon: Scale,
  },
  {
    category: 'Penyusunan RKS',
    prompt: 'Buatkan draf RKS untuk pengadaan jasa katering',
    icon: FileText,
  },
  {
    category: 'Kebijakan TKDN',
    prompt: 'Jelaskan ketentuan TKDN dalam pedoman pengadaan',
    icon: ShieldCheck,
  },
  {
    category: 'Amandemen Kontrak',
    prompt: 'Generate dokumen amandemen kontrak',
    icon: FilePen,
  },
]

export default function MessageList({ messages, loading, onSelectSuggestion }) {
  const bottomRef = useRef(null)

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, loading])

  if (messages.length === 0 && !loading) {
    return (
      <div className="flex-1 min-h-0 overflow-y-auto px-4 pt-6 pb-4 sm:px-6 lg:px-8">
        <div className="mx-auto flex min-h-full w-full max-w-4xl flex-col justify-center py-2">
          {/* Royal Blue Gradient Hero Banner */}
          <div className="hero-blue-banner relative overflow-hidden rounded-3xl p-6 text-white sm:p-8">
            <div className="hero-grid-overlay pointer-events-none absolute inset-0 opacity-60" />
            <div className="relative z-10 flex flex-col gap-5 sm:flex-row sm:items-start sm:justify-between">
              <div className="max-w-xl">
                <div className="flex flex-wrap items-center gap-2.5">
                  <h1 className="text-2xl font-bold tracking-tight text-white sm:text-3xl">
                    Asisten Pengadaan Pertamina
                  </h1>
                  <span className="inline-flex items-center gap-1 rounded-full bg-[#5ea368] px-3 py-0.5 text-[11px] font-bold tracking-wide text-white uppercase shadow-xs">
                    <CheckCircle2 className="h-3 w-3" />
                    AI Aktif
                  </span>
                </div>
                <p className="mt-2.5 text-sm leading-relaxed text-blue-100 sm:text-[15px]">
                  Tanyakan seputar regulasi pengadaan, tender, RKS, ketentuan TKDN, amandemen
                  kontrak, atau susun draf dokumen resmi standar Pertamina Patra Niaga.
                </p>

                {/* Metadata Row */}
                <div className="mt-5 flex flex-wrap items-center gap-x-5 gap-y-2 text-xs font-medium text-blue-50/95">
                  <span className="inline-flex items-center gap-1.5">
                    <Database className="h-3.5 w-3.5 text-blue-200" />
                    8 Dokumen Knowledge Base
                  </span>
                  <span className="inline-flex items-center gap-1.5">
                    <ShieldCheck className="h-3.5 w-3.5 text-blue-200" />
                    Acuan PTK &amp; CSMS Terbaru
                  </span>
                  <span className="inline-flex items-center gap-1.5">
                    <Sparkles className="h-3.5 w-3.5 text-blue-200" />
                    ITeC Procurement AI
                  </span>
                </div>
              </div>

              {/* Right-side Emblem Card */}
              <div className="hidden shrink-0 rounded-2xl bg-white/12 p-4 backdrop-blur-xs ring-1 ring-white/25 sm:flex sm:flex-col sm:items-center">
                <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-white text-blue-600 shadow-sm">
                  <Bot className="h-6 w-6" />
                </div>
                <span className="mt-2 text-[11px] font-semibold text-blue-50">Siap Membantu</span>
              </div>
            </div>
          </div>

          {/* Section Label + 2x2 Prompt Suggestion Cards */}
          <div className="mt-7">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="text-sm font-bold text-slate-800 dark:text-slate-100">
                Rekomendasi Pertanyaan Cepat
              </h2>
              <span className="text-xs font-medium text-slate-400 dark:text-slate-400">
                Klik salah satu untuk mulai
              </span>
            </div>

            <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-2">
              {SUGGESTIONS.map((item, i) => {
                const Icon = item.icon
                return (
                  <button
                    key={i}
                    type="button"
                    onClick={() => onSelectSuggestion && onSelectSuggestion(item.prompt)}
                    title="Klik untuk menanyakan langsung"
                    className="surface-card-interactive group flex items-center gap-3.5 p-4 text-left hover:-translate-y-0.5 focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-500"
                  >
                    <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-blue-50 text-blue-600 ring-1 ring-blue-100 transition-colors group-hover:bg-blue-600 group-hover:text-white dark:bg-blue-500/15 dark:text-sky-300 dark:ring-blue-500/30">
                      <Icon className="h-4 w-4" />
                    </div>
                    <div className="min-w-0 flex-1">
                      <div className="text-[11px] font-bold tracking-wide text-blue-600 uppercase dark:text-sky-400">
                        {item.category}
                      </div>
                      <div className="mt-0.5 text-sm font-medium text-slate-800 group-hover:text-slate-950 dark:text-slate-100 dark:group-hover:text-white">
                        {item.prompt}
                      </div>
                    </div>
                    <ChevronRight className="h-4 w-4 shrink-0 text-slate-300 transition-transform group-hover:translate-x-0.5 group-hover:text-blue-600 dark:text-slate-600 dark:group-hover:text-sky-400" />
                  </button>
                )
              })}
            </div>
          </div>
        </div>
      </div>
    )
  }

  return (
    <div className="flex-1 min-h-0 overflow-y-auto px-4 pt-6 pb-4 sm:px-6 lg:px-8">
      <div className="mx-auto w-full max-w-3xl space-y-5 pb-4">
        {messages.map((msg, i) => (
          <ChatMessage key={i} message={msg} />
        ))}
        {loading && <TypingIndicator />}
        <div ref={bottomRef} />
      </div>
    </div>
  )
}
