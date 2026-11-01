// Settings — khóa truy cập, API KICH BAN, tham số thu thập.
import { useEffect, useState } from "react";
import { IconSettings, IconDeviceFloppy, IconInfoCircle } from "@tabler/icons-react";
import { api } from "../api";
import { useStore } from "../store";

export default function Settings() {
  const { toast } = useStore();
  const [s, setS] = useState<any>({});

  useEffect(() => {
    api.getSettings().then((d) => setS(d.settings || {}));
  }, []);

  async function save() {
    const payload: any = {
      access_token: s.access_token || "",
      kichban_api_base: s.kichban_api_base || "",
      collect_scroll_batches: +s.collect_scroll_batches || 4,
      collect_delay_ms: +s.collect_delay_ms || 1600,
      gemini_api_key: s.gemini_api_key || "",
      gemini_model: s.gemini_model || "gemini-3.5-flash",
    };
    // Chỉ gửi youtube_api_key nếu user thực sự nhập mới (không gửi giá trị masked)
    if (s.youtube_api_key && s.youtube_api_key !== "••••••••")
      payload.youtube_api_key = s.youtube_api_key;
    await api.saveSettings(payload);
    toast("Đã lưu cài đặt", "ok");
  }

  const set = (k: string) => (e: any) => setS({ ...s, [k]: e.target.value });

  return (
    <div className="mx-auto max-w-2xl space-y-5">
      <div className="card p-5">
        <div className="mb-4 flex items-center gap-2">
          <IconSettings size={18} className="text-brand-300" />
          <h2 className="text-sm font-semibold text-white">Cài đặt</h2>
        </div>
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="label">Khóa truy cập từ xa (trống = không khóa)</label>
            <input value={s.access_token || ""} onChange={set("access_token")} placeholder="chuỗi bí mật" className="input" />
          </div>
          <div>
            <label className="label">API KICH BAN (Veo 3 Auto)</label>
            <input value={s.kichban_api_base || ""} onChange={set("kichban_api_base")} placeholder="http://127.0.0.1:5000" className="input" />
          </div>
          <div>
            <label className="label">Gemini API key</label>
            <input type="password" value={s.gemini_api_key || ""} onChange={set("gemini_api_key")} placeholder="Nhập khóa từ Google AI Studio" className="input" autoComplete="off" />
          </div>
          <div>
            <label className="label">Model Gemini Vision</label>
            <input value={s.gemini_model || "gemini-3.5-flash"} onChange={set("gemini_model")} placeholder="gemini-3.5-flash" className="input" />
          </div>
          <div>
            <label className="label">Số lần cuộn mỗi kênh</label>
            <input type="number" min={1} max={15} value={s.collect_scroll_batches ?? 4} onChange={set("collect_scroll_batches")} className="input" />
          </div>
          <div>
            <label className="label">Nghỉ giữa mỗi lần cuộn (ms)</label>
            <input type="number" min={500} max={5000} step={100} value={s.collect_delay_ms ?? 1600} onChange={set("collect_delay_ms")} className="input" />
          </div>
          <div className="sm:col-span-2">
            <label className="label">YouTube API Key (cho YT Research)</label>
            <input type="password" value={s.youtube_api_key || ""} onChange={set("youtube_api_key")} placeholder="AIzaSy... — lấy từ Google Cloud Console" className="input" autoComplete="off" />
            <p className="mt-1 text-[11px] text-slate-500">Dùng cho tab YT Research. Lấy key tại <a href="https://console.cloud.google.com/apis/credentials" target="_blank" className="text-cyan-500 hover:underline">Google Cloud Console</a> → YouTube Data API v3.</p>
          </div>
        </div>
        <button className="btn btn-primary mt-4" onClick={save}>
          <IconDeviceFloppy size={16} /> Lưu cài đặt
        </button>
      </div>

      <div className="card p-5">
        <div className="mb-2 flex items-center gap-2">
          <IconInfoCircle size={16} className="text-cyan-400" />
          <h3 className="text-sm font-semibold text-white">Truy cập từ xa</h3>
        </div>
        <p className="text-xs leading-relaxed text-slate-400">
          Backend nghe ở <code className="rounded bg-ink-700 px-1.5 py-0.5 font-mono">0.0.0.0:8760</code>. Trong mạng LAN, máy
          khác vào <code className="rounded bg-ink-700 px-1.5 py-0.5 font-mono">http://IP-máy-này:8760</code>. Mở ra Internet:
          dùng Cloudflare Tunnel/ngrok trỏ vào cổng 8760 và <b className="text-slate-300">bắt buộc</b> đặt khóa truy cập ở trên.
        </p>
      </div>

      <div className="card p-5">
        <h3 className="mb-2 text-sm font-semibold text-white">Về phương pháp</h3>
        <p className="text-xs leading-relaxed text-slate-400">
          Outlier Score tính theo <b className="text-slate-300">trung vị</b> (chuẩn hơn trung bình — không bị 1 hit cũ kéo
          lệch), tách baseline theo định dạng, chuẩn hóa tuổi cho video mới, và chỉ coi format là tín hiệu khi lặp ≥2 kênh.
          Đây là bản đã sửa các lỗi thống kê của phương pháp gốc — công cụ nâng tỷ lệ trúng, không phải máy dự đoán tuyệt đối.
        </p>
      </div>
    </div>
  );
}
