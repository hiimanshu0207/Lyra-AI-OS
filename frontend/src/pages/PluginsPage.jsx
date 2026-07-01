/**
 * Lyra AI OS — Plugin Manager Page
 * Lists installed plugins with load/unload controls.
 */

import { useState, useEffect } from 'react'
import { Puzzle, Play, Square, RefreshCw, Shield, ChevronDown, ChevronUp, AlertTriangle } from 'lucide-react'
import { listPlugins, loadPlugin, unloadPlugin } from '../lib/api'
import { clsx } from 'clsx'

export default function PluginsPage() {
  const [plugins, setPlugins] = useState([])
  const [isLoading, setIsLoading] = useState(true)
  const [actionId, setActionId] = useState(null)

  const fetchPlugins = async () => {
    setIsLoading(true)
    try {
      const data = await listPlugins()
      setPlugins(Array.isArray(data) ? data : data?.plugins ?? [])
    } catch (err) {
      console.error('listPlugins:', err)
    } finally {
      setIsLoading(false)
    }
  }

  useEffect(() => { fetchPlugins() }, [])

  const handleToggle = async (plugin) => {
    setActionId(plugin.plugin_id)
    try {
      if (plugin.is_loaded) {
        await unloadPlugin(plugin.plugin_id)
        setPlugins((prev) => prev.map((p) =>
          p.plugin_id === plugin.plugin_id ? { ...p, is_loaded: false } : p
        ))
      } else {
        await loadPlugin(plugin.plugin_id)
        setPlugins((prev) => prev.map((p) =>
          p.plugin_id === plugin.plugin_id ? { ...p, is_loaded: true, load_error: null } : p
        ))
      }
    } catch (err) {
      console.error('plugin toggle:', err)
    } finally {
      setActionId(null)
    }
  }

  const loaded = plugins.filter((p) => p.is_loaded)
  const unloaded = plugins.filter((p) => !p.is_loaded)

  return (
    <div className="flex flex-col h-full">
      {/* Header */}
      <div className="flex items-center justify-between px-6 py-4 border-b border-white/5">
        <div className="flex items-center gap-3">
          <div className="w-8 h-8 rounded-xl bg-lyra-600/20 border border-lyra-500/30
                          flex items-center justify-center">
            <Puzzle size={16} className="text-lyra-400" />
          </div>
          <div>
            <h1 className="font-semibold text-gray-100">Plugins</h1>
            <p className="text-xs text-gray-500">
              {loaded.length} active · {plugins.length} installed
            </p>
          </div>
        </div>
        <button onClick={fetchPlugins} className="btn-icon" title="Refresh">
          <RefreshCw size={16} className={isLoading ? 'animate-spin' : ''} />
        </button>
      </div>

      {/* Plugin list */}
      <div className="flex-1 overflow-y-auto p-6 space-y-3">
        {isLoading ? (
          <div className="space-y-3">
            {[...Array(4)].map((_, i) => (
              <div key={i} className="h-20 rounded-xl shimmer-loading" />
            ))}
          </div>
        ) : plugins.length === 0 ? (
          <div className="flex flex-col items-center justify-center h-full text-center py-16">
            <Puzzle size={48} className="text-gray-700 mb-4" />
            <p className="text-gray-400 font-medium">No plugins installed</p>
            <p className="text-gray-600 text-sm mt-1">
              Place plugin folders in the{' '}
              <code className="text-lyra-400">plugins/</code> directory.
            </p>
          </div>
        ) : (
          plugins.map((plugin) => (
            <PluginCard
              key={plugin.plugin_id}
              plugin={plugin}
              isActing={actionId === plugin.plugin_id}
              onToggle={() => handleToggle(plugin)}
            />
          ))
        )}
      </div>
    </div>
  )
}

