import React, { useState, useEffect, useCallback } from 'react'
import { BrowserRouter, Routes, Route, Link } from 'react-router-dom'
import Layout from './components/Layout'
import ChatPage from './pages/ChatPage'
import TenderPage from './pages/TenderPage'
import RKSPage from './pages/RKSPage'
import AmandemenPage from './pages/AmandemenPage'
import KnowledgeBasePage from './pages/KnowledgeBasePage'
import { chatService } from './services/api'

export default function App() {
  const [threads, setThreads] = useState([])
  const [activeThreadId, setActiveThreadId] = useState(null)
  const [chatKey, setChatKey] = useState(0)
  const [threadsLoading, setThreadsLoading] = useState(false)
  const [threadsError, setThreadsError] = useState(null)
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false)
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)
  const [darkMode, setDarkMode] = useState(() => {
    try {
      return localStorage.getItem('itec-theme') === 'dark'
    } catch {
      return false
    }
  })

  useEffect(() => {
    document.documentElement.classList.toggle('dark', darkMode)
    try {
      localStorage.setItem('itec-theme', darkMode ? 'dark' : 'light')
    } catch {
      // ignore storage errors
    }
  }, [darkMode])

  // Load threads from backend
  const loadThreads = useCallback(async () => {
    setThreadsLoading(true)
    setThreadsError(null)
    try {
      const data = await chatService.listThreads()
      setThreads(data.threads ?? [])
    } catch {
      setThreadsError('Gagal memuat riwayat percakapan')
      setThreads([])
    } finally {
      setThreadsLoading(false)
    }
  }, [])

  useEffect(() => {
    loadThreads()
  }, [loadThreads])

  // Trigger fresh new chat session
  const handleNewChat = useCallback(() => {
    setActiveThreadId(null)
    setChatKey((prev) => prev + 1)
  }, [])

  const handleSelectThread = useCallback((id) => {
    setActiveThreadId(id)
  }, [])

  const handleDeleteThread = useCallback(
    async (id) => {
      try {
        await chatService.deleteThread(id)
        setThreads((prev) => prev.filter((t) => t.id !== id))
        if (activeThreadId === id) {
          setActiveThreadId(null)
          setChatKey((prev) => prev + 1)
        }
      } catch {
        // ignore delete errors
      }
    },
    [activeThreadId]
  )

  const handleRenameThread = useCallback(async (id, title) => {
    try {
      await chatService.renameThread(id, title)
      setThreads((prev) => prev.map((t) => (t.id === id ? { ...t, title } : t)))
    } catch {
      // ignore rename errors
    }
  }, [])

  // Called by ChatPage or other pages when backend creates a new thread
  const handleThreadChange = useCallback(
    (newId) => {
      setActiveThreadId(newId)
      loadThreads() // refresh the sidebar list
    },
    [loadThreads]
  )

  return (
    <BrowserRouter>
      <Layout
        collapsed={sidebarCollapsed}
        onToggleCollapse={() => setSidebarCollapsed((c) => !c)}
        mobileOpen={mobileMenuOpen}
        onOpenMobile={() => setMobileMenuOpen(true)}
        onCloseMobile={() => setMobileMenuOpen(false)}
        darkMode={darkMode}
        onToggleDarkMode={() => setDarkMode((d) => !d)}
        threads={threads}
        activeThreadId={activeThreadId}
        onSelectThread={handleSelectThread}
        onNewChat={handleNewChat}
        onDeleteThread={handleDeleteThread}
        onRenameThread={handleRenameThread}
        loading={threadsLoading}
        error={threadsError}
      >
        <Routes>
          <Route
            path="/"
            element={
              <ChatPage
                key={`${activeThreadId || 'new'}-${chatKey}`}
                activeThreadId={activeThreadId}
                onThreadChange={handleThreadChange}
              />
            }
          />
          <Route path="/generate-tender" element={<TenderPage />} />
          <Route path="/generate-rks" element={<RKSPage />} />
          <Route
            path="/generate-amandemen"
            element={<AmandemenPage onSelectThread={handleSelectThread} />}
          />
          <Route path="/knowledge-base" element={<KnowledgeBasePage />} />
          <Route
            path="*"
            element={
              <div className="flex flex-1 flex-col items-center justify-center gap-3 px-5 py-12 text-center">
                <div className="text-5xl font-bold tracking-tight text-blue-600 dark:text-sky-400">
                  404
                </div>
                <h1 className="text-xl font-semibold text-slate-900 dark:text-white">
                  Halaman Tidak Ditemukan (404)
                </h1>
                <p className="max-w-md text-sm text-slate-600 dark:text-slate-400">
                  Halaman yang Anda cari tidak tersedia atau telah dipindahkan.
                </p>
                <Link
                  to="/"
                  className="mt-2 inline-flex items-center gap-2 rounded-xl bg-blue-600 px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition-colors hover:bg-blue-700"
                >
                  Kembali ke Beranda
                </Link>
              </div>
            }
          />
        </Routes>
      </Layout>
    </BrowserRouter>
  )
}
