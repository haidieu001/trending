// Component UI dùng lại: Toasts, Modal, StatCard, BandBadge, Empty, Spinner.
import React from "react";
import { createPortal } from "react-dom";
import { IconX } from "@tabler/icons-react";
import { useStore } from "../store";
import { BAND_LABEL, bandClass } from "../lib";

export function Toasts() {
  const toasts = useStore((s) => s.toasts);
  const drop = useStore((s) => s.dropToast);
  return createPortal(
    <div className="fixed bottom-5 right-5 z-[200] flex flex-col gap-2">
      {toasts.map((t) => (
        <div
          key={t.id}
          className={`animate-fade-up flex items-start gap-3 rounded-lg border bg-ink-800/95 px-4 py-3 text-sm shadow-card backdrop-blur
            ${t.type === "err" ? "border-l-4 border-l-rose-500 border-white/10" : t.type === "ok" ? "border-l-4 border-l-emerald-500 border-white/10" : "border-l-4 border-l-brand-500 border-white/10"}`}
        >
          <span className="max-w-xs text-slate-200">{t.msg}</span>
          <button onClick={() => drop(t.id)} className="text-slate-500 hover:text-slate-300">
            <IconX size={15} />
          </button>
        </div>
      ))}
    </div>,
    document.body
  );
}

export function Modal({
  open,
  onClose,
  title,
  children,
  wide,
}: {
  open: boolean;
  onClose: () => void;
  title: string;
  children: React.ReactNode;
  wide?: boolean;
}) {
  if (!open) return null;
  return createPortal(
    <div
      className="fixed inset-0 z-[150] flex items-center justify-center bg-black/60 p-4 backdrop-blur-sm"
      onMouseDown={(e) => e.target === e.currentTarget && onClose()}
    >
      <div className={`card animate-fade-up w-full ${wide ? "max-w-2xl" : "max-w-lg"} p-5`}>
        <div className="mb-4 flex items-center justify-between">
          <h3 className="text-base font-semibold text-white">{title}</h3>
          <button onClick={onClose} className="text-slate-500 hover:text-slate-200">
            <IconX size={18} />
          </button>
        </div>
        {children}
      </div>
    </div>,
    document.body
  );
}

export function BandBadge({ band }: { band: string }) {
  return (
    <span className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${bandClass(band)}`}>
      {BAND_LABEL[band] || band}
    </span>
  );
}

export function StatCard({
  label,
  value,
  icon,
  accent,
}: {
  label: string;
  value: React.ReactNode;
  icon?: React.ReactNode;
  accent?: string;
}) {
  return (
    <div className="card animate-fade-up relative overflow-hidden p-4">
      <div className="pointer-events-none absolute inset-0 bg-card-sheen" />
      <div className="relative flex items-center gap-3">
        {icon && (
          <div className={`grid h-10 w-10 place-items-center rounded-lg ${accent || "bg-brand-500/15 text-brand-300"}`}>
            {icon}
          </div>
        )}
        <div>
          <div className="text-2xl font-bold leading-none text-white">{value}</div>
          <div className="mt-1 text-xs text-slate-400">{label}</div>
        </div>
      </div>
    </div>
  );
}

export function Empty({ children }: { children: React.ReactNode }) {
  return <div className="py-16 text-center text-sm text-slate-500">{children}</div>;
}

// Thanh phân bố dải outlier (stacked) — action/strong/extreme/watch, có khe 2px giữa các mảng.
export function BandBar({ bands, height = 8 }: { bands: Record<string, number>; height?: number }) {
  const order = ["action", "strong", "extreme", "watch"];
  const fill: Record<string, string> = {
    action: "bg-emerald-500",
    strong: "bg-orange-500",
    extreme: "bg-rose-500",
    watch: "bg-slate-600",
  };
  const total = order.reduce((s, k) => s + (bands[k] || 0), 0) || 1;
  return (
    <div className="flex w-full overflow-hidden rounded-full" style={{ height, gap: 2 }}>
      {order.map((k) =>
        bands[k] ? (
          <div
            key={k}
            className={fill[k]}
            style={{ width: `${(100 * bands[k]) / total}%` }}
            title={`${k}: ${bands[k]}`}
          />
        ) : null
      )}
    </div>
  );
}

// Thanh mức đơn (meter) cho reusability / độ phủ — nền + fill gradient.
export function Meter({ value, max = 100, className = "" }: { value: number; max?: number; className?: string }) {
  const pct = Math.max(0, Math.min(100, (100 * value) / max));
  return (
    <div className={`h-1.5 w-full overflow-hidden rounded-full bg-ink-700 ${className}`}>
      <div className="h-full rounded-full bg-brand-gradient" style={{ width: `${pct}%` }} />
    </div>
  );
}

export function Spinner() {
  return (
    <span className="inline-block h-4 w-4 animate-spin rounded-full border-2 border-brand-400 border-t-transparent" />
  );
}
