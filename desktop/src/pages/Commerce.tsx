// Bán hàng & Trend AI (VN) — format AI nào đang bán/viral + kênh seller + video bán vượt trội.
import { useEffect, useState } from "react";
import {
  IconShoppingBag, IconRobot, IconExternalLink, IconSearch, IconLoader2, IconInfoCircle,
} from "@tabler/icons-react";
import { api, openExternal } from "../api";
import { useStore } from "../store";
import { StatCard, Empty, Spinner, Meter } from "../components/ui";
import { fmtViews } from "../lib";

export default function Commerce() {
  const toast = useStore((s) => s.toast);
  const [trend, setTrend] = useState<any>(null);
  const [selling, setSelling] = useState<any[]>([]);
  const [cats, setCats] = useState<any[]>([]);
  const [sellers, setSellers] = useState<any>({ seller_channels: 0, selling_outliers: 0, ai_selling: 0 });
  const [loading, setLoading] = useState(true);
  const [discovering, setDiscovering] = useState(false);

  const load = () => {
    setLoading(true);
    Promise.all([
      api.aiTrend("VN"), api.sellingOutliers("VN"), api.sellerSummary(), api.sellerCategories("VN"),
    ]).then(([t, s, sm, ct]) => {
      setTrend(t);
      setSelling(s.outliers || []);
      setSellers(sm);
      setCats(ct.categories || []);
      setLoading(false);
    });
  };
  useEffect(load, []);

  const discover = async () => {
    const r = await api.discoverSellers({});
    if (!r.ok) return toast(r.error || "Không chạy được", "err");
    toast(`Bắt đầu khám phá kênh seller (${r.total} từ khóa)`, "ok");
    setDiscovering(true);
    const poll = setInterval(async () => {
      const d = await api.sellersStatus();
      if (!d.state?.running) {
        clearInterval(poll);
        setDiscovering(false);
        toast(`Đã thêm ${d.state?.added || 0} kênh seller — bấm 'Thu thập ngay' để chấm điểm`, "ok");
        load();
      }
    }, 1500);
  };

  if (loading) return <div className="py-16 text-center"><Spinner /></div>;

  return (
    <div className="space-y-5">
      {/* intro */}
      <div className="card p-5">
        <div className="flex items-center gap-2">
          <IconShoppingBag size={18} className="text-brand-300" />
          <h2 className="text-sm font-semibold text-white">Bán hàng & Trend AI — thị trường Việt Nam</h2>
        </div>
        <p className="mt-2 text-xs leading-relaxed text-slate-500">
          Theo dõi <b className="text-slate-300">video bán hàng</b> và <b className="text-slate-300">format AI</b> đang
          được dùng để bán (phim hoạt hình 3D, rau củ AI, kể chuyện AI...). Dữ liệu Shop chính xác (số đã bán)
          cần công cụ trả phí như Kalodata — ở đây là tín hiệu trend miễn phí từ nội dung.
        </p>
      </div>

      {/* headline AI */}
      <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
        <StatCard label="Video AI (VN)" value={trend.ai_videos} icon={<IconRobot size={18} />}
          accent="bg-cyan-500/15 text-cyan-300" />
        <StatCard label="Tỷ lệ nội dung AI" value={`${trend.ai_share}%`} icon={<span className="text-base">🤖</span>} />
        <StatCard label="Tổng view video AI" value={fmtViews(trend.ai_views)} icon={<span className="text-base">👁</span>}
          accent="bg-emerald-500/15 text-emerald-300" />
        <StatCard label="Kênh seller theo dõi" value={sellers.seller_channels} icon={<IconShoppingBag size={18} />}
          accent="bg-brand-500/15 text-brand-200" />
      </div>

      <div className="grid gap-5 lg:grid-cols-2">
        {/* Format AI đang dùng */}
        <div className="card p-5">
          <h3 className="mb-1 flex items-center gap-2 text-sm font-semibold text-white">
            <IconRobot size={16} className="text-cyan-300" /> Format AI đang được dùng để bán
          </h3>
          <p className="mb-3 text-[11px] text-slate-500">Khung nội dung AI nào đang chạy, tổng view.</p>
          {trend.formats?.length ? (
            <div className="space-y-2.5">
              {trend.formats.slice(0, 8).map((f: any) => {
                const max = trend.formats[0].views || 1;
                return (
                  <div key={f.format}>
                    <div className="mb-1 flex items-center justify-between text-xs">
                      <span className="text-slate-200">{f.format}</span>
                      <span className="font-mono text-slate-400">
                        {fmtViews(f.views)} · {f.videos} vid · {f.niches} ngách
                      </span>
                    </div>
                    <Meter value={f.views} max={max} />
                  </div>
                );
              })}
            </div>
          ) : (
            <Empty>Chưa có video AI nào được nhận diện.</Empty>
          )}
        </div>

        {/* Hashtag AI */}
        <div className="card p-5">
          <h3 className="mb-1 flex items-center gap-2 text-sm font-semibold text-white">
            # Hashtag AI đang nổi
          </h3>
          <p className="mb-3 text-[11px] text-slate-500">Từ khóa AI theo tổng view.</p>
          {trend.hashtags?.length ? (
            <div className="flex flex-wrap gap-2">
              {trend.hashtags.slice(0, 18).map((h: any) => (
                <span
                  key={h.tag}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-white/[0.06] bg-ink-800/60 px-2.5 py-1 text-xs"
                  title={`${h.videos} video`}
                >
                  <span className="text-cyan-300">#{h.tag}</span>
                  <span className="font-mono text-[10px] text-slate-500">{fmtViews(h.views)}</span>
                  {h.recent14 > 0 && <span className="text-[10px] text-emerald-400">🆕{h.recent14}</span>}
                </span>
              ))}
            </div>
          ) : (
            <Empty>Chưa có hashtag AI.</Empty>
          )}
        </div>
      </div>

      {/* Top video AI */}
      <div className="card p-0">
        <div className="border-b border-white/[0.06] px-5 py-3">
          <h3 className="text-sm font-semibold text-white">Top video AI (view cao nhất)</h3>
        </div>
        <div className="divide-y divide-white/[0.04]">
          {(trend.top_videos || []).slice(0, 10).map((v: any, i: number) => (
            <button
              key={i}
              onClick={() => openExternal(v.url)}
              className="flex w-full items-center gap-3 px-5 py-2.5 text-left hover:bg-white/[0.02]"
            >
              <span className="w-16 shrink-0 font-mono text-xs text-slate-300">{fmtViews(v.views)}</span>
              <span className="w-12 shrink-0 font-mono text-xs font-bold text-emerald-300">{v.score}x</span>
              <span className="chip shrink-0 font-mono text-[10px]">{v.niche}</span>
              <span className="flex-1 truncate text-xs text-slate-300">{v.title || "(không tiêu đề)"}</span>
              <IconExternalLink size={13} className="shrink-0 text-slate-600" />
            </button>
          ))}
        </div>
      </div>

      {/* Kênh seller + video bán vượt trội */}
      <div className="card p-5">
        <div className="flex flex-wrap items-center gap-3">
          <IconShoppingBag size={16} className="text-brand-300" />
          <h3 className="text-sm font-semibold text-white">Kênh seller & video bán vượt trội</h3>
          <div className="flex-1" />
          <button className="btn btn-primary btn-sm" disabled={discovering} onClick={discover}>
            {discovering ? <IconLoader2 size={14} className="animate-spin" /> : <IconSearch size={14} />}
            {discovering ? "Đang khám phá…" : "Khám phá kênh seller"}
          </button>
        </div>

        {sellers.seller_channels === 0 ? (
          <div className="mt-3 flex items-start gap-2 rounded-lg border border-white/[0.06] bg-ink-850/60 p-3 text-xs text-slate-400">
            <IconInfoCircle size={15} className="mt-0.5 shrink-0 text-brand-300" />
            <span>
              Chưa có kênh seller. Bấm <b className="text-slate-200">Khám phá kênh seller</b> để tìm các kênh
              affiliate/shop trong ngách sản phẩm của bạn (theo <code>data/product_seeds.json</code>), rồi
              bấm <b className="text-slate-200">Thu thập ngay</b> ở thanh trên để chấm outlier video bán hàng.
            </span>
          </div>
        ) : (
          <>
            {/* bảng nhóm sản phẩm */}
            {cats.length > 0 && (
              <div className="mt-3 overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-white/[0.06] text-left text-[11px] uppercase tracking-wide text-slate-500">
                      <th className="py-2 pr-3 font-medium">Nhóm sản phẩm</th>
                      <th className="px-2 py-2 text-right font-medium">Kênh</th>
                      <th className="px-2 py-2 text-right font-medium">Video</th>
                      <th className="px-2 py-2 text-right font-medium">3–10x</th>
                      <th className="px-2 py-2 text-right font-medium">Đỉnh view</th>
                    </tr>
                  </thead>
                  <tbody>
                    {cats.map((c) => (
                      <tr key={c.category} className="border-b border-white/[0.04]">
                        <td className="py-2 pr-3 font-medium capitalize text-slate-200">{c.category}</td>
                        <td className="px-2 py-2 text-right font-mono text-xs text-slate-400">{c.channels}</td>
                        <td className="px-2 py-2 text-right font-mono text-xs text-slate-400">{c.videos}</td>
                        <td className="px-2 py-2 text-right font-mono text-xs text-emerald-300">{c.action}</td>
                        <td className="px-2 py-2 text-right font-mono text-xs text-slate-300">{fmtViews(c.peak_views)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            {/* video bán hàng đáng học */}
            <div className="mt-4 mb-1 text-xs font-semibold text-slate-300">
              Video bán hàng đáng học (vùng 3–20x, view cao — tái lặp được)
            </div>
            {selling.length ? (
              <div className="divide-y divide-white/[0.04]">
                {selling.slice(0, 15).map((o, i) => (
                  <button
                    key={i}
                    onClick={() => openExternal(o.url)}
                    className="flex w-full items-center gap-3 py-2 text-left hover:bg-white/[0.02]"
                  >
                    <span className="w-14 shrink-0 font-mono text-xs font-bold text-slate-200">{fmtViews(o.views)}</span>
                    <span className="w-12 shrink-0 font-mono text-xs text-emerald-300">{o.score}x</span>
                    {o.is_ai ? (
                      <span className="chip shrink-0 bg-cyan-500/15 text-cyan-300">🤖 AI</span>
                    ) : (
                      <span className="chip shrink-0 text-slate-500">người thật</span>
                    )}
                    <span className="flex-1 truncate text-xs text-slate-300">{o.title || "(không tiêu đề)"}</span>
                    <span className="shrink-0 text-[11px] text-slate-500">{o.channel}</span>
                  </button>
                ))}
              </div>
            ) : (
              <div className="text-xs text-slate-500">
                Đã có {sellers.seller_channels} kênh seller. Bấm <b>Thu thập ngay</b> để lấy video.
              </div>
            )}
          </>
        )}
      </div>
    </div>
  );
}
