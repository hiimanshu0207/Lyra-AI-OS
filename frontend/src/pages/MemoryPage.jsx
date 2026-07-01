/**
 * Lyra AI OS — Memory Browser Page
 * Search, browse, and manage semantic memories.
 */

import { useState, useEffect } from 'react'
import { Search, Brain, Trash2, Tag, Clock, RefreshCw } from 'lucide-react'
import { listMemories, searchMemory, deleteMemory } from '../lib/api'
import { format } from 'date-fns'
import { clsx } from 'clsx'

export default function MemoryPage() {
  const [memories, setMemories] = useState([])
  const [query, setQuery] = useState('')
  const [isLoading, setIsLoading] = useState(true)
  const [isSearching, setIsSearching] = useState(false)
  const [deletingId, setDeletingId] = useState(null)

  const fetchMemories = async () => {
    setIsLoading(true)
    try {
      const data = await listMemories({ limit: 50 })
      setMemories(Array.isArray(data) ? data : data?.memories ?? [])
    } catch (err) {
      console.error('listMemories:', err)
    } finally {
      setIsLoading(false)
    }
  }

  useEffect(() => { fetchMemories() }, [])

  const handleSearch = async () => {
    if (!query.trim()) { fetchMemories(); return }
    setIsSearching(true)
    try {
      const data = await searchMemory(query, { limit: 20 })
      setMemories(Array.isArray(data) ? data : data?.results ?? [])
    } catch (err) {
      console.error('searchMemory:', err)
    } finally {
      setIsSearching(false)
    }
  }

  const handleDelete = async (id) => {
    setDeletingId(id)
    try {
      await deleteMemory(id)
      setMemories((prev) => prev.filter((m) => m.id !== id))
    } catch (err) {
      console.error('deleteMemory:', err)
    } finally {
      setDeletingId(null)
    }
  }

  return (
    <div className="flex flex-col h-full">
      {/* Header */}
      <div className="flex items-center justify-between px-6 py-4 border-b border-white/5">
        <div className="flex items-center gap-3">
          <div className="w-8 h-8 rounded-xl bg-lyra-600/20 border border-lyra-500/30 
                          flex items-center justify-center">
            <Brain size={16} className="text-lyra-400" />
          </div>
          <div>
            <h1 className="font-semibold text-gray-100">Memory</h1>
            <p className="text-xs text-gray-500">{memories.length} stored memories</p>
          </div>
        </div>
        <button onClick={fetchMemories} className="btn-icon" title="Refresh">
          <RefreshCw size={16} className={isLoading ? 'animate-spin' : ''} />
        </button>
      </div>

      {/* Search */}
      <div className="px-6 py-3 border-b border-white/5">
        <div className="flex gap-2">
          <div className="relative flex-1">
            <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-500" />
            <input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && handleSearch()}
              placeholder="Semantic search your memories…"
              className="input-base pl-10"
            />
          </div>
          <button
            onClick={handleSearch}
            disabled={isSearching}
            className="btn-primary px-5"
          >
            {isSearching ? 'Searching…' : 'Search'}
          </button>
        </div>
      </div>

      {/* Memory list */}
      <div className="flex-1 overflow-y-auto p-6 space-y-3">
        {isLoading ? (
          <div className="space-y-3">
            {[...Array(6)].map((_, i) => (
              <div key={i} className="h-24 rounded-xl shimmer-loading" />
            ))}
          </div>
        ) : memories.length === 0 ? (
          <div className="flex flex-col items-center justify-center h-full text-center py-16">
            <Brain size={48} className="text-gray-700 mb-4" />
            <p className="text-gray-400 font-medium">No memories yet</p>
            <p className="text-gray-600 text-sm mt-1">
              Memories are created automatically during conversations.
            </p>
          </div>
        ) : (
          memories.map((mem) => <MemoryCard key={mem.id} memory={mem} onDelete={handleDelete} deletingId={deletingId} />)
        )}
      </div>
    </div>
  )
}

function MemoryCard({ memory, onDelete, deletingId }) {
  const tags = Array.isArray(memory.tags) ? memory.tags : []

  return (
    <div className="card group animate-fade-in">
      <div className="flex items-start justify-between gap-4">
        <div className="flex-1 min-w-0">
          <p className="text-sm text-gray-200 leading-relaxed line-clamp-3">
            {memory.content}
          </p>

          <div className="flex items-center flex-wrap gap-2 mt-3">
            {/* Type badge */}
            <span className={clsx(
              'text-xs px-2 py-0.5 rounded-full font-medium',
              memory.memory_type === 'semantic'   ? 'bg-lyra-900/60 text-lyra-400 border border-lyra-800/40' :
              memory.memory_type === 'episodic'   ? 'bg-blue-900/60 text-blue-400 border border-blue-800/40' :
              memory.memory_type === 'procedural' ? 'bg-green-900/60 text-green-400 border border-green-800/40' :
                                                     'bg-surface-400/60 text-gray-400'
            )}>
              {memory.memory_type ?? 'memory'}
            </span>

            {/* Tags */}
            {tags.slice(0, 4).map((tag) => (
              <span key={tag} className="flex items-center gap-1 text-xs px-2 py-0.5 rounded-full
                                          bg-surface-400/40 text-gray-500 border border-white/5">
                <Tag size={10} />
                {tag}
              </span>
            ))}

            {/* Timestamp */}
            {memory.created_at && (
              <span className="flex items-center gap-1 text-xs text-gray-600 ml-auto">
                <Clock size={10} />
                {format(new Date(memory.created_at), 'MMM d, HH:mm')}
              </span>
            )}
          </div>
        </div>

        <button
          onClick={() => onDelete(memory.id)}
          disabled={deletingId === memory.id}
          className="flex-shrink-0 p-1.5 rounded-lg text-gray-600 hover:text-red-400 
                     hover:bg-red-500/10 transition-colors opacity-0 group-hover:opacity-100"
          title="Delete memory"
        >
          <Trash2 size={14} />
        </button>
      </div>

      {/* Relevance score */}
      {memory.score !== undefined && (
        <div className="mt-2 flex items-center gap-2">
          <div className="flex-1 bg-surface-400/40 rounded-full h-1">
            <div
              className="bg-lyra-500 h-1 rounded-full"
              style={{ width: `${Math.round((memory.score ?? 0) * 100)}%` }}
            />
          </div>
          <span className="text-xs text-gray-600">{Math.round((memory.score ?? 0) * 100)}% match</span>
        </div>
      )}
    </div>
  )
}
