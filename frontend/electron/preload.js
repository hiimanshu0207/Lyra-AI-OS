/**
 * Lyra AI OS — Electron Preload Script
 * Safely exposes IPC APIs to the renderer via contextBridge.
 */

const { contextBridge, ipcRenderer } = require('electron')

contextBridge.exposeInMainWorld('lyra', {
  // Window controls
  window: {
    minimize: () => ipcRenderer.send('window:minimize'),
    maximize: () => ipcRenderer.send('window:maximize'),
    close: () => ipcRenderer.send('window:close'),
    hide: () => ipcRenderer.send('window:hide'),
  },

  // Backend
  backend: {
    status: () => ipcRenderer.invoke('backend:status'),
  },

  // Dialogs
  dialog: {
    openFile: (options) => ipcRenderer.invoke('dialog:openFile', options),
  },

  // Shell
  shell: {
    openExternal: (url) => ipcRenderer.send('shell:openExternal', url),
  },

  // Platform info
  platform: process.platform,
  isElectron: true,
})
