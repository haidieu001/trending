// Chưng cất Format — báo cáo cốt lõi: format nào đang thắng, format nào MỚI NỔI, ở những ngách nào.
import { useEffect, useState, Fragment } from "react";
import { IconFlask2, IconExternalLink, IconInfoCircle, IconSparkles } from "@tabler/icons-react";
import { api, openExternal } from "../api";
import { useStore } from "../store";
import { Empty, Spinner, StatCard, Meter } from "../components/ui";
import { fmtViews, FORMAT_STATUS, FORMAT_EVIDENCE, AI_FEASIBILITY } from "../lib";

const SORTS: Record<string, (a: any, b: any) => number> = {
  smart: () => 0, // giữ nguyên thứ tự backend (nóng/mới nổi trước)
  niches: (a, b) => b.niches - a.niches,
  videos: (a, b) => b.videos - a.videos,
  score: (a, b) => b.channel_lift - a.channel_lift,
  hit: (a, b) => b.hit_rate_lower - a.hit_rate_lower,
  momentum: (a, b) => (b.momentum_ratio || 0) - (a.momentum_ratio || 0),
  recent: (a, b) => b.recent14 - a.recent14,
  ai: (a, b) => (b.ai_score || 0) - (a.ai_score || 0),
};

export default function Formats() {
  const market = useStore((s) => s.market);
  const [sum, setSum] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [sort, setSort] = useState("smart");
  const [statusFilter, setStatusFilter] = useState<string>("");
  const [evidenceFilter, setEvidenceFilter] = useState<string>("");
  const [aiMode, setAiMode] = useState(false); // chỉ hiện format làm được bằng AI
  const [open, setOpen] = useState<string | null>(null);

  useEffect(() => {
    setLoading(true);
    api.formatDistill({ market }).then((d) => {
      setSum(d);
      setLoading(false);
    });
  }, [market]);

  const all = sum?.formats || [];
  const statusCount = (s: string) =>
    s === "new" ? all.filter((f: any) => ["hot", "emerging"].includes(f.status)).length
      : s === "universal" ? all.filter((f: any) => f.niches >= 8).length
      : all.filter((f: any) => f.status === s).length;
  const aiCount = all.filter((f: any) => f.ai_feasibility && f.ai_feasibility !== "thap").length;
  let filtered = statusFilter
    ? statusFilter === "new"
      ? all.filter((f: any) => ["hot", "emerging"].includes(f.status))
      : statusFilter === "universal"
        ? all.filter((f: any) => f.niches >= 8)
      : all.filter((f: any) => f.status === statusFilter)
    : all;
  if (evidenceFilter) filtered = filtered.filter((f: any) => f.evidence === evidenceFilter);
  if (aiMode) filtered = filtered.filter((f: any) => f.ai_feasibility && f.ai_feasibility !== "thap");
  const effSort = aiMode && sort === "smart" ? "ai" : sort;
  const formats = effSort === "smart" ? filtered : [...filtered].sort(SORTS[effSort]);

  return (
    <div className="space-y-5">
      {/* Giải thích + headline */}
      <div className="card p-5">
        <div className="flex items-center gap-2">
          <IconFlask2 size={18} className="text-brand-300" />
          <h2 className="text-sm font-semibold text-white">Chưng cất Format — ưu tiên bằng chứng, không chỉ view lớn</h2>
        </div>
        <p className="mt-2 text-xs leading-relaxed text-slate-500">
          Mỗi nhãn tự động trước hết là <b className="text-slate-300">mẫu text/hook</b>, chưa chắc là format hoàn chỉnh.
          Bảng tính cả bài không đạt, chỉ xem 3–20x là tín hiệu tái sử dụng, và so với tỷ lệ trúng
          vốn có của từng kênh. Hãy dùng mục <b className="text-slate-300">Đã chứng minh</b> để ưu tiên thử, không để sao chép máy móc.
        </p>
      </div>

      {loading ? (
        <div className="py-16 text-center"><Spinner /></div>
      ) : !sum?.formats?.length ? (
        <div className="card"><Empty>Chưa nhận diện được format. Thu thập dữ liệu trước.</Empty></div>
      ) : (
        <>
          <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
            <StatCard label="Format nhận diện" value={sum.total_formats} icon={<IconFlask2 size={18} />} />
            <StatCard
              label="Mới nổi / đang nóng"
              value={sum.emerging}
              icon={<span className="text-base">🆕</span>}
              accent="bg-cyan-500/15 text-cyan-300"
            />
            <StatCard
              label="Đã chứng minh"
              value={sum.proven || 0}
              icon={<span className="text-base">✓</span>}
              accent="bg-emerald-500/15 text-emerald-300"
            />
            <StatCard
              label="Phổ quát (≥8 ngách)"
              value={sum.universal}
              icon={<span className="text-base">🌐</span>}
              accent="bg-brand-500/15 text-brand-200"
            />
          </div>

          {/* bảng chưng cất */}
          <div className="card overflow-hidden p-0">
            <div className="flex flex-wrap items-center gap-3 border-b border-white/[0.06] px-4 py-3">
              <span className="text-xs font-semibold text-slate-300">Bảng chưng cất format</span>
              <div className="flex items-center gap-1.5">
                <FilterChip active={statusFilter === ""} onClick={() => setStatusFilter("")}>
                  Tất cả ({all.length})
                </FilterChip>
                <FilterChip active={statusFilter === "new"} onClick={() => setStatusFilter("new")}>
                  🆕 Mới nổi/nóng ({statusCount("new")})
                </FilterChip>
                <FilterChip active={statusFilter === "universal"} onClick={() => setStatusFilter("universal")}>
                  🌐 Phổ quát ({statusCount("universal")})
                </FilterChip>
                <FilterChip active={statusFilter === "steady"} onClick={() => setStatusFilter("steady")}>
                  ✅ Ổn định ({statusCount("steady")})
                </FilterChip>
                <FilterChip active={statusFilter === "cooling"} onClick={() => setStatusFilter("cooling")}>
                  📉 Nguội ({statusCount("cooling")})
                </FilterChip>
                <span className="mx-1 h-4 w-px bg-white/10" />
                <FilterChip active={evidenceFilter === "proven"} onClick={() => setEvidenceFilter(evidenceFilter === "proven" ? "" : "proven")}>
                  ✓ Đã chứng minh ({sum.proven || 0})
                </FilterChip>
                <span className="mx-1 h-4 w-px bg-white/10" />
                <button
                  onClick={() => setAiMode((v) => !v)}
                  className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[11px] font-semibold transition ${
                    aiMode
                      ? "bg-emerald-500/20 text-emerald-200 ring-1 ring-emerald-500/40"
                      : "border border-white/10 text-slate-300 hover:bg-white/5"
                  }`}
                  title="Chỉ hiện format bạn làm được bằng AI (ẩn format khó bằng AI)"
                >
                  <IconSparkles size={13} /> Làm được bằng AI ({aiCount})
                </button>
              </div>
              <div className="flex-1" />
              <span className="text-xs text-slate-500">Sắp theo</span>
              <select value={sort} onChange={(e) => setSort(e.target.value)} className="input w-auto py-1 text-xs">
                <option value="smart">Ưu tiên (nóng → mới → phổ quát)</option>
                <option value="ai">Khả thi AI</option>
                <option value="niches">Độ phủ ngách</option>
                <option value="videos">Số video</option>
                <option value="score">Lift so với kênh</option>
                <option value="hit">Tỷ lệ trúng (thận trọng)</option>
                <option value="momentum">Đà view thực</option>
                <option value="recent">Mới nhất (14 ngày)</option>
              </select>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-white/[0.06] text-left text-[11px] uppercase tracking-wide text-slate-500">
                    <th className="px-4 py-2.5 font-medium">Format</th>
                    <th className="px-3 py-2.5 font-medium">Bằng chứng</th>
                    <th className="px-3 py-2.5 font-medium">Khả thi AI</th>
                    <th className="px-3 py-2.5 font-medium">Trạng thái</th>
                    <th className="px-3 py-2.5 text-center font-medium">Kênh / bài</th>
                    <th className="px-3 py-2.5 text-right font-medium">Trúng 3–20x</th>
                    <th className="px-3 py-2.5 text-right font-medium">Lift kênh</th>
                    <th className="px-3 py-2.5 text-right font-medium">Đà view</th>
                    <th className="px-2 py-2.5"></th>
                  </tr>
                </thead>
                <tbody>
                  {formats.map((f: any) => {
                    const st = FORMAT_STATUS[f.status] || FORMAT_STATUS.steady;
                    const ev = FORMAT_EVIDENCE[f.evidence] || FORMAT_EVIDENCE.candidate;
                    const expanded = open === f.format;
                    return (
                      <Fragment key={f.format}>
                        <tr
                          onClick={() => setOpen(expanded ? null : f.format)}
                          className="cursor-pointer border-b border-white/[0.04] transition hover:bg-white/[0.02]"
                        >
                          <td className="px-4 py-2.5 font-medium text-slate-100">{f.format}</td>
                          <td className="px-3 py-2.5">
                            <span className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-semibold ring-1 ${ev.cls}`}>
                              {ev.icon} {ev.label}
                            </span>
                          </td>
                          <td className="px-3 py-2.5">
                            {f.ai_feasibility ? (
                              <span className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-semibold ring-1 ${(AI_FEASIBILITY[f.ai_feasibility] || AI_FEASIBILITY.vua).cls}`}>
                                {(AI_FEASIBILITY[f.ai_feasibility] || AI_FEASIBILITY.vua).icon} {(AI_FEASIBILITY[f.ai_feasibility] || AI_FEASIBILITY.vua).label}
                                {f.ai_score ? <span className="ml-0.5 opacity-70">{f.ai_score}</span> : null}
                              </span>
                            ) : (
                              <span className="text-[11px] text-slate-600">—</span>
                            )}
                            {f.ai_share > 0 && (
                              <div className="mt-0.5 text-[10px] text-slate-500">{f.ai_share}% đã là AI</div>
                            )}
                          </td>
                          <td className="px-3 py-2.5">
                            <span className={`inline-flex items-center gap-1.5 rounded-full px-2 py-0.5 text-[11px] font-semibold ring-1 ${st.cls}`}>
                              <span>{st.icon}</span> {st.label}
                            </span>
                          </td>
                          <td className="px-3 py-2.5">
                            <div className="flex items-center justify-center gap-2">
                              <span className="w-11 text-right font-mono text-xs text-slate-200">{f.channels}/{f.posts}</span>
                              <div className="w-16">
                                <Meter value={f.channels} max={34} />
                              </div>
                            </div>
                          </td>
                          <td className="px-3 py-2.5 text-right font-mono text-xs text-slate-300" title="Tỷ lệ bài đạt 3–20x; số trong ngoặc là cận dưới thận trọng 95%">
                            {f.hit_rate}% <span className="text-slate-600">({f.hit_rate_lower}%)</span>
                          </td>
                          <td className={`px-3 py-2.5 text-right font-mono text-xs ${f.channel_lift >= 1.25 ? "text-emerald-300" : "text-slate-300"}`}>
                            {f.channel_lift}x
                          </td>
                          <td className="px-3 py-2.5 text-right font-mono text-xs">
                            {f.momentum_ratio != null ? (
                              <span className={f.momentum_ratio >= 1.2 ? "text-cyan-300" : "text-slate-400"}>{f.momentum_ratio}x</span>
                            ) : <span className="text-slate-600">—</span>}
                          </td>
                          <td className="px-2 py-2.5 text-slate-600">{expanded ? "▲" : "▼"}</td>
                        </tr>
                        {expanded && (
                          <tr className="bg-ink-850/50">
                            <td colSpan={9} className="px-4 py-3">
                              <div className="grid gap-3 md:grid-cols-2">
                                <div>
                                  <div className="mb-1.5 text-[10px] uppercase tracking-wide text-slate-500">
                                    {f.format_source === "text_pattern" ? "Mẫu text/hook tự động — cần xem video xác minh" : "Format đã có nguồn gán nhãn"}
                                  </div>
                                  <div className="flex flex-wrap gap-1">
                                    {(f.niche_list || []).map((nid: string) => (
                                      <span key={nid} className="chip font-mono text-[10px]">{nid}</span>
                                    ))}
                                  </div>
                                  <div className="mt-2 flex gap-4 text-[11px] text-slate-500">
                                    <span>{f.channels} kênh · {f.posts} bài</span>
                                    <span>{f.videos} bài 3–20x</span>
                                    <span>{f.extreme} extreme loại khỏi tỷ lệ trúng</span>
                                    <span>đỉnh {fmtViews(f.peak_views)}</span>
                                    <span>median score (cap 20x) {f.avg_score}x</span>
                                    {f.last_age_days != null && <span>mới nhất {f.last_age_days}d trước</span>}
                                  </div>
                                  <div className="mt-2 text-[11px] text-slate-500">
                                    Cận tỷ lệ trúng 95%: <b className="text-slate-300">{f.hit_rate_lower}%</b> · lift đã điều chỉnh kênh: <b className="text-slate-300">{f.channel_lift}x</b>
                                    {f.momentum_ratio != null && <> · đà snapshot: <b className="text-slate-300">{f.momentum_ratio}x</b> ({f.velocity_samples} video mới)</>}
                                  </div>
                                </div>
                                {f.example && (
                                  <button
                                    onClick={() => openExternal(f.example.url)}
                                    className="rounded-lg border border-white/[0.06] bg-ink-800/60 p-2.5 text-left hover:bg-white/5"
                                  >
                                    <div className="mb-1 flex items-center gap-1.5 text-[10px] uppercase tracking-wide text-slate-500">
                                      <IconExternalLink size={11} /> Ví dụ tiêu biểu · {f.example.score}x · {fmtViews(f.example.views)}
                                    </div>
                                    <div className="text-xs text-slate-300">{f.example.title || "(không tiêu đề)"}</div>
                                  </button>
                                )}
                              </div>

                              {/* Cách làm bằng AI (do AI đánh giá) */}
                              {f.ai_approach && (
                                <div className="mt-3 rounded-lg border border-emerald-500/15 bg-emerald-500/[0.04] p-3">
                                  <div className="mb-1.5 flex items-center gap-1.5 text-[11px] font-semibold text-emerald-300">
                                    <IconSparkles size={13} /> Cách làm format này bằng AI
                                    {f.ai_score ? <span className="text-slate-500">· khả thi {f.ai_score}/100</span> : null}
                                  </div>
                                  {f.ai_note && <p className="mb-2 text-xs leading-relaxed text-slate-400">{f.ai_note}</p>}
                                  <div className="grid gap-2 md:grid-cols-2">
                                    <div>
                                      <div className="text-[10px] uppercase tracking-wide text-slate-500">Phương pháp AI</div>
                                      <p className="mt-0.5 text-xs text-slate-300">{f.ai_approach}</p>
                                    </div>
                                    {f.ai_howto && (
                                      <div>
                                        <div className="text-[10px] uppercase tracking-wide text-slate-500">Ví dụ triển khai</div>
                                        <p className="mt-0.5 text-xs text-slate-300">{f.ai_howto}</p>
                                      </div>
                                    )}
                                  </div>
                                  {f.ai_caveat && (
                                    <p className="mt-2 text-[11px] leading-relaxed text-amber-300/80">
                                      ⚠ Điểm khó: {f.ai_caveat}
                                    </p>
                                  )}
                                </div>
                              )}
                            </td>
                          </tr>
                        )}
                      </Fragment>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>

          <div className="flex items-start gap-2 px-1 text-[11px] leading-relaxed text-slate-500">
            <IconInfoCircle size={14} className="mt-0.5 shrink-0" />
            <span>
              “Trúng” chỉ tính video <b>3–20x</b>; extreme vẫn hiển thị nhưng không được dùng làm bằng chứng tái sử dụng.
              “Đà view” là median tốc độ view giữa 2 snapshot so với các video cùng tuổi của chính kênh. Nhãn text/hook là tín hiệu sơ bộ —
              cần xem video, transcript/OCR 2 giây đầu và AI/human review trước khi biến thành format sản xuất.
            </span>
          </div>
        </>
      )}
    </div>
  );
}

function FilterChip({ active, onClick, children }: { active: boolean; onClick: () => void; children: React.ReactNode }) {
  return (
    <button
      onClick={onClick}
      className={`rounded-full px-2.5 py-1 text-[11px] font-semibold transition ${
        active
          ? "bg-brand-500/20 text-brand-100 ring-1 ring-brand-500/40"
          : "text-slate-400 hover:bg-white/5 hover:text-slate-200"
      }`}
    >
      {children}
    </button>
  );
}
