// Preload (CommonJS — an toàn với renderer sandbox). Cầu nối React ↔ main process.
const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("trendRadar", {
  apiBase: () => ipcRenderer.invoke("app:apiBase"),
  openExternal: (url) => ipcRenderer.invoke("app:openExternal", url),
  isDesktop: true,
});
