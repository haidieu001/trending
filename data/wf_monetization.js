export const meta = {
  name: 'monetization-research',
  description: 'Research each platform monetization method: 2026 rates, VN eligibility, AI policy, action plan',
  phases: [{ title: 'Research', detail: 'one agent per monetization method' }],
}

const METHODS = [{"id": "tiktok_creator_rewards", "name": "TikTok Creator Rewards Program", "platform": "TikTok", "content_type": "video", "category": "ad_share"}, {"id": "tiktok_shop_affiliate", "name": "TikTok Shop Affiliate (hoa h\u1ed3ng)", "platform": "TikTok", "content_type": "video", "category": "affiliate"}, {"id": "tiktok_live_gift", "name": "TikTok LIVE (qu\u00e0 t\u1eb7ng)", "platform": "TikTok", "content_type": "video", "category": "gift"}, {"id": "youtube_shorts_ads", "name": "YouTube Partner Program \u2014 Shorts", "platform": "YouTube", "content_type": "video", "category": "ad_share"}, {"id": "youtube_long_ads", "name": "YouTube Partner Program \u2014 video d\u00e0i", "platform": "YouTube", "content_type": "video", "category": "ad_share"}, {"id": "youtube_shopping", "name": "YouTube Shopping affiliate", "platform": "YouTube", "content_type": "video", "category": "affiliate"}, {"id": "facebook_reels_bonus", "name": "Facebook Content Monetization (Reels)", "platform": "Facebook", "content_type": "video", "category": "ad_share"}, {"id": "instagram_reels", "name": "Instagram Reels / bonus", "platform": "Instagram", "content_type": "video", "category": "ad_share"}, {"id": "brand_deals", "name": "Brand deal / video t\u00e0i tr\u1ee3", "platform": "\u0110a n\u1ec1n t\u1ea3ng", "content_type": "video", "category": "service"}, {"id": "video_service", "name": "L\u00e0m video thu\u00ea (d\u1ecbch v\u1ee5 s\u1ea3n xu\u1ea5t)", "platform": "B2B", "content_type": "video", "category": "service"}, {"id": "channel_flip", "name": "B\u00e1n k\u00eanh (channel flipping)", "platform": "\u0110a n\u1ec1n t\u1ea3ng", "content_type": "video", "category": "flip"}, {"id": "shopee_affiliate", "name": "Shopee Affiliate (VN)", "platform": "Shopee", "content_type": "video", "category": "affiliate"}, {"id": "stock_media", "name": "B\u00e1n \u1ea3nh/video stock (Adobe Stock, Shutterstock)", "platform": "Stock", "content_type": "image", "category": "asset_sale"}, {"id": "print_on_demand", "name": "Print-on-demand (Redbubble, Merch, Etsy)", "platform": "POD", "content_type": "image", "category": "asset_sale"}, {"id": "blog_adsense", "name": "Blog + Google AdSense", "platform": "Web", "content_type": "article", "category": "ad_share"}, {"id": "digital_products", "name": "B\u00e1n s\u1ea3n ph\u1ea9m s\u1ed1 (prompt pack, template, kh\u00f3a h\u1ecdc)", "platform": "Gumroad/Web", "content_type": "mixed", "category": "direct_sale"}]

const SCHEMA = {
  type: 'object',
  properties: {
    how_it_works: { type: 'string', description: 'Co che hoat dong, 2-3 cau, tieng Viet' },
    requirements: { type: 'array', maxItems: 6, items: { type: 'string' }, description: 'Dieu kien tham gia (nguong follower/view, tuoi, tai khoan...), tieng Viet' },
    vn_eligible: { type: 'string', enum: ['yes','no','partial','unknown'], description: 'Nguoi o Viet Nam co dung duoc khong' },
    vn_note: { type: 'string', description: 'Giai thich cu the ve VN: co chan khong, lach kieu gi, rui ro' },
    payout: { type: 'string', description: 'Cach nhan tien ve VN (bank, Payoneer, PayPal...), nguong rut toi thieu' },
    rate_note: { type: 'string', description: 'Ty le/RPM/hoa hong THUC TE 2026, ghi ro con so' },
    income_low: { type: 'integer', description: 'USD/thang thuc te muc thap cho nguoi moi lam nghiem tuc' },
    income_high: { type: 'integer', description: 'USD/thang thuc te muc cao (khong phai top 0.1%)' },
    effort: { type: 'integer', description: '1=rat nhe .. 5=rat nang' },
    time_to_first: { type: 'string', description: 'Bao lau toi dong tien dau tien' },
    ai_friendly: { type: 'integer', description: '0-100: chinh sach nen tang voi noi dung AI/hang loat. 0=cam thang, 100=hoan toan OK' },
    risk: { type: 'string', description: 'Rui ro chinh (chinh sach, bao hoa, khoa tai khoan...)' },
    action_plan: { type: 'array', maxItems: 6, items: { type: 'string' }, description: 'Cac buoc thuc hien cu the cho user nay, tieng Viet' },
    sources: { type: 'array', maxItems: 4, items: { type: 'string' }, description: 'URL nguon' }
  },
  required: ['how_it_works','requirements','vn_eligible','vn_note','payout','rate_note','income_low','income_high','effort','time_to_first','ai_friendly','risk','action_plan','sources'],
  additionalProperties: false
}

const USER_CTX = 'NGUOI DUNG: dang o Viet Nam. Co san day chuyen san xuat VIDEO AI HANG LOAT (tu dong hoa Google Veo3 + AI viet kich ban), lam kenh FACELESS (khong len hinh), 37 ngach noi dung, nham ca thi truong Viet Nam va My. Da ban hang qua video drama TikTok Shop. Co AI viet bai va tao anh. KHONG muon len hinh.'

function buildPrompt(m) {
  return 'Today is July 2026. Research this monetization method with CURRENT, VERIFIED facts. Use web search + fetch official pages (platform help/policy pages, payout docs). Do NOT answer from memory - rates and eligibility change often.\n\n'
    + 'METHOD: ' + m.name + ' (platform: ' + m.platform + ', content type: ' + m.content_type + ', model: ' + m.category + ')\n\n'
    + USER_CTX + '\n\n'
    + 'CRITICAL THINGS TO VERIFY:\n'
    + '1. VIETNAM ELIGIBILITY - many creator programs block Vietnam entirely. Check the official supported-country list. This is the single most important fact. If VN is blocked, say vn_eligible="no" and explain any legitimate workaround (or state there is none).\n'
    + '2. AI CONTENT POLICY - the user mass-produces AI video. Check the platform current stance on AI/mass-produced/templated content (e.g. YouTube inauthentic-content policy since Jul 2025, stock sites banning AI, TikTok AI disclosure rules). Score ai_friendly 0-100 honestly.\n'
    + '3. REAL 2026 RATES - actual RPM/commission numbers from creator reports, not marketing claims.\n'
    + '4. REALISTIC INCOME - what a serious operator actually makes per month, NOT top-0.1% outliers. Be conservative and honest.\n'
    + '5. ACTION PLAN - concrete steps tailored to THIS user (AI faceless video pipeline, in Vietnam). If the method does not fit them, say so plainly in the plan.\n\n'
    + 'Write all text fields in VIETNAMESE. Return only the structured object.'
}

phase('Research')
const results = await parallel(METHODS.map((m) => () =>
  agent(buildPrompt(m), { label: 'money:' + m.id, phase: 'Research', schema: SCHEMA })
    .then((r) => ({ ...m, ...r }))
    .catch(() => null)
))
const ok = results.filter(Boolean)
log('Researched ' + ok.length + '/' + METHODS.length + ' methods')
return { results: ok }
