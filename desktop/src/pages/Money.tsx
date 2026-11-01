// Kiếm tiền — nghiên cứu, so sánh, đánh giá & phương án thực hiện cho từng cách kiếm tiền.
import { useEffect, useState } from "react";
import {
  IconCoins, IconX, IconExternalLink, IconInfoCircle, IconChecklist, IconAlertTriangle,
} from "@tabler/icons-react";
import { api, openExternal } from "../api";
import { Empty, Spinner, StatCard, Meter } from "../components/ui";

const CT_LABEL: Record<string, string> = {
  video: "🎬 Video", image: "🖼 Ảnh", article: "📝 Bài viết", mixed: "🧩 Kết hợp",
};
const VN_BADGE: Record<string, { label: string; cls: string }> = {
  yes: { label: "✅ VN dùng được", cls: "bg-emerald-500/12 text-emerald-300 ring-emerald-500/25" },
  partial: { label: "⚠️ VN một phần", cls: "bg-orange-500/12 text-orange-300 ring-orange-500/25" },
  no: { label: "❌ VN bị chặn", cls: "bg-rose-500/12 text-rose-300 ring-rose-500/25" },
  unknown: { label: "? Chưa rõ", cls: "bg-slate-500/12 text-slate-400 ring-slate-500/20" },
};

function aiCls(v: number) {
  if (v >= 70) return "text-emerald-300";
  if (v >= 40) return "text-orange-300";
  return "text-rose-300";
}
function fmtUsd(n: number) {
  if (!n && n !== 0) return "—";
  if (n === 0) return "$0";
  return n >= 1000 ? `$${(n / 1000).toFixed(n >= 10000 ? 0 : 1)}k` : `$${n}`;
}
// Công sức: dùng KÝ TỰ khác nhau (● đầy / ○ rỗng) — không mã hóa bằng màu đơn thuần.
function effortDots(n: number) {
  const e = Math.max(1, Math.min(5, n || 3));
  return "●".repeat(e) + "○".repeat(5 - e);
}

