# -*- coding: utf-8 -*-
"""Trend Radar — nghiên cứu & phát hiện format viral sớm cho TikTok/YouTube.

Gói con:
  config      — hằng số & đường dẫn
  db          — SQLite: kênh, video, snapshot view (time series)
  scoring     — outlier score theo trung vị (THUẦN, có test)
  collectors  — thu thập dữ liệu (TikTok qua Chrome CDP; base adapter)
  formats     — gom cụm format bằng AI (tách format/topic, sinh ý tưởng)
  integrations— nối sang KICH BAN (sinh kịch bản) & xuất báo cáo
  server      — Flask dashboard + API (local + từ xa)
"""
__version__ = "0.1.0"
