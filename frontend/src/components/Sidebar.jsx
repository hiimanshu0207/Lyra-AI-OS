/**
 * Lyra AI OS — Sidebar Navigation
 * Conversation list + page navigation + bottom status bar.
 */

import { useState } from 'react'
import {
  MessageSquare, Brain, Puzzle, Settings, Plus, Search,
  ChevronLeft, ChevronRight, Trash2, Pencil, Check, X, Sparkles,
  Wifi, WifiOff, MoreHorizontal
} from 'lucide-react'
import { useConversationStore, useUIStore } from '../store'
import { clsx } from 'clsx'
import { formatDistanceToNow } from 'date-fns'

const NAV_ITEMS = [
  { id: 'chat',     icon: MessageSquare, label: 'Chat' },
  { id: 'memory',   icon: Brain,         label: 'Memory' },
  { id: 'plugins',  icon: Puzzle,        label: 'Plugins' },
  { id: 'settings', icon: Settings,      label: 'Settings' },
]

export default function Sidebar() {
  const { sidebarOpen, toggleSidebar, activePage, setActivePage, backendConnected } = useUIStore()
  const {
    conversations, activeConversationId, isLoading,
    createConversation, selectConversation, deleteConversation, renameConversation
  } = useConversationStore()

  const [search, setSearch] = useState('')
  const [editingId, setEditingId] = useState(null)
  const [editTitle, setEditTitle] = useState('')

  const filtered = conversations.filter((c) =>
    c.title?.toLowerCase().includes(search.toLowerCase())
  )

  const handleNewChat = async () => {
    setActivePage('chat')
    await createConversation('New Conversation')
  }

  const handleRename = async (id) => {
    if (editTitle.trim()) {
      await renameConversation(id, editTitle.trim())
    }
    setEditingId(null)
  }

  return (
    <aside
      className={clsx(
        'flex flex-col flex-shrink-0 border-r border-white/5 bg-surface-100/60',
        'transition-all duration-200 ease-in-out overflow-hidden',
        sidebarOpen ? 'w-64' : 'w-14'
      )}
    >
      {/* Logo + Collapse toggle */}
      <div className="flex items-center justify-between px-3 py-3 border-b border-white/5">
        {sidebarOpen && (
          <div className="flex items-center gap-2">
            <div className="w-7 h-7 rounded-lg bg-lyra-600 flex items-center justify-center shadow-glow-sm">
              <Sparkles size={14} className="text-white" />
            </div>
            <span className="font-semibold text-sm text-gradient">Lyra AI</span>
          </div>
        )}
        <button
          onClick={toggleSidebar}
          className="btn-icon ml-auto"
          title={sidebarOpen ? 'Collapse sidebar' : 'Expand sidebar'}
        >
          {sidebarOpen ? <ChevronLeft size={16} /> : <ChevronRight size={16} />}
        </button>
      </div>

      {/* Nav items */}
      <nav className="px-2 py-2 space-y-0.5">
        {NAV_ITEMS.map(({ id, icon: Icon, label }) => (
          <button
            key={id}
            onClick={() => setActivePage(id)}
            className={clsx('sidebar-item w-full', activePage === id && 'active')}
            title={!sidebarOpen ? label : undefined}
          >
            <Icon size={18} className="flex-shrink-0" />
            {sidebarOpen && <span className="text-sm truncate">{label}</span>}
          </button>
        ))}
      </nav>

      {/* Divider */}
      <div className="mx-3 border-t border-white/5 my-1" />

      {/* New Chat + Search — only when expanded */}
      {sidebarOpen && (
        <div className="px-2 space-y-1.5 mb-1">
          <button
            onClick={handleNewChat}
            className="flex items-center gap-2 w-full px-3 py-2 rounded-xl 
                       bg-lyra-600/20 hover:bg-lyra-600/30 border border-lyra-600/30 
                       text-lyra-300 hover:text-lyra-200 text-sm font-medium
                       transition-all duration-150 group"
          >
            <Plus size={16} className="group-hover:rotate-90 transition-transform duration-200" />
            New Conversation
          </button>
          <div className="relative">
            <Search size={14} className="absolute left-2.5 top-1/2 -translate-y-1/2 text-gray-500" />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search conversations…"
              className="input-base text-sm pl-8 py-1.5"
            />
          </div>
        </div>
      )}

      {/* Conversation List */}
      <div className="flex-1 overflow-y-auto px-2 pb-2 space-y-0.5 min-h-0">
        {sidebarOpen && isLoading && (
          <div className="space-y-2 p-1">
            {[...Array(4)].map((_, i) => (
              <div key={i} className="h-12 rounded-xl shimmer-loading" />
            ))}
          </div>
        )}

        {sidebarOpen && !isLoading && filtered.length === 0 && (
          <div className="text-center py-8 text-gray-500 text-sm">
            {search ? 'No matches' : 'No conversations yet'}
          </div>
        )}

        {sidebarOpen && filtered.map((conv) => (
          <ConversationItem
            key={conv.id}
            conv={conv}
            isActive={conv.id === activeConversationId}
            isEditing={editingId === conv.id}
            editTitle={editTitle}
            onSelect={() => {
              setActivePage('chat')
              selectConversation(conv.id)
            }}
            onStartEdit={() => { setEditingId(conv.id); setEditTitle(conv.title) }}
            onEditChange={setEditTitle}
            onEditSave={() => handleRename(conv.id)}
            onEditCancel={() => setEditingId(null)}
            onDelete={() => deleteConversation(conv.id)}
          />
        ))}

        {/* New chat icon when collapsed */}
        {!sidebarOpen && (
          <button
            onClick={handleNewChat}
            className="sidebar-item w-full justify-center"
            title="New Conversation"
          >
            <Plus size={18} />
          </button>
        )}
      </div>

      {/* Bottom status */}
      <div className="border-t border-white/5 px-3 py-2 flex items-center gap-2">
        {backendConnected ? (
          <Wifi size={14} className="text-emerald-400 flex-shrink-0" />
        ) : (
          <WifiOff size={14} className="text-red-400 flex-shrink-0" />
        )}
        {sidebarOpen && (
          <span className={clsx('text-xs', backendConnected ? 'text-emerald-400/80' : 'text-red-400/80')}>
            {backendConnected ? 'Backend connected' : 'Backend offline'}
          </span>
        )}
      </div>
    </aside>
  )
}