function PluginCard({ plugin, isActing, onToggle }) {
  const [expanded, setExpanded] = useState(false)
  const permissions = (() => {
    try { return JSON.parse(plugin.permissions_json || '[]') } catch { return [] }
  })()
  const manifest = (() => {
    try { return JSON.parse(plugin.manifest_json || '{}') } catch { return {} }
  })()

  return (
    <div className={clsx(
      'card transition-all duration-200',
      plugin.is_loaded && 'border-lyra-800/40 bg-lyra-950/30'
    )}>
      <div className="flex items-start gap-4">
        {/* Icon */}
        <div className={clsx(
          'w-10 h-10 rounded-xl flex items-center justify-center flex-shrink-0',
          plugin.is_loaded
            ? 'bg-lyra-600/30 border border-lyra-500/40'
            : 'bg-surface-400/40 border border-white/8'
        )}>
          <Puzzle size={20} className={plugin.is_loaded ? 'text-lyra-400' : 'text-gray-500'} />
        </div>

        {/* Info */}
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2 flex-wrap">
            <h3 className="font-semibold text-gray-100 text-sm">{plugin.name}</h3>
            <span className="text-xs text-gray-500">v{plugin.version}</span>
            {plugin.is_loaded && (
              <span className="text-xs px-2 py-0.5 rounded-full bg-emerald-900/40 text-emerald-400 border border-emerald-800/40">
                Active
              </span>
            )}
            {plugin.load_error && (
              <span className="text-xs px-2 py-0.5 rounded-full bg-red-900/40 text-red-400 border border-red-800/40 flex items-center gap-1">
                <AlertTriangle size={10} /> Error
              </span>
            )}
          </div>
          <p className="text-xs text-gray-500 mt-0.5 line-clamp-1">{plugin.description}</p>

          {/* Author + permissions */}
          <div className="flex items-center gap-3 mt-1.5">
            {plugin.author && (
              <span className="text-xs text-gray-600">by {plugin.author}</span>
            )}
            {permissions.length > 0 && (
              <div className="flex items-center gap-1 text-xs text-gray-600">
                <Shield size={10} />
                {permissions.length} permission{permissions.length !== 1 ? 's' : ''}
              </div>
            )}
          </div>
        </div>

        {/* Controls */}
        <div className="flex items-center gap-2 flex-shrink-0">
          <button
            onClick={() => setExpanded((e) => !e)}
            className="btn-icon"
            title="Show details"
          >
            {expanded ? <ChevronUp size={16} /> : <ChevronDown size={16} />}
          </button>
          <button
            onClick={onToggle}
            disabled={isActing}
            className={clsx(
              'flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm font-medium transition-all duration-150',
              plugin.is_loaded
                ? 'bg-surface-400/60 hover:bg-red-900/30 text-gray-300 hover:text-red-300 border border-white/10'
                : 'bg-lyra-600/20 hover:bg-lyra-600/40 text-lyra-300 border border-lyra-600/30'
            )}
          >
            {isActing ? (
              <RefreshCw size={14} className="animate-spin" />
            ) : plugin.is_loaded ? (
              <><Square size={12} /> Unload</>
            ) : (
              <><Play size={12} /> Load</>
            )}
          </button>
        </div>
      </div>

      {/* Expanded details */}
      {expanded && (
        <div className="mt-4 pt-4 border-t border-white/5 space-y-3 animate-fade-in">
          {plugin.load_error && (
            <div className="bg-red-900/20 border border-red-800/40 rounded-lg p-3 text-xs text-red-300">
              <strong>Load Error:</strong> {plugin.load_error}
            </div>
          )}
          {permissions.length > 0 && (
            <div>
              <p className="text-xs font-medium text-gray-400 mb-2">Permissions</p>
              <div className="flex flex-wrap gap-1.5">
                {permissions.map((perm) => (
                  <span key={perm}
                    className="text-xs px-2 py-0.5 rounded bg-surface-400/40 text-gray-500 border border-white/5">
                    {perm}
                  </span>
                ))}
              </div>
            </div>
          )}
          {manifest.commands?.length > 0 && (
            <div>
              <p className="text-xs font-medium text-gray-400 mb-2">Commands</p>
              <div className="space-y-1">
                {manifest.commands.map((cmd) => (
                  <div key={cmd.name} className="flex items-center gap-2 text-xs">
                    <code className="text-lyra-400 bg-surface-400/40 px-1.5 py-0.5 rounded">{cmd.name}</code>
                    <span className="text-gray-500">{cmd.description}</span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
