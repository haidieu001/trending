// API client — gọi backend Flask. Trong Electron lấy base qua preload; ngoài trình duyệt
// (dev thuần) mặc định 127.0.0.1:8760.
declare global {
  interface Window {
    trendRadar?: {
      apiBase: () => Promise<string>;
      openExternal: (url: string) => Promise<void>;
      isDesktop: boolean;
    };
  }
}

let _base = "http://127.0.0.1:8760";

export async function initApiBase() {
  try {
    if (window.trendRadar?.apiBase) _base = await window.trendRadar.apiBase();
  } catch {
    /* dùng mặc định */
  }
  return _base;
}

export function openExternal(url: string) {
  if (window.trendRadar?.openExternal) window.trendRadar.openExternal(url);
  else window.open(url, "_blank");
}

async function req(path: string, opts: RequestInit = {}) {
  const r = await fetch(_base + path, {
    headers: { "Content-Type": "application/json" },
    ...opts,
  });
  const data = await r.json().catch(() => ({}));
  if (!r.ok && data?.ok === undefined) throw new Error(data?.error || `HTTP ${r.status}`);
  return data;
}

export const api = {
  summary: () => req("/api/summary"),
  channels: (market = "") => req(`/api/channels${market ? "?market=" + market : ""}`),
  addChannel: (b: any) => req("/api/channels", { method: "POST", body: JSON.stringify(b) }),
  importChannels: (b: any) => req("/api/channels/import", { method: "POST", body: JSON.stringify(b) }),
  delChannel: (id: string) => req(`/api/channels/${encodeURIComponent(id)}`, { method: "DELETE" }),
  toggleChannel: (id: string, active: boolean) =>
    req(`/api/channels/${encodeURIComponent(id)}/toggle`, { method: "POST", body: JSON.stringify({ active }) }),

  collect: (b: any) => req("/api/collect", { method: "POST", body: JSON.stringify(b) }),
  collectStatus: () => req("/api/collect/status"),

  outliers: (p: { market?: string; min_score?: number; limit?: number }) => {
    const q = new URLSearchParams();
    if (p.market) q.set("market", p.market);
    if (p.min_score != null) q.set("min_score", String(p.min_score));
    q.set("limit", String(p.limit ?? 200));
    return req("/api/outliers?" + q.toString());
  },
  formats: () => req("/api/formats"),
  nichesOverview: (market = "") => req(`/api/niches/overview${market ? "?market=" + market : ""}`),
  formatDistill: (p: { market?: string; ai_only?: boolean; min_ai_share?: number } = {}) => {
    const q = new URLSearchParams();
    if (p.market) q.set("market", p.market);
    if (p.ai_only) q.set("ai_only", "1");
    if (p.min_ai_share) q.set("min_ai_share", String(p.min_ai_share));
    const s = q.toString();
    return req("/api/formats/distill" + (s ? "?" + s : ""));
  },
  rebuildFormatPatterns: (market = "") => req("/api/formats/rebuild-patterns", {
    method: "POST", body: JSON.stringify({ market }),
  }),
  nicheDetail: (id: string) => req(`/api/niche/${encodeURIComponent(id)}`),

  mediaCandidates: (p: { market?: string; limit?: number; include_extreme?: boolean } = {}) => {
    const q = new URLSearchParams();
    if (p.market) q.set("market", p.market);
    q.set("limit", String(p.limit ?? 80));
    if (p.include_extreme) q.set("include_extreme", "1");
    return req("/api/media/candidates?" + q.toString());
  },
  mediaDetail: (id: string) => req(`/api/media/${encodeURIComponent(id)}`),
  mediaAnalyze: (id: string, transcribe = false, gemini_video = false) =>
    req(`/api/media/${encodeURIComponent(id)}/analyze`, {
      method: "POST", body: JSON.stringify({ transcribe, gemini_video }),
    }),
  mediaPrompt: (id: string) => req(`/api/media/${encodeURIComponent(id)}/prompt`),
  mediaBlueprint: (id: string, data: string) => req(`/api/media/${encodeURIComponent(id)}/blueprint`, { method: "POST", body: JSON.stringify({ data }) }),
  mediaGenerateBlueprint: (id: string) => req(`/api/media/${encodeURIComponent(id)}/blueprint/generate`, { method: "POST", body: "{}" }),
  mediaAssetUrl: (id: string, asset: string) =>
    `${_base}/api/media/${encodeURIComponent(id)}/asset/${encodeURIComponent(asset)}`,

  ideas: (status = "") => req(`/api/ideas${status ? "?status=" + status : ""}`),
  addIdea: (b: any) => req("/api/ideas", { method: "POST", body: JSON.stringify(b) }),
  ideaStatus: (id: number, status: string) =>
    req(`/api/ideas/${id}/status`, { method: "POST", body: JSON.stringify({ status }) }),

  kichbanNiches: () => req("/api/kichban/niches"),
  kichbanPreview: (idea_id: number, extra = "") =>
    req("/api/kichban/preview", { method: "POST", body: JSON.stringify({ idea_id, extra }) }),
  kichbanSend: (idea_id: number, niche_id: string, extra = "") =>
    req("/api/kichban/send", { method: "POST", body: JSON.stringify({ idea_id, niche_id, extra }) }),

  aiPrompt: (b: any) => req("/api/ai/format-prompt", { method: "POST", body: JSON.stringify(b) }),
  aiIngest: (b: any) => req("/api/ai/ingest", { method: "POST", body: JSON.stringify(b) }),
  aiDistill: (b: any) => req("/api/ai/distill", { method: "POST", body: JSON.stringify(b) }),

  aiTrend: (market = "VN") => req(`/api/ai-trend?market=${market}`),
  sellingOutliers: (market = "VN") => req(`/api/selling-outliers?market=${market}`),
  sellerCategories: (market = "VN") => req(`/api/seller-categories?market=${market}`),
  sellerSummary: () => req("/api/sellers/summary"),

  monetization: (p: { content_type?: string; vn_only?: boolean } = {}) => {
    const q = new URLSearchParams();
    if (p.content_type) q.set("content_type", p.content_type);
    if (p.vn_only) q.set("vn_only", "1");
    return req("/api/monetization" + (q.toString() ? "?" + q.toString() : ""));
  },
  monetMethod: (id: string) => req(`/api/monetization/${id}`),
  monetStatus: (id: string, status: string) =>
    req(`/api/monetization/${id}/status`, { method: "POST", body: JSON.stringify({ status }) }),
  productSeeds: () => req("/api/products/seeds"),
  discoverSellers: (b: any) => req("/api/sellers/discover", { method: "POST", body: JSON.stringify(b) }),
  sellersStatus: () => req("/api/sellers/status"),

  exportReport: (b: any) => req("/api/export", { method: "POST", body: JSON.stringify(b) }),
  getSettings: () => req("/api/settings"),
  saveSettings: (b: any) => req("/api/settings", { method: "POST", body: JSON.stringify(b) }),
};

export function downloadUrl(path: string) {
  return `${_base}/api/export/download?path=${encodeURIComponent(path)}`;
}
