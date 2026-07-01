/**
 * Lyra AI OS — Chat Page
 * Full conversation view with message list and streaming input.
 */

import { useEffect, useRef, useState, useCallback } from 'react'
import { Send, StopCircle, Plus, Sparkles, Bot, User, AlertCircle, Copy, Check, ChevronDown } from 'lucide-react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import rehypeHighlight from 'rehype-highlight'
import 'highlight.js/styles/github-dark.css'
import { clsx } from 'clsx'
import { useConversationStore, useUIStore } from '../store'
import { format } from 'date-fns'

export default function ChatPage() {
  const {
    activeConversationId, conversations, messages,
    isSending, streamingMessageId,
    createConversation, selectConversation, sendMessage, cancelStream, fetchMessages
  } = useConversationStore()

  const [input, setInput] = useState('')
  const [showScrollBtn, setShowScrollBtn] = useState(false)
  const messagesEndRef = useRef(null)
  const messagesContainerRef = useRef(null)
  const textareaRef = useRef(null)

  const activeConv = conversations.find((c) => c.id === activeConversationId)
  const activeMessages = (activeConversationId ? messages[activeConversationId] : null) ?? []

  // Auto-scroll to bottom when new messages arrive
  useEffect(() => {
    if (!showScrollBtn) {
      messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
    }
  }, [activeMessages])

  // Track scroll position to show/hide scroll-to-bottom button
  const handleScroll = useCallback(() => {
    const el = messagesContainerRef.current
    if (!el) return
    const distFromBottom = el.scrollHeight - el.scrollTop - el.clientHeight
    setShowScrollBtn(distFromBottom > 200)
  }, [])

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
    setShowScrollBtn(false)
  }

  const handleSend = async () => {
    if (!input.trim() || isSending) return

    let convId = activeConversationId
    if (!convId) {
      const conv = await createConversation(input.slice(0, 60) || 'New Conversation')
      convId = conv.id
    }

    const text = input.trim()
    setInput('')
    textareaRef.current?.focus()
    await sendMessage(convId, text)
  }

  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      handleSend()
    }
  }

  // Auto-resize textarea
  const handleInputChange = (e) => {
    setInput(e.target.value)
    const el = e.target
    el.style.height = 'auto'
    el.style.height = Math.min(el.scrollHeight, 200) + 'px'
  }

  // ── Empty State ────────────────────────────────────────────────────────────
  if (!activeConversationId || activeMessages.length === 0) {
    return (
      <div className="flex flex-col h-full">
        {/* Welcome screen */}
        <div className="flex-1 flex flex-col items-center justify-center px-6 pb-32">
          <div className="w-16 h-16 rounded-2xl bg-lyra-600/20 border border-lyra-500/30 
                          flex items-center justify-center mb-6 shadow-glow-md">
            <Sparkles size={32} className="text-lyra-400" />
          </div>
          <h1 className="text-2xl font-bold text-gradient mb-2">Hello, I'm Lyra</h1>
          <p className="text-gray-400 text-center max-w-md mb-8">
            Your cross-device AI assistant. Ask me anything — I remember context 
            across conversations and can help with code, research, writing, and more.
          </p>

          {/* Suggestion chips */}
          <div className="grid grid-cols-2 gap-2 max-w-lg w-full">
            {SUGGESTIONS.map((s) => (
              <button
                key={s}
                onClick={() => setInput(s)}
                className="text-left px-4 py-3 rounded-xl bg-surface-200/60 border border-white/8
                           text-gray-300 text-sm hover:border-lyra-500/40 hover:text-gray-100
                           hover:bg-lyra-900/20 transition-all duration-150"
              >
                {s}
              </button>
            ))}
          </div>
        </div>

        {/* Input always at bottom */}
        <ChatInput
          input={input}
          isSending={isSending}
          textareaRef={textareaRef}
          onChange={handleInputChange}
          onKeyDown={handleKeyDown}
          onSend={handleSend}
          onCancel={cancelStream}
        />
      </div>
    )
  }

  return (
    <div className="flex flex-col h-full relative">
      {/* Conversation header */}
      <div className="flex items-center gap-3 px-5 py-3 border-b border-white/5 flex-shrink-0">
        <div>
          <h2 className="font-semibold text-gray-100 text-sm truncate">{activeConv?.title ?? 'Conversation'}</h2>
          <p className="text-xs text-gray-500">
            {activeMessages.filter(m => m.role !== 'system').length} messages
          </p>
        </div>
      </div>

      {/* Messages */}
      <div
        ref={messagesContainerRef}
        onScroll={handleScroll}
        className="flex-1 overflow-y-auto px-4 py-4 space-y-4"
      >
        {activeMessages.map((msg) => (
          <MessageBubble key={msg.id} message={msg} isStreaming={msg.id === streamingMessageId} />
        ))}
        <div ref={messagesEndRef} />
      </div>

      {/* Scroll to bottom button */}
      {showScrollBtn && (
        <button
          onClick={scrollToBottom}
          className="absolute bottom-24 right-6 w-9 h-9 rounded-full 
                     bg-lyra-600 hover:bg-lyra-500 shadow-glow-sm
                     flex items-center justify-center transition-all duration-150"
        >
          <ChevronDown size={18} className="text-white" />
        </button>
      )}

      {/* Input */}
      <ChatInput
        input={input}
        isSending={isSending}
        textareaRef={textareaRef}
        onChange={handleInputChange}
        onKeyDown={handleKeyDown}
        onSend={handleSend}
        onCancel={cancelStream}
      />
    </div>
  )
}

