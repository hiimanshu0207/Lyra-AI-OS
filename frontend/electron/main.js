/**
 * Lyra AI OS — Electron Main Process
 * Manages the browser window, system tray, IPC bridge, and backend lifecycle.
 */

const { app, BrowserWindow, Tray, Menu, ipcMain, nativeImage, shell, dialog } = require('electron')
const path = require('path')
const { spawn } = require('child_process')
const http = require('http')

const isDev = process.env.NODE_ENV === 'development'
const BACKEND_URL = 'http://127.0.0.1:8765'
const BACKEND_HEALTH_URL = `${BACKEND_URL}/health`
const PRELOAD_PATH = path.join(__dirname, 'preload.js')

let mainWindow = null
let tray = null
let backendProcess = null
let backendReady = false

// ─── Window Management ────────────────────────────────────────────────────────

function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1280,
    height: 800,
    minWidth: 900,
    minHeight: 600,
    frame: false,           // Custom title bar
    titleBarStyle: 'hidden',
    backgroundColor: '#0a0a0f',
    webPreferences: {
      preload: PRELOAD_PATH,
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: false,
    },
    show: false, // Show after ready-to-show
    icon: path.join(__dirname, '../public/icon.png'),
  })

  mainWindow.once('ready-to-show', () => {
    mainWindow.show()
    if (isDev) {
      mainWindow.webContents.openDevTools({ mode: 'detach' })
    }
  })

  const url = isDev
    ? 'http://localhost:5173'
    : `file://${path.join(__dirname, '../dist/index.html')}`

  mainWindow.loadURL(url)

  mainWindow.on('close', (event) => {
    if (!app.isQuitting) {
      event.preventDefault()
      mainWindow.hide()
    }
  })

  mainWindow.on('closed', () => {
    mainWindow = null
  })
}

// ─── System Tray ─────────────────────────────────────────────────────────────

function createTray() {
  const iconPath = path.join(__dirname, '../public/tray-icon.png')
  let icon
  try {
    icon = nativeImage.createFromPath(iconPath)
    if (icon.isEmpty()) throw new Error('empty')
  } catch {
    // Fallback: create a 16x16 purple square icon
    icon = nativeImage.createEmpty()
  }

  tray = new Tray(icon)
  tray.setToolTip('Lyra AI OS')

  const contextMenu = Menu.buildFromTemplate([
    {
      label: 'Open Lyra',
      click: () => {
        if (mainWindow) {
          mainWindow.show()
          mainWindow.focus()
        } else {
          createWindow()
        }
      },
    },
    { type: 'separator' },
    {
      label: 'Backend Status',
      enabled: false,
      label: backendReady ? '✅ Backend Running' : '⏳ Backend Starting…',
    },
    { type: 'separator' },
    {
      label: 'Open API Docs',
      click: () => shell.openExternal(`${BACKEND_URL}/api/docs`),
    },
    { type: 'separator' },
    {
      label: 'Quit Lyra',
      click: () => {
        app.isQuitting = true
        app.quit()
      },
    },
  ])

  tray.setContextMenu(contextMenu)
  tray.on('double-click', () => {
    if (mainWindow) {
      mainWindow.show()
      mainWindow.focus()
    }
  })
}

// ─── Backend Lifecycle ────────────────────────────────────────────────────────

function waitForBackend(retries = 30, delay = 1000) {
  return new Promise((resolve, reject) => {
    let attempts = 0

    function check() {
      http.get(BACKEND_HEALTH_URL, (res) => {
        if (res.statusCode === 200) {
          backendReady = true
          resolve()
        } else {
          retry()
        }
      }).on('error', retry)
    }

    function retry() {
      attempts++
      if (attempts >= retries) {
        reject(new Error('Backend did not start in time'))
      } else {
        setTimeout(check, delay)
      }
    }

    check()
  })
}

function startBackend() {
  // Only auto-start in production; in dev, the user starts the backend manually
  if (isDev) {
    console.log('[Lyra] Dev mode: assuming backend is already running on :8765')
    backendReady = true
    return
  }

  const pythonPath = process.platform === 'win32' ? 'python' : 'python3'
  const backendDir = path.join(__dirname, '../../backend')
  const mainScript = path.join(backendDir, 'main.py')

  backendProcess = spawn(pythonPath, [mainScript], {
    cwd: backendDir,
    env: { ...process.env, PYTHONUNBUFFERED: '1' },
    stdio: ['ignore', 'pipe', 'pipe'],
  })

  backendProcess.stdout.on('data', (d) => console.log('[Backend]', d.toString().trim()))
  backendProcess.stderr.on('data', (d) => console.error('[Backend ERR]', d.toString().trim()))

  backendProcess.on('exit', (code) => {
    console.log(`[Lyra] Backend exited with code ${code}`)
    backendReady = false
  })
}

function stopBackend() {
  if (backendProcess) {
    backendProcess.kill('SIGTERM')
    backendProcess = null
  }
}

// ─── IPC Handlers ─────────────────────────────────────────────────────────────

// Window controls (custom titlebar)
ipcMain.on('window:minimize', () => mainWindow?.minimize())
ipcMain.on('window:maximize', () => {
  if (mainWindow?.isMaximized()) {
    mainWindow.unmaximize()
  } else {
    mainWindow?.maximize()
  }
})
ipcMain.on('window:close', () => mainWindow?.close())
ipcMain.on('window:hide', () => mainWindow?.hide())

// Backend status
ipcMain.handle('backend:status', () => ({
  ready: backendReady,
  url: BACKEND_URL,
}))

// File open dialog
ipcMain.handle('dialog:openFile', async (_, options) => {
  const result = await dialog.showOpenDialog(mainWindow, options)
  return result
})

// External links
ipcMain.on('shell:openExternal', (_, url) => shell.openExternal(url))

// ─── App Lifecycle ────────────────────────────────────────────────────────────

app.whenReady().then(async () => {
  createTray()
  startBackend()

  // Wait for backend (with timeout)
  try {
    await waitForBackend()
    console.log('[Lyra] Backend is ready')
  } catch (err) {
    console.warn('[Lyra] Backend not ready:', err.message)
    // Still open window — will show connection error in UI
  }

  createWindow()

  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) {
      createWindow()
    } else {
      mainWindow?.show()
    }
  })
})

app.on('window-all-closed', () => {
  // On macOS, keep the app running in the system tray
  if (process.platform !== 'darwin') {
    // Don't quit — stay in tray
  }
})

app.on('before-quit', () => {
  app.isQuitting = true
  stopBackend()
})

app.on('will-quit', () => {
  stopBackend()
})
