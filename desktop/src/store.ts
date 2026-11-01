// Zustand store — state toàn cục: bộ lọc thị trường, summary, tiến trình thu thập, toast.
import { create } from "zustand";
import { api } from "./api";

export type Toast = { id: number; msg: string; type: "ok" | "err" | "info" };

type CollectState = {
  running: boolean;
  phase: string;
  current: string;
  done: number;
  total: number;
  log: string[];
};

type Store = {
  market: string;
  setMarket: (m: string) => void;

  summary: Record<string, number>;
  refreshSummary: () => Promise<void>;

  collect: CollectState;
  polling: boolean;
  startCollect: () => Promise<void>;
  pollCollect: () => void;

  toasts: Toast[];
  toast: (msg: string, type?: Toast["type"]) => void;
  dropToast: (id: number) => void;
};

let toastId = 1;
let pollTimer: any = null;

export const useStore = create<Store>((set, get) => ({
  market: "",
  setMarket: (m) => set({ market: m }),

  summary: {},
  refreshSummary: async () => {
    try {
      const d = await api.summary();
      if (d.ok) set({ summary: d.summary });
    } catch {}
  },

  collect: { running: false, phase: "", current: "", done: 0, total: 0, log: [] },
  polling: false,

  startCollect: async () => {
    const { market, toast, pollCollect } = get();
    try {
      const r = await api.collect({ market: market || null });
      if (!r.ok) return toast(r.error || "Không chạy được", "err");
      toast(`Bắt đầu thu thập ${r.total} kênh`, "ok");
      pollCollect();
    } catch (e: any) {
      toast(e.message || "Lỗi kết nối backend", "err");
    }
  },

  pollCollect: () => {
    if (pollTimer) clearInterval(pollTimer);
    set({ polling: true });
    pollTimer = setInterval(async () => {
      try {
        const d = await api.collectStatus();
        const s = d.state as CollectState;
        set({ collect: s });
        if (!s.running) {
          clearInterval(pollTimer);
          pollTimer = null;
          set({ polling: false });
          get().refreshSummary();
          get().toast("Thu thập xong", "ok");
        }
      } catch {}
    }, 1200);
  },

  toasts: [],
  toast: (msg, type = "info") => {
    const id = toastId++;
    set((s) => ({ toasts: [...s.toasts, { id, msg, type }] }));
    setTimeout(() => get().dropToast(id), 3400);
  },
  dropToast: (id) => set((s) => ({ toasts: s.toasts.filter((t) => t.id !== id) })),
}));
