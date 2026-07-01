/**
 * Lyra AI OS — Backend API Client
 * Handles all HTTP communication with the FastAPI backend.
 * Supports REST, SSE streaming, and WebSocket connections.
 *
 * In dev:    relative URLs → Vite proxy → backend on :8765
 * In Vercel: reads BACKEND_URL from localStorage (set in Settings)
 *            falls back to VITE_API_URL env var, then localhost
 */

/**
 * Get the backend base URL at runtime.
 * Priority: localStorage (user-set tunnel URL) > env var > localhost
 */
export function getBaseUrl() {
  if (import.meta.env.DEV) return '' // Vite proxy handles it
  return (
    localStorage.getItem('lyra_backend_url') ||
    import.meta.env.VITE_API_URL ||
    'http://127.0.0.1:8765'
  )
}

const BASE_URL = import.meta.env.DEV ? '' : getBaseUrl()

class ApiError extends Error {
  constructor(status, code, message, details) {
    super(message)
    this.status = status
    this.code = code
    this.details = details
  }
}

async function handleResponse(res) {
  if (res.status === 204) return null
  const data = await res.json().catch(() => null)
  if (!res.ok) {
    throw new ApiError(res.status, data?.error ?? 'UNKNOWN', data?.message ?? res.statusText, data?.details)
  }
  return data
}

function getDeviceId() {
  let id = localStorage.getItem('lyra_device_id')
  if (!id) {
    id = crypto.randomUUID().replace(/-/g, '')
    localStorage.setItem('lyra_device_id', id)
  }
  return id
}

function getHeaders(extra = {}) {
  return {
    'Content-Type': 'application/json',
    'X-Device-ID': getDeviceId(),
    ...extra,
  }
}

// ─── Health ────────────────────────────────────────────────────────────────────

export async function checkHealth() {
  const res = await fetch(`${BASE_URL}/health`)
  return handleResponse(res)
}

export async function getSystemInfo() {
  const res = await fetch(`${BASE_URL}/api/system/info`, { headers: getHeaders() })
  return handleResponse(res)
}

export async function getProviderStatus() {
  const res = await fetch(`${BASE_URL}/api/system/providers/status`, { headers: getHeaders() })
  return handleResponse(res)
}

export async function switchProvider(provider, conversationId) {
  const res = await fetch(`${BASE_URL}/api/system/providers/switch`, {
    method: 'POST',
    headers: getHeaders(),
    body: JSON.stringify({ provider, conversation_id: conversationId }),
  })
  return handleResponse(res)
}

// ─── Conversations ─────────────────────────────────────────────────────────────

export async function listConversations(params = {}) {
  const qs = new URLSearchParams(params).toString()
  const res = await fetch(`${BASE_URL}/api/chat/conversations${qs ? '?' + qs : ''}`, {
    headers: getHeaders(),
  })
  return handleResponse(res)
}

export async function createConversation(body) {
  const res = await fetch(`${BASE_URL}/api/chat/conversations`, {
    method: 'POST',
    headers: getHeaders(),
    body: JSON.stringify(body),
  })
  return handleResponse(res)
}

export async function getConversation(id) {
  const res = await fetch(`${BASE_URL}/api/chat/conversations/${id}`, {
    headers: getHeaders(),
  })
  return handleResponse(res)
}

export async function updateConversation(id, body) {
  const res = await fetch(`${BASE_URL}/api/chat/conversations/${id}`, {
    method: 'PATCH',
    headers: getHeaders(),
    body: JSON.stringify(body),
  })
  return handleResponse(res)
}

export async function deleteConversation(id) {
  const res = await fetch(`${BASE_URL}/api/chat/conversations/${id}`, {
    method: 'DELETE',
    headers: getHeaders(),
  })
  return handleResponse(res)
}

export async function getConversationMessages(id, params = {}) {
  const qs = new URLSearchParams(params).toString()
  const res = await fetch(`${BASE_URL}/api/chat/conversations/${id}/messages${qs ? '?' + qs : ''}`, {
    headers: getHeaders(),
  })
  return handleResponse(res)
}

// ─── Streaming Chat ────────────────────────────────────────────────────────────