export default function Money() {
  const [rows, setRows] = useState<any[]>([]);
  const [sum, setSum] = useState<any>({});
  const [loading, setLoading] = useState(true);
  const [ct, setCt] = useState("");
  const [vnOnly, setVnOnly] = useState(false);
  const [detail, setDetail] = useState<any | null>(null);

  const load = () => {
    setLoading(true);
    api.monetization({ content_type: ct || undefined, vn_only: vnOnly }).then((d) => {
      setRows(d.methods || []);
      setSum(d.summary || {});
      setLoading(false);
    });
  };
  useEffect(load, [ct, vnOnly]);

  return (
    <div className="space-y-5">
      <div className="card p-5">
        <div className="flex items-center gap-2">
          <IconCoins size={18} className="text-brand-300" />
          <h2 className="text-sm font-semibold text-white">Kiếm tiền từ nền tảng — so sánh & phương án</h2>
        </div>
        <p className="mt-2 text-xs leading-relaxed text-slate-500">
          Mỗi cách kiếm tiền được nghiên cứu thật (rate 2026, điều kiện, cách nhận tiền về VN) và chấm{" "}
          <b className="text-slate-300">độ phù hợp</b> với năng lực của bạn: sản xuất video AI hàng loạt,
          faceless, ở VN, nhắm VN+US. Hai yếu tố quyết định điểm:{" "}
          <b className="text-slate-300">VN có dùng được không</b> và{" "}
          <b className="text-slate-300">chính sách với nội dung AI</b>.
        </p>
      </div>

      {loading ? (
        <div className="py-16 text-center"><Spinner /></div>
      ) : !rows.length ? (
        <div className="card">
          <Empty>
            Chưa có dữ liệu. Chạy nghiên cứu để nạp các phương thức kiếm tiền.
          </Empty>
        </div>
      ) : (
        <>
          <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
            <StatCard label="Phương thức" value={sum.total || 0} icon={<IconCoins size={18} />} />
            <StatCard label="VN dùng được" value={sum.vn_eligible || 0}
              icon={<span className="text-base">🇻🇳</span>} accent="bg-emerald-500/15 text-emerald-300" />
            <StatCard label="Thân thiện AI" value={sum.ai_friendly || 0}
              icon={<span className="text-base">🤖</span>} accent="bg-cyan-500/15 text-cyan-300" />
            <StatCard label="Hợp nhất" value={`${sum.top_fit || 0}/100`}
              icon={<span className="text-base">🎯</span>} accent="bg-brand-500/15 text-brand-200" />
          </div>

          <div className="card overflow-hidden p-0">
            <div className="flex flex-wrap items-center gap-3 border-b border-white/[0.06] px-4 py-3">
              <span className="text-xs font-semibold text-slate-300">Bảng so sánh</span>
              <div className="flex items-center gap-1.5">
                {["", "video", "image", "article"].map((v) => (
                  <button key={v} onClick={() => setCt(v)}
                    className={`rounded-full px-2.5 py-1 text-[11px] font-semibold transition ${
                      ct === v ? "bg-brand-500/20 text-brand-100 ring-1 ring-brand-500/40"
                        : "text-slate-400 hover:bg-white/5 hover:text-slate-200"}`}>
                    {v === "" ? "Tất cả" : CT_LABEL[v]}
                  </button>
                ))}
              </div>
              <div className="flex-1" />
              <label className="flex cursor-pointer items-center gap-1.5 text-[11px] text-slate-400">
                <input type="checkbox" checked={vnOnly} onChange={(e) => setVnOnly(e.target.checked)} />
                Chỉ hiện cái VN dùng được
              </label>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-white/[0.06] text-left text-[11px] uppercase tracking-wide text-slate-500">
                    <th className="px-4 py-2.5 font-medium">Phương thức</th>
                    <th className="px-3 py-2.5 font-medium">Loại</th>
                    <th className="px-3 py-2.5 font-medium">VN</th>
                    <th className="px-3 py-2.5 text-center font-medium">Hợp AI</th>
                    <th className="px-3 py-2.5 text-right font-medium">Thu nhập/tháng</th>
                    <th className="px-3 py-2.5 text-center font-medium">Công sức</th>
                    <th className="px-3 py-2.5 text-center font-medium">Độ phù hợp</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((m) => {
                    const vb = VN_BADGE[m.vn_eligible] || VN_BADGE.unknown;
                    return (
                      <tr key={m.id} onClick={() => setDetail(m)}
                        className="cursor-pointer border-b border-white/[0.04] transition hover:bg-white/[0.02]">
                        <td className="px-4 py-2.5">
                          <div className="font-medium text-slate-100">{m.name}</div>
                          <div className="text-[10px] text-slate-500">{m.platform}</div>
                        </td>
                        <td className="px-3 py-2.5 text-xs text-slate-400">{CT_LABEL[m.content_type] || m.content_type}</td>
                        <td className="px-3 py-2.5">
                          <span className={`inline-flex rounded-full px-2 py-0.5 text-[10px] font-semibold ring-1 ${vb.cls}`}>
                            {vb.label}
                          </span>
                        </td>
                        <td className={`px-3 py-2.5 text-center font-mono text-xs ${aiCls(m.ai_friendly)}`}>
                          {m.ai_friendly}
                        </td>
                        <td className="px-3 py-2.5 text-right font-mono text-xs text-slate-300">
                          {fmtUsd(m.income_low)}–{fmtUsd(m.income_high)}
                        </td>
                        <td className="px-3 py-2.5 text-center font-mono text-xs text-slate-400"
                            title={`Công sức ${m.effort}/5`}>
                          {effortDots(m.effort)}
                        </td>
                        <td className="px-3 py-2.5">
                          <div className="flex items-center justify-center gap-2">
                            <span className="w-6 text-right font-mono text-xs font-bold text-brand-200">{m.fit_score}</span>
                            <div className="w-14"><Meter value={m.fit_score} /></div>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>

          <div className="flex items-start gap-2 px-1 text-[11px] leading-relaxed text-slate-500">
            <IconInfoCircle size={14} className="mt-0.5 shrink-0" />
            <span>
              Thu nhập là mức <b>thực tế của người làm nghiêm túc</b>, không phải top 0.1%. Độ phù hợp tính tự động
              từ: VN dùng được (30đ) · chính sách AI (25đ) · thu nhập (20đ, thang log) · công sức nhẹ (15đ) ·
              tận dụng pipeline sẵn có (10đ). Bấm một dòng để xem phương án thực hiện.
            </span>
          </div>
        </>
      )}

      {detail && <MoneyDrawer m={detail} onClose={() => setDetail(null)} onChange={load} />}
    </div>
  );
}

function MoneyDrawer({ m, onClose, onChange }: { m: any; onClose: () => void; onChange: () => void }) {
  const vb = VN_BADGE[m.vn_eligible] || VN_BADGE.unknown;
  const setStatus = async (s: string) => {
    await api.monetStatus(m.id, s);
    onChange();
    onClose();
  };
  return (
    <div className="fixed inset-0 z-[150] flex justify-end bg-black/50 backdrop-blur-sm"
      onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className="animate-fade-up h-full w-full max-w-xl overflow-auto border-l border-white/10 bg-ink-850 p-6">
        <div className="mb-4 flex items-start justify-between gap-3">
          <div>
            <div className="text-lg font-bold text-white">{m.name}</div>
            <div className="mt-0.5 text-[11px] text-slate-500">
              {m.platform} · {CT_LABEL[m.content_type] || m.content_type}
            </div>
            <div className="mt-2 flex flex-wrap items-center gap-2">
              <span className={`inline-flex rounded-full px-2 py-0.5 text-[10px] font-semibold ring-1 ${vb.cls}`}>
                {vb.label}
              </span>
              <span className="chip">🤖 Hợp AI: <b className={aiCls(m.ai_friendly)}>{m.ai_friendly}/100</b></span>
              <span className="chip">🎯 Phù hợp: <b className="text-brand-200">{m.fit_score}/100</b></span>
            </div>
          </div>
          <button onClick={onClose} className="text-slate-500 hover:text-slate-200"><IconX size={20} /></button>
        </div>

        {m.fit_reason && (
          <div className="mb-4 rounded-lg border border-brand-500/20 bg-brand-500/[0.07] p-2.5 text-xs text-brand-100">
            {m.fit_reason}
          </div>
        )}

        <div className="space-y-4">
          <Sec title="Cơ chế">{m.how_it_works}</Sec>
          <Sec title="Tỷ lệ / RPM thực tế 2026">{m.rate_note}</Sec>
          <div className="grid grid-cols-2 gap-3">
            <Box label="Thu nhập thực tế" value={`${fmtUsd(m.income_low)} – ${fmtUsd(m.income_high)}/tháng`} />
            <Box label="Thời gian ra tiền" value={m.time_to_first || "—"} />
          </div>
          <Sec title="🇻🇳 Tình hình Việt Nam">{m.vn_note}</Sec>
          <Sec title="Cách nhận tiền">{m.payout}</Sec>

          {m.requirements?.length > 0 && (
            <div>
              <SecTitle>Điều kiện tham gia</SecTitle>
              <ul className="space-y-1">
                {m.requirements.map((r: string, i: number) => (
                  <li key={i} className="flex gap-2 text-xs text-slate-300">
                    <span className="text-slate-600">•</span>{r}
                  </li>
                ))}
              </ul>
            </div>
          )}

          {m.risk && (
            <div className="rounded-lg border border-rose-500/20 bg-rose-500/[0.07] p-3">
              <div className="mb-1 flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-wide text-rose-300">
                <IconAlertTriangle size={12} /> Rủi ro
              </div>
              <div className="text-xs leading-relaxed text-slate-300">{m.risk}</div>
            </div>
          )}

          {m.action_plan?.length > 0 && (
            <div className="rounded-lg border border-emerald-500/20 bg-emerald-500/[0.05] p-3">
              <div className="mb-2 flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-wide text-emerald-300">
                <IconChecklist size={12} /> Phương án thực hiện
              </div>
              <ol className="space-y-1.5">
                {m.action_plan.map((s: string, i: number) => (
                  <li key={i} className="flex gap-2 text-xs leading-relaxed text-slate-200">
                    <span className="mt-0.5 grid h-4 w-4 shrink-0 place-items-center rounded-full bg-emerald-500/20 text-[9px] font-bold text-emerald-300">
                      {i + 1}
                    </span>
                    {s}
                  </li>
                ))}
              </ol>
            </div>
          )}

          {m.sources?.length > 0 && (
            <div>
              <SecTitle>Nguồn</SecTitle>
              <div className="space-y-1">
                {m.sources.map((s: string, i: number) => (
                  <button key={i} onClick={() => openExternal(s)}
                    className="flex w-full items-center gap-1.5 text-left text-[11px] text-cyan-400 hover:underline">
                    <IconExternalLink size={11} className="shrink-0" />
                    <span className="truncate">{s}</span>
                  </button>
                ))}
              </div>
            </div>
          )}

          <div className="flex gap-2 border-t border-white/[0.06] pt-4">
            <button className="btn btn-primary btn-sm" onClick={() => setStatus("doing")}>Đang làm</button>
            <button className="btn btn-soft btn-sm" onClick={() => setStatus("trying")}>Sẽ thử</button>
            <button className="btn btn-ghost btn-sm" onClick={() => setStatus("rejected")}>Loại</button>
            {m.status && m.status !== "new" && (
              <span className="ml-auto self-center text-[11px] text-slate-500">Trạng thái: {m.status}</span>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

function SecTitle({ children }: { children: React.ReactNode }) {
  return <div className="mb-1.5 text-[10px] font-semibold uppercase tracking-wide text-slate-500">{children}</div>;
}
function Sec({ title, children }: { title: string; children: React.ReactNode }) {
  if (!children) return null;
  return (
    <div>
      <SecTitle>{title}</SecTitle>
      <div className="text-xs leading-relaxed text-slate-300">{children}</div>
    </div>
  );
}
function Box({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg border border-white/[0.05] bg-ink-800/60 p-2.5">
      <div className="text-[10px] text-slate-500">{label}</div>
      <div className="mt-0.5 text-sm font-semibold text-white">{value}</div>
    </div>
  );
}
