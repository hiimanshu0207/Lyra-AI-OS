# Lyra AI OS

**Production-grade, cross-device AI assistant built with FastAPI + Electron + React.**

---

## Quick Start

### 1. Backend

```bash
cd backend
pip install -r requirements.txt
cp .env.example .env     # Add your API keys
python main.py
# → http://localhost:8765
```

### 2. Frontend (Development)

```bash
cd frontend
npm install
npm run dev:vite     # Vite dev server on :5173
# Open http://localhost:5173 in browser  — or —
npm run dev          # Full Electron app
```

### 3. Production Build

```bash
cd frontend
npm run build        # Creates dist/ + Electron installer in dist-electron/
```

---

## Architecture

```
Lyra AI OS/
├── backend/                # FastAPI Python backend
│   ├── main.py             # App entry point
│   ├── config.py           # Settings (pydantic-settings)
│   ├── routers/            # API route handlers
│   │   ├── chat.py         # Conversation CRUD + SSE streaming
│   │   ├── memory.py       # Semantic memory CRUD + search
│   │   ├── plugins.py      # Plugin management
│   │   ├── sync.py         # Cross-device sync
│   │   └── system.py       # Health, info, providers
│   ├── services/
│   │   ├── ai/             # Gemini, Claude, OpenAI, Ollama providers
│   │   ├── memory/         # SentenceTransformers + FAISS embeddings
│   │   ├── security/       # AES-256-GCM encryption, JWT auth
│   │   ├── sync/           # LAN mDNS + Firebase + conflict resolution
│   │   ├── plugins/        # Plugin loader, sandbox, event bus
│   │   └── mcp/            # FastMCP tools server
│   └── tests/              # pytest (21 tests, all passing)
│
├── frontend/               # Electron + React + Vite
│   ├── electron/
│   │   ├── main.js         # Electron main process (window, tray, IPC)
│   │   └── preload.js      # Secure contextBridge API
│   └── src/
│       ├── App.jsx          # Root shell + backend connectivity
│       ├── components/
│       │   ├── TitleBar.jsx # Custom frameless window titlebar
│       │   ├── Sidebar.jsx  # Navigation + conversation list
│       │   └── BackendOffline.jsx
│       ├── pages/
│       │   ├── ChatPage.jsx    # Streaming chat UI
│       │   ├── MemoryPage.jsx  # Memory browser + semantic search
│       │   ├── PluginsPage.jsx # Plugin manager
│       │   └── SettingsPage.jsx
│       ├── store/index.js   # Zustand global state
│       └── lib/api.js       # Backend API client
│
└── plugins/                # First-party plugins
    ├── file-manager/
    ├── system-control/
    ├── web-search/
    ├── calendar/
    └── clipboard/
```

---

## AI Providers

| Provider | Status | Config |
|----------|--------|--------|
| Ollama (local) | ✅ Auto-detected | Requires `ollama serve` |
| Gemini | ⚙️ API key required | `GEMINI_API_KEY` |
| Claude | ⚙️ API key required | `CLAUDE_API_KEY` |
| OpenAI | ⚙️ API key required | `OPENAI_API_KEY` |

---

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/health` | Health check |
| GET | `/api/system/info` | App info |
| GET | `/api/system/providers/status` | Provider health |
| POST | `/api/chat/conversations` | Create conversation |
| GET | `/api/chat/conversations` | List conversations |
| POST | `/api/chat/conversations/{id}/stream` | Stream chat (SSE) |
| POST | `/api/memory/search` | Semantic memory search |
| GET | `/api/plugins` | List plugins |
| POST | `/api/plugins/{id}/load` | Load plugin |

Full docs at `http://localhost:8765/api/docs` when backend is running.
