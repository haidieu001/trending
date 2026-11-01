// YT Research — Tìm kênh YouTube theo lĩnh vực + cross-check TikTok reuse.
// Page độc lập, gọi API /api/ytresearch/* từ backend plugin yt_research.
import { useEffect, useState, useCallback } from "react";
import {
  IconSearch, IconBrandYoutube, IconBrandTiktok, IconBolt, IconTrash,
  IconRefresh, IconExternalLink, IconInfoCircle, IconLoader2, IconX,
  IconUsers, IconEye, IconVideo, IconChartBar,
  IconSparkles, IconSend, IconMessageChatbot, IconChevronDown, IconChevronUp,
} from "@tabler/icons-react";
import { useStore } from "../store";
import { fmtViews } from "../lib";
import { StatCard, Empty, Modal, Spinner, Meter } from "../components/ui";
import { openExternal } from "../api";
import { useRef } from "react";

/* ─── API helpers (tự chứa, không sửa api.ts chính) ─── */
const BASE = "http://127.0.0.1:8760";
async function ytReq(path: string, opts: RequestInit = {}) {
  const r = await fetch(BASE + path, { headers: { "Content-Type": "application/json" }, ...opts });
  return r.json().catch(() => ({}));
}
const ytApi = {
  search: (q: string, niche: string, max: number, maxSubs = 0, minSubs = 0, minVideos = 0) =>
    ytReq(`/api/ytresearch/search?q=${encodeURIComponent(q)}&niche=${encodeURIComponent(niche)}&max=${max}&max_subs=${maxSubs}&min_subs=${minSubs}&min_videos=${minVideos}`),
  channels: () => ytReq("/api/ytresearch/channels"),
  addChannel: (url: string, niche: string) =>
    ytReq("/api/ytresearch/channels", { method: "POST", body: JSON.stringify({ url, channel_id: url, niche }) }),
  deleteChannel: (id: string) =>
    ytReq(`/api/ytresearch/channel/${encodeURIComponent(id)}`, { method: "DELETE" }),
  channelDetail: (id: string) => ytReq(`/api/ytresearch/channel/${encodeURIComponent(id)}`),
  crosscheck: (id: string) =>
    ytReq(`/api/ytresearch/crosscheck/${encodeURIComponent(id)}`, { method: "POST", body: "{}" }),
  crosscheckBatch: () =>
    ytReq("/api/ytresearch/crosscheck/batch", { method: "POST", body: "{}" }),
  crosscheckStatus: () => ytReq("/api/ytresearch/crosscheck/status"),
  batchDelete: (ids: string[]) =>
    ytReq("/api/ytresearch/channels/batch-delete", { method: "POST", body: JSON.stringify({ channel_ids: ids }) }),
  // Gemini chat
  chat: (messages: any[]) =>
    ytReq("/api/ytresearch/chat", { method: "POST", body: JSON.stringify({ messages }) }),
  analyzeChannels: (urls: string[]) =>
    ytReq("/api/ytresearch/analyze-channels", { method: "POST", body: JSON.stringify({ urls }) }),
};

/* ─── Types ─── */
type YTChannel = {
  id: string; title: string; handle: string; description: string;
  thumbnail_url: string; subscriber_count: number; view_count: number;
  video_count: number; avg_views: number; niche: string; search_query: string;
  tiktok_checked: number; tiktok_accounts: number; tiktok_reuse_score: number;
  tiktok_check_at: number; added_at: number;
};
type YTStats = {
  channels: number; videos: number; checked: number; with_reuse: number; total_tiktok_accounts: number;
};
type CrosscheckResult = {
  tiktok_handle: string; tiktok_nickname: string; tiktok_video_id: string;
  tiktok_desc: string; tiktok_views: number; confidence: number;
  search_query: string; query_type: string;
};
type ChatMsg = { role: "user" | "model"; text: string; keywords?: string[] };

/* ─── Reuse level badges ─── */
function reuseLevel(score: number) {
  if (score >= 5) return { label: "Cao", cls: "text-emerald-300 bg-emerald-500/12 ring-emerald-500/25", icon: "🟢" };
  if (score >= 2) return { label: "TB", cls: "text-amber-300 bg-amber-500/12 ring-amber-500/25", icon: "🟡" };
  if (score >= 0.5) return { label: "Thấp", cls: "text-orange-300 bg-orange-500/12 ring-orange-500/25", icon: "🟠" };
  if (score > 0) return { label: "Rất thấp", cls: "text-slate-400 bg-slate-500/10 ring-slate-500/20", icon: "⚪" };
  return { label: "—", cls: "text-slate-500 bg-slate-500/8 ring-slate-500/15", icon: "" };
}

