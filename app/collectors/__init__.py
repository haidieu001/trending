# -*- coding: utf-8 -*-
"""Collectors — thu thập dữ liệu trend từ các nền tảng.

base       — giao diện adapter chung + chuẩn hóa video
chrome_cdp — quản lý 1 Chrome RIÊNG của app + tiện ích CDP (websocket thuần)
tiktok     — adapter TikTok (chặn /api/post/item_list lấy view từng video)
youtube    — adapter YouTube (Data API v3, giai đoạn 2)
"""
