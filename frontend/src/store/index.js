/**
 * Lyra AI OS — Global State Store (Zustand)
 * Manages conversations, messages, UI state, and backend connectivity.
 */

import { create } from 'zustand'
import { persist } from 'zustand/middleware'
import * as api from '../lib/api'

// ─── Conversation Store ────────────────────────────────────────────────────────

export const useConversationStore = create(
  persist(
    (set, get) => ({
      conversations: [],
      activeConversationId: null,
      messages: {}, // { [conversationId]: Message[] }
      isLoading: false,
      isSending: false,
      streamingMessageId: null,
      abortStream: null,

      // Load all conversations from backend
      fetchConversations: async () => {
        set({ isLoading: true })
        try {
          const convs = await api.listConversations()
          set({ conversations: Array.isArray(convs) ? convs : [] })
        } catch (err) {
          console.error('fetchConversations:', err)
        } finally {
          set({ isLoading: false })
        }
      },

      // Create a new conversation and make it active
      createConversation: async (title = 'New Conversation') => {
        const conv = await api.createConversation({ title })
        set((state) => ({
          conversations: [conv, ...state.conversations],
          activeConversationId: conv.id,
          messages: { ...state.messages, [conv.id]: [] },
        }))
        return conv
      },

      // Select a conversation by ID, loading its messages if not yet loaded
      selectConversation: async (id) => {
        set({ activeConversationId: id })
        const { messages } = get()
        if (!messages[id]) {
          await get().fetchMessages(id)
        }
      },

      // Fetch messages for a conversation
      fetchMessages: async (conversationId) => {
        try {
          const data = await api.getConversationMessages(conversationId)
          const msgs = Array.isArray(data) ? data : (data?.messages ?? [])
          set((state) => ({
            messages: { ...state.messages, [conversationId]: msgs },
          }))
        } catch (err) {
          console.error('fetchMessages:', err)
        }
      },

      // Send a message and stream the response
      sendMessage: async (conversationId, content) => {
        const userMsg = {
          id: `tmp_${Date.now()}`,
          conversation_id: conversationId,
          role: 'user',
          content,
          created_at: new Date().toISOString(),
        }

        const assistantMsgId = `streaming_${Date.now()}`
        const assistantMsg = {
          id: assistantMsgId,
          conversation_id: conversationId,
          role: 'assistant',
          content: '',
          is_streaming: true,
          created_at: new Date().toISOString(),
        }

        // Optimistically add user message + placeholder assistant message
        set((state) => ({
          messages: {
            ...state.messages,
            [conversationId]: [
              ...(state.messages[conversationId] ?? []),
              userMsg,
              assistantMsg,
            ],
          },
          isSending: true,
          streamingMessageId: assistantMsgId,
        }))

        const abort = api.streamChat(
          conversationId,
          content,
          {},
          // onChunk: append text to assistant message
          (chunk) => {
            set((state) => ({
              messages: {
                ...state.messages,
                [conversationId]: state.messages[conversationId]?.map((m) =>
                  m.id === assistantMsgId
                    ? { ...m, content: m.content + chunk }
                    : m
                ),
              },
            }))
          },
          // onDone: finalize message
          (finalChunk) => {
            set((state) => ({
              messages: {
                ...state.messages,
                [conversationId]: state.messages[conversationId]?.map((m) =>
                  m.id === assistantMsgId
                    ? { ...m, is_streaming: false, id: finalChunk?.message_id ?? m.id }
                    : m
                ),
              },
              isSending: false,
              streamingMessageId: null,
              abortStream: null,
            }))
            // Refresh conversations to update message_count / last_active
            get().fetchConversations()
          },
          // onError
          (err) => {
            console.error('streamChat error:', err)
            set((state) => ({
              messages: {
                ...state.messages,
                [conversationId]: state.messages[conversationId]?.map((m) =>
                  m.id === assistantMsgId
                    ? { ...m, is_streaming: false, is_error: true, content: err.message || 'Error generating response' }
                    : m
                ),
              },
              isSending: false,
              streamingMessageId: null,
              abortStream: null,
            }))
          }
        )

        set({ abortStream: abort })
      },

      // Cancel the active stream
      cancelStream: () => {
        const { abortStream, streamingMessageId, activeConversationId } = get()
        if (abortStream) {
          abortStream()
          set((state) => ({
            messages: {
              ...state.messages,
              [activeConversationId]: state.messages[activeConversationId]?.map((m) =>
                m.id === streamingMessageId
                  ? { ...m, is_streaming: false }
                  : m
              ),
            },
            isSending: false,
            streamingMessageId: null,
            abortStream: null,
          }))
        }
      },

      // Delete a conversation
      deleteConversation: async (id) => {
        await api.deleteConversation(id)
        set((state) => {
          const convs = state.conversations.filter((c) => c.id !== id)
          const msgs = { ...state.messages }
          delete msgs[id]
          return {
            conversations: convs,
            activeConversationId: state.activeConversationId === id
              ? (convs[0]?.id ?? null)
              : state.activeConversationId,
            messages: msgs,
          }
        })
      },

      // Rename a conversation
      renameConversation: async (id, title) => {
        const updated = await api.updateConversation(id, { title })
        set((state) => ({
          conversations: state.conversations.map((c) =>
            c.id === id ? { ...c, title } : c
          ),
        }))
        return updated
      },
    }),
    {
      name: 'lyra-conversations',
      partialize: (state) => ({
        conversations: state.conversations,
        activeConversationId: state.activeConversationId,
      }),
    }
  )
)

// ─── UI Store ─────────────────────────────────────────────────────────────────

export const useUIStore = create((set) => ({
  sidebarOpen: true,
  activePage: 'chat', // 'chat' | 'memory' | 'plugins' | 'settings'
  backendConnected: false,
  backendChecking: true,
  theme: 'dark',

  setSidebarOpen: (open) => set({ sidebarOpen: open }),
  toggleSidebar: () => set((s) => ({ sidebarOpen: !s.sidebarOpen })),
  setActivePage: (page) => set({ activePage: page }),
  setBackendConnected: (connected) => set({ backendConnected: connected, backendChecking: false }),
  setBackendChecking: (checking) => set({ backendChecking: checking }),
}))

// ─── System Store ─────────────────────────────────────────────────────────────

export const useSystemStore = create((set) => ({
  info: null,
  providers: null,
  isLoading: false,

  fetchInfo: async () => {
    try {
      const info = await api.getSystemInfo()
      set({ info })
    } catch {}
  },

  fetchProviders: async () => {
    try {
      const providers = await api.getProviderStatus()
      set({ providers })
    } catch {}
  },
}))