/* ─── Format Gemini reply (basic markdown → HTML) ─── */
function formatGeminiReply(text: string): string {
  // Strip keyword code blocks
  let s = text.replace(/```keywords[\s\S]*?```/g, "").replace(/```json[\s\S]*?```/g, "").trim();
  // Escape HTML
  s = s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  // Headers: ### → bold colored
  s = s.replace(/^#{1,4}\s+(.+)$/gm, '<div class="mt-2 mb-1 font-semibold text-cyan-300">$1</div>');
  // Bold: **text**
  s = s.replace(/\*\*(.+?)\*\*/g, '<strong class="text-white">$1</strong>');
  // Italic: *text*
  s = s.replace(/(?<!\*)\*([^*]+)\*(?!\*)/g, '<em>$1</em>');
  // Inline code: `text`
  s = s.replace(/`([^`]+)`/g, '<code class="rounded bg-ink-700 px-1 py-0.5 text-[12px] text-brand-300">$1</code>');
  return s;
}

export default function YTResearch() {
  const toast = useStore((s) => s.toast);
  const [channels, setChannels] = useState<YTChannel[]>([]);
  const [stats, setStats] = useState<YTStats>({ channels: 0, videos: 0, checked: 0, with_reuse: 0, total_tiktok_accounts: 0 });
  const [query, setQuery] = useState("");
  const [niche, setNiche] = useState("");
  const [maxCh, setMaxCh] = useState(20);
  const [maxSubs, setMaxSubs] = useState(500000);
  const [minSubs, setMinSubs] = useState(1000); // Mặc định >= 1K sub
  const [minVideos, setMinVideos] = useState(50); // Mặc định >= 50 videos
  const [searching, setSearching] = useState(false);
  const [checking, setChecking] = useState<string | null>(null);
  const [selected, setSelected] = useState<Set<string>>(new Set());

  // Cross-check batch state
  const [batchRunning, setBatchRunning] = useState(false);
  const [batchState, setBatchState] = useState({ done: 0, total: 0, current: "", log: [] as string[] });

  // Detail modal
  const [detailOpen, setDetailOpen] = useState(false);
  const [detailChannel, setDetailChannel] = useState<YTChannel | null>(null);
  const [detailVideos, setDetailVideos] = useState<any[]>([]);
  const [detailCrosscheck, setDetailCrosscheck] = useState<CrosscheckResult[]>([]);
  const [detailAccounts, setDetailAccounts] = useState<string[]>([]);

  // Add channel modal
  const [addOpen, setAddOpen] = useState(false);
  const [addUrl, setAddUrl] = useState("");
  const [addNiche, setAddNiche] = useState("");

  // Gemini chat
  const [chatOpen, setChatOpen] = useState(false);
  const [chatMsgs, setChatMsgs] = useState<ChatMsg[]>([]);
  const [chatInput, setChatInput] = useState("");
  const [chatLoading, setChatLoading] = useState(false);
  const chatEndRef = useRef<HTMLDivElement>(null);

  const loadChannels = useCallback(async () => {
    try {
      const d = await ytApi.channels();
      if (d.channels) setChannels(d.channels);
      if (d.stats) setStats(d.stats);
    } catch {}
  }, []);

  useEffect(() => {
    loadChannels();
    // Check if batch crosscheck is running
    ytApi.crosscheckStatus().then((d: any) => {
      if (d.state?.running) startPollBatch();
    });
  }, []);

  // ─── Search ───
  const doSearch = async () => {
    if (!query.trim()) return toast("Nhập từ khóa lĩnh vực", "err");
    setSearching(true);
    try {
      const d = await ytApi.search(query.trim(), niche.trim(), maxCh, maxSubs, minSubs, minVideos);
      if (d.ok) {
        const filteredMsg = d.filtered ? ` (loại ${d.filtered} kênh)` : "";
        toast(`Tìm thấy ${(d.channels || []).length} kênh${filteredMsg}`, "ok");
        loadChannels();
      } else {
        toast(d.error || "Lỗi tìm kiếm", "err");
      }
    } catch (e: any) {
      toast(e.message || "Lỗi kết nối", "err");
    }
    setSearching(false);
  };

  // ─── Single crosscheck ───
  const crosscheckOne = async (id: string) => {
    setChecking(id);
    try {
      const d = await ytApi.crosscheck(id);
      if (d.ok) {
        toast(`✅ ${d.accounts} TK TikTok, ${d.matches} match, score=${d.reuse_score}`, "ok");
        loadChannels();
      } else {
        toast(d.error || "Lỗi cross-check", "err");
      }
    } catch (e: any) {
      toast(e.message, "err");
    }
    setChecking(null);
  };

  // ─── Batch crosscheck ───
  const crosscheckAll = async () => {
    const d = await ytApi.crosscheckBatch();
    if (!d.ok) return toast(d.error || "Lỗi", "err");
    toast(`Bắt đầu cross-check ${d.total} kênh…`, "ok");
    startPollBatch();
  };
  let pollRef: any = null;
  const startPollBatch = () => {
    setBatchRunning(true);
    if (pollRef) clearInterval(pollRef);
    pollRef = setInterval(async () => {
      const d = await ytApi.crosscheckStatus();
      const s = d.state;
      if (s) setBatchState({ done: s.done, total: s.total, current: s.current || "", log: s.log || [] });
      if (!s?.running) {
        clearInterval(pollRef); pollRef = null;
        setBatchRunning(false);
        toast("Cross-check hoàn tất", "ok");
        loadChannels();
      }
    }, 1500);
  };

  // ─── Detail modal ───
  const openDetail = async (ch: YTChannel) => {
    setDetailChannel(ch);
    setDetailOpen(true);
    try {
      const d = await ytApi.channelDetail(ch.id);
      if (d.ok) {
        setDetailChannel(d.channel);
        setDetailVideos(d.videos || []);
        setDetailCrosscheck(d.crosscheck || []);
        setDetailAccounts(d.tiktok_accounts || []);
      }
    } catch {}
  };

  // ─── Add channel ───
  const doAdd = async () => {
    if (!addUrl.trim()) return toast("Nhập URL hoặc Channel ID", "err");
    const d = await ytApi.addChannel(addUrl.trim(), addNiche.trim());
    if (d.ok) {
      toast(`Đã thêm kênh ${d.channel?.title || ""}`, "ok");
      setAddOpen(false); setAddUrl("");
      loadChannels();
    } else {
      toast(d.error || "Lỗi", "err");
    }
  };

  // ─── Delete ───
  const deleteCh = async (id: string) => {
    await ytApi.deleteChannel(id);
    setSelected((prev) => { const s = new Set(prev); s.delete(id); return s; });
    loadChannels();
  };

  const batchDelete = async () => {
    if (selected.size === 0) return;
    await ytApi.batchDelete([...selected]);
    toast(`Đã xóa ${selected.size} kênh`, "ok");
    setSelected(new Set());
    loadChannels();
  };

  const toggleSelect = (id: string) => {
    setSelected((prev) => {
      const s = new Set(prev);
      if (s.has(id)) s.delete(id); else s.add(id);
      return s;
    });
  };

  const toggleSelectAll = () => {
    if (selected.size === channels.length) setSelected(new Set());
    else setSelected(new Set(channels.map((c) => c.id)));
  };

  // ─── Gemini chat ───
  const sendChat = async () => {
    const text = chatInput.trim();
    if (!text || chatLoading) return;
    const userMsg: ChatMsg = { role: "user", text };
    const newMsgs = [...chatMsgs, userMsg];
    setChatMsgs(newMsgs);
    setChatInput("");
    setChatLoading(true);
    setTimeout(() => chatEndRef.current?.scrollIntoView({ behavior: "smooth" }), 50);
    try {
      const apiMsgs = newMsgs.map(m => ({ role: m.role, text: m.text }));
      const d = await ytApi.chat(apiMsgs);
      if (d.ok) {
        setChatMsgs([...newMsgs, { role: "model", text: d.reply, keywords: d.keywords || [] }]);
      } else {
        setChatMsgs([...newMsgs, { role: "model", text: `❌ ${d.error || "Lỗi"}` }]);
      }
    } catch (e: any) {
      setChatMsgs([...newMsgs, { role: "model", text: `❌ ${e.message}` }]);
    }
    setChatLoading(false);
    setTimeout(() => chatEndRef.current?.scrollIntoView({ behavior: "smooth" }), 100);
  };

  const useKeyword = (kw: string) => {
    setQuery(kw);
    toast(`Đã điền keyword: ${kw}`, "ok");
  };

  const searchKeyword = async (kw: string) => {
    setQuery(kw);
    setSearching(true);
    try {
      const d = await ytApi.search(kw, niche.trim(), maxCh, maxSubs, minSubs, minVideos);
      if (d.ok) {
        toast(`Tìm thấy ${(d.channels || []).length} kênh cho "${kw}"`, "ok");
        loadChannels();
      } else {
        toast(d.error || "Lỗi", "err");
      }
    } catch (e: any) { toast(e.message, "err"); }
    setSearching(false);
  };

  return (
    <div className="space-y-5">
      {/* Stats */}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-5">
        <StatCard label="Kênh YouTube" value={stats.channels} icon={<IconBrandYoutube size={20} />} accent="bg-red-500/15 text-red-400" />
        <StatCard label="Đã cross-check" value={stats.checked} icon={<IconChartBar size={20} />} accent="bg-brand-500/15 text-brand-300" />
        <StatCard label="Có TikTok reuse" value={stats.with_reuse} icon={<IconBrandTiktok size={20} />} accent="bg-cyan-500/15 text-cyan-300" />
        <StatCard label="TK TikTok phát hiện" value={stats.total_tiktok_accounts} icon={<IconUsers size={20} />} accent="bg-emerald-500/15 text-emerald-300" />
      </div>

      {/* Search panel */}
      <div className="card relative overflow-hidden p-5">
        <div className="pointer-events-none absolute left-0 right-0 top-0 h-0.5 bg-gradient-to-r from-red-500 via-brand-500 to-cyan-500" />
        <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold text-white">
          <IconSearch size={16} /> Tìm kênh YouTube theo lĩnh vực
        </h3>
        <div className="flex flex-wrap items-end gap-3">
          <div className="flex flex-col gap-1">
            <label className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">Từ khóa / Lĩnh vực</label>
            <input className="input w-72" placeholder="VD: cooking recipes, pet care..." value={query}
              onChange={(e) => setQuery(e.target.value)} onKeyDown={(e) => e.key === "Enter" && doSearch()} />
          </div>
          <div className="flex flex-col gap-1">
            <label className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">Ngách (tag)</label>
            <input className="input w-36" placeholder="food, pets..." value={niche} onChange={(e) => setNiche(e.target.value)} />
          </div>
          <div className="flex flex-col gap-1">
            <label className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">Số kênh</label>
            <select className="input w-20" value={maxCh} onChange={(e) => setMaxCh(+e.target.value)}>
              <option value={10}>10</option>
              <option value={20}>20</option>
              <option value={30}>30</option>
              <option value={50}>50</option>
            </select>
          </div>
          <div className="flex flex-col gap-1">
            <label className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">Subscriber tối đa</label>
            <select className="input w-32" value={maxSubs} onChange={(e) => setMaxSubs(+e.target.value)}>
              <option value={0}>Không giới hạn</option>
              <option value={10000}>&lt; 10K (rất nhỏ)</option>
              <option value={50000}>&lt; 50K (nhỏ)</option>
              <option value={100000}>&lt; 100K (mới nổi)</option>
              <option value={500000}>&lt; 500K (trung bình)</option>
              <option value={1000000}>&lt; 1M</option>
              <option value={5000000}>&lt; 5M</option>
            </select>
          </div>
          <div className="flex flex-col gap-1">
            <label className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">Sub tối thiểu</label>
            <select className="input w-28" value={minSubs} onChange={(e) => setMinSubs(+e.target.value)}>
              <option value={0}>Không lọc</option>
              <option value={500}>&ge; 500</option>
              <option value={1000}>&ge; 1K</option>
              <option value={5000}>&ge; 5K</option>
              <option value={10000}>&ge; 10K</option>
              <option value={50000}>&ge; 50K</option>
            </select>
          </div>
          <div className="flex flex-col gap-1">
            <label className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">Video tối thiểu</label>
            <select className="input w-28" value={minVideos} onChange={(e) => setMinVideos(+e.target.value)}>
              <option value={0}>Không lọc</option>
              <option value={10}>&ge; 10</option>
              <option value={30}>&ge; 30</option>
              <option value={50}>&ge; 50</option>
              <option value={100}>&ge; 100</option>
              <option value={300}>&ge; 300</option>
            </select>
          </div>
          <button className="btn btn-primary" disabled={searching} onClick={doSearch}>
            {searching ? <IconLoader2 size={15} className="animate-spin" /> : <IconSearch size={15} />}
            {searching ? "Đang tìm…" : "Tìm kiếm"}
          </button>
          <button className="btn btn-ghost text-xs" onClick={() => setAddOpen(true)}>+ Thêm thủ công</button>
        </div>
      </div>

      {/* Gemini AI Chat */}
      <div className="card overflow-hidden p-0">
        <button className="flex w-full items-center gap-2 px-5 py-3 text-left transition hover:bg-ink-800/40"
          onClick={() => setChatOpen(!chatOpen)}>
          <IconSparkles size={16} className="text-brand-300" />
          <span className="text-sm font-semibold text-white">Gemini AI Assistant</span>
          <span className="text-[11px] text-slate-500">— Nghiên cứu niche, gợi ý keyword, phân tích kênh</span>
          <span className="flex-1" />
          {chatOpen ? <IconChevronUp size={16} className="text-slate-500" /> : <IconChevronDown size={16} className="text-slate-500" />}
        </button>

        {chatOpen && (
          <div className="border-t border-white/[0.06]">
            {/* Quick actions */}
            <div className="flex flex-wrap gap-2 border-b border-white/[0.04] px-4 py-2.5">
              <button className="rounded-full border border-white/10 bg-ink-800/60 px-3 py-1 text-[11px] text-slate-300 transition hover:border-brand-500/30 hover:text-brand-300"
                onClick={() => { setChatInput("Gợi ý 10 niche YouTube tiềm năng để làm TikTok reuse, ít cạnh tranh, nhiều nội dung dài"); }}>
                💡 Gợi ý niche tiềm năng
              </button>
              <button className="rounded-full border border-white/10 bg-ink-800/60 px-3 py-1 text-[11px] text-slate-300 transition hover:border-brand-500/30 hover:text-brand-300"
                onClick={() => { setChatInput("Phân tích các kênh sau và gợi ý keyword tìm kênh tương tự:\n"); }}>
                🔗 Phân tích link kênh
              </button>
              <button className="rounded-full border border-white/10 bg-ink-800/60 px-3 py-1 text-[11px] text-slate-300 transition hover:border-brand-500/30 hover:text-brand-300"
                onClick={() => { setChatInput("Liệt kê 15 từ khóa search YouTube cho niche: "); }}>
                🔎 Gợi ý từ khóa search
              </button>
              <button className="rounded-full border border-white/10 bg-ink-800/60 px-3 py-1 text-[11px] text-slate-300 transition hover:border-brand-500/30 hover:text-brand-300"
                onClick={() => { setChatInput("Niche nào trên YouTube có nhiều nội dung dạng dài, dễ chia nhỏ thành TikTok, và ít bị claim bản quyền?"); }}>
                📊 Niche an toàn cho reuse
              </button>
            </div>

            {/* Messages */}
            <div className="max-h-[600px] min-h-[280px] overflow-y-auto px-4 py-3" id="chatScroll">
              {chatMsgs.length === 0 && (
                <div className="py-8 text-center text-sm text-slate-600">
                  <IconMessageChatbot size={32} className="mx-auto mb-2 opacity-30" />
                  Hỏi Gemini bất cứ điều gì về niche YouTube, keyword, chiến lược content…
                </div>
              )}
              {chatMsgs.map((m, i) => (
                <div key={i} className={`mb-3 flex ${m.role === "user" ? "justify-end" : "justify-start"}`}>
                  <div className={`max-w-[85%] rounded-xl px-4 py-2.5 text-[13px] leading-relaxed ${
                    m.role === "user"
                      ? "bg-brand-500/20 text-brand-100"
                      : "bg-ink-800 text-slate-200 ring-1 ring-white/[0.06]"
                  }`}>
                    {m.role === "model" ? (
                      <div className="whitespace-pre-wrap gemini-reply" dangerouslySetInnerHTML={{
                        __html: formatGeminiReply(m.text)
                      }} />
                    ) : (
                      <div className="whitespace-pre-wrap">{m.text}</div>
                    )}
                    {/* Keyword chips */}
                    {m.keywords && m.keywords.length > 0 && (
                      <div className="mt-3 border-t border-white/[0.06] pt-2">
                        <div className="mb-1.5 text-[10px] font-semibold uppercase text-slate-500">🔍 Keywords — click để search YouTube:</div>
                        <div className="flex flex-wrap gap-1.5">
                          {m.keywords.map((kw, ki) => (
                            <button key={ki} className="group flex items-center gap-1 rounded-full bg-brand-500/12 px-2.5 py-1 text-[11px] font-medium text-brand-300 ring-1 ring-brand-500/20 transition hover:bg-brand-500/25 hover:ring-brand-500/40"
                              onClick={() => searchKeyword(kw)}>
                              <IconSearch size={11} />
                              {kw}
                            </button>
                          ))}
                        </div>
                      </div>
                    )}
                  </div>
                </div>
              ))}
              {chatLoading && (
                <div className="mb-3 flex justify-start">
                  <div className="flex items-center gap-2 rounded-xl bg-ink-800 px-4 py-3 text-sm text-slate-400 ring-1 ring-white/[0.06]">
                    <IconLoader2 size={14} className="animate-spin" /> Gemini đang suy nghĩ…
                  </div>
                </div>
              )}
              <div ref={chatEndRef} />
            </div>

            {/* Input */}
            <div className="flex items-end gap-2 border-t border-white/[0.06] px-4 py-3">
              <textarea className="input min-h-[38px] max-h-32 flex-1 resize-y text-[13px]"
                rows={1} placeholder="Hỏi Gemini: paste link kênh, mô tả lĩnh vực, hoặc hỏi gợi ý niche…"
                value={chatInput}
                onChange={(e) => setChatInput(e.target.value)}
                onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); sendChat(); } }} />
              <button className="btn btn-primary shrink-0" disabled={chatLoading || !chatInput.trim()} onClick={sendChat}>
                <IconSend size={15} /> Gửi
              </button>
            </div>
          </div>
        )}
      </div>

      {/* Batch crosscheck progress */}
      {batchRunning && (
        <div className="card border-brand-500/30 p-4">
          <div className="mb-2 flex items-center justify-between text-xs text-slate-400">
            <span>Cross-check: {batchState.current || "…"}</span>
            <span className="font-mono">{batchState.done}/{batchState.total}</span>
          </div>
          <div className="h-1.5 overflow-hidden rounded-full bg-ink-700">
            <div className="h-full bg-brand-gradient transition-all"
              style={{ width: `${batchState.total ? (100 * batchState.done / batchState.total) : 6}%` }} />
          </div>
        </div>
      )}

      {/* Channels table */}
      <div className="card p-0">
        <div className="flex items-center gap-3 border-b border-white/[0.06] px-4 py-3">
          <h3 className="text-sm font-semibold text-white">📊 Kênh YouTube đã nghiên cứu</h3>
          {selected.size > 0 && (
            <span className="rounded-full bg-rose-500/15 px-2.5 py-0.5 text-[11px] font-semibold text-rose-400">
              {selected.size} đã chọn
            </span>
          )}
          <div className="flex-1" />
          {selected.size > 0 && (
            <button className="btn btn-ghost text-xs text-rose-400 hover:bg-rose-500/10" onClick={batchDelete}>
              <IconTrash size={14} /> Xóa {selected.size} kênh
            </button>
          )}
          <button className="btn btn-ghost text-xs" disabled={batchRunning} onClick={crosscheckAll}>
            <IconBolt size={14} /> Cross-check tất cả
          </button>
          <button className="btn btn-ghost text-xs" onClick={loadChannels}>
            <IconRefresh size={14} /> Làm mới
          </button>
        </div>
        {channels.length === 0 ? (
          <Empty>Chưa có kênh nào. Nhập từ khóa lĩnh vực ở trên để bắt đầu.</Empty>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-[13px]">
              <thead>
                <tr className="border-b border-white/[0.06] bg-ink-800/60">
                  <th className="w-10 px-2 py-2.5">
                    <input type="checkbox" className="accent-brand-500 h-3.5 w-3.5 cursor-pointer"
                      checked={channels.length > 0 && selected.size === channels.length}
                      onChange={toggleSelectAll} />
                  </th>
                  <th className="px-3 py-2.5 text-left text-[10px] font-semibold uppercase tracking-wider text-slate-500" style={{width:40}}></th>
                  <th className="px-3 py-2.5 text-left text-[10px] font-semibold uppercase tracking-wider text-slate-500">Kênh</th>
                  <th className="px-3 py-2.5 text-right text-[10px] font-semibold uppercase tracking-wider text-slate-500">Subscriber</th>
                  <th className="px-3 py-2.5 text-right text-[10px] font-semibold uppercase tracking-wider text-slate-500">Total Views</th>
                  <th className="px-3 py-2.5 text-right text-[10px] font-semibold uppercase tracking-wider text-slate-500">Videos</th>
                  <th className="px-3 py-2.5 text-right text-[10px] font-semibold uppercase tracking-wider text-slate-500">Avg Views</th>
                  <th className="px-3 py-2.5 text-left text-[10px] font-semibold uppercase tracking-wider text-slate-500">TikTok Reuse</th>
                  <th className="px-3 py-2.5 text-right text-[10px] font-semibold uppercase tracking-wider text-slate-500">TK TikTok</th>
                  <th className="px-3 py-2.5 text-right text-[10px] font-semibold uppercase tracking-wider text-slate-500">Score</th>
                  <th className="px-3 py-2.5 text-[10px] font-semibold uppercase tracking-wider text-slate-500" style={{width:100}}></th>
                </tr>
              </thead>
              <tbody>
                {channels.map((ch) => {
                  const level = ch.tiktok_checked ? reuseLevel(ch.tiktok_reuse_score) : null;
                  const isSel = selected.has(ch.id);
                  return (
                    <tr key={ch.id} className={`border-b border-white/[0.04] transition hover:bg-ink-800/40 ${isSel ? "bg-brand-500/5" : ""}`}>
                      <td className="w-10 px-2 py-2.5">
                        <input type="checkbox" className="accent-brand-500 h-3.5 w-3.5 cursor-pointer"
                          checked={isSel} onChange={() => toggleSelect(ch.id)} />
                      </td>
                      <td className="px-3 py-2.5">
                        {ch.thumbnail_url ? (
                          <img src={ch.thumbnail_url} alt="" className="h-8 w-8 rounded-full object-cover ring-1 ring-white/10" />
                        ) : (
                          <div className="grid h-8 w-8 place-items-center rounded-full bg-ink-700 text-sm">📺</div>
                        )}
                      </td>
                      <td className="px-3 py-2.5">
                        <button className="text-left hover:text-cyan-300 transition" onClick={() => openDetail(ch)}>
                          <div className="font-semibold text-white">{ch.title}</div>
                          <div className="text-[11px] text-slate-500">{ch.handle || ch.id}</div>
                        </button>
                        {ch.niche && <span className="ml-1.5 inline-block rounded bg-ink-700 px-1.5 py-0.5 text-[10px] text-slate-400">{ch.niche}</span>}
                      </td>
                      <td className="px-3 py-2.5 text-right font-mono text-slate-300">{fmtViews(ch.subscriber_count)}</td>
                      <td className="px-3 py-2.5 text-right font-mono text-slate-300">{fmtViews(ch.view_count)}</td>
                      <td className="px-3 py-2.5 text-right font-mono text-slate-400">{fmtViews(ch.video_count)}</td>
                      <td className="px-3 py-2.5 text-right font-mono font-semibold text-cyan-400">{fmtViews(ch.avg_views)}</td>
                      <td className="px-3 py-2.5">
                        {ch.tiktok_checked ? (
                          <span className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[11px] font-semibold ring-1 ${level!.cls}`}>
                            {level!.icon} {level!.label}
                          </span>
                        ) : (
                          <span className="rounded-full border border-dashed border-slate-700 px-2.5 py-0.5 text-[11px] text-slate-600">
                            chưa check
                          </span>
                        )}
                      </td>
                      <td className="px-3 py-2.5 text-right">
                        <span className={`font-mono font-bold ${ch.tiktok_accounts > 0 ? "text-emerald-400" : "text-slate-600"}`}>
                          {ch.tiktok_accounts || "—"}
                        </span>
                      </td>
                      <td className="px-3 py-2.5 text-right">
                        <div className="flex items-center justify-end gap-2">
                          <Meter value={ch.tiktok_reuse_score} max={10} className="w-12" />
                          <span className={`w-8 text-right font-mono text-xs font-bold ${
                            ch.tiktok_reuse_score >= 5 ? "text-emerald-400" : ch.tiktok_reuse_score >= 2 ? "text-amber-400" : "text-slate-500"
                          }`}>
                            {ch.tiktok_reuse_score > 0 ? ch.tiktok_reuse_score.toFixed(1) : "—"}
                          </span>
                        </div>
                      </td>
                      <td className="px-3 py-2.5">
                        <div className="flex gap-1.5">
                          <button className="btn btn-ghost p-1.5 text-xs" title="Chi tiết" onClick={() => openDetail(ch)}>
                            <IconInfoCircle size={15} />
                          </button>
                          <button className="btn btn-ghost p-1.5 text-xs" title="Cross-check TikTok"
                            disabled={checking === ch.id} onClick={() => crosscheckOne(ch.id)}>
                            {checking === ch.id ? <IconLoader2 size={15} className="animate-spin" /> : <IconBolt size={15} />}
                          </button>
                          <button className="btn btn-ghost p-1.5 text-xs text-rose-400/60 hover:text-rose-400" title="Xóa"
                            onClick={() => deleteCh(ch.id)}>
                            <IconTrash size={15} />
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Detail Modal */}
      <Modal open={detailOpen} onClose={() => setDetailOpen(false)} title={detailChannel?.title || "Chi tiết kênh"} wide>
        {detailChannel && (
          <div className="space-y-5">
            {/* Stats grid */}
            <div className="grid grid-cols-3 gap-3">
              <div className="rounded-lg border border-white/[0.06] bg-ink-800/60 p-3">
                <div className="text-[10px] uppercase text-slate-500">Subscribers</div>
                <div className="text-lg font-bold text-cyan-400">{fmtViews(detailChannel.subscriber_count)}</div>
              </div>
              <div className="rounded-lg border border-white/[0.06] bg-ink-800/60 p-3">
                <div className="text-[10px] uppercase text-slate-500">Avg Views</div>
                <div className="text-lg font-bold text-white">{fmtViews(detailChannel.avg_views)}</div>
              </div>
              <div className="rounded-lg border border-white/[0.06] bg-ink-800/60 p-3">
                <div className="text-[10px] uppercase text-slate-500">TK TikTok</div>
                <div className={`text-lg font-bold ${detailChannel.tiktok_accounts > 0 ? "text-emerald-400" : "text-slate-500"}`}>
                  {detailChannel.tiktok_accounts || 0}
                </div>
              </div>
            </div>

            {/* Top videos */}
            {detailVideos.length > 0 && (
              <>
                <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-500">📹 Top Videos</h4>
                <div className="max-h-48 overflow-auto rounded border border-white/[0.06]">
                  <table className="w-full text-[12px]">
                    <thead><tr className="bg-ink-800/60">
                      <th className="px-3 py-2 text-left text-[10px] text-slate-500">Tiêu đề</th>
                      <th className="px-3 py-2 text-right text-[10px] text-slate-500">Views</th>
                      <th className="px-3 py-2 text-right text-[10px] text-slate-500">Likes</th>
                    </tr></thead>
                    <tbody>
                      {detailVideos.slice(0, 15).map((v: any) => (
                        <tr key={v.id} className="border-t border-white/[0.04]">
                          <td className="max-w-[240px] truncate px-3 py-1.5">
                            <button className="text-left text-cyan-300/80 hover:text-cyan-300" onClick={() => openExternal(`https://youtube.com/watch?v=${v.id}`)}>
                              {v.title}
                            </button>
                          </td>
                          <td className="px-3 py-1.5 text-right font-mono">{fmtViews(v.view_count)}</td>
                          <td className="px-3 py-1.5 text-right font-mono text-slate-500">{fmtViews(v.like_count)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </>
            )}

            {/* TikTok accounts */}
            {detailAccounts.length > 0 && (
              <>
                <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                  👥 TikTok Accounts đã tái sử dụng ({detailAccounts.length})
                </h4>
                <div className="flex flex-wrap gap-1.5">
                  {detailAccounts.map((a) => (
                    <button key={a} className="rounded bg-ink-700 px-2 py-0.5 text-xs text-cyan-300 hover:bg-ink-600 transition"
                      onClick={() => openExternal(`https://tiktok.com/@${a}`)}>
                      @{a}
                    </button>
                  ))}
                </div>
              </>
            )}

            {/* Crosscheck matches */}
            {detailCrosscheck.length > 0 && (
              <>
                <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                  🔗 Cross-check kết quả ({detailCrosscheck.length})
                </h4>
                <div className="max-h-48 overflow-auto rounded border border-white/[0.06]">
                  <table className="w-full text-[12px]">
                    <thead><tr className="bg-ink-800/60">
                      <th className="px-3 py-2 text-left text-[10px] text-slate-500">TikTok Account</th>
                      <th className="px-3 py-2 text-left text-[10px] text-slate-500">Query</th>
                      <th className="px-3 py-2 text-left text-[10px] text-slate-500">Loại</th>
                      <th className="px-3 py-2 text-right text-[10px] text-slate-500">Views</th>
                      <th className="px-3 py-2 text-right text-[10px] text-slate-500">Confidence</th>
                    </tr></thead>
                    <tbody>
                      {detailCrosscheck.slice(0, 50).map((r, i) => (
                        <tr key={i} className="border-t border-white/[0.04]">
                          <td className="px-3 py-1.5">
                            <button className="text-cyan-300/80 hover:text-cyan-300" onClick={() => openExternal(`https://tiktok.com/@${r.tiktok_handle}`)}>
                              @{r.tiktok_handle}
                            </button>
                          </td>
                          <td className="max-w-[160px] truncate px-3 py-1.5 text-slate-400">{r.search_query}</td>
                          <td className="px-3 py-1.5"><span className="rounded bg-ink-700 px-1.5 py-0.5 text-[10px]">{r.query_type}</span></td>
                          <td className="px-3 py-1.5 text-right font-mono">{fmtViews(r.tiktok_views)}</td>
                          <td className="px-3 py-1.5 text-right">
                            <span className={`font-mono font-semibold ${r.confidence >= 0.7 ? "text-emerald-400" : r.confidence >= 0.5 ? "text-amber-400" : "text-slate-500"}`}>
                              {(r.confidence * 100).toFixed(0)}%
                            </span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </>
            )}

            {detailChannel.tiktok_checked && detailCrosscheck.length === 0 && (
              <div className="rounded-lg border border-white/[0.06] bg-ink-800/40 p-4 text-center text-sm text-slate-500">
                Không phát hiện dấu hiệu tái sử dụng trên TikTok.
              </div>
            )}
          </div>
        )}
      </Modal>

      {/* Add Channel Modal */}
      <Modal open={addOpen} onClose={() => setAddOpen(false)} title="Thêm kênh YouTube thủ công">
        <div className="space-y-3">
          <div className="flex flex-col gap-1">
            <label className="text-xs text-slate-400">YouTube URL hoặc Channel ID</label>
            <input className="input" placeholder="https://youtube.com/@channelname hoặc UCxxxxxxx"
              value={addUrl} onChange={(e) => setAddUrl(e.target.value)} />
          </div>
          <div className="flex flex-col gap-1">
            <label className="text-xs text-slate-400">Ngách (tag)</label>
            <input className="input" placeholder="food, tech..." value={addNiche} onChange={(e) => setAddNiche(e.target.value)} />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button className="btn btn-ghost" onClick={() => setAddOpen(false)}>Hủy</button>
            <button className="btn btn-primary" onClick={doAdd}>Thêm kênh</button>
          </div>
        </div>
      </Modal>
    </div>
  );
}
