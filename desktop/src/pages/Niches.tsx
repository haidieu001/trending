// Ngách — mỗi ngách KICH BAN một scorecard: nhìn là định hình được ngách đang ra sao.
import { useEffect, useState } from "react";
import { IconLayoutGrid, IconExternalLink, IconBulb, IconFlame, IconX } from "@tabler/icons-react";
import { api, openExternal } from "../api";
import { useStore } from "../store";
import { BandBar, Empty, Spinner } from "../components/ui";
import { fmtViews, REACH_TIER } from "../lib";

const SORTS: Record<string, (a: any, b: any) => number> = {
  active: (a, b) => b.bands.action - a.bands.action,
  reach: (a, b) => b.typical_reach - a.typical_reach,
  peak: (a, b) => b.peak_views - a.peak_views,
  recent: (a, b) => b.recent - a.recent,
};

export default function Niches() {
  const market = useStore((s) => s.market);
  const [rows, setRows] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [sort, setSort] = useState("active");
  const [detail, setDetail] = useState<any | null>(null);

  useEffect(() => {
    setLoading(true);
    api.nichesOverview(market).then((d) => {
      setRows(d.niches || []);
      setLoading(false);
    });
  }, [market]);

  const sorted = [...rows].sort(SORTS[sort]);

  return (
    <div className="space-y-5">
      <div className="card p-5">
        <div className="flex flex-wrap items-center gap-3">
          <IconLayoutGrid size={18} className="text-brand-300" />
          <h2 className="text-sm font-semibold text-white">Bức tranh từng ngách</h2>
          <div className="flex-1" />
          <span className="text-xs text-slate-500">Sắp theo</span>
          <select value={sort} onChange={(e) => setSort(e.target.value)} className="input w-auto py-1.5 text-xs">
            <option value="active">Hoạt động (outlier 3–10x)</option>
            <option value="reach">Reach điển hình</option>
            <option value="peak">View đỉnh</option>
            <option value="recent">Mới nổi (14 ngày)</option>
          </select>
        </div>
        <p className="mt-2 text-xs leading-relaxed text-slate-500">
          Mỗi thẻ là một ngách trong KICH BAN. Thanh màu = phân bố outlier:{" "}
          <span className="text-emerald-400">■ 3–10x nên làm</span> ·{" "}
          <span className="text-orange-400">■ 10–20x mạnh</span> ·{" "}
          <span className="text-rose-400">■ ≥20x cực đại (thường khó lặp)</span>. Bấm thẻ để xem chi tiết.
        </p>
      </div>

      {loading ? (
        <div className="py-16 text-center">
          <Spinner />
        </div>
      ) : sorted.length ? (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {sorted.map((n) => (
            <NicheCard key={n.niche_id} n={n} onOpen={() => setDetail(n)} />
          ))}
        </div>
      ) : (
        <div className="card">
          <Empty>Chưa có dữ liệu ngách. Thêm kênh và thu thập trước.</Empty>
        </div>
      )}

      {detail && <NicheDrawer niche={detail} onClose={() => setDetail(null)} />}
    </div>
  );
}

function NicheCard({ n, onOpen }: { n: any; onOpen: () => void }) {
  const b = n.bands;
  return (
    <button
      onClick={onOpen}
      className="card animate-fade-up group p-4 text-left transition hover:ring-1 hover:ring-brand-500/30"
    >
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="truncate font-semibold text-white">{n.name}</div>
          <div className="mt-0.5 font-mono text-[10px] text-slate-500">{n.niche_id}</div>
        </div>
        <span className="chip shrink-0">{n.market === "US" ? "🇺🇸 US" : "🇻🇳 VN"}</span>
      </div>

      {/* thanh phân bố dải */}
      <div className="mt-3">
        <BandBar bands={b} />
        <div className="mt-1.5 flex gap-3 text-[11px] text-slate-400">
          <span><b className="text-emerald-300">{b.action}</b> nên làm</span>
          <span><b className="text-orange-300">{b.strong}</b> mạnh</span>
          <span><b className="text-rose-300">{b.extreme}</b> cực đại</span>
        </div>
      </div>

      {/* số liệu */}
      <div className="mt-3 grid grid-cols-3 gap-2 text-center">
        <Cell label="Kênh" value={n.channels} />
        <Cell label="Video" value={n.videos} />
        <Cell label="Reach" value={<span className={REACH_TIER[n.reach_tier]}>{fmtViews(n.typical_reach)}</span>} />
      </div>

      {/* format mạnh nhất */}
      {n.top_format && (
        <div className="mt-3 rounded-lg border border-white/[0.05] bg-ink-850/60 p-2.5">
          <div className="flex items-center gap-1.5 text-[10px] uppercase tracking-wide text-slate-500">
            <IconFlame size={11} /> Format mạnh nhất
          </div>
          <div className="mt-1 flex items-center justify-between gap-2">
            <span className="truncate text-xs text-slate-200">{n.top_format}</span>
            <span className="chip shrink-0 bg-brand-500/15 text-brand-200">{n.top_format_score}/100</span>
          </div>
        </div>
      )}

      {/* nóng nhất + ý tưởng */}
      <div className="mt-3 flex items-center justify-between text-[11px]">
        {n.hot_video ? (
          <span className="truncate text-slate-400">
            🔥 <b className="text-slate-200">{n.hot_video.score}x</b> {n.hot_video.title.slice(0, 26)}
          </span>
        ) : (
          <span className="text-slate-600">—</span>
        )}
        {n.ideas > 0 && (
          <span className="ml-2 inline-flex shrink-0 items-center gap-1 text-cyan-300">
            <IconBulb size={12} /> {n.ideas}
          </span>
        )}
      </div>
    </button>
  );
}

