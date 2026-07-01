/**
 * Lyra AI OS — Settings Page
 * App configuration, provider setup, and device management.
 */

import { useState, useEffect } from 'react'
import { Settings, Cpu, Wifi, Key, Info, Link, CheckCircle } from 'lucide-react'
import { getBaseUrl } from '../lib/api'
import { useSystemStore } from '../store'
import { clsx } from 'clsx'

export default function SettingsPage() {
  const { info, providers, fetchInfo, fetchProviders } = useSystemStore()


  useEffect(() => {
    fetchInfo()
    fetchProviders()
  }, [])

  const SECTIONS = [
    { id: 'connection', icon: Link,     label: 'Connection' },
    { id: 'providers',  icon: Cpu,      label: 'AI Providers' },
    { id: 'sync',       icon: Wifi,     label: 'Sync & Devices' },
    { id: 'security',   icon: Key,      label: 'Security & Privacy' },
    { id: 'about',      icon: Info,     label: 'About' },
  ]
  const [activeSection, setActiveSection] = useState('connection')

  return (
    <div className="flex h-full">
      {/* Settings nav */}
      <div className="w-52 border-r border-white/5 p-3 flex-shrink-0">
        <div className="flex items-center gap-2 px-3 py-2 mb-2">
          <Settings size={16} className="text-lyra-400" />
          <span className="font-semibold text-sm text-gray-100">Settings</span>
        </div>
        {SECTIONS.map(({ id, icon: Icon, label }) => (
          <button
            key={id}
            onClick={() => setActiveSection(id)}
            className={clsx('sidebar-item w-full', activeSection === id && 'active')}
          >
            <Icon size={16} />
            <span className="text-sm">{label}</span>
          </button>
        ))}
      </div>

      {/* Settings content */}
      <div className="flex-1 overflow-y-auto p-6">
        {activeSection === 'connection' && <ConnectionSection />}
        {activeSection === 'providers' && <ProvidersSection providers={providers} />}
        {activeSection === 'sync' && <SyncSection info={info} />}
        {activeSection === 'security' && <SecuritySection />}
        {activeSection === 'about' && <AboutSection info={info} />}
      </div>
    </div>
  )
}

// ── Connection Section ─────────────────────────────────────────────────────────

function ConnectionSection() {
  const saved = localStorage.getItem('lyra_backend_url') || ''
  const [url, setUrl] = useState(saved)
  const [status, setStatus] = useState(null) // null | 'ok' | 'error'
  const [testing, setTesting] = useState(false)

  async function testAndSave() {
    const trimmed = url.trim().replace(/\/$/, '') // strip trailing slash
    if (!trimmed) return
    setTesting(true)
    setStatus(null)
    try {
      const res = await fetch(`${trimmed}/health`, { signal: AbortSignal.timeout(6000) })
      if (res.ok) {
        localStorage.setItem('lyra_backend_url', trimmed)
        setStatus('ok')
      } else {
        setStatus('error')
      }
    } catch {
      setStatus('error')
    } finally {
      setTesting(false)
    }
  }

  const current = getBaseUrl()

  return (
    <div className="space-y-6 max-w-2xl">
      <div>
        <h2 className="text-lg font-semibold text-gray-100">Backend Connection</h2>
        <p className="text-sm text-gray-500 mt-1">
          Paste your Cloudflare Tunnel URL so the web app can reach your local Lyra backend.
        </p>
      </div>

      {/* Current URL */}
      <div className="card space-y-1">
        <p className="text-xs text-gray-500 uppercase tracking-wider">Currently connecting to</p>
        <p className="text-sm font-mono text-lyra-400 break-all">{current || 'Not configured'}</p>
      </div>

      {/* Input */}
      <div className="space-y-3">
        <label className="text-sm text-gray-300 font-medium">Cloudflare Tunnel URL</label>
        <div className="flex gap-2">
          <input
            type="url"
            value={url}
            onChange={e => setUrl(e.target.value)}
            onKeyDown={e => e.key === 'Enter' && testAndSave()}
            placeholder="https://xxxx-xx-xx-xx-xx.trycloudflare.com"
            className="flex-1 bg-surface-400/40 border border-white/10 rounded-lg px-3 py-2 text-sm text-gray-100 placeholder-gray-600 focus:outline-none focus:border-lyra-500/60"
          />
          <button
            onClick={testAndSave}
            disabled={testing || !url.trim()}
            className="btn-primary px-4 py-2 text-sm disabled:opacity-50"
          >
            {testing ? 'Testing…' : 'Save & Test'}
          </button>
        </div>

        {status === 'ok' && (
          <div className="flex items-center gap-2 text-sm text-emerald-400">
            <CheckCircle size={14} />
            Connected! Reload the page to apply.
          </div>
        )}
        {status === 'error' && (
          <p className="text-sm text-red-400">
            Could not reach that URL. Make sure your tunnel is running and the URL is correct.
          </p>
        )}
      </div>

      {/* How-to */}
      <div className="bg-lyra-900/20 border border-lyra-800/40 rounded-xl p-4 space-y-2">
        <p className="text-sm font-medium text-lyra-300">How to get your tunnel URL</p>
        <p className="text-xs text-gray-400">Run this on your PC (one command — no account needed):</p>
        <pre className="text-xs text-lyra-300 bg-surface-400/40 rounded p-2 overflow-x-auto">
{`# Windows PowerShell\nStart-Process .\\start-lyra.ps1`}
        </pre>
        <p className="text-xs text-gray-500">Copy the <span className="text-lyra-400">trycloudflare.com</span> URL from the terminal and paste it above.</p>
      </div>
    </div>
  )
}

