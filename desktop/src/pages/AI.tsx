// AI — tạo prompt gom cụm format, chạy qua AI, dán JSON kết quả để lưu format & ý tưởng.
import { useState } from "react";
import { IconSparkles, IconCopy, IconDeviceFloppy, IconWand } from "@tabler/icons-react";
import { api } from "../api";
import { useStore } from "../store";

export default function AI() {
  const { market, toast, refreshSummary } = useStore();
  const [niche, setNiche] = useState("");
  const [prompt, setPrompt] = useState("");
  const [result, setResult] = useState("");
  const [busy, setBusy] = useState(false);

  async function gen() {
    setBusy(true);
    try {
      const d = await api.aiPrompt({ market: market || null, niche: niche.trim(), limit: 25 });
      let p = d.prompt || "";
      if (niche.trim()) p = p.replaceAll("(ngách của bạn)", niche.trim());
      setPrompt(p);
      toast("Đã tạo prompt — copy chạy qua AI", "ok");
    } catch (e: any) {
      toast(e.message, "err");
    }
    setBusy(false);
  }

  async function ingest() {
    if (!result.trim()) return toast("Dán JSON kết quả AI vào ô dưới", "err");
    try {
      const d = await api.aiIngest({ data: result, market: market || "", niche: niche.trim() });
      if (d.ok) {
        toast(`Đã lưu ${d.formats} format, ${d.ideas} ý tưởng`, "ok");
        refreshSummary();
        setResult("");
      } else toast(d.error || "Lỗi", "err");
    } catch (e: any) {
      toast(e.message, "err");
    }
  }

  async function distill() {
    setBusy(true);
    try {
      const d = await api.aiDistill({ market: market || null, niche: niche.trim(), limit: 25 });
      if (!d.ok) throw new Error(d.error || "Gemini chưa chưng cất được format.");
      toast(`Gemini đã lưu ${d.formats} Format DNA và ${d.ideas} ý tưởng.`, "ok");
      refreshSummary();
    } catch (e: any) {
      toast(e.message, "err");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mx-auto max-w-3xl space-y-5">
      <div className="card p-5">
        <div className="flex items-center gap-2">
          <IconSparkles size={18} className="text-brand-300" />
          <h2 className="text-sm font-semibold text-white">Phân tích format bằng AI</h2>
        </div>
        <p className="mt-2 text-xs text-slate-500">
          Chỉ sử dụng <b className="text-slate-300">Video Blueprint đã review</b>, tìm cấu trúc lặp qua ít nhất hai kênh độc lập rồi tách Format DNA khỏi chủ đề.
        </p>
      </div>

      {/* step 1 */}
      <div className="card p-5">
        <div className="mb-3 flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-brand-300">
          <span className="grid h-5 w-5 place-items-center rounded-full bg-brand-500/20">1</span> Tạo prompt
        </div>
        <div className="flex flex-wrap items-end gap-3">
          <div className="flex-1">
            <label className="label">Ngách (để AI sinh ý tưởng đúng ngách)</label>
            <input
              value={niche}
              onChange={(e) => setNiche(e.target.value)}
              placeholder="vd: health, us_petdrama, news…"
              className="input"
            />
          </div>
          <button className="btn btn-primary" onClick={gen} disabled={busy}>
            <IconWand size={16} /> Tạo prompt
          </button>
          <button className="btn btn-primary" onClick={distill} disabled={busy}>
            <IconSparkles size={16} /> Gemini tự chưng cất
          </button>
        </div>
        <div className="mt-3">
          <textarea
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            rows={7}
            placeholder="Bấm 'Tạo prompt'…"
            className="input font-mono text-xs"
          />
          <button
            className="btn btn-soft btn-sm mt-2"
            onClick={() => {
              navigator.clipboard.writeText(prompt);
              toast("Đã copy prompt", "ok");
            }}
          >
            <IconCopy size={14} /> Copy prompt
          </button>
        </div>
      </div>

      {/* step 2 */}
      <div className="card p-5">
        <div className="mb-3 flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-brand-300">
          <span className="grid h-5 w-5 place-items-center rounded-full bg-brand-500/20">2</span> Dán JSON kết quả AI
        </div>
        <textarea
          value={result}
          onChange={(e) => setResult(e.target.value)}
          rows={8}
          placeholder='{"formats":[…],"best_format_key":"…","ideas":[…]}'
          className="input font-mono text-xs"
        />
        <button className="btn btn-primary mt-2" onClick={ingest}>
          <IconDeviceFloppy size={16} /> Lưu Format & Ý tưởng
        </button>
      </div>
    </div>
  );
}