function Cell({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div className="rounded-lg bg-ink-850/60 py-1.5">
      <div className="text-sm font-bold text-white">{value}</div>
      <div className="text-[10px] text-slate-500">{label}</div>
    </div>
  );
}

function NicheDrawer({ niche, onClose }: { niche: any; onClose: () => void }) {
  const [data, setData] = useState<any | null>(null);
  useEffect(() => {
    api.nicheDetail(niche.niche_id).then(setData);
  }, [niche.niche_id]);

  return (
    <div
      className="fixed inset-0 z-[150] flex justify-end bg-black/50 backdrop-blur-sm"
      onMouseDown={(e) => e.target === e.currentTarget && onClose()}
    >
      <div className="animate-fade-up h-full w-full max-w-xl overflow-auto border-l border-white/10 bg-ink-850 p-6">
        <div className="mb-4 flex items-start justify-between">
          <div>
            <div className="text-lg font-bold text-white">{niche.name}</div>
            <div className="font-mono text-[11px] text-slate-500">
              {niche.niche_id} · {niche.market} · reach {niche.reach_tier} · đỉnh {fmtViews(niche.peak_views)}
            </div>
          </div>
          <button onClick={onClose} className="text-slate-500 hover:text-slate-200">
            <IconX size={20} />
          </button>
        </div>

        {!data ? (
          <div className="py-10 text-center"><Spinner /></div>
        ) : (
          <div className="space-y-5">
            <Section title={`Format đã chưng cất (${data.formats?.length || 0})`}>
              {(data.formats || []).map((f: any) => (
                <div key={f.key} className="rounded-lg border border-white/[0.05] bg-ink-800/60 p-3">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-sm font-semibold text-white">
                      {(f.label || "").replace(/^\[.*?\]\s*/, "")}
                    </span>
                    <span className="chip bg-brand-500/15 text-brand-200">{f.reusability}/100</span>
                  </div>
                  {f.description && <p className="mt-1.5 text-xs leading-relaxed text-slate-400">{f.description}</p>}
                </div>
              ))}
            </Section>

            <Section title={`Ý tưởng sẵn (${data.ideas?.length || 0}) — chờ bạn duyệt`}>
              {(data.ideas || []).slice(0, 8).map((it: any) => (
                <div key={it.id} className="rounded-lg border border-white/[0.05] bg-ink-800/60 p-2.5">
                  <div className="text-xs font-semibold text-slate-100">
                    #{it.ai_rank} · {it.hook}
                  </div>
                  <div className="mt-0.5 text-[11px] text-slate-500">2s đầu: {it.first_2s}</div>
                </div>
              ))}
            </Section>

            <Section title={`Top outlier tái lặp được (${data.outliers?.length || 0})`}>
              {(data.outliers || []).map((o: any, i: number) => (
                <button
                  key={i}
                  onClick={() => openExternal(o.url)}
                  className="flex w-full items-center gap-2 rounded-lg px-2 py-1.5 text-left hover:bg-white/5"
                >
                  <span className="w-12 shrink-0 font-mono text-xs font-bold text-emerald-300">
                    {(+o.outlier_score).toFixed(1)}x
                  </span>
                  <span className="w-12 shrink-0 text-[11px] text-slate-500">{fmtViews(o.cur_views)}</span>
                  <span className="flex-1 truncate text-xs text-slate-300">{o.title || "(không tiêu đề)"}</span>
                  <IconExternalLink size={13} className="shrink-0 text-slate-600" />
                </button>
              ))}
            </Section>
          </div>
        )}
      </div>
    </div>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div>
      <div className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-400">{title}</div>
      <div className="space-y-2">{children}</div>
    </div>
  );
}
