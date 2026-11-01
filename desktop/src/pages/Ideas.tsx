// Ideas — hàng đợi ý tưởng, gửi sang KICH BAN (Veo 3 Auto) hoặc loại.
import { useEffect, useState } from "react";
import { IconBulb, IconSend, IconX, IconArrowRight } from "@tabler/icons-react";
import { api } from "../api";
import { useStore } from "../store";
import { Empty, Modal } from "../components/ui";

const STATUS_LABEL: Record<string, string> = {
  new: "Mới",
  sent_kichban: "✔ đã gửi",
  rejected: "đã loại",
  queued: "chờ",
  done: "xong",
};

export default function Ideas() {
  const { toast, refreshSummary } = useStore();
  const [status, setStatus] = useState("");
  const [rows, setRows] = useState<any[]>([]);

  // modal gửi KICH BAN
  const [sendId, setSendId] = useState<number | null>(null);
  const [niches, setNiches] = useState<any[]>([]);
  const [nicheId, setNicheId] = useState("");
  const [preview, setPreview] = useState("");
  const [sending, setSending] = useState(false);

  async function load() {
    const d = await api.ideas(status);
    setRows(d.ideas || []);
  }
  useEffect(() => {
    load();
  }, [status]);

  async function openSend(id: number) {
    setSendId(id);
    setNicheId("");
    const [n, p] = await Promise.all([api.kichbanNiches(), api.kichbanPreview(id)]);
    setNiches(n.niches || []);
    if (n.niches?.[0]) setNicheId(n.niches[0].id);
    setPreview(p.prompt || "");
  }

  async function doSend() {
    if (sendId == null) return;
    setSending(true);
    try {
      const r = await api.kichbanSend(sendId, nicheId);
      if (r.ok) {
        toast("Đã gửi sang KICH BAN ✔", "ok");
        setSendId(null);
        load();
      } else toast(r.error || "Gửi thất bại", "err");
    } catch (e: any) {
      toast(e.message, "err");
    }
    setSending(false);
  }

  async function reject(id: number) {
    await api.ideaStatus(id, "rejected");
    load();
    refreshSummary();
  }

  return (
    <div className="space-y-5">
      <div className="card flex items-center gap-3 p-4">
        <IconBulb size={18} className="text-brand-300" />
        <h2 className="text-sm font-semibold text-white">Hàng đợi ý tưởng</h2>
        <div className="flex-1" />
        <select value={status} onChange={(e) => setStatus(e.target.value)} className="input w-48">
          <option value="">Tất cả</option>
          <option value="new">Mới</option>
          <option value="sent_kichban">Đã gửi KICH BAN</option>
          <option value="rejected">Đã loại</option>
        </select>
      </div>

      <div className="card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-white/[0.06] text-left text-[11px] uppercase tracking-wide text-slate-500">
                <th className="px-4 py-3">#</th>
                <th className="px-4 py-3">Format</th>
                <th className="px-4 py-3">Hook</th>
                <th className="px-4 py-3">2 giây đầu</th>
                <th className="px-4 py-3">Ý tưởng</th>
                <th className="px-4 py-3">Rank</th>
                <th className="px-4 py-3">Trạng thái</th>
                <th className="px-4 py-3"></th>
              </tr>
            </thead>
            <tbody>
              {rows.map((it) => (
                <tr key={it.id} className="border-b border-white/[0.04] hover:bg-white/[0.02]">
                  <td className="px-4 py-3 font-mono text-slate-500">{it.id}</td>
                  <td className="px-4 py-3">
                    <span className="chip">{it.format_label || "—"}</span>
                  </td>
                  <td className="px-4 py-3 font-medium text-slate-200">{it.hook}</td>
                  <td className="max-w-[180px] px-4 py-3 text-xs text-slate-400">{it.first_2s}</td>
                  <td className="max-w-[220px] px-4 py-3 text-xs text-slate-500">{it.idea}</td>
                  <td className="px-4 py-3 font-mono text-slate-400">{it.ai_rank || ""}</td>
                  <td className="px-4 py-3 text-xs text-slate-400">{STATUS_LABEL[it.status] || it.status}</td>
                  <td className="px-4 py-3">
                    <div className="flex items-center gap-1.5">
                      <button className="btn btn-soft btn-sm" onClick={() => openSend(it.id)}>
                        <IconArrowRight size={13} /> KICH BAN
                      </button>
                      <button className="btn btn-ghost btn-sm" onClick={() => reject(it.id)}>
                        <IconX size={13} />
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {!rows.length && (
          <Empty>
            Chưa có ý tưởng. Chạy <b className="text-slate-300">Phân tích AI</b> hoặc bấm "+ ý tưởng" ở Outlier Feed.
          </Empty>
        )}
      </div>

      <Modal open={sendId != null} onClose={() => setSendId(null)} title="Gửi ý tưởng sang KICH BAN" wide>
        <div className="space-y-4">
          <div>
            <label className="label">Chọn niche của KICH BAN (Veo 3 Auto)</label>
            <select value={nicheId} onChange={(e) => setNicheId(e.target.value)} className="input">
              {niches.length ? (
                niches.map((n) => (
                  <option key={n.id} value={n.id}>
                    {n.name}
                    {n.lang ? ` (${n.lang})` : ""}
                  </option>
                ))
              ) : (
                <option value="">(không đọc được niches — mở Veo 3 Auto?)</option>
              )}
            </select>
          </div>
          <div>
            <label className="label">Prompt sẽ gửi (xem trước)</label>
            <textarea value={preview} onChange={(e) => setPreview(e.target.value)} rows={7} className="input font-mono text-xs" />
          </div>
          <div className="flex items-center gap-2">
            <button className="btn btn-primary" onClick={doSend} disabled={sending}>
              <IconSend size={15} /> Gửi sinh kịch bản
            </button>
            <button className="btn btn-ghost" onClick={() => setSendId(null)}>
              Hủy
            </button>
          </div>
          <p className="text-xs text-slate-500">
            Cần Veo 3 Auto (KICH BAN) đang chạy. Nếu chưa, chỉ cần copy prompt trên để tự dùng.
          </p>
        </div>
      </Modal>
    </div>
  );
}