// ── Providers Section ──────────────────────────────────────────────────────────

function ProvidersSection({ providers }) {
  const providerList = providers?.providers ?? []

  return (
    <div className="space-y-6 max-w-2xl">
      <div>
        <h2 className="text-lg font-semibold text-gray-100">AI Providers</h2>
        <p className="text-sm text-gray-500 mt-1">
          Configure your AI providers. Active provider: <span className="text-lyra-400">{providers?.active_provider ?? '…'}</span>
        </p>
      </div>

      {providerList.length === 0 ? (
        <div className="card text-center py-8 text-gray-500">Loading provider status…</div>
      ) : (
        <div className="space-y-3">
          {providerList.map((p) => (
            <div key={p.name} className="card">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-3">
                  <div className={clsx(
                    'w-2.5 h-2.5 rounded-full',
                    p.is_available ? 'bg-emerald-400 shadow-[0_0_6px_rgba(52,211,153,0.6)]' :
                    p.is_configured ? 'bg-yellow-400' : 'bg-gray-600'
                  )} />
                  <div>
                    <p className="font-medium text-gray-100 text-sm capitalize">{p.name}</p>
                    <p className="text-xs text-gray-500">
                      {p.is_available ? `${p.latency_ms}ms · Available` :
                       p.is_configured ? 'Configured, not available' :
                       'Not configured'}
                    </p>
                  </div>
                </div>
                {p.error && (
                  <span className="text-xs text-red-400 max-w-xs text-right truncate">{p.error}</span>
                )}
              </div>
              {p.models?.length > 0 && (
                <div className="mt-2 flex flex-wrap gap-1">
                  {p.models.map((m) => (
                    <span key={m} className="text-xs px-2 py-0.5 bg-surface-400/40 rounded text-gray-500 border border-white/5">
                      {m}
                    </span>
                  ))}
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      <ApiKeyNote />
    </div>
  )
}

function ApiKeyNote() {
  return (
    <div className="bg-lyra-900/20 border border-lyra-800/40 rounded-xl p-4">
      <p className="text-sm font-medium text-lyra-300 mb-1">How to configure API keys</p>
      <p className="text-xs text-gray-400">
        Set your API keys in the <code className="text-lyra-400">backend/.env</code> file:
      </p>
      <pre className="mt-2 text-xs text-gray-400 bg-surface-400/40 rounded p-2">
        GEMINI_API_KEY=your_key_here{'\n'}
        OPENAI_API_KEY=your_key_here{'\n'}
        CLAUDE_API_KEY=your_key_here
      </pre>
    </div>
  )
}

// ── Sync Section ───────────────────────────────────────────────────────────────

function SyncSection({ info }) {
  return (
    <div className="space-y-6 max-w-2xl">
      <div>
        <h2 className="text-lg font-semibold text-gray-100">Sync & Devices</h2>
        <p className="text-sm text-gray-500 mt-1">Manage connected devices and sync settings.</p>
      </div>

      <div className="card space-y-3">
        <SettingRow label="This Device" value={info?.device_name ?? '…'} />
        <SettingRow label="Device ID" value={<code className="text-xs text-lyra-400 font-mono">{info?.device_id?.slice(0, 16) ?? '…'}…</code>} />
        <SettingRow label="Sync Enabled" value={info?.sync_enabled ? 'Yes' : 'No'} />
        <SettingRow label="MCP Enabled" value={info?.mcp_enabled ? 'Yes' : 'No'} />
      </div>

      <div className="card">
        <p className="text-sm text-gray-400">
          Configure Firebase sync in <code className="text-lyra-400">backend/.env</code> for cross-network device syncing.
          LAN sync works automatically when devices are on the same network.
        </p>
      </div>
    </div>
  )
}

// ── Security Section ───────────────────────────────────────────────────────────

function SecuritySection() {
  return (
    <div className="space-y-6 max-w-2xl">
      <div>
        <h2 className="text-lg font-semibold text-gray-100">Security & Privacy</h2>
        <p className="text-sm text-gray-500 mt-1">Encryption and data handling settings.</p>
      </div>

      <div className="space-y-3">
        {[
          { label: 'End-to-End Encryption', desc: 'All sync data is AES-256-GCM encrypted', enabled: true },
          { label: 'Memory Persistence', desc: 'Conversation context stored locally in SQLite', enabled: true },
          { label: 'Plugin Sandbox', desc: 'Plugins run in restricted execution environments', enabled: true },
          { label: 'Audit Logging', desc: 'Security events logged to disk', enabled: true },
        ].map((item) => (
          <div key={item.label} className="card flex items-center justify-between">
            <div>
              <p className="text-sm font-medium text-gray-100">{item.label}</p>
              <p className="text-xs text-gray-500">{item.desc}</p>
            </div>
            <div className={clsx(
              'text-xs px-2 py-0.5 rounded-full font-medium',
              item.enabled ? 'bg-emerald-900/40 text-emerald-400 border border-emerald-800/40' :
                             'bg-surface-400/60 text-gray-500'
            )}>
              {item.enabled ? 'Enabled' : 'Disabled'}
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}

// ── About Section ──────────────────────────────────────────────────────────────

function AboutSection({ info }) {
  return (
    <div className="space-y-6 max-w-2xl">
      <div>
        <h2 className="text-lg font-semibold text-gray-100">About Lyra AI OS</h2>
      </div>

      <div className="card space-y-3">
        <SettingRow label="Version" value={info?.version ?? '…'} />
        <SettingRow label="Environment" value={info?.environment ?? '…'} />
        <SettingRow label="Python" value={info?.python_version?.split(' ')[0] ?? '…'} />
        <SettingRow label="Platform" value={info?.platform ?? '…'} />
      </div>

      <div className="bg-lyra-950/40 border border-lyra-900/40 rounded-2xl p-5 text-center">
        <div className="text-2xl font-bold text-gradient mb-1">Lyra AI OS</div>
        <p className="text-sm text-gray-400">
          A production-grade cross-device AI assistant.<br />
          Built with FastAPI, SQLAlchemy, and Electron.
        </p>
      </div>
    </div>
  )
}

function SettingRow({ label, value }) {
  return (
    <div className="flex items-center justify-between py-1.5 border-b border-white/5 last:border-0">
      <span className="text-sm text-gray-400">{label}</span>
      <span className="text-sm text-gray-200">{value}</span>
    </div>
  )
}
