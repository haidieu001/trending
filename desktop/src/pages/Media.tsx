// Review video thật: chỉ chạy khi người dùng chủ động chọn một outlier công khai.
import { useCallback, useEffect, useState } from "react";
import {
  IconCopy, IconDeviceFloppy, IconExternalLink, IconEye, IconLoader2, IconMovie, IconPlayerPlay, IconVolume,
} from "@tabler/icons-react";
import { api, openExternal } from "../api";
import { useStore } from "../store";
import { fmtViews } from "../lib";
import { Empty, Modal, Spinner } from "../components/ui";

const ACTIVE = new Set(["queued", "downloading", "extracting", "transcribing", "gemini_analyzing"]);

function statusLabel(status: string) {
  const labels: Record<string, string> = {
    queued: "Đang xếp hàng",
    downloading: "Đang lấy video",
    extracting: "Đang đọc hình",
    transcribing: "Đang đọc lời thoại",
    gemini_analyzing: "Gemini đang đọc video gốc",
    ready: "Đã có bằng chứng",
    failed: "Chưa đọc được",
  };
  return labels[status] || "Chưa xem";
}

export default function Media() {
  const { market, toast } = useStore();
  const [rows, setRows] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [transcribe, setTranscribe] = useState(false);
  const [geminiVideo, setGeminiVideo] = useState(true);
  const [selected, setSelected] = useState<any>(null);
  const [detail, setDetail] = useState<any>(null);
  const [showDetail, setShowDetail] = useState(false);
  const [blueprintText, setBlueprintText] = useState("");
  const [generating, setGenerating] = useState(false);

  const load = useCallback(async (quiet = false) => {
    if (!quiet) setLoading(true);
    try {
      const d = await api.mediaCandidates({ market, limit: 80 });
      setRows(d.videos || []);
    } catch (e: any) {
      if (!quiet) toast(e.message, "err");
    } finally {
      if (!quiet) setLoading(false);
    }
  }, [market, toast]);

  useEffect(() => { load(); }, [load]);
  const hasActive = rows.some((r) => ACTIVE.has(r.media_status));
  useEffect(() => {
    if (!hasActive) return;
    const timer = window.setInterval(() => load(true), 2200);
    return () => window.clearInterval(timer);
  }, [hasActive, load]);

  async function analyze(row: any) {
    try {
      const d = await api.mediaAnalyze(row.id, transcribe, geminiVideo);
      if (!d.ok) throw new Error(d.error || "Không thể bắt đầu review video.");
      toast(transcribe ? "Đang đọc khung hình và lời thoại…" : "Đang trích khung hình thật…", "ok");
      await load(true);
    } catch (e: any) {
      toast(e.message, "err");
    }
  }

  async function viewResult(row: any) {
    setSelected(row);
    setDetail(null);
    setShowDetail(true);
    try {
      const d = await api.mediaDetail(row.id);
      setDetail(d);
      setBlueprintText(d.review?.blueprint && Object.keys(d.review.blueprint).length ? JSON.stringify(d.review.blueprint, null, 2) : "");
    } catch (e: any) {
      toast(e.message, "err");
    }
  }

  async function saveBlueprint() {
    if (!blueprintText.trim()) return toast("Hãy dán JSON Blueprint từ AI Vision.", "err");
    try {
      const d = await api.mediaBlueprint(video.id, blueprintText);
      if (!d.ok) throw new Error(d.error || "Blueprint không hợp lệ.");
      setDetail((old: any) => ({ ...old, review: { ...old.review, blueprint: d.blueprint, blueprint_status: "reviewed" } }));
      toast("Đã xác thực và lưu Video Blueprint.", "ok");
      await load(true);
    } catch (e: any) {
      toast(e.message, "err");
    }
  }

  async function generateBlueprint() {
    setGenerating(true);
    try {
      const d = await api.mediaGenerateBlueprint(video.id);
      if (!d.ok) throw new Error(d.error || "Gemini chưa tạo được Blueprint.");
      setBlueprintText(JSON.stringify(d.blueprint, null, 2));
      setDetail((old: any) => ({ ...old, review: { ...old.review, blueprint: d.blueprint, blueprint_status: "reviewed" } }));
      toast(`Gemini đã tạo và lưu Blueprint${d.model ? ` · ${d.model}` : ""}.`, "ok");
      await load(true);
    } catch (e: any) {
      toast(e.message, "err");
    } finally {
      setGenerating(false);
    }
  }

  async function copyPrompt() {
    const prompt = detail?.review?.review_prompt;
    if (!prompt) return;
    try {
      await navigator.clipboard.writeText(prompt);
      toast("Đã chép prompt phân tích. Đính kèm contact sheet khi gửi cho Claude/GPT.", "ok");
    } catch {
      toast("Không thể chép tự động; hãy chọn và chép phần prompt bên dưới.", "err");
    }
  }

  const review = detail?.review || {};
  const video = detail?.video || selected || {};

  return (
    <div className="space-y-5">
      <section className="card p-5">
        <div className="flex items-center gap-2">
          <IconMovie size={19} className="text-cyan-300" />
          <h2 className="text-sm font-semibold text-white">Đọc video thật trước khi chưng cất format</h2>
        </div>
        <p className="mt-2 max-w-4xl text-xs leading-relaxed text-slate-400">
          App phát hiện chuyển cảnh, lấy frame theo timeline, OCR và lời thoại có timestamp. Sau khi AI Vision đọc gói bằng chứng, hãy lưu JSON thành Video Blueprint; chỉ Blueprint đã review mới được dùng để chưng cất format.
        </p>
        <label className="mt-4 inline-flex cursor-pointer items-start gap-2 text-xs text-slate-300">
          <input
            type="checkbox"
            checked={transcribe}
            onChange={(e) => setTranscribe(e.target.checked)}
            className="mt-0.5 accent-cyan-400"
          />
          <span><b className="font-medium text-slate-200">Trích toàn bộ lời thoại bằng Whisper cục bộ</b><br />
            Lần đầu có thể cần tải model nhỏ; để tắt nếu chỉ muốn đọc hình.</span>
        </label>
        <label className="ml-6 mt-4 inline-flex cursor-pointer items-start gap-2 text-xs text-slate-300">
          <input type="checkbox" checked={geminiVideo} onChange={(e) => setGeminiVideo(e.target.checked)} className="mt-0.5 accent-cyan-400" />
          <span><b className="font-medium text-slate-200">Cho Gemini đọc trực tiếp video gốc</b><br />
            Video được upload tạm, phân tích cả hình/chuyển động/âm thanh, rồi xóa khỏi Gemini Files API ngay sau khi hoàn tất.</span>
        </label>
      </section>

      <section className="card overflow-hidden">
        <div className="flex items-center gap-3 border-b border-white/[0.06] px-4 py-3">
          <span className="text-sm font-semibold text-slate-200">Outlier nên kiểm chứng</span>
          <span className="text-xs text-slate-500">Đã loại các score cực đoan trên 20x để giảm nhiễu.</span>
          <div className="flex-1" />
          {hasActive && <span className="inline-flex items-center gap-1.5 text-xs text-cyan-300"><IconLoader2 size={14} className="animate-spin" /> Đang xử lý</span>}
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-white/[0.06] text-left text-[11px] uppercase tracking-wide text-slate-500">
                <th className="px-4 py-3">Outlier</th>
                <th className="px-4 py-3">Kênh / ngách</th>
                <th className="px-4 py-3">Video</th>
                <th className="px-4 py-3">Bằng chứng</th>
                <th className="px-4 py-3"></th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => {
                const status = row.media_status || "";
                const busy = ACTIVE.has(status);
                return (
                  <tr key={row.id} className="border-b border-white/[0.04] hover:bg-white/[0.02]">
                    <td className="px-4 py-3 font-mono font-bold text-white">{(+row.outlier_score).toFixed(1)}x</td>
                    <td className="px-4 py-3">
                      <div className="font-medium text-slate-200">{row.channel_name || row.channel_handle || "Kênh"}</div>
                      <div className="text-[11px] text-slate-500">{row.channel_market} {row.channel_niche ? `· ${row.channel_niche}` : ""}</div>
                    </td>
                    <td className="max-w-md px-4 py-3">
                      <button className="line-clamp-2 text-left text-slate-300 hover:text-cyan-300" onClick={() => openExternal(row.url)}>
                        {row.title || "(không có caption)"} <IconExternalLink size={12} className="inline opacity-60" />
                      </button>
                      <div className="mt-0.5 text-[11px] text-slate-500">{fmtViews(row.cur_views)} views · {row.duration_s || "?"}s</div>
                    </td>
                    <td className="px-4 py-3">
                      <span className={`rounded-full px-2 py-1 text-[11px] font-medium ${status === "ready" ? "bg-emerald-500/15 text-emerald-300" : status === "failed" ? "bg-rose-500/15 text-rose-300" : busy ? "bg-cyan-500/15 text-cyan-300" : "bg-white/[0.05] text-slate-400"}`}>
                        {statusLabel(status)}
                      </span>
                      {status === "failed" && row.media_error && <div className="mt-1 max-w-xs text-[10px] text-rose-300/70">{row.media_error}</div>}
                    </td>
                    <td className="px-4 py-3 text-right">
                      {status === "ready" ? (
                        <button className="btn btn-soft btn-sm" onClick={() => viewResult(row)}><IconEye size={14} /> Xem</button>
                      ) : busy ? (
                        <span className="inline-flex items-center gap-1.5 text-xs text-cyan-300"><Spinner /> {statusLabel(status)}</span>
                      ) : (
                        <button className="btn btn-primary btn-sm" onClick={() => analyze(row)}><IconPlayerPlay size={14} /> Đọc video</button>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        {!rows.length && !loading && <Empty>Chưa có outlier 3–20x có URL video. Hãy thu thập thêm dữ liệu trước.</Empty>}
        {loading && <Empty>Đang tải danh sách…</Empty>}
      </section>

      <Modal open={showDetail} onClose={() => setShowDetail(false)} title="Bằng chứng từ video" wide>
        {!detail ? <div className="py-12 text-center"><Spinner /></div> : (
          <div className="max-h-[72vh] space-y-4 overflow-y-auto pr-1">
            <div className="flex items-start gap-3">
              <div className="min-w-0 flex-1">
                <div className="line-clamp-2 text-sm font-medium text-slate-100">{video.title || "(không có caption)"}</div>
                <div className="mt-1 text-xs text-slate-500">{video.channel_name || video.channel_handle} · outlier {(+video.outlier_score).toFixed(1)}x · {(+review.duration_s).toFixed(1)}s</div>
              </div>
              <button className="btn btn-ghost btn-sm" onClick={() => openExternal(video.url)}><IconExternalLink size={14} /> Gốc</button>
            </div>

            {review.contact_sheet ? (
              <img
                className="w-full rounded-lg border border-white/10 bg-black"
                src={api.mediaAssetUrl(video.id, review.contact_sheet)}
                alt="Khung hình thật trích từ video"
              />
            ) : <div className="rounded-lg border border-rose-500/20 bg-rose-500/10 p-3 text-xs text-rose-200">Chưa có contact sheet.</div>}

            <div className="grid gap-3 md:grid-cols-2">
              <Evidence title="Chữ trên hình (OCR)" text={review.ocr_text || review.transcript_note || "Không có OCR. Xem trực tiếp contact sheet."} />
              <Evidence title={<><IconVolume size={14} className="inline" /> Lời thoại</>} text={review.transcript || review.transcript_note || "Chưa yêu cầu trích lời thoại."} />
            </div>

            <div className="rounded-lg border border-cyan-400/15 bg-cyan-400/[0.05] p-3">
              <div className="flex items-center gap-2">
                <span className="text-xs font-semibold text-cyan-200">Gói để Claude/GPT Vision phân tích format</span>
                <div className="flex-1" />
                <button className="btn btn-soft btn-sm" onClick={copyPrompt}><IconCopy size={14} /> Chép prompt</button>
              </div>
              <p className="mt-2 text-[11px] leading-relaxed text-slate-400">Đính kèm contact sheet ở trên cùng prompt. AI được yêu cầu chỉ kết luận trong phạm vi bằng chứng, tách phần lặp lại được khỏi phần biến thiên.</p>
              <textarea readOnly value={review.review_prompt || "Prompt chưa sẵn sàng."} className="input mt-3 h-32 w-full resize-y font-mono text-[10px] leading-relaxed" />
            </div>

            <div className="rounded-lg border border-emerald-400/15 bg-emerald-400/[0.04] p-3">
              <div className="flex items-center gap-2">
                <span className="text-xs font-semibold text-emerald-200">Video Blueprint {review.blueprint_status === "reviewed" ? "· đã review" : "· chưa lưu"}</span>
                <div className="flex-1" />
                <button className="btn btn-soft btn-sm" onClick={generateBlueprint} disabled={generating}>
                  {generating ? <IconLoader2 size={14} className="animate-spin" /> : <IconMovie size={14} />} {generating ? "Gemini đang đọc…" : "Tạo bằng Gemini"}
                </button>
                <button className="btn btn-primary btn-sm" onClick={saveBlueprint}><IconDeviceFloppy size={14} /> Lưu Blueprint</button>
              </div>
              <p className="mt-2 text-[11px] leading-relaxed text-slate-400">Dán nguyên JSON AI trả về. Hệ thống kiểm tra schema và giữ liên kết về video nguồn trước khi cho phép chưng cất Format DNA.</p>
              <textarea value={blueprintText} onChange={(e) => setBlueprintText(e.target.value)} placeholder='{"hook_0_2s": …}' className="input mt-3 h-48 w-full resize-y font-mono text-[10px] leading-relaxed" />
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}

function Evidence({ title, text }: { title: any; text: string }) {
  return (
    <div className="rounded-lg border border-white/[0.07] bg-ink-800/40 p-3">
      <div className="text-[11px] font-semibold text-slate-300">{title}</div>
      <p className="mt-1 max-h-32 overflow-auto whitespace-pre-wrap text-xs leading-relaxed text-slate-400">{text}</p>
    </div>
  );
}
