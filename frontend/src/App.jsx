/**
 * Lyra AI OS — App Shell
 * Root component: backend connectivity check, routing, layout.
 */

import { useEffect } from 'react'
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom'
import TitleBar from './components/TitleBar'
import Sidebar from './components/Sidebar'
import ChatPage from './pages/ChatPage'
import MemoryPage from './pages/MemoryPage'
import PluginsPage from './pages/PluginsPage'
import SettingsPage from './pages/SettingsPage'
import BackendOffline from './components/BackendOffline'
import { useUIStore, useConversationStore, useSystemStore } from './store'
import { checkHealth } from './lib/api'

export default function App() {
  const { backendConnected, backendChecking, activePage, setBackendConnected, setBackendChecking } = useUIStore()
  const { fetchConversations } = useConversationStore()
  const { fetchInfo, fetchProviders } = useSystemStore()

  // Check backend connectivity on mount and periodically
  useEffect(() => {
    let timer

    async function check() {
      try {
        await checkHealth()
        setBackendConnected(true)
        // Only fetch metadata once after connecting
        if (!useUIStore.getState().backendConnected) {
          await Promise.all([fetchConversations(), fetchInfo(), fetchProviders()])
        }
      } catch {
        setBackendConnected(false)
      }
    }

    // Visibility-aware polling: pause when tab is hidden
    function onVisible() {
      if (!document.hidden) check()
    }
    document.addEventListener('visibilitychange', onVisible)

    check()
    // 30s when connected, 60s when offline
    timer = setInterval(() => {
      if (!document.hidden) check()
    }, 30_000)

    return () => {
      clearInterval(timer)
      document.removeEventListener('visibilitychange', onVisible)
    }
  }, [])

  const isElectron = typeof window.lyra !== 'undefined'

  return (
    <div className="flex flex-col h-screen bg-surface-50 text-gray-100">
      {/* Custom title bar (Electron only) */}
      {isElectron && <TitleBar />}

      {/* Main layout */}
      <div className="flex flex-1 min-h-0">
        <Sidebar />

        <main className="flex-1 min-w-0 flex flex-col">
          {backendChecking ? (
            <div className="flex-1 flex items-center justify-center">
              <div className="text-center space-y-4">
                <div className="w-12 h-12 border-2 border-lyra-500 border-t-transparent rounded-full animate-spin mx-auto" />
                <p className="text-gray-400">Connecting to Lyra backend…</p>
              </div>
            </div>
          ) : !backendConnected ? (
            <BackendOffline />
          ) : (
            <PageRouter activePage={activePage} />
          )}
        </main>
      </div>
    </div>
  )
}

function PageRouter({ activePage }) {
  switch (activePage) {
    case 'chat':     return <ChatPage />
    case 'memory':   return <MemoryPage />
    case 'plugins':  return <PluginsPage />
    case 'settings': return <SettingsPage />
    default:         return <ChatPage />
  }
}
