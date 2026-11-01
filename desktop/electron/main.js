// Electron main — spawn backend Python (sidecar) rồi mở cửa sổ React.
import { app, BrowserWindow, shell, ipcMain } from "electron";
import { spawn } from "node:child_process";
import { fileURLToPath } from "node:url";
import path from "node:path";
import http from "node:http";
import net from "node:net";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const isDev = process.env.ELECTRON_DEV === "1";
const PORT = 8760;

let backend = null;
let win = null;

// ─────────── tìm Python ───────────
function pythonExe() {
  // ưu tiên biến môi trường, rồi 'py -3' trên Windows, rồi 'python'
  if (process.env.TREND_PYTHON) return process.env.TREND_PYTHON;
  return process.platform === "win32" ? "python" : "python3";
}

function backendCommand() {
  if (isDev) {
    return { command: pythonExe(), args: ["run.py", "--api-only"] };
  }
  return {
    command: path.join(process.resourcesPath, "backend", "trend-radar-backend.exe"),
    args: ["--api-only"],
  };
}

// thư mục gốc chứa run.py: dev = ../.. ; prod (đóng gói) = resources/backend
function backendCwd() {
  if (isDev) return path.resolve(__dirname, "..", "..");
  return path.join(process.resourcesPath, "backend");
}

// ─────────── chờ backend sẵn sàng ───────────
function waitForPort(port, timeoutMs = 30000) {
  const start = Date.now();
  return new Promise((resolve, reject) => {
    const tick = () => {
      const sock = net.connect(port, "127.0.0.1");
      sock.once("connect", () => { sock.destroy(); resolve(true); });
      sock.once("error", () => {
        sock.destroy();
        if (Date.now() - start > timeoutMs) reject(new Error("backend timeout"));
        else setTimeout(tick, 400);
      });
    };
    tick();
  });
}

function startBackend() {
  const cwd = backendCwd();
  const { command, args } = backendCommand();
  const portableHome = process.env.PORTABLE_EXECUTABLE_DIR || cwd;
  backend = spawn(command, args, {
    cwd,
    env: {
      ...process.env,
      TREND_RADAR_PORT: String(PORT),
      TREND_RADAR_HOME: isDev ? cwd : portableHome,
      PYTHONIOENCODING: "utf-8",
    },
    stdio: ["ignore", "pipe", "pipe"],
  });
  backend.stdout.on("data", (d) => process.stdout.write(`[backend] ${d}`));
  backend.stderr.on("data", (d) => process.stderr.write(`[backend] ${d}`));
  backend.on("exit", (code) => console.log(`[backend] thoát code ${code}`));
}

function createWindow() {
  win = new BrowserWindow({
    width: 1360,
    height: 880,
    minWidth: 1040,
    minHeight: 680,
    backgroundColor: "#0b0d14",
    show: false,
    title: "Trend Radar",
    autoHideMenuBar: true,
    webPreferences: {
      preload: path.join(__dirname, "preload.cjs"),
      contextIsolation: true,
      nodeIntegration: false,
    },
  });

  win.once("ready-to-show", () => win.show());

  // mở link ngoài bằng trình duyệt hệ thống
  win.webContents.setWindowOpenHandler(({ url }) => {
    shell.openExternal(url);
    return { action: "deny" };
  });

  if (isDev) {
    win.loadURL("http://localhost:5219");
    // win.webContents.openDevTools({ mode: "detach" });
  } else {
    win.loadFile(path.join(__dirname, "..", "dist", "index.html"));
  }
}

ipcMain.handle("app:apiBase", () => `http://127.0.0.1:${PORT}`);
ipcMain.handle("app:openExternal", (_e, url) => shell.openExternal(url));

app.whenReady().then(async () => {
  startBackend();
  try {
    await waitForPort(PORT);
  } catch (e) {
    console.error("Backend không khởi động:", e.message);
  }
  createWindow();

  app.on("activate", () => {
    if (BrowserWindow.getAllWindows().length === 0) createWindow();
  });
});

app.on("window-all-closed", () => {
  if (process.platform !== "darwin") app.quit();
});

app.on("before-quit", () => {
  if (backend) {
    try { backend.kill(); } catch {}
  }
});
