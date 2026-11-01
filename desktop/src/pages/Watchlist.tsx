// Watchlist — quản lý kênh theo dõi (thêm lẻ / nhập hàng loạt / bật-tắt / xóa).
import { useEffect, useState } from "react";
import { IconPlus, IconUpload, IconTrash, IconExternalLink } from "@tabler/icons-react";
import { api, openExternal } from "../api";
import { useStore } from "../store";
import { relTime } from "../lib";
import { Empty, Modal } from "../components/ui";

export default function Watchlist() {
  const { market, toast, refreshSummary } = useStore();
  const [rows, setRows] = useState<any[]>([]);
  const [addOpen, setAddOpen] = useState(false);
  const [impOpen, setImpOpen] = useState(false);

  const [h, setH] = useState("");
  const [m, setM] = useState("VN");
  const [ni, setNi] = useState("");

  const [impText, setImpText] = useState("");
  const [impM, setImpM] = useState("VN");
  const [impNi, setImpNi] = useState("");

  async function load() {
    const d = await api.channels(market);
    setRows(d.channels || []);
  }
  useEffect(() => {
    load();
  }, [market]);

  async function add() {
    if (!h.trim()) return toast("Nhập handle", "err");
    await api.addChannel({ handle: h.trim(), market: m, niche: ni });
    setAddOpen(false);
    setH("");
    setNi("");
    load();
    refreshSummary();
    toast("Đã thêm kênh", "ok");
  }
  async function imp() {
    const r = await api.importChannels({ text: impText, market: impM, niche: impNi });
    setImpOpen(false);
    setImpText("");
    load();
    refreshSummary();
    toast(`Đã nhập ${r.added} kênh`, "ok");
  }
  async function del(id: string) {
    if (!confirm("Xóa kênh này?")) return;
    await api.delChannel(id);
    load();
    refreshSummary();
  }
  async function toggle(id: string, active: boolean) {
    await api.toggleChannel(id, active);
    load();
  }

  return (
    <div className="space-y-5">
      <div className="card flex items-center gap-3 p-4">
        <h2 className="text-sm font-semibold text-white">Kênh theo dõi</h2>
        <div className="flex-1" />
        <button className="btn btn-soft btn-sm" onClick={() => setImpOpen(true)}>
          <IconUpload size={15} /> Nhập hàng loạt
        </button>
        <button className="btn btn-primary btn-sm" onClick={() => setAddOpen(true)}>
          <IconPlus size={15} /> Thêm kênh
        </button>
      </div>

      <div className="card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-white/[0.06] text-left text-[11px] uppercase tracking-wide text-slate-500">
                <th className="px-4 py-3">Handle</th>
                <th className="px-4 py-3">Tên</th>
                <th className="px-4 py-3">TT</th>
                <th className="px-4 py-3">Ngách</th>
                <th className="px-4 py-3">Thu gần nhất</th>
                <th className="px-4 py-3">Bật</th>
                <th className="px-4 py-3"></th>
              </tr>
            </thead>
            <tbody>
              {rows.map((c) => (
                <tr key={c.id} className="border-b border-white/[0.04] hover:bg-white/[0.02]">
                  <td className="px-4 py-3">
                    <button onClick={() => openExternal(c.url)} className="font-mono text-cyan-400 hover:underline">
                      {c.handle} <IconExternalLink size={11} className="inline opacity-50" />
                    </button>
                  </td>
                  <td className="px-4 py-3 text-slate-300">{c.display_name || "—"}</td>
                  <td className="px-4 py-3">
                    <span className="chip">{c.market || "—"}</span>
                  </td>
                  <td className="px-4 py-3 text-slate-400">{c.niche || "—"}</td>
                  <td className="px-4 py-3 text-xs text-slate-500">{relTime(c.last_collect)}</td>
                  <td className="px-4 py-3">
                    <input
                      type="checkbox"
                      checked={!!c.active}
                      onChange={(e) => toggle(c.id, e.target.checked)}
                      className="h-4 w-4 accent-brand-500"
                    />
                  </td>
                  <td className="px-4 py-3">
                    <button className="btn btn-ghost btn-sm" onClick={() => del(c.id)}>
                      <IconTrash size={13} />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {!rows.length && (
          <Empty>
            Watchlist trống. Bấm <b className="text-brand-300">Thêm kênh</b> để bắt đầu.
          </Empty>
        )}
      </div>

      <Modal open={addOpen} onClose={() => setAddOpen(false)} title="Thêm kênh">
        <div className="space-y-3">
          <div>
            <label className="label">Handle TikTok (vd @60giay.com)</label>
            <input value={h} onChange={(e) => setH(e.target.value)} placeholder="@handle" className="input" />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="label">Thị trường</label>
              <select value={m} onChange={(e) => setM(e.target.value)} className="input">
                <option value="VN">VN</option>
                <option value="US">US</option>
              </select>
            </div>
            <div>
              <label className="label">Ngách</label>
              <input value={ni} onChange={(e) => setNi(e.target.value)} placeholder="news, health…" className="input" />
            </div>
          </div>
          <div className="flex gap-2 pt-1">
            <button className="btn btn-primary" onClick={add}>
              Thêm
            </button>
            <button className="btn btn-ghost" onClick={() => setAddOpen(false)}>
              Hủy
            </button>
          </div>
        </div>
      </Modal>

      <Modal open={impOpen} onClose={() => setImpOpen(false)} title="Nhập hàng loạt" wide>
        <div className="space-y-3">
          <p className="text-xs text-slate-500">
            Mỗi dòng: <code className="rounded bg-ink-700 px-1.5 py-0.5 font-mono">handle, thị_trường, ngách</code> (bỏ trống
            để dùng mặc định)
          </p>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="label">Thị trường mặc định</label>
              <select value={impM} onChange={(e) => setImpM(e.target.value)} className="input">
                <option value="VN">VN</option>
                <option value="US">US</option>
              </select>
            </div>
            <div>
              <label className="label">Ngách mặc định</label>
              <input value={impNi} onChange={(e) => setImpNi(e.target.value)} className="input" />
            </div>
          </div>
          <textarea
            value={impText}
            onChange={(e) => setImpText(e.target.value)}
            rows={8}
            placeholder={"@60giay.com, VN, news\n@theanh28entertainment, VN, news\n@mrbeast, US, challenge"}
            className="input font-mono text-xs"
          />
          <div className="flex gap-2">
            <button className="btn btn-primary" onClick={imp}>
              Nhập
            </button>
            <button className="btn btn-ghost" onClick={() => setImpOpen(false)}>
              Hủy
            </button>
          </div>
        </div>
      </Modal>
    </div>
  );
}