function ConversationItem({
  conv, isActive, isEditing, editTitle,
  onSelect, onStartEdit, onEditChange, onEditSave, onEditCancel, onDelete
}) {
  const [hovering, setHovering] = useState(false)

  return (
    <div
      className={clsx(
        'group relative flex items-start gap-2 px-3 py-2 rounded-xl cursor-pointer',
        'transition-all duration-150',
        isActive
          ? 'bg-lyra-900/50 border border-lyra-800/40 text-lyra-100'
          : 'hover:bg-white/4 text-gray-400 hover:text-gray-100'
      )}
      onClick={onSelect}
      onMouseEnter={() => setHovering(true)}
      onMouseLeave={() => setHovering(false)}
    >
      {isEditing ? (
        <div
          className="flex-1 flex items-center gap-1"
          onClick={(e) => e.stopPropagation()}
        >
          <input
            autoFocus
            value={editTitle}
            onChange={(e) => onEditChange(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter') onEditSave()
              if (e.key === 'Escape') onEditCancel()
            }}
            className="flex-1 bg-surface-400/60 text-gray-100 text-sm rounded px-2 py-0.5 
                       border border-lyra-500/40 outline-none focus:border-lyra-500"
          />
          <button onClick={onEditSave} className="btn-icon p-1 text-emerald-400"><Check size={13} /></button>
          <button onClick={onEditCancel} className="btn-icon p-1 text-red-400"><X size={13} /></button>
        </div>
      ) : (
        <>
          <div className="flex-1 min-w-0">
            <p className="text-sm font-medium truncate leading-tight">{conv.title}</p>
            <p className="text-xs text-gray-500 mt-0.5">
              {conv.message_count ?? 0} messages
              {conv.updated_at && (
                <> · {formatDistanceToNow(new Date(conv.updated_at), { addSuffix: true })}</>
              )}
            </p>
          </div>

          {/* Action buttons */}
          {(hovering || isActive) && (
            <div
              className="flex items-center gap-0.5 flex-shrink-0"
              onClick={(e) => e.stopPropagation()}
            >
              <button
                onClick={onStartEdit}
                className="p-1 rounded text-gray-500 hover:text-gray-200 hover:bg-white/8 transition-colors"
                title="Rename"
              >
                <Pencil size={12} />
              </button>
              <button
                onClick={onDelete}
                className="p-1 rounded text-gray-500 hover:text-red-400 hover:bg-red-500/10 transition-colors"
                title="Delete"
              >
                <Trash2 size={12} />
              </button>
            </div>
          )}
        </>
      )}
    </div>
  )
}
