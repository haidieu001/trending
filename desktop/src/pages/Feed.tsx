// Feed — video outlier, lọc theo ngưỡng & thị trường, thêm ý tưởng, xuất báo cáo.
import { useEffect, useState } from "react";
import {
  IconExternalLink, IconBulb, IconDownload, IconTrendingUp, IconBolt, IconFlame, IconChartBar,
} from "@tabler/icons-react";
import { api, openExternal, downloadUrl } from "../api";
import { useStore } from "../store";
import { fmtViews, relTime } from "../lib";
import { BandBadge, StatCard, Empty } from "../components/ui";

export default function Feed() {
  const { market, toast, summary } = useStore();
  const [minScore, setMinScore] = useState(3);
  const [rows, setRows] = useState<any[]>([]);
  const [loading, setLoading] = useState(false);

  async function load() {
    setLoading(true);
    try {
      const d = await api.outliers({ market, min_score: minScore, limit: 200 });
      setRows(d.outliers || []);
    } catch (e: any) {
      toast(e.message, "err");
    }
    setLoading(false);
  }
  useEffect(() => {
    load();
  }, [market, minScore]);

  async function quickIdea(o: any) {
    await api.addIdea({
      market: o.channel_market,
      niche: o.channel_niche,
      format_label: o.format_key || "",
      format_key: o.format_key || "",
      hook: (o.title || "").slice(0, 60),
      first_2s: o.hook || "",
      idea: "Tái sử dụng format từ: " + (o.title || ""),
      source_video: o.url,
    });
    toast("Đã thêm vào hàng đợi ý tưởng", "ok");
    useStore.getState().refreshSummary();
  }

  async function doExport(fmt: string) {
    try {
      const d = await api.exportReport({ market: market || null, format: fmt });
      if (d.ok) {
        toast(`Đã xuất ${d.outliers} outlier`, "ok");
        openExternal(downloadUrl(d.path));
      }
    } catch (e: any) {
      toast(e.message, "err");
    }
  }

  return (
    <div className="space-y-5">
      {/* stat row */}
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <StatCard label="Kênh theo dõi" value={summary.channels ?? 0} icon={<IconChartBar size={20} />} />
        <StatCard label="Tổng video" value={summary.videos ?? 0} icon={<IconTrendingUp size={20} />} />
        <StatCard
          label="Outlier ≥3x"
          value={summary.outliers ?? 0}
          icon={<IconBolt size={20} />}
          accent="bg-emerald-500/15 text-emerald-300"
        />
        <StatCard
          label="Mạnh ≥10x"
          value={summary.strong ?? 0}
          icon={<IconFlame size={20} />}
          accent="bg-orange-500/15 text-orange-300"
        />
      </div>

      {/* toolbar */}
      <div className="card p-4">
        <div className="flex flex-wrap items-center gap-3">
          <h2 className="text-sm font-semibold text-white">Video vượt trội (Outlier)</h2>
          <div className="flex-1" />
          <span className="text-xs text-slate-400">Ngưỡng score ≥</span>
          <select value={minScore} onChange={(e) => setMinScore(+e.target.value)} className="input w-40">
            <option value={3}>3x · vùng hành động</option>
            <option value={10}>10x · mạnh</option>
            <option value={1.5}>1.5x · theo dõi</option>
          </select>
          <button className="btn btn-soft btn-sm" onClick={() => doExport("md")}>
            <IconDownload size={15} /> Xuất báo cáo
          </button>
        </div>
        <p className="mt-3 text-xs text-slate-500">
          Outlier Score = views ÷ trung vị kênh (cùng định dạng).{" "}
          <b className="text-emerald-400">3–10x</b> nên làm ·{" "}
          <b className="text-orange-400">10–20x</b> mạnh ·{" "}
          <b className="text-rose-400">≥20x</b> cẩn trọng (thường do yếu tố ngoại lai, khó lặp lại).
        </p>
      </div>

      {/* table */}
      <div className="card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-white/[0.06] text-left text-[11px] uppercase tracking-wide text-slate-500">
                <th className="px-4 py-3">Score</th>
                <th className="px-4 py-3">Dải</th>
                <th className="px-4 py-3">TT</th>
                <th className="px-4 py-3">Kênh</th>
                <th className="px-4 py-3">Views</th>
                <th className="px-4 py-3">Đà</th>
                <th className="px-4 py-3">Mẫu text</th>
                <th className="px-4 py-3">Tiêu đề / Hook</th>
                <th className="px-4 py-3"></th>
              </tr>
            </thead>
            <tbody>
              {rows.map((o, i) => (
                <tr key={o.id} className="group border-b border-white/[0.04] transition hover:bg-white/[0.02]">
                  <td className="px-4 py-3">
                    <span className="font-mono text-base font-bold text-white">{(+o.outlier_score).toFixed(1)}x</span>
                  </td>
                  <td className="px-4 py-3">
                    <BandBadge band={o.band} />
                  </td>
                  <td className="px-4 py-3">
                    <span className="chip">{o.channel_market || "—"}</span>
                  </td>
                  <td className="px-4 py-3">
                    <div className="font-medium text-slate-200">
                      {o.channel_name || o.channel_id.replace("tiktok:", "")}
                    </div>
                    <div className="text-[11px] text-slate-500">{o.channel_niche}</div>
                  </td>
                  <td className="px-4 py-3 font-mono text-slate-300">{fmtViews(o.cur_views)}</td>
                  <td className="px-4 py-3">
                    {o.velocity_vph != null ? (
                      <span className="font-mono text-xs text-cyan-400">{fmtViews(o.velocity_vph)}/h</span>
                    ) : (
                      <span className="text-slate-600">—</span>
                    )}
                  </td>
                  <td className="px-4 py-3">
                    {o.format_key ? <span className="chip">{o.format_key}</span> : <span className="text-slate-600">—</span>}
                  </td>
                  <td className="max-w-sm px-4 py-3">
                    <button
                      onClick={() => openExternal(o.url)}
                      className="line-clamp-2 text-left text-slate-300 hover:text-cyan-400"
                    >
                      {o.title || "(không tiêu đề)"}
                      <IconExternalLink size={12} className="ml-1 inline opacity-50" />
                    </button>
                  </td>
                  <td className="px-4 py-3">
                    <button
                      onClick={() => quickIdea(o)}
                      className="btn btn-ghost btn-sm opacity-0 transition group-hover:opacity-100"
                    >
                      <IconBulb size={14} /> ý tưởng
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {!rows.length && !loading && (
          <Empty>
            Chưa có dữ liệu. Thêm kênh ở tab <b className="text-slate-300">Watchlist</b> rồi bấm{" "}
            <b className="text-brand-300">Thu thập ngay</b>.
          </Empty>
        )}
        {loading && <Empty>Đang tải…</Empty>}
      </div>
    </div>
  );
}