/**
 * Stream a chat response via SSE.
 * @param {string} conversationId
 * @param {string} content - User message text
 * @param {object} options - provider, model, stream
 * @param {function} onChunk - Called with each text chunk
 * @param {function} onDone - Called when stream completes with final message
 * @param {function} onError - Called on error
 * @returns {function} abort - Call to cancel the stream
 */
export function streamChat(conversationId, content, options, onChunk, onDone, onError) {
  const controller = new AbortController()

  fetch(`${BASE_URL}/api/chat/conversations/${conversationId}/stream`, {
    method: 'POST',
    headers: getHeaders(),
    body: JSON.stringify({ content, ...options }),
    signal: controller.signal,
  }).then(async (res) => {
    if (!res.ok) {
      const err = await res.json().catch(() => ({ message: res.statusText }))
      onError(new ApiError(res.status, err.error, err.message, err.details))
      return
    }

    const reader = res.body.getReader()
    const decoder = new TextDecoder()
    let buffer = ''

    while (true) {
      const { done, value } = await reader.read()
      if (done) break

      buffer += decoder.decode(value, { stream: true })
      const lines = buffer.split('\n')
      buffer = lines.pop() // Keep incomplete line in buffer

      for (const line of lines) {
        if (line.startsWith('data: ')) {
          const raw = line.slice(6).trim()
          if (raw === '[DONE]') {
            onDone()
            return
          }
          try {
            const chunk = JSON.parse(raw)
            if (chunk.type === 'token') {
              onChunk(chunk.content)
            } else if (chunk.type === 'done') {
              onDone(chunk)
            } else if (chunk.type === 'error') {
              onError(new Error(chunk.message))
            }
          } catch {
            // Non-JSON line, skip
          }
        }
      }
    }
    onDone()
  }).catch((err) => {
    if (err.name !== 'AbortError') {
      onError(err)
    }
  })

  return () => controller.abort()
}

// ─── Memory ────────────────────────────────────────────────────────────────────

export async function searchMemory(query, params = {}) {
  const res = await fetch(`${BASE_URL}/api/memory/search`, {
    method: 'POST',
    headers: getHeaders(),
    body: JSON.stringify({ query, ...params }),
  })
  return handleResponse(res)
}

export async function listMemories(params = {}) {
  const qs = new URLSearchParams(params).toString()
  const res = await fetch(`${BASE_URL}/api/memory${qs ? '?' + qs : ''}`, {
    headers: getHeaders(),
  })
  return handleResponse(res)
}

export async function deleteMemory(id) {
  const res = await fetch(`${BASE_URL}/api/memory/${id}`, {
    method: 'DELETE',
    headers: getHeaders(),
  })
  return handleResponse(res)
}

export async function getClipboardHistory(params = {}) {
  const qs = new URLSearchParams(params).toString()
  const res = await fetch(`${BASE_URL}/api/memory/clipboard${qs ? '?' + qs : ''}`, {
    headers: getHeaders(),
  })
  return handleResponse(res)
}

// ─── Plugins ───────────────────────────────────────────────────────────────────

export async function listPlugins() {
  const res = await fetch(`${BASE_URL}/api/plugins`, { headers: getHeaders() })
  return handleResponse(res)
}

export async function loadPlugin(pluginId) {
  const res = await fetch(`${BASE_URL}/api/plugins/${pluginId}/load`, {
    method: 'POST',
    headers: getHeaders(),
  })
  return handleResponse(res)
}

export async function unloadPlugin(pluginId) {
  const res = await fetch(`${BASE_URL}/api/plugins/${pluginId}/unload`, {
    method: 'POST',
    headers: getHeaders(),
  })
  return handleResponse(res)
}

export async function invokePluginCommand(pluginId, command, args = {}) {
  const res = await fetch(`${BASE_URL}/api/plugins/${pluginId}/invoke`, {
    method: 'POST',
    headers: getHeaders(),
    body: JSON.stringify({ command, args }),
  })
  return handleResponse(res)
}

// ─── Sync / Devices ────────────────────────────────────────────────────────────

export async function getSyncStatus() {
  const res = await fetch(`${BASE_URL}/api/system/sync/status`, { headers: getHeaders() })
  return handleResponse(res)
}

export async function listDevices() {
  const res = await fetch(`${BASE_URL}/api/sync/devices`, { headers: getHeaders() })
  return handleResponse(res)
}

export { ApiError, getDeviceId }
