/**
 * Lyra AI OS — Backend Offline Screen
 */

import { RefreshCw, ServerCrash } from 'lucide-react'
import { useUIStore } from '../store'
import { checkHealth } from '../lib/api'

export default function BackendOffline() {
  const { setBackendConnected, setBackendChecking } = useUIStore()

  const retry = async () => {
    setBackendChecking(true)
    try {
      await checkHealth()
      setBackendConnected(true)
    } catch {
      setBackendConnected(false)
    }
  }

  return (
    <div className="flex-1 flex flex-col items-center justify-center text-center p-8">
      <div className="w-16 h-16 rounded-2xl bg-red-500/10 border border-red-500/30 
                      flex items-center justify-center mb-6">
        <ServerCrash size={32} className="text-red-400" />
      </div>
      <h2 className="text-xl font-bold text-gray-100 mb-2">Backend Offline</h2>
      <p className="text-gray-400 max-w-sm mb-6">
        Cannot connect to the Lyra backend at{' '}
        <code className="text-lyra-300 bg-surface-300/60 px-1.5 py-0.5 rounded text-sm">
          localhost:8765
        </code>
        . Make sure the server is running.
      </p>
      <button onClick={retry} className="btn-primary flex items-center gap-2">
        <RefreshCw size={16} />
        Retry Connection
      </button>
      <p className="text-xs text-gray-600 mt-4">
        Run{' '}
        <code className="text-lyra-400">python main.py</code>
        {' '}in the backend directory to start the server.
      </p>
    </div>
  )
}
