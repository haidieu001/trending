// Layout — sidebar điều hướng + topbar (bộ lọc thị trường + nút thu thập) + vùng nội dung.
import React, { useEffect } from "react";
import { NavLink, useLocation } from "react-router-dom";
import {
  IconFlame, IconFlask2, IconLayoutGrid, IconSparkles, IconBulb, IconList, IconSettings,
  IconRadar2, IconPlayerPlayFilled, IconLoader2, IconShoppingBag, IconCoins,
  IconMovie, IconBrandYoutube,
} from "@tabler/icons-react";
import { useStore } from "../store";
import { Toasts } from "./ui";

const NAV = [
  { to: "/", label: "Outlier Feed", icon: IconFlame, end: true },
  { to: "/niches", label: "Ngách", icon: IconLayoutGrid },
  { to: "/formats", label: "Chưng cất Format", icon: IconFlask2 },
  { to: "/media", label: "Đọc video", icon: IconMovie },
  { to: "/commerce", label: "Bán hàng & AI", icon: IconShoppingBag },
  { to: "/money", label: "Kiếm tiền", icon: IconCoins },
  { to: "/ai", label: "Phân tích AI", icon: IconSparkles },
  { to: "/ideas", label: "Ý tưởng", icon: IconBulb },
  { to: "/watchlist", label: "Watchlist", icon: IconList },
  { to: "/ytresearch", label: "YT Research", icon: IconBrandYoutube },
  { to: "/settings", label: "Cài đặt", icon: IconSettings },
];

export default function Layout({ children }: { children: React.ReactNode }) {
  const { market, setMarket, summary, refreshSummary, startCollect, collect, polling, pollCollect } =
    useStore();
  const loc = useLocation();

  useEffect(() => {
    refreshSummary();
    // nếu backend đang thu thập dở thì bắt nhịp poll
    (async () => {
      try {
        const { api } = await import("../api");
        const d = await api.collectStatus();
        if (d.state?.running) pollCollect();
      } catch {}
    })();
    const t = setInterval(refreshSummary, 15000);
    return () => clearInterval(t);
  }, []);

  return (
    <div className="flex h-full">
      {/* Sidebar */}
      <aside className="flex w-60 shrink-0 flex-col border-r border-white/[0.06] bg-ink-850/60 px-3 py-4 backdrop-blur">
        <div className="mb-6 flex items-center gap-2.5 px-2">
          <div className="grid h-9 w-9 place-items-center rounded-xl bg-brand-gradient shadow-glow">
            <IconRadar2 size={20} className="text-white" />
          </div>
          <div>
            <div className="text-[15px] font-bold leading-none text-white">
              Trend <span className="text-cyan-400">Radar</span>
            </div>
            <div className="mt-0.5 text-[10px] uppercase tracking-wider text-slate-500">
              format viral finder
            </div>
          </div>
        </div>

        <nav className="flex flex-col gap-1">
          {NAV.map((n) => (
            <NavLink
              key={n.to}
              to={n.to}
              end={n.end}
              className={({ isActive }) => `navlink ${isActive ? "navlink-active" : ""}`}
            >
              <n.icon size={18} stroke={1.8} />
              {n.label}
            </NavLink>
          ))}
        </nav>

        <div className="mt-auto space-y-2 px-1">
          <MiniStat label="Kênh" value={summary.channels ?? 0} />
          <MiniStat label="Outlier ≥3x" value={summary.outliers ?? 0} accent />
          <MiniStat label="Mạnh ≥10x" value={summary.strong ?? 0} />
        </div>
      </aside>

      {/* Main */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center gap-3 border-b border-white/[0.06] bg-ink-850/40 px-6 py-3 backdrop-blur">
          <div className="text-sm font-semibold text-slate-300">
            {NAV.find((n) => (n.end ? loc.pathname === n.to : loc.pathname.startsWith(n.to) && n.to !== "/"))?.label ||
              "Outlier Feed"}
          </div>
          <div className="flex-1" />
          <select value={market} onChange={(e) => setMarket(e.target.value)} className="input w-44">
            <option value="">Tất cả thị trường</option>
            <option value="VN">🇻🇳 Việt Nam</option>
            <option value="US">🇺🇸 US</option>
          </select>
          <button className="btn btn-primary" disabled={collect.running} onClick={startCollect}>
            {collect.running ? <IconLoader2 size={16} className="animate-spin" /> : <IconPlayerPlayFilled size={15} />}
            {collect.running ? "Đang thu thập…" : "Thu thập ngay"}
          </button>
        </header>

        {/* progress bar */}
        {(collect.running || polling) && (
          <div className="border-b border-white/[0.06] bg-ink-800/60 px-6 py-2.5">
            <div className="mb-1.5 flex items-center justify-between text-xs text-slate-400">
              <span>
                {collect.phase === "clustering" ? "Đang gom cụm format…" : `Đang thu thập: ${collect.current || "…"}`}
              </span>
              <span className="font-mono">
                {collect.done}/{collect.total}
              </span>
            </div>
            <div className="h-1.5 overflow-hidden rounded-full bg-ink-700">
              <div
                className="h-full bg-brand-gradient transition-all"
                style={{ width: `${collect.total ? (100 * collect.done) / collect.total : 6}%` }}
              />
            </div>
          </div>
        )}

        <main className="min-h-0 flex-1 overflow-auto p-6">{children}</main>
      </div>

      <Toasts />
    </div>
  );
}

function MiniStat({ label, value, accent }: { label: string; value: number; accent?: boolean }) {
  return (
    <div className="flex items-center justify-between rounded-lg border border-white/[0.05] bg-ink-800/60 px-3 py-2">
      <span className="text-xs text-slate-400">{label}</span>
      <span className={`font-mono text-sm font-bold ${accent ? "text-cyan-400" : "text-slate-200"}`}>{value}</span>
    </div>
  );
}