// ── Message Bubble ─────────────────────────────────────────────────────────────

function MessageBubble({ message, isStreaming }) {
  const [copied, setCopied] = useState(false)
  const isUser = message.role === 'user'
  const isError = message.is_error

  const copyContent = () => {
    navigator.clipboard.writeText(message.content)
    setCopied(true)
    setTimeout(() => setCopied(false), 1500)
  }

  return (
    <div className={clsx('flex gap-3 animate-fade-in', isUser && 'flex-row-reverse')}>
      {/* Avatar */}
      <div className={clsx(
        'w-8 h-8 rounded-xl flex-shrink-0 flex items-center justify-center',
        isUser
          ? 'bg-lyra-700/60 border border-lyra-600/40'
          : 'bg-surface-400/60 border border-white/10'
      )}>
        {isUser
          ? <User size={16} className="text-lyra-300" />
          : <Bot size={16} className="text-gray-300" />
        }
      </div>

      <div className={clsx('group flex flex-col gap-1 max-w-[80%]', isUser && 'items-end')}>
        {/* Bubble */}
        <div className={clsx(
          isUser ? 'msg-user' : isError ? 'msg-assistant border border-red-500/30' : 'msg-assistant'
        )}>
          {isUser ? (
            <p className="text-sm leading-relaxed whitespace-pre-wrap">{message.content}</p>
          ) : isStreaming && !message.content ? (
            // Typing indicator
            <div className="flex gap-1 items-center h-5">
              <div className="typing-dot" />
              <div className="typing-dot" />
              <div className="typing-dot" />
            </div>
          ) : (
            <div className="markdown-content text-sm">
              <ReactMarkdown
                remarkPlugins={[remarkGfm]}
                rehypePlugins={[rehypeHighlight]}
              >
                {message.content}
              </ReactMarkdown>
              {isStreaming && <span className="inline-block w-0.5 h-4 bg-lyra-400 animate-pulse ml-0.5 align-middle" />}
            </div>
          )}

          {isError && (
            <div className="flex items-center gap-1 mt-2 text-red-400 text-xs">
              <AlertCircle size={12} />
              <span>Generation failed</span>
            </div>
          )}
        </div>

        {/* Metadata row */}
        <div className="flex items-center gap-2 opacity-0 group-hover:opacity-100 transition-opacity">
          {message.created_at && (
            <span className="text-xs text-gray-600">
              {format(new Date(message.created_at), 'HH:mm')}
            </span>
          )}
          {message.provider && (
            <span className="text-xs text-gray-600">{message.provider}</span>
          )}
          {!isUser && message.content && (
            <button onClick={copyContent} className="btn-icon p-0.5" title="Copy">
              {copied ? <Check size={12} className="text-emerald-400" /> : <Copy size={12} />}
            </button>
          )}
        </div>
      </div>
    </div>
  )
}

// ── Chat Input ─────────────────────────────────────────────────────────────────

function ChatInput({ input, isSending, textareaRef, onChange, onKeyDown, onSend, onCancel }) {
  return (
    <div className="flex-shrink-0 px-4 pb-4 pt-2">
      <div className="flex items-end gap-3 bg-surface-300/70 border border-white/10 rounded-2xl px-4 py-3
                      focus-within:border-lyra-500/50 focus-within:shadow-glow-sm transition-all duration-150">
        <textarea
          ref={textareaRef}
          value={input}
          onChange={onChange}
          onKeyDown={onKeyDown}
          placeholder="Message Lyra… (Shift+Enter for new line)"
          rows={1}
          className="flex-1 bg-transparent text-gray-100 placeholder-gray-500 resize-none outline-none
                     text-sm leading-relaxed max-h-48 overflow-y-auto scrollbar-hidden"
          style={{ minHeight: '24px' }}
        />
        <button
          onClick={isSending ? onCancel : onSend}
          disabled={!isSending && !input.trim()}
          className={clsx(
            'flex-shrink-0 w-9 h-9 rounded-xl flex items-center justify-center transition-all duration-150',
            isSending
              ? 'bg-red-600/80 hover:bg-red-500 text-white'
              : input.trim()
              ? 'bg-lyra-600 hover:bg-lyra-500 text-white shadow-glow-sm hover:shadow-glow-md'
              : 'bg-surface-400/60 text-gray-600 cursor-not-allowed'
          )}
          title={isSending ? 'Stop generation' : 'Send message'}
        >
          {isSending ? <StopCircle size={18} /> : <Send size={16} />}
        </button>
      </div>
      <p className="text-center text-xs text-gray-600 mt-2">
        Lyra can make mistakes. Verify important information.
      </p>
    </div>
  )
}

const SUGGESTIONS = [
  'Explain how quantum computing works',
  'Write a Python function to parse JSON',
  'Summarize the key ideas of stoicism',
  'Help me debug this error: TypeError',
]
