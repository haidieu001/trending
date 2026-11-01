// Tiện ích dùng chung.

export function fmtViews(n: number): string {
  n = +n || 0;
  if (n >= 1e6) return (n / 1e6).toFixed(1) + "M";
  if (n >= 1e3) return Math.round(n / 1e3) + "K";
  return String(n);
}

export const BAND_LABEL: Record<string, string> = {
  extreme: "cực đại",
  strong: "mạnh",
  action: "làm được",
  watch: "theo dõi",
  noise: "—",
};

export function bandClass(b: string) {
  return `band-${b || "noise"}`;
}

export function relTime(ts: number): string {
  if (!ts) return "chưa";
  const d = Date.now() / 1000 - ts;
  if (d < 60) return "vừa xong";
  if (d < 3600) return `${Math.floor(d / 60)} phút trước`;
  if (d < 86400) return `${Math.floor(d / 3600)} giờ trước`;
  return `${Math.floor(d / 86400)} ngày trước`;
}

// Trạng thái format (chưng cất) → nhãn + màu + icon-emoji. Dùng status-palette (reserved).
export const FORMAT_STATUS: Record<string, { label: string; cls: string; dot: string; icon: string }> = {
  hot: { label: "Đang nóng", cls: "text-rose-300 bg-rose-500/12 ring-rose-500/25", dot: "bg-rose-400", icon: "🔥" },
  emerging: { label: "Mới nổi", cls: "text-cyan-300 bg-cyan-500/12 ring-cyan-500/25", dot: "bg-cyan-400", icon: "🆕" },
  universal: { label: "Phổ quát", cls: "text-brand-200 bg-brand-500/12 ring-brand-500/25", dot: "bg-brand-400", icon: "🌐" },
  steady: { label: "Ổn định", cls: "text-emerald-300 bg-emerald-500/12 ring-emerald-500/25", dot: "bg-emerald-400", icon: "✅" },
  cooling: { label: "Nguội", cls: "text-slate-400 bg-slate-500/10 ring-slate-500/20", dot: "bg-slate-500", icon: "📉" },
};

// Độ tin cậy của bằng chứng. "Candidate" là tín hiệu để xem/kiểm chứng, chưa phải
// kết luận rằng format sẽ thắng khi tái sản xuất.
export const FORMAT_EVIDENCE: Record<string, { label: string; cls: string; icon: string }> = {
  proven: { label: "Đã chứng minh", cls: "text-emerald-200 bg-emerald-500/12 ring-emerald-500/25", icon: "✓" },
  test: { label: "Nên thử", cls: "text-amber-200 bg-amber-500/12 ring-amber-500/25", icon: "◐" },
  candidate: { label: "Tín hiệu sớm", cls: "text-slate-300 bg-slate-500/10 ring-slate-500/20", icon: "◌" },
};

export const REACH_TIER: Record<string, string> = {
  "rất lớn": "text-rose-300",
  "lớn": "text-orange-300",
  "vừa": "text-emerald-300",
  "nhỏ": "text-slate-300",
  "rất nhỏ": "text-slate-500",
};

// màu các dải outlier (đồng bộ index.css) cho thanh phân bố
export const BAND_FILL: Record<string, string> = {
  action: "bg-emerald-500",
  strong: "bg-orange-500",
  extreme: "bg-rose-500",
  watch: "bg-slate-600",
};

// mức khả thi làm bằng AI
export const AI_FEASIBILITY: Record<string, { label: string; cls: string; icon: string }> = {
  cao: { label: "Dễ làm AI", cls: "text-emerald-300 bg-emerald-500/12 ring-emerald-500/25", icon: "🟢" },
  vua: { label: "Làm được", cls: "text-amber-300 bg-amber-500/12 ring-amber-500/25", icon: "🟡" },
  thap: { label: "Khó bằng AI", cls: "text-slate-400 bg-slate-500/10 ring-slate-500/20", icon: "🔴" },
};
