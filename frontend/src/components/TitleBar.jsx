/**
 * Lyra AI OS — Custom Titlebar
 * Drag region with window controls for Electron's frameless window.
 */

import { Minus, Square, X, Sparkles } from 'lucide-react'
import { useUIStore } from '../store'

export default function TitleBar() {
  const { backendConnected } = useUIStore()
  const isElectron = typeof window.lyra !== 'undefined'

  const minimize = () => isElectron && window.lyra.window.minimize()
  const maximize = () => isElectron && window.lyra.window.maximize()
  const close    = () => isElectron && window.lyra.window.close()

  return (
    <div
      className="drag-region flex items-center justify-between h-9 
                 bg-surface-100/90 border-b border-white/5 px-3 flex-shrink-0 select-none"
    >
      {/* Left: App identity */}
      <div className="no-drag flex items-center gap-2">
        <div className="w-5 h-5 rounded-md bg-lyra-600 flex items-center justify-center">
          <Sparkles size={12} className="text-white" />
        </div>
        <span className="text-xs font-semibold text-lyra-300 tracking-wider uppercase">
          Lyra AI OS
        </span>
        {/* Backend status dot */}
        <span
          className={`w-1.5 h-1.5 rounded-full ${
            backendConnected ? 'bg-emerald-400 shadow-[0_0_6px_rgba(52,211,153,0.8)]' : 'bg-red-400'
          }`}
          title={backendConnected ? 'Backend connected' : 'Backend offline'}
        />
      </div>

      {/* Center: draggable */}
      <div className="flex-1" />

      {/* Right: Window controls */}
      <div className="no-drag flex items-center gap-0.5">
        <button
          onClick={minimize}
          className="w-8 h-8 flex items-center justify-center rounded-md 
                     text-gray-500 hover:text-gray-200 hover:bg-white/8 transition-colors"
          title="Minimize"
        >
          <Minus size={14} />
        </button>
        <button
          onClick={maximize}
          className="w-8 h-8 flex items-center justify-center rounded-md 
                     text-gray-500 hover:text-gray-200 hover:bg-white/8 transition-colors"
          title="Maximize"
        >
          <Square size={11} />
        </button>
        <button
          onClick={close}
          className="w-8 h-8 flex items-center justify-center rounded-md 
                     text-gray-500 hover:text-red-400 hover:bg-red-500/10 transition-colors"
          title="Close"
        >
          <X size={14} />
        </button>
      </div>
    </div>
  )
}
