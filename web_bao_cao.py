"""Trang web động xem báo cáo nhân viên 24/7.

DỮ LIỆU:
    Đọc trực tiếp tab `SERVICE LIST` của Google Sheet nguồn bằng Service
    Account, dựng lại báo cáo 1 trang cho 4 ngôn ngữ (Việt – Anh – Trung – Hàn).
    Có bộ nhớ đệm ngắn (mặc định 60 giây) để giảm số lần gọi API.

ĐƯỜNG DẪN:
    /bao-cao                 -> trang nhập mã
    /bao-cao/<mã>?lang=vi    -> báo cáo 1 trang
    /api/bao-cao/<mã>?lang=en-> dữ liệu JSON
    /nhac/<tên>.mp3          -> phát nhạc nền chủ đề (tắt mặc định, bật bằng BAT_NHAC_NEN=1)
    /health                  -> do bot Render xử lý

CHẠY RIÊNG:
    python web_bao_cao.py --port 8080
    Mở http://127.0.0.1:8080/bao-cao/806

GẮN VÀO BOT RENDER:
    Từ `telegram_ca_bot.HealthHandler.do_GET`, gọi `web_bao_cao.xu_ly(...)`.
"""

from __future__ import annotations

import csv
import html
import io
import json
import os
import re
import secrets
import time
import traceback
from datetime import date, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, unquote, urlencode

import du_lieu_anh
import du_lieu_len_ca
import tuong_tac
from bao_cao_nhan_vien_806 import (
    CSKH_URL, LANG, doc_dong, dung_trang_mot,
)

CACHE_TTL = int(os.getenv("BAO_CAO_CACHE_SECONDS", "60"))
_CACHE: dict[str, tuple[float, tuple[int, list[str]]]] = {}

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
NHAC_DIR = os.path.join(BASE_DIR, "nhac_nen")
NHAC_PLAYLIST = [f"{i:02d}.mp3" for i in range(1, 20)]
# Tắt nhạc nền tự động mặc định để tiết kiệm 5 GB băng thông/tháng của Render.
# Bật lại khi cần: đặt biến môi trường BAT_NHAC_NEN=1 trên Render.
BAT_NHAC_NEN = os.getenv("BAT_NHAC_NEN", "0").strip().lower() in (
    "1", "true", "yes", "on")

NGON_NGU = {
    "vi": "🇻🇳 Tiếng Việt",
    "en": "🇬🇧 English",
    "zh": "🇨🇳 中文",
    "ko": "🇰🇷 한국어",
}

TG_HOP_LE = ("24h", "36h", "48h", "tuan", "thang")

WEB_T = {
    "vi": {
        "nav_home": "🏠 Trang chủ", "nav_avail": "🟢 Available",
        "nav_khong_con": "👶 Lên ca không con",
        "nav_photos": "📸 Có ảnh", "nav_search": "🔎 Tra cứu mã",
        "nav_cham_diem": "📊 Chấm điểm quy trình",
        "nav_kenh": "📡 Phân tích kênh Telegram",
        "nav_meta": "💳 Thanh toán Meta",
        "nav_meta_video": "📹 Meta video",
        "nav_meta_bai_viet": "📝 Meta bài viết",
        "nav_meta_trang": "📈 Meta trang",
        "nav_meta_quang_cao": "📣 Meta quảng cáo",
        "nav_tin_nhan": "💬 Tin nhắn Telegram",
        "nav_100_nhom": "🧰 100 nhóm công cụ",
        "refresh": "↻ Làm mới",
        "foot": "🔒 Liên kết riêng tư — vui lòng không chia sẻ công khai.",
        "cskh": "💬 Liên hệ CSKH",
        "empty_filter": "Không có nhân viên phù hợp bộ lọc.",
        "chip_tip": "Bấm để lọc", "reset_tip": "Bỏ mọi bộ lọc",
        "view_report": "📄 Xem báo cáo →",
        "no_profile": "⚠️ Chưa có hồ sơ dịch vụ",
        "stale_warn": "⚠️ Quá 24 giờ chưa cập nhật",
        "hist_empty": "Chưa có lịch sử lên ca",
        "no_shift": "⚪ Chưa lên ca",
        "loc_all": "📍 Tất cả địa điểm",
        "loc_tip": "Bấm để lọc theo địa điểm",
        "loc_all_tip": "Bỏ lọc địa điểm",
        "search_ph": "🔎 Tìm mã, địa điểm, trạng thái...",
        "f_all": "Tất cả", "p_all": "Tất cả ảnh",
        "p1": "📷 Có ảnh", "p0": "👤 Chưa ảnh",
        "stat_total": "Tổng", "stat_avail": "🟢 Available",
        "stat_not": "🔴 Not Available", "stat_rest1": "🟡 Rest 1h",
        "stat_rest3": "🟠 Rest 3h", "stat_off": "⚫ Off duty",
        "stat_men": "🟣 Menstruation", "stat_none": "⚪ Chưa lên ca",
        "stat_photo": "📷 Có ảnh", "stat_stale": "⚠️ Quá 24h",
        "home_title": "Trang chủ — Báo cáo nhân viên",
        "home_h1": "🏠 Trang chủ — Báo cáo nhân viên",
        "home_desc": "Tổng hợp mã số, địa điểm, trạng thái và lịch sử lên ca. Bấm vào thẻ để xem báo cáo chi tiết.",
        "note_staff": "Hiển thị <b id=\"count\">{n}</b> / {total} nhân viên.",
        "photos_title": "Có ảnh — Báo cáo nhân viên",
        "photos_h1": "📸 Trang chủ có ảnh — Báo cáo nhân viên",
        "photos_desc": 'Nhân viên có ảnh Telegram. Bấm vào ảnh để xem lớn, bấm mã hoặc "Xem báo cáo" để xem hồ sơ.',
        "photos_empty": "Chưa có nhân viên nào có ảnh Telegram.",
        "note_photos": "Hiển thị <b id=\"count\">{n}</b> / {total} nhân viên có ảnh.",
        "photo_tip": "Bấm để xem ảnh lớn",
        "avail_title": "Available theo ngày",
        "avail_h1": "🟢 Available theo ngày",
        "avail_desc": "Chỉ hiển thị nhân viên có lần cập nhật cuối trong ngày/khoảng là Available. Mặc định ngày mới nhất.",
        "avail_one_day": "📅 Một ngày:",
        "avail_from": "📆 Từ ngày:", "avail_to": "đến:",
        "btn_range": "Lọc khoảng", "btn_latest": "📅 Ngày mới nhất",
        "btn_csv": "⬇️ Xuất CSV",
        "stat_date": "📅 Ngày", "stat_period": "Thời gian",
        "note_avail": 'Hiển thị <b id="count">{n}</b> / {total} nhân viên Available {mo_ta}.',
        "avail_mo_ta_day": "ngày {nhan}",
        "avail_mo_ta_range": "trong khoảng {nhan}",
        "avail_empty": "Khoảng thời gian này chưa có ai Available.",
        "tg_all": "♾️ Tất cả thời gian", "tg_24h": "⏱️ Trong 24 giờ",
        "tg_36h": "⏱️ Trong 36 giờ", "tg_48h": "⏱️ Trong 48 giờ",
        "tg_tuan": "📅 Tuần này", "tg_thang": "🗓️ Tháng này",
        "avail_tg_nhan_24h": "24 giờ qua",
        "avail_tg_nhan_36h": "36 giờ qua",
        "avail_tg_nhan_48h": "48 giờ qua",
        "avail_tg_nhan_tuan": "tuần này",
        "avail_tg_nhan_thang": "tháng này",
        "avail_tg_mo_ta_24h": "trong vòng 24 giờ qua",
        "avail_tg_mo_ta_36h": "trong vòng 36 giờ qua",
        "avail_tg_mo_ta_48h": "trong vòng 48 giờ qua",
        "avail_tg_mo_ta_tuan": "trong tuần này",
        "avail_tg_mo_ta_thang": "trong tháng này",
        "search_title": "Báo cáo nhân viên 24/7",
        "search_h1": "Báo cáo nhân viên 24/7",
        "search_desc": "Nhập mã nhân viên để xem hồ sơ, dịch vụ và tổng hợp. Hỗ trợ 4 ngôn ngữ.",
        "search_h2": "🔎 Tra cứu mã nhân viên",
        "search_input_ph": "Ví dụ: 806",
        "search_btn": "Xem báo cáo",
        "search_note": "Dữ liệu đọc trực tiếp từ Google Sheet và tự làm mới mỗi 5 phút.",
        "nav_change_code": "↩ Đổi mã", "nav_share": "🔗 Chia sẻ",
        "nav_tg": "📨 Gửi Telegram", "nav_print": "🖨️ In",
        "tg_open_post": "📨 Mở bài gốc trên Telegram",
        "tg_all_photos": "📸 Xem tất cả {n} ảnh",
        "tg_gallery_h2": "📸 Tất cả ảnh ({n})",
        "tg_gallery_note": "Bấm vào ảnh để xem lớn ngay trên web. Trong khung xem lớn có nút mở bài gốc trên Telegram.",
        "lightbox_close": "✖ Đóng", "share_copied": "✅ Đã sao chép",
        "share_prompt": "Sao chép liên kết:",
        "photo_alt": "Ảnh {code}", "back_search": "↩ Quay lại trang tra cứu",
        "stat_avail_title": "📊 Thống kê ngày Available",
        "stat_avail_desc": "Biểu đồ cột và bảng số ngày Available theo tháng, từ lúc bắt đầu làm đến hiện tại.",
        "stat_start": "📅 Ngày bắt đầu",
        "stat_total_days": "🟢 Tổng ngày Available",
        "stat_rate": "📈 Tỷ lệ",
        "stat_best_month": "🏆 Tháng nhiều nhất",
        "chart_rule": "Quy tắc tính: một ngày được tính là Available khi lần cập nhật cuối trong ngày đó có trạng thái Available.",
        "th_no": "STT", "th_month": "Tháng",
        "th_days": "Số ngày Available", "th_elapsed": "Tổng ngày đã qua",
        "th_rate": "Tỷ lệ", "th_level": "Mức độ",
        "day_unit": "ngày",
        "lvl_great": "Rất chăm", "lvl_steady": "Ổn định",
        "lvl_mid": "Cần đều hơn", "lvl_low": "Còn ít",
        "no_history": "Chưa có lịch sử lên ca để vẽ biểu đồ ngày Available.",
        "nav_saved": "📚 Bộ sưu tập",
        "prev_staff": "Nhân viên trước", "next_staff": "Nhân viên tiếp theo",
        "prev_tip": "Nhân viên trước", "next_tip": "Nhân viên tiếp theo",
        "back_page": "◀ Quay lại", "forward_page": "Tiếp theo ▶",
        "luu_trang": "🔖 Lưu trang", "da_luu_trang": "✅ Đã lưu trang",
        "collection": "📚 Bộ sưu tập",
        "saved_pages_h2": "📄 Trang đã lưu",
        "saved_reports_h2": "📌 Báo cáo lưu xem sau",
        "saved_pages_empty": "Chưa lưu trang nào. Bấm 🔖 Lưu trang ở thanh trên cùng.",
        "save_later": "🔖 Lưu lại xem sau",
        "saved_ok": "✅ Đã lưu xem sau",
        "saved_link_fmt": "🔖 Đã lưu ({n})",
        "saved_title": "Bộ sưu tập",
        "saved_desc": "Trang và báo cáo bạn đã lưu để quay lại thật nhanh.",
        "saved_empty": "Chưa có báo cáo nào được lưu. Hãy bấm 🔖 Lưu lại xem sau trong trang báo cáo.",
        "react_title": "💬 Cảm xúc của mọi người",
        "react_desc": "Bấm vào cảm xúc để thả; mọi người đều thấy số lượt.",
        "react_like": "Thích", "react_love": "Yêu thích",
        "react_care": "Thương", "react_haha": "Haha",
        "react_wow": "Wow",
        "react_total_label": "Mọi người đã thả",
        "react_save_label": "Đã lưu",
        "react_none": "Chưa có ai thả cảm xúc. Hãy là người đầu tiên!",
        "react_my": "Bạn đã chọn",
        "react_err": "Không gửi được, vui lòng thử lại.",
    },
    "en": {
        "nav_home": "🏠 Home", "nav_avail": "🟢 Available",
        "nav_khong_con": "👶 Available, no kids",
        "nav_photos": "📸 Photos", "nav_search": "🔎 Search code",
        "nav_cham_diem": "📊 Process scoring",
        "nav_kenh": "📡 Telegram channel analysis",
        "nav_meta": "💳 Meta payments",
        "nav_meta_video": "📹 Meta videos",
        "nav_meta_bai_viet": "📝 Meta posts",
        "nav_meta_trang": "📈 Meta page",
        "nav_meta_quang_cao": "📣 Meta ads",
        "nav_tin_nhan": "💬 Telegram messages",
        "nav_100_nhom": "🧰 100 tool groups",
        "refresh": "↻ Refresh",
        "foot": "🔒 Private link — please do not share publicly.",
        "cskh": "💬 Contact support",
        "empty_filter": "No staff match the filter.",
        "chip_tip": "Click to filter", "reset_tip": "Clear all filters",
        "view_report": "📄 View report →",
        "no_profile": "⚠️ No service profile yet",
        "stale_warn": "⚠️ No update for over 24 hours",
        "hist_empty": "No shift history yet",
        "no_shift": "⚪ No shift yet",
        "loc_all": "📍 All locations",
        "loc_tip": "Click to filter by location",
        "loc_all_tip": "Clear location filter",
        "search_ph": "🔎 Search code, location, status...",
        "f_all": "All", "p_all": "All photos",
        "p1": "📷 With photo", "p0": "👤 No photo",
        "stat_total": "Total", "stat_avail": "🟢 Available",
        "stat_not": "🔴 Not Available", "stat_rest1": "🟡 Rest 1h",
        "stat_rest3": "🟠 Rest 3h", "stat_off": "⚫ Off duty",
        "stat_men": "🟣 Menstruation", "stat_none": "⚪ No shift yet",
        "stat_photo": "📷 With photo", "stat_stale": "⚠️ Over 24h",
        "home_title": "Home — Staff reports",
        "home_h1": "🏠 Home — Staff reports",
        "home_desc": "Summary of codes, locations, statuses and shift history. Click a card to view the full report.",
        "note_staff": 'Showing <b id="count">{n}</b> / {total} staff.',
        "photos_title": "Photos — Staff reports",
        "photos_h1": "📸 Photo gallery — Staff reports",
        "photos_desc": 'Staff with Telegram photos. Tap a photo to enlarge, tap the code or "View report" to open the profile.',
        "photos_empty": "No staff with Telegram photos yet.",
        "note_photos": 'Showing <b id="count">{n}</b> / {total} staff with photos.',
        "photo_tip": "Click to enlarge",
        "avail_title": "Available by date",
        "avail_h1": "🟢 Available by date",
        "avail_desc": "Shows staff whose latest update in the selected day/range is Available. Defaults to the most recent day.",
        "avail_one_day": "📅 Single day:",
        "avail_from": "📆 From:", "avail_to": "to:",
        "btn_range": "Filter range", "btn_latest": "📅 Latest day",
        "btn_csv": "⬇️ Export CSV",
        "stat_date": "📅 Date", "stat_period": "Period",
        "note_avail": 'Showing <b id="count">{n}</b> / {total} Available staff {mo_ta}.',
        "avail_mo_ta_day": "on {nhan}",
        "avail_mo_ta_range": "from {nhan}",
        "avail_empty": "No one is Available in this period.",
        "tg_all": "♾️ All time", "tg_24h": "⏱️ Last 24 hours",
        "tg_36h": "⏱️ Last 36 hours", "tg_48h": "⏱️ Last 48 hours",
        "tg_tuan": "📅 This week", "tg_thang": "🗓️ This month",
        "avail_tg_nhan_24h": "last 24 hours",
        "avail_tg_nhan_36h": "last 36 hours",
        "avail_tg_nhan_48h": "last 48 hours",
        "avail_tg_nhan_tuan": "this week",
        "avail_tg_nhan_thang": "this month",
        "avail_tg_mo_ta_24h": "in the last 24 hours",
        "avail_tg_mo_ta_36h": "in the last 36 hours",
        "avail_tg_mo_ta_48h": "in the last 48 hours",
        "avail_tg_mo_ta_tuan": "this week",
        "avail_tg_mo_ta_thang": "this month",
        "search_title": "Staff reports 24/7",
        "search_h1": "Staff reports 24/7",
        "search_desc": "Enter a staff code to view profile, services and summary. Supports 4 languages.",
        "search_h2": "🔎 Search staff code",
        "search_input_ph": "e.g. 806",
        "search_btn": "View report",
        "search_note": "Data is read directly from Google Sheets and refreshes every 5 minutes.",
        "nav_change_code": "↩ Change code", "nav_share": "🔗 Share",
        "nav_tg": "📨 Send Telegram", "nav_print": "🖨️ Print",
        "tg_open_post": "📨 Open original post on Telegram",
        "tg_all_photos": "📸 View all {n} photos",
        "tg_gallery_h2": "📸 All photos ({n})",
        "tg_gallery_note": "Tap a photo to enlarge on the web. The fullscreen viewer has a button to open the original Telegram post.",
        "lightbox_close": "✖ Close", "share_copied": "✅ Copied",
        "share_prompt": "Copy link:",
        "photo_alt": "Photo {code}", "back_search": "↩ Back to search",
        "stat_avail_title": "📊 Available days statistics",
        "stat_avail_desc": "Bar chart and table of Available days by month, from the start date to now.",
        "stat_start": "📅 Start date",
        "stat_total_days": "🟢 Total Available days",
        "stat_rate": "📈 Rate",
        "stat_best_month": "🏆 Best month",
        "chart_rule": "Rule: a day counts as Available when the last update of that day is Available.",
        "th_no": "No.", "th_month": "Month",
        "th_days": "Available days", "th_elapsed": "Days elapsed",
        "th_rate": "Rate", "th_level": "Level",
        "day_unit": "days",
        "lvl_great": "Very active", "lvl_steady": "Steady",
        "lvl_mid": "Needs more", "lvl_low": "Low",
        "no_history": "No shift history yet to draw the Available days chart.",
        "nav_saved": "📚 Collection",
        "prev_staff": "Previous staff", "next_staff": "Next staff",
        "prev_tip": "Previous staff", "next_tip": "Next staff",
        "back_page": "◀ Back", "forward_page": "Next ▶",
        "luu_trang": "🔖 Save page", "da_luu_trang": "✅ Page saved",
        "collection": "📚 Collection",
        "saved_pages_h2": "📄 Saved pages",
        "saved_reports_h2": "📌 Reports saved for later",
        "saved_pages_empty": "No saved pages yet. Tap 🔖 Save page in the top bar.",
        "save_later": "🔖 Save for later",
        "saved_ok": "✅ Saved for later",
        "saved_link_fmt": "🔖 Saved ({n})",
        "saved_title": "Collection",
        "saved_desc": "Pages and reports you saved to return quickly.",
        "saved_empty": "No saved reports yet. Tap 🔖 Save for later on a report page.",
        "react_title": "💬 People's reactions",
        "react_desc": "Tap a reaction to send; everyone can see the counts.",
        "react_like": "Like", "react_love": "Love",
        "react_care": "Care", "react_haha": "Haha",
        "react_wow": "Wow",
        "react_total_label": "Reactions",
        "react_save_label": "Saved",
        "react_none": "No reactions yet. Be the first!",
        "react_my": "You chose",
        "react_err": "Could not send, please try again.",
    },
    "zh": {
        "nav_home": "🏠 首页", "nav_avail": "🟢 在岗",
        "nav_khong_con": "👶 在岗无孩子",
        "nav_photos": "📸 有照片", "nav_search": "🔎 查询编号",
        "nav_cham_diem": "📊 流程评分",
        "nav_kenh": "📡 Telegram 频道分析",
        "nav_meta": "💳 Meta 支付",
        "nav_meta_video": "📹 Meta 视频",
        "nav_meta_bai_viet": "📝 Meta 帖子",
        "nav_meta_trang": "📈 Meta 主页",
        "nav_meta_quang_cao": "📣 Meta 广告",
        "nav_tin_nhan": "💬 Telegram 消息",
        "nav_100_nhom": "🧰 100 组工具",
        "refresh": "↻ 刷新",
        "foot": "🔒 私人链接 — 请勿公开分享。",
        "cskh": "💬 联系客服",
        "empty_filter": "没有符合筛选条件的员工。",
        "chip_tip": "点击筛选", "reset_tip": "清除所有筛选",
        "view_report": "📄 查看报告 →",
        "no_profile": "⚠️ 暂无服务档案",
        "stale_warn": "⚠️ 超过24小时未更新",
        "hist_empty": "暂无上班记录",
        "no_shift": "⚪ 尚未上班",
        "loc_all": "📍 全部地点",
        "loc_tip": "点击按地点筛选",
        "loc_all_tip": "清除地点筛选",
        "search_ph": "🔎 搜索编号、地点、状态...",
        "f_all": "全部", "p_all": "全部照片",
        "p1": "📷 有照片", "p0": "👤 无照片",
        "stat_total": "总计", "stat_avail": "🟢 Available",
        "stat_not": "🔴 Not Available", "stat_rest1": "🟡 Rest 1h",
        "stat_rest3": "🟠 Rest 3h", "stat_off": "⚫ Off duty",
        "stat_men": "🟣 Menstruation", "stat_none": "⚪ 尚未上班",
        "stat_photo": "📷 有照片", "stat_stale": "⚠️ 超过24小时",
        "home_title": "首页 — 员工报告",
        "home_h1": "🏠 首页 — 员工报告",
        "home_desc": "汇总编号、地点、状态和上班记录。点击卡片查看详细报告。",
        "note_staff": '显示 <b id="count">{n}</b> / {total} 名员工。',
        "photos_title": "有照片 — 员工报告",
        "photos_h1": "📸 照片主页 — 员工报告",
        "photos_desc": "有 Telegram 照片的员工。点击照片查看大图，点击编号或“查看报告”查看档案。",
        "photos_empty": "暂无有 Telegram 照片的员工。",
        "note_photos": '显示 <b id="count">{n}</b> / {total} 名有照片的员工。',
        "photo_tip": "点击查看大图",
        "avail_title": "按日期在岗",
        "avail_h1": "🟢 按日期在岗",
        "avail_desc": "仅显示所选日期/区间内最后一次更新为 Available 的员工。默认最新日期。",
        "avail_one_day": "📅 单日：",
        "avail_from": "📆 从：", "avail_to": "至：",
        "btn_range": "筛选区间", "btn_latest": "📅 最新日期",
        "btn_csv": "⬇️ 导出 CSV",
        "stat_date": "📅 日期", "stat_period": "时间范围",
        "note_avail": '显示 <b id="count">{n}</b> / {total} 名 Available 员工（{mo_ta}）。',
        "avail_mo_ta_day": "{nhan} 当天",
        "avail_mo_ta_range": "区间 {nhan}",
        "avail_empty": "该时间段内无人在岗。",
        "tg_all": "♾️ 全部时间", "tg_24h": "⏱️ 过去24小时",
        "tg_36h": "⏱️ 过去36小时", "tg_48h": "⏱️ 过去48小时",
        "tg_tuan": "📅 本周", "tg_thang": "🗓️ 本月",
        "avail_tg_nhan_24h": "过去24小时",
        "avail_tg_nhan_36h": "过去36小时",
        "avail_tg_nhan_48h": "过去48小时",
        "avail_tg_nhan_tuan": "本周",
        "avail_tg_nhan_thang": "本月",
        "avail_tg_mo_ta_24h": "过去24小时内",
        "avail_tg_mo_ta_36h": "过去36小时内",
        "avail_tg_mo_ta_48h": "过去48小时内",
        "avail_tg_mo_ta_tuan": "本周内",
        "avail_tg_mo_ta_thang": "本月内",
        "search_title": "员工报告 24/7",
        "search_h1": "员工报告 24/7",
        "search_desc": "输入员工编号查看档案、服务和汇总。支持4种语言。",
        "search_h2": "🔎 查询员工编号",
        "search_input_ph": "例如：806",
        "search_btn": "查看报告",
        "search_note": "数据直接从 Google 表格读取，每5分钟自动刷新。",
        "nav_change_code": "↩ 更换编号", "nav_share": "🔗 分享",
        "nav_tg": "📨 发送 Telegram", "nav_print": "🖨️ 打印",
        "tg_open_post": "📨 打开 Telegram 原帖",
        "tg_all_photos": "📸 查看全部 {n} 张照片",
        "tg_gallery_h2": "📸 全部照片 ({n})",
        "tg_gallery_note": "点击照片在网页上查看大图。大图窗口中有打开 Telegram 原帖的按钮。",
        "lightbox_close": "✖ 关闭", "share_copied": "✅ 已复制",
        "share_prompt": "复制链接：",
        "photo_alt": "照片 {code}", "back_search": "↩ 返回查询页",
        "stat_avail_title": "📊 Available 天数统计",
        "stat_avail_desc": "从开始工作到现在的每月 Available 天数柱状图和表格。",
        "stat_start": "📅 开始日期",
        "stat_total_days": "🟢 Available 总天数",
        "stat_rate": "📈 比例",
        "stat_best_month": "🏆 最多月份",
        "chart_rule": "计算规则：当天最后一次更新为 Available 才计为 Available 日。",
        "th_no": "序号", "th_month": "月份",
        "th_days": "Available 天数", "th_elapsed": "已过天数",
        "th_rate": "比例", "th_level": "程度",
        "day_unit": "天",
        "lvl_great": "很积极", "lvl_steady": "稳定",
        "lvl_mid": "需更规律", "lvl_low": "较少",
        "no_history": "暂无上班记录，无法绘制 Available 天数图表。",
        "nav_saved": "📚 收藏夹",
        "prev_staff": "上一位员工", "next_staff": "下一位员工",
        "prev_tip": "上一位员工", "next_tip": "下一位员工",
        "back_page": "◀ 返回", "forward_page": "前进 ▶",
        "luu_trang": "🔖 收藏本页", "da_luu_trang": "✅ 已收藏本页",
        "collection": "📚 收藏夹",
        "saved_pages_h2": "📄 已收藏的页面",
        "saved_reports_h2": "📌 稍后再看的报告",
        "saved_pages_empty": "还没有收藏页面。请点击顶部的 🔖 收藏本页。",
        "save_later": "🔖 稍后再看",
        "saved_ok": "✅ 已保存稍后再看",
        "saved_link_fmt": "🔖 已保存 ({n})",
        "saved_title": "收藏夹",
        "saved_desc": "你收藏的页面和报告，方便快速返回。",
        "saved_empty": "还没有保存的报告。请在报告页点击 🔖 稍后再看。",
        "react_title": "💬 大家的表情",
        "react_desc": "点击表情即可发送；所有人都能看到数量。",
        "react_like": "赞", "react_love": "爱心",
        "react_care": "关心", "react_haha": "哈哈",
        "react_wow": "哇",
        "react_total_label": "大家的反应",
        "react_save_label": "已保存",
        "react_none": "还没有人发表情，快来第一个吧！",
        "react_my": "你选择了",
        "react_err": "发送失败，请重试。",
    },
    "ko": {
        "nav_home": "🏠 홈", "nav_avail": "🟢 근무 가능",
        "nav_khong_con": "👶 근무 가능 · 아이 없음",
        "nav_photos": "📸 사진", "nav_search": "🔎 번호 조회",
        "nav_cham_diem": "📊 과정 점수",
        "nav_kenh": "📡 Telegram 채널 분석",
        "nav_meta": "💳 Meta 결제",
        "nav_meta_video": "📹 Meta 동영상",
        "nav_meta_bai_viet": "📝 Meta 게시물",
        "nav_meta_trang": "📈 Meta 페이지",
        "nav_meta_quang_cao": "📣 Meta 광고",
        "nav_tin_nhan": "💬 Telegram 메시지",
        "nav_100_nhom": "🧰 100개 도구 그룹",
        "refresh": "↻ 새로고침",
        "foot": "🔒 비공개 링크 — 공개적으로 공유하지 마세요.",
        "cskh": "💬 고객센터",
        "empty_filter": "필터에 맞는 직원이 없습니다.",
        "chip_tip": "클릭하여 필터", "reset_tip": "모든 필터 해제",
        "view_report": "📄 보고서 보기 →",
        "no_profile": "⚠️ 서비스 정보 없음",
        "stale_warn": "⚠️ 24시간 이상 업데이트 없음",
        "hist_empty": "근무 기록 없음",
        "no_shift": "⚪ 근무 전",
        "loc_all": "📍 전체 지역",
        "loc_tip": "클릭하여 지역 필터",
        "loc_all_tip": "지역 필터 해제",
        "search_ph": "🔎 번호, 지역, 상태 검색...",
        "f_all": "전체", "p_all": "전체 사진",
        "p1": "📷 사진 있음", "p0": "👤 사진 없음",
        "stat_total": "전체", "stat_avail": "🟢 Available",
        "stat_not": "🔴 Not Available", "stat_rest1": "🟡 Rest 1h",
        "stat_rest3": "🟠 Rest 3h", "stat_off": "⚫ Off duty",
        "stat_men": "🟣 Menstruation", "stat_none": "⚪ 근무 전",
        "stat_photo": "📷 사진 있음", "stat_stale": "⚠️ 24시간 초과",
        "home_title": "홈 — 직원 보고서",
        "home_h1": "🏠 홈 — 직원 보고서",
        "home_desc": "번호, 지역, 상태, 근무 기록을 요약합니다. 카드를 클릭하면 상세 보고서를 볼 수 있습니다.",
        "note_staff": '표시 <b id="count">{n}</b> / {total}명 직원.',
        "photos_title": "사진 — 직원 보고서",
        "photos_h1": "📸 사진 갤러리 — 직원 보고서",
        "photos_desc": "Telegram 사진이 있는 직원입니다. 사진을 클릭하면 크게 보고, 번호나 '보고서 보기'를 클릭하면 정보를 볼 수 있습니다.",
        "photos_empty": "Telegram 사진이 있는 직원이 없습니다.",
        "note_photos": '표시 <b id="count">{n}</b> / {total}명 사진 있는 직원.',
        "photo_tip": "클릭하여 크게 보기",
        "avail_title": "날짜별 근무 가능",
        "avail_h1": "🟢 날짜별 근무 가능",
        "avail_desc": "선택한 날짜/기간 내 마지막 업데이트가 Available인 직원만 표시합니다. 기본값은 최신 날짜입니다.",
        "avail_one_day": "📅 하루:",
        "avail_from": "📆 시작일:", "avail_to": "종료일:",
        "btn_range": "기간 필터", "btn_latest": "📅 최신 날짜",
        "btn_csv": "⬇️ CSV 내보내기",
        "stat_date": "📅 날짜", "stat_period": "기간",
        "note_avail": '표시 <b id="count">{n}</b> / {total}명 Available 직원 ({mo_ta}).',
        "avail_mo_ta_day": "{nhan} 기준",
        "avail_mo_ta_range": "기간 {nhan}",
        "avail_empty": "이 기간에 Available인 직원이 없습니다.",
        "tg_all": "♾️ 전체 기간", "tg_24h": "⏱️ 최근 24시간",
        "tg_36h": "⏱️ 최근 36시간", "tg_48h": "⏱️ 최근 48시간",
        "tg_tuan": "📅 이번 주", "tg_thang": "🗓️ 이번 달",
        "avail_tg_nhan_24h": "최근 24시간",
        "avail_tg_nhan_36h": "최근 36시간",
        "avail_tg_nhan_48h": "최근 48시간",
        "avail_tg_nhan_tuan": "이번 주",
        "avail_tg_nhan_thang": "이번 달",
        "avail_tg_mo_ta_24h": "최근 24시간 이내",
        "avail_tg_mo_ta_36h": "최근 36시간 이내",
        "avail_tg_mo_ta_48h": "최근 48시간 이내",
        "avail_tg_mo_ta_tuan": "이번 주",
        "avail_tg_mo_ta_thang": "이번 달",
        "search_title": "직원 보고서 24/7",
        "search_h1": "직원 보고서 24/7",
        "search_desc": "직원 번호를 입력하면 정보, 서비스, 요약을 볼 수 있습니다. 4개 언어 지원.",
        "search_h2": "🔎 직원 번호 조회",
        "search_input_ph": "예: 806",
        "search_btn": "보고서 보기",
        "search_note": "데이터는 Google 스프레드시트에서 직접 읽으며 5분마다 자동 갱신됩니다.",
        "nav_change_code": "↩ 번호 변경", "nav_share": "🔗 공유",
        "nav_tg": "📨 Telegram 전송", "nav_print": "🖨️ 인쇄",
        "tg_open_post": "📨 Telegram 원문 열기",
        "tg_all_photos": "📸 사진 {n}장 모두 보기",
        "tg_gallery_h2": "📸 전체 사진 ({n})",
        "tg_gallery_note": "사진을 클릭하면 웹에서 크게 볼 수 있습니다. 전체 화면에 Telegram 원문을 여는 버튼이 있습니다.",
        "lightbox_close": "✖ 닫기", "share_copied": "✅ 복사됨",
        "share_prompt": "링크 복사:",
        "photo_alt": "사진 {code}", "back_search": "↩ 검색 페이지로 돌아가기",
        "stat_avail_title": "📊 Available 일수 통계",
        "stat_avail_desc": "시작일부터 현재까지 월별 Available 일수 막대그래프와 표입니다.",
        "stat_start": "📅 시작일",
        "stat_total_days": "🟢 총 Available 일수",
        "stat_rate": "📈 비율",
        "stat_best_month": "🏆 가장 많은 달",
        "chart_rule": "계산 규칙: 그날 마지막 업데이트가 Available이면 Available 일수로 계산합니다.",
        "th_no": "번호", "th_month": "월",
        "th_days": "Available 일수", "th_elapsed": "경과 일수",
        "th_rate": "비율", "th_level": "수준",
        "day_unit": "일",
        "lvl_great": "매우 활발", "lvl_steady": "꾸준함",
        "lvl_mid": "더 자주 필요", "lvl_low": "적음",
        "no_history": "근무 기록이 없어 Available 일수 차트를 그릴 수 없습니다.",
        "nav_saved": "📚 보관함",
        "prev_staff": "이전 직원", "next_staff": "다음 직원",
        "prev_tip": "이전 직원", "next_tip": "다음 직원",
        "back_page": "◀ 뒤로", "forward_page": "앞으로 ▶",
        "luu_trang": "🔖 페이지 저장", "da_luu_trang": "✅ 페이지 저장됨",
        "collection": "📚 보관함",
        "saved_pages_h2": "📄 저장한 페이지",
        "saved_reports_h2": "📌 나중에 볼 보고서",
        "saved_pages_empty": "저장한 페이지가 없습니다. 상단의 🔖 페이지 저장을 눌러 주세요.",
        "save_later": "🔖 나중에 보기",
        "saved_ok": "✅ 나중에 보기로 저장됨",
        "saved_link_fmt": "🔖 저장됨 ({n})",
        "saved_title": "보관함",
        "saved_desc": "빠르게 돌아가려고 저장한 페이지와 보고서입니다.",
        "saved_empty": "저장한 보고서가 없습니다. 보고서 페이지에서 🔖 나중에 보기를 눌러 주세요.",
        "react_title": "💬 모두의 반응",
        "react_desc": "반응을 클릭하면 전송되며 모든 사람이 횟수를 볼 수 있습니다.",
        "react_like": "좋아요", "react_love": "사랑해요",
        "react_care": "케어", "react_haha": "하하",
        "react_wow": "와우",
        "react_total_label": "반응",
        "react_save_label": "저장",
        "react_none": "아직 반응이 없습니다. 첫 번째가 되어 보세요!",
        "react_my": "내 선택",
        "react_err": "전송에 실패했습니다. 다시 시도해 주세요.",
    },
}


def _t(lang: str, key: str, **kw) -> str:
    ba = WEB_T.get(lang, WEB_T["vi"])
    text = ba.get(key, WEB_T["vi"].get(key, key))
    return text.format(**kw) if kw else text


def _url(path: str, lang: str, **params) -> str:
    q = {k: v for k, v in params.items() if v not in (None, "")}
    q["lang"] = lang
    return path + "?" + urlencode(q)


def _thanh_chon_ngon_ngu(lang: str, url_fn) -> str:
    nut = []
    for code, label in NGON_NGU.items():
        active = " active" if code == lang else ""
        nut.append(
            f'<a class="{active.strip()}" data-lang="{code}" '
            f'href="{_esc(url_fn(code))}" onclick="nhoNgonNgu(this)">'
            f'{label}</a>')
    return "".join(nut)


def _thanh_tren(active: str, lang: str, url_fn, refresh_url: str) -> str:
    muc = [
        ("home", "/", "nav_home"),
        ("available", "/available", "nav_avail"),
        ("khong_con", "/len-ca-khong-con", "nav_khong_con"),
        ("photos", "/trang-chu-anh", "nav_photos"),
        ("search", "/bao-cao", "nav_search"),
        ("cham_diem", "/cham-diem-quy-trinh", "nav_cham_diem"),
        ("kenh", "/phan-tich-kenh", "nav_kenh"),
        ("meta", "/meta-thanh-toan", "nav_meta"),
        ("meta_video", "/meta-video", "nav_meta_video"),
        ("meta_bai_viet", "/meta-bai-viet", "nav_meta_bai_viet"),
        ("meta_trang", "/meta-trang", "nav_meta_trang"),
        ("meta_quang_cao", "/meta-quang-cao", "nav_meta_quang_cao"),
        ("tin_nhan", "/tin-nhan-telegram", "nav_tin_nhan"),
        ("100_nhom", "/100-nhom-cong-cu", "nav_100_nhom"),
        ("saved", "/bao-cao/da-luu", "nav_saved"),
    ]
    links = []
    for key, path, tk in muc:
        cls = ' class="active"' if key == active else ""
        links.append(
            f'<a{cls} href="{_esc(_url(path, lang))}">{_t(lang, tk)}</a>')
    lang_html = _thanh_chon_ngon_ngu(lang, url_fn)
    return f"""  <div class="top">
    <div class="langs">{''.join(links)}</div>
    <div class="top-right no-print">
      <div class="langs lang-switch">{lang_html}</div>
      <div class="langs"><a href="{_esc(refresh_url)}">{_t(lang, 'refresh')}</a></div>
    </div>
  </div>"""


JS_LUU_NGON_NGU = """
<script>
function nhoNgonNgu(el){
  try{localStorage.setItem('web_lang',el.getAttribute('data-lang')||'vi');}catch(e){}
}
(function(){
  try{
    if(!/[?&]lang=/.test(location.search)){
      var l=localStorage.getItem('web_lang');
      if(l&&l!=='vi'){
        var sep=location.search?'&':'?';
        location.replace(location.pathname+location.search+sep+'lang='+l+location.hash);
      }
    }
  }catch(e){}
})();
</script>
"""

NHAN_PHOTO = {
    "vi": ("Có ảnh", "📷 Xem ảnh"),
    "en": ("Photo attached", "📷 View photo"),
    "zh": ("附有照片", "📷 查看照片"),
    "ko": ("사진 첨부", "📷 사진 보기"),
}

KENH_TG = "xiuche_gaigoi_manila_06"
KENH_TG_CHO_PHEP = {
    "xiuche_gaigoi_manila_06",
    "zaigang_xiuche_gaigoi",
}

LOI = {
    "vi": ("Không tìm thấy nhân viên",
           "Mã {ma} không có trong tab SERVICE LIST. Vui lòng kiểm tra lại."),
    "en": ("Employee not found",
           "Code {ma} was not found in the SERVICE LIST tab."),
    "zh": ("未找到员工", "在 SERVICE LIST 工作表中未找到编号 {ma}。"),
    "ko": ("직원을 찾을 수 없습니다",
           "SERVICE LIST 시트에서 코드 {ma}를 찾을 수 없습니다."),
}

CSS = """
:root{
  --primary:#a80810;--primary2:#c20811;
  --bg:#fbfbfb;--card:#ffffff;--line:#e6e6e6;
  --text:#2f2f2f;--muted:#69727d;
  --ok:#eef8e4;--oktext:#3f7a12;
  --bad:#fdeaea;--badtext:#a80810;
  --mid:#fff7dc;--midtext:#8a6d00;
}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);line-height:1.45;
  font-family:"Roboto","Segoe UI","Noto Sans","Malgun Gothic","Microsoft YaHei",Arial,sans-serif}
a{color:var(--primary2)}
a:hover{color:var(--primary)}
.item .value a{font-weight:700}
.page{max-width:1000px;margin:0 auto;padding:18px}
.top{display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap;align-items:center}
.langs{display:flex;gap:6px;flex-wrap:wrap}
.langs a,.btn{border:1px solid var(--line);background:#fff;color:var(--primary);
  padding:7px 11px;border-radius:999px;text-decoration:none;font-size:13px;font-weight:600}
.langs a:hover,.btn:hover{border-color:var(--primary2);color:var(--primary2)}
.langs a.active{background:var(--primary);color:#fff;border-color:var(--primary)}
.top-right{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
.lang-switch a{font-size:12px;padding:6px 9px}
.btn{cursor:pointer;font-family:inherit}
.btn.active{background:var(--primary);color:#fff;border-color:var(--primary)}
.btn.active:hover{background:var(--primary2);color:#fff}
.action-bar{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:12px 0}
.action-bar .btn{display:inline-flex;align-items:center;gap:5px}
.action-bar .btn small{opacity:.68;font-weight:700}
.btn.save-btn.active{background:#ffe3e5;color:var(--primary);border-color:var(--primary2)}
.react-buttons{display:flex;gap:8px;flex-wrap:wrap;margin:10px 0}
.react-btn{border:1px solid var(--line);background:#fff;color:var(--text);
  border-radius:999px;padding:8px 12px;font-size:13px;font-weight:700;
  font-family:inherit;cursor:pointer;display:inline-flex;align-items:center;
  gap:5px;transition:transform .12s,border-color .12s,background .12s}
.react-btn:hover{border-color:var(--primary2);transform:translateY(-1px)}
.react-btn.active{background:var(--primary);color:#fff;border-color:var(--primary)}
.react-btn .react-emoji{font-size:16px}
.react-btn .react-count{font-size:11px;font-weight:800}
.react-btn.active .react-count{color:#fff}
.react-summary{font-size:13px;color:var(--muted);margin-top:6px}
.react-summary b{color:var(--primary)}
.quick-bar{position:sticky;top:6px;z-index:950;display:flex;gap:6px;flex-wrap:wrap;
  align-items:center;background:#fff;border:1px solid var(--line);
  border-radius:999px;padding:6px 8px;margin:0 0 12px;
  box-shadow:0 4px 14px rgba(0,0,0,.08)}
.qb-btn{border:1px solid var(--line);background:#fff;color:var(--primary);
  border-radius:999px;padding:6px 11px;font-size:12px;font-weight:700;
  font-family:inherit;cursor:pointer;text-decoration:none;display:inline-flex;
  align-items:center;gap:4px}
.qb-btn:hover{border-color:var(--primary2);color:var(--primary2)}
.qb-btn.active{background:var(--primary);color:#fff;border-color:var(--primary)}
.saved-pages{display:flex;flex-direction:column;gap:8px}
.saved-page-row{display:flex;justify-content:space-between;gap:10px;
  align-items:center;flex-wrap:wrap;border:1px solid var(--line);
  border-radius:10px;padding:8px 10px;background:#fff}
.saved-page-row a{font-weight:700;text-decoration:none;color:var(--primary)}
.saved-page-row small{color:var(--muted);font-weight:600}
.btn.primary{background:var(--primary);color:#fff;border-color:var(--primary)}
.btn.primary:hover{background:var(--primary2);border-color:var(--primary2);color:#fff}
.head{background:linear-gradient(135deg,#a80810,#c20811);color:#fff;
  border-radius:16px;padding:20px 22px;margin:14px 0 16px;
  box-shadow:0 8px 24px rgba(168,8,16,.20)}
.head h1{margin:0 0 6px;font-size:clamp(20px,3vw,28px);letter-spacing:.2px}
.head p{margin:0;opacity:.92;font-size:13px}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;
  padding:16px 18px;margin:14px 0;box-shadow:0 4px 14px rgba(0,0,0,.05)}
.card h2{margin:0 0 12px;font-size:16px;color:var(--primary);
  border-left:5px solid var(--primary2);padding-left:10px}
.profile{display:grid;grid-template-columns:1fr 1fr;gap:6px 18px}
.item{display:grid;grid-template-columns:130px 1fr;gap:8px;
  border-bottom:1px dashed #ededed;padding:6px 0}
.item .label{color:var(--muted);font-weight:600;font-size:13px}
.item .value{font-weight:600;word-break:break-word;overflow-wrap:anywhere}
.two{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:14px}
.two>div{min-width:0}
table{width:100%;table-layout:fixed;border-collapse:collapse;font-size:13px}
th,td{border-bottom:1px solid #efefef;padding:6px 7px;text-align:left;
  vertical-align:middle;overflow-wrap:anywhere;word-break:break-word}
th{background:#f9ecec;color:var(--primary);font-size:12px;text-transform:uppercase;
  letter-spacing:.3px}
th:nth-child(1),td:nth-child(1){width:42px}
th:nth-child(3),td:nth-child(3){width:86px}
th:nth-child(3),td:nth-child(3){width:98px}
td.num{width:42px;text-align:center;color:var(--muted)}
td.ans{text-align:center;white-space:normal}
td.res{text-align:center;font-weight:700;border-radius:6px}
.res-icon{display:inline-block;font-size:15px;line-height:1;
  animation:nhap-nhay 1.1s ease-in-out infinite}
@keyframes nhap-nhay{
  0%,100%{opacity:1;transform:scale(1)}
  50%{opacity:.35;transform:scale(.8)}
}
@media (prefers-reduced-motion: reduce){.res-icon{animation:none}}
.photo{color:var(--primary2);font-weight:700;text-decoration:none}
.photo:hover{text-decoration:underline}
.ok{background:var(--ok);color:var(--oktext)}
.bad{background:var(--bad);color:var(--badtext)}
.mid{background:var(--mid);color:var(--midtext)}
.summary dl{display:grid;grid-template-columns:190px 1fr;gap:8px 14px;margin:0}
.summary dt{color:var(--muted);font-weight:700;font-size:13px}
.summary dd{margin:0;font-weight:600;word-break:break-word}
.notice{background:#fff7dc;border:1px solid #f0d98a;color:#6b5700;
  border-radius:10px;padding:10px 12px;font-size:13px;margin-top:12px}
.note{color:var(--muted);font-size:12px}
.price{margin-top:10px;font-size:13px;font-weight:600;line-height:1.7;
  background:#fafafa;border:1px solid #ececec;border-radius:10px;
  padding:10px 12px;overflow-wrap:anywhere}
.foot{text-align:center;color:var(--muted);font-size:12px;margin:18px 0 6px}
.warn{font-size:12px;font-weight:700;color:var(--badtext);background:var(--bad);
  border-radius:8px;padding:4px 8px}
.float-cskh{position:fixed;right:16px;bottom:16px;z-index:1000;
  background:var(--primary);color:#fff;text-decoration:none;font-weight:800;
  font-size:14px;padding:11px 16px;border-radius:999px;
  box-shadow:0 6px 18px rgba(168,8,16,.30);display:inline-flex;
  align-items:center;gap:6px}
.float-cskh:hover{background:var(--primary2)}
.form{display:flex;gap:10px;flex-wrap:wrap;align-items:center}
.form input{border:1px solid var(--line);border-radius:10px;padding:10px 12px;
  font-size:16px;min-width:180px;font-family:inherit}
.form input:focus{outline:2px solid #f0a6ab;border-color:var(--primary2)}
.form select,.dash-tools select{border:1px solid var(--line);
  border-radius:10px;padding:10px 12px;font-size:15px;font-family:inherit;
  background:#fff;color:var(--primary);font-weight:700}
.chips{display:flex;gap:8px;flex-wrap:wrap;margin-top:12px}
.chips a{background:#f7eded;color:var(--primary);text-decoration:none;
  border-radius:999px;padding:6px 11px;font-size:13px;font-weight:600}
.dash-tools{display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin:12px 0}
.dash-tools input{flex:1;min-width:220px;border:1px solid var(--line);
  border-radius:10px;padding:10px 12px;font-size:15px;font-family:inherit}
.stats{display:flex;gap:8px;flex-wrap:wrap;margin:6px 0 12px}
.stat{background:#fff;border:1px solid var(--line);border-radius:999px;
  padding:6px 11px;font-size:12px;font-weight:700;color:var(--muted)}
.stat b{color:var(--primary);font-size:13px}
.stat.chip-btn{font-family:inherit;cursor:pointer;transition:all .15s}
.stat.chip-btn:hover{border-color:var(--primary2);color:var(--primary2)}
.stat.chip-btn.active{background:var(--primary);border-color:var(--primary);color:#fff}
.stat.chip-btn.active b{color:#fff}
.chart-bars{display:flex;gap:8px;align-items:flex-end;overflow-x:auto;
  padding:12px 4px 4px;border-bottom:1px solid var(--line);margin-top:10px}
.bar-col{flex:0 0 46px;display:flex;flex-direction:column;
  align-items:center;gap:4px}
.bar-val{font-size:11px;font-weight:800;color:var(--primary)}
.bar-track{height:150px;width:26px;display:flex;align-items:flex-end;
  background:#f7eded;border-radius:8px;overflow:hidden;border:1px solid var(--line)}
.bar-fill{width:100%;background:linear-gradient(180deg,#ff5c6c,var(--primary));
  border-radius:6px 6px 0 0;min-height:2px}
.bar-fill.zero{background:#e3c9cb}
.bar-lbl{font-size:10px;font-weight:700;color:var(--muted);white-space:nowrap}
.chart-table-wrap{overflow-x:auto;margin-top:10px}
.chart-table{width:100%;border-collapse:collapse;font-size:13px}
.chart-table th{background:#f9ecec;color:var(--primary);font-size:11px;
  padding:7px 8px;text-align:left;border-bottom:1px solid #efefef}
.chart-table td{padding:7px 8px;border-bottom:1px solid #efefef}
.chart-table th:first-child,.chart-table td:first-child{text-align:right;width:42px}
.chart-table td.num{text-align:right}
.chart-table .lvl{font-weight:700;white-space:nowrap}
.filters button.stat{border-radius:999px;padding:6px 11px}
.filters button.stat b{margin-left:2px}
.filters{display:flex;gap:6px;flex-wrap:wrap}
.filters button{border:1px solid var(--line);background:#fff;color:var(--primary);
  padding:7px 11px;border-radius:999px;font-size:12px;font-weight:700;
  cursor:pointer;font-family:inherit}
.filters button:hover{border-color:var(--primary2);color:var(--primary2)}
.filters button.active{background:var(--primary);color:#fff;border-color:var(--primary)}
.grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}
.staff{display:flex;flex-direction:column;gap:7px;background:#fff;
  border:1px solid var(--line);border-radius:14px;padding:13px 14px;
  text-decoration:none;color:inherit;
  box-shadow:0 3px 10px rgba(0,0,0,.04);
  transition:transform .15s,box-shadow .15s}
a.staff:hover{transform:translateY(-2px);
  box-shadow:0 8px 20px rgba(0,0,0,.12);border-color:#f0c4c6}
.staff.disabled{opacity:.72;background:#fafafa}
.staff-top{display:flex;justify-content:space-between;gap:8px;
  align-items:center}
.staff-head{display:flex;align-items:center;gap:9px;min-width:0}
.avatar{width:54px;height:54px;border-radius:12px;object-fit:cover;
  background:#f2f2f2;border:1px solid var(--line);flex:0 0 auto}
.avatar.ph{display:flex;align-items:center;justify-content:center;
  font-size:24px;color:#9aa0a6}
.head-flex{display:flex;gap:16px;align-items:center}
.report-photo{width:104px;height:132px;border-radius:12px;
  object-fit:cover;background:#f2f2f2;
  border:2px solid rgba(255,255,255,.55);flex:0 0 auto;display:block}
.report-photo.ph{display:flex;align-items:center;justify-content:center;
  font-size:38px;color:#c4c8cc}
.staff-code{font-size:20px;font-weight:800;color:var(--primary)}
.badge{font-size:11px;font-weight:800;padding:4px 8px;border-radius:999px;
  white-space:nowrap}
.badge.available{background:var(--ok);color:var(--oktext)}
.badge.not-available{background:var(--bad);color:var(--badtext)}
.badge.rest-1{background:var(--mid);color:var(--midtext)}
.badge.rest-3{background:#ffe3cc;color:#9a4b00}
.badge.off-duty{background:#e9ecef;color:#495057}
.badge.menstruation{background:#f3e5ff;color:#6a1b9a}
.badge.none{background:#eef1f5;color:#6b7785}
.staff-meta{font-size:12px;color:var(--muted)}
.hist{display:flex;flex-direction:column;gap:3px;
  border-top:1px dashed #ededed;padding-top:7px;font-size:12px;
  color:#3a3a3a}
.hist div{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.hist-empty{font-size:12px;color:var(--muted);
  border-top:1px dashed #ededed;padding-top:7px}
.staff-action{margin-top:auto;font-size:12px;font-weight:800;
  color:var(--primary2)}
.staff.available{border-left:5px solid #75c32c}
.staff.not-available{border-left:5px solid #c20811}
.staff.rest-1{border-left:5px solid #f9a825}
.staff.rest-3{border-left:5px solid #ef6c00}
.staff.off-duty{border-left:5px solid #6b7785}
.staff.menstruation{border-left:5px solid #8e24aa}
.staff.none{border-left:5px solid #d9d9d9}
.photo-grid{display:grid;grid-template-columns:1fr 1fr;gap:6px}
.photo-grid.single{grid-template-columns:1fr}
.photo-wrap{display:block;height:220px;background:#f2f2f2;
  border-radius:10px;overflow:hidden}
.photo-grid.single .photo-wrap{height:340px}
.photo-wrap img{width:100%;height:100%;object-fit:cover;display:block}
.photo-card .staff-code{text-decoration:none}
a.staff-action{text-decoration:none}
.tg-link{display:inline-block;margin:8px 6px 0 0;
  background:rgba(255,255,255,.18);color:#fff;text-decoration:none;
  font-size:12px;font-weight:700;padding:6px 10px;border-radius:999px;
  border:1px solid rgba(255,255,255,.45)}
.tg-link:hover{background:rgba(255,255,255,.32);color:#fff}
.tg-grid{column-width:130px;column-gap:8px}
.tg-photo{display:block;margin:0 0 8px;break-inside:avoid;
  border-radius:10px;overflow:hidden;border:1px solid var(--line);
  background:#f2f2f2}
.tg-photo img{width:100%;height:auto;display:block}
.tg-photo:hover{border-color:var(--primary2)}
.lightbox{position:fixed;inset:0;background:rgba(0,0,0,.88);z-index:2000;
  display:none;align-items:center;justify-content:center;padding:16px}
.lightbox.open{display:flex}
.lightbox-inner{max-width:min(92vw,700px);max-height:92vh;display:flex;
  flex-direction:column;gap:10px;align-items:center}
.lightbox-inner img{max-width:100%;max-height:78vh;border-radius:12px;
  box-shadow:0 10px 40px rgba(0,0,0,.5)}
.lightbox-bar{display:flex;gap:10px;flex-wrap:wrap;justify-content:center}
.lightbox-bar a,.lightbox-bar button{background:var(--primary);color:#fff;
  border:0;border-radius:999px;padding:9px 14px;font-size:13px;
  font-weight:700;text-decoration:none;cursor:pointer;font-family:inherit}
.lightbox-bar a{background:#fff;color:var(--primary)}
.lightbox-bar a:hover{background:#f7eded}
@media(max-width:980px){.grid{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media(max-width:640px){.grid{grid-template-columns:1fr}}
@media(max-width:640px){.head-flex{gap:10px}
  .report-photo{width:74px;height:96px}}
@media(max-width:760px){
  .profile{grid-template-columns:1fr}
  .two{grid-template-columns:1fr}
  .summary dl{grid-template-columns:1fr}
  .item{grid-template-columns:110px 1fr}
}
@media print{
  body{background:#fff}
  .page{max-width:none;padding:0}
  .langs,.no-print,.float-cskh,.lightbox{display:none!important}
  .bar-fill,.chart-table th{print-color-adjust:exact;-webkit-print-color-adjust:exact}
  .card,.head{box-shadow:none;border-radius:0}
  .head{background:#fff;color:#000;border-bottom:2px solid #a80810}
  .head h1{color:#a80810}
  .card{break-inside:avoid}
}
"""


NHAC_CSS = """
<style>
.nhac-nen{position:fixed;left:16px;bottom:16px;z-index:1000;display:flex;
  align-items:center;gap:8px;background:#fff;border:1px solid var(--line);
  border-radius:999px;padding:6px 14px 6px 6px;
  box-shadow:0 6px 18px rgba(168,8,16,.22)}
.nhac-nen button{border:0;background:var(--primary);color:#fff;width:36px;
  height:36px;border-radius:50%;font-size:16px;cursor:pointer;line-height:1}
.nhac-nen button:hover{background:var(--primary2)}
.nhac-nen .nhac-so{font-size:13px;font-weight:800;color:var(--primary);
  letter-spacing:1px;min-width:22px;text-align:center}
.nhac-nen.cho-nhan button{animation:nhacPulse 1.6s infinite}
@keyframes nhacPulse{0%,100%{box-shadow:0 0 0 0 rgba(168,8,16,.45)}
  50%{box-shadow:0 0 0 8px rgba(168,8,16,0)}}
@media print{.nhac-nen{display:none!important}}
</style>
"""

NHAC_HTML = """
<div class="nhac-nen no-print cho-nhan" id="nhac-nen" title="Nhạc nền">
  <button type="button" id="nhac-nen-btn" aria-label="Bật hoặc tắt nhạc nền">🎵</button>
  <span class="nhac-so" id="nhac-nen-so">01</span>
</div>
<audio id="nhac-nen-audio" preload="none"></audio>
"""

NHAC_JS = """
<script>
(function(){
  var audio=document.getElementById('nhac-nen-audio');
  var box=document.getElementById('nhac-nen');
  var btn=document.getElementById('nhac-nen-btn');
  var so=document.getElementById('nhac-nen-so');
  if(!audio||!btn)return;
  var BAI=__BAI__;
  var AM_LUONG=0.22, TRE_MS=1200, FADE_MS=5000, BUOC_MS=200;
  var KEY_TAT='nhac_nen_tat';
  var KEY_TU='nhac_nen_thu_tu', KEY_VI='nhac_nen_vi_tri';
  var hienTai=0, viTri=0, tat=false, henGio=null, dangFade=null;
  try{tat=localStorage.getItem(KEY_TAT)==='1';}catch(e){}
  var thuTu=[];
  try{thuTu=JSON.parse(sessionStorage.getItem(KEY_TU)||'null');}catch(e){}
  if(!Array.isArray(thuTu)||thuTu.length!==BAI.length){
    thuTu=[];
    for(var k=0;k<BAI.length;k++)thuTu.push(k);
    for(var j=thuTu.length-1;j>0;j--){
      var r=Math.floor(Math.random()*(j+1));
      var t=thuTu[j];thuTu[j]=thuTu[r];thuTu[r]=t;
    }
    try{sessionStorage.setItem(KEY_TU,JSON.stringify(thuTu));}catch(e){}
  }
  try{
    var v=parseInt(sessionStorage.getItem(KEY_VI)||'0',10);
    if(isFinite(v)&&v>=0&&v<thuTu.length)viTri=v;
  }catch(e){}
  function keyGiay(i){return 'nhac_nen_giay_'+i;}
  function luuGiay(){
    try{sessionStorage.setItem(keyGiay(hienTai),String(audio.currentTime||0));}catch(e){}
  }
  audio.addEventListener('timeupdate',luuGiay);
  function hienSo(){
    var k=String(hienTai+1);
    if(k.length<2)k='0'+k;
    so.textContent=k;
  }
  function datBai(i){
    viTri=((i%thuTu.length)+thuTu.length)%thuTu.length;
    hienTai=thuTu[viTri];
    audio.src='/nhac/'+BAI[hienTai];
    try{sessionStorage.setItem(KEY_VI,String(viTri));}catch(e){}
    hienSo();
  }
  audio.addEventListener('loadedmetadata',function(){
    try{
      var g=parseFloat(sessionStorage.getItem(keyGiay(hienTai))||'0');
      if(isFinite(g)&&g>0&&Math.abs(audio.currentTime-g)>1)audio.currentTime=g;
    }catch(e){}
  });
  function dungFade(){
    if(dangFade){clearInterval(dangFade);dangFade=null;}
  }
  function fadeVao(ms){
    dungFade();
    audio.volume=0;
    var soBuoc=Math.max(1,Math.round(ms/BUOC_MS));
    var buoc=0;
    dangFade=setInterval(function(){
      buoc++;
      var v=AM_LUONG*(buoc/soBuoc);
      if(buoc>=soBuoc){v=AM_LUONG;dungFade();}
      try{audio.volume=v;}catch(e){}
    },BUOC_MS);
  }
  function fadeRa(ms,xong){
    dungFade();
    var bd=audio.volume||AM_LUONG;
    var soBuoc=Math.max(1,Math.round(ms/BUOC_MS));
    var buoc=0;
    dangFade=setInterval(function(){
      buoc++;
      var v=bd*(1-buoc/soBuoc);
      if(buoc>=soBuoc){dungFade();try{audio.volume=0;}catch(e){};
        if(xong)xong();return;}
      try{audio.volume=Math.max(0,v);}catch(e){}
    },BUOC_MS);
  }
  function capNhat(){
    var chay=!audio.paused;
    btn.textContent=chay?'⏸':'🎵';
    btn.setAttribute('aria-pressed',chay?'true':'false');
    if(chay)box.classList.remove('cho-nhan');
  }
  function phatCoTre(tre,fadeMs){
    if(!audio.paused)return;
    if(henGio)return;
    box.classList.add('cho-nhan');
    henGio=setTimeout(function(){
      henGio=null;
      if(tat)return;
      fadeVao(fadeMs);
      var p=audio.play();
      if(p&&p.catch){p.catch(function(){
        dungFade();
        try{audio.volume=AM_LUONG;}catch(e){}
        box.classList.add('cho-nhan');
      });}
    },tre);
  }
  audio.addEventListener('play',capNhat);
  audio.addEventListener('pause',capNhat);
  audio.addEventListener('ended',function(){
    try{sessionStorage.removeItem(keyGiay(hienTai));}catch(e){}
    if(tat)return;
    datBai(viTri+1);
    phatCoTre(300,1500);
  });
  btn.addEventListener('click',function(e){
    e.stopPropagation();
    if(audio.paused){
      tat=false;try{localStorage.setItem(KEY_TAT,'0');}catch(e){}
      phatCoTre(TRE_MS,FADE_MS);
    }else{
      tat=true;audio.pause();dungFade();
      if(henGio){clearTimeout(henGio);henGio=null;}
      luuGiay();
      try{localStorage.setItem(KEY_TAT,'1');}catch(e){}
    }
    capNhat();
  });
  function doiBai(){
    viTri=(viTri+1)%thuTu.length;
    try{sessionStorage.removeItem(keyGiay(thuTu[viTri]));}catch(e){}
    datBai(viTri);
  }
  document.addEventListener('click',function(e){
    var a=e.target&&e.target.closest?e.target.closest('a'):null;
    if(!a||a.hasAttribute('data-lang'))return;
    var href=a.getAttribute('href')||'';
    var m=href.match(/\/bao-cao\/([^?#\/]+)/);
    if(m){
      var ma=decodeURIComponent(m[1]);
      if(ma&&ma!=='da-luu'&&ma!=='xem-sau')doiBai();
    }
  },true);
  document.addEventListener('submit',function(e){
    var f=e.target;
    if(f&&f.querySelector&&f.querySelector('#ma'))doiBai();
  },true);
  datBai(viTri);
  hienSo();
  capNhat();
})();
</script>
"""


def _nhac_nen_html() -> str:
    return (NHAC_CSS + NHAC_HTML
            + NHAC_JS.replace("__BAI__", json.dumps(NHAC_PLAYLIST)))


def _gui_nhac(handler, ten: str) -> bool:
    ten = os.path.basename(ten or "")
    if ten not in NHAC_PLAYLIST:
        return _gui(handler, 404, "not found", "text/plain; charset=utf-8")
    duong_dan = os.path.join(NHAC_DIR, ten)
    if not os.path.isfile(duong_dan):
        return _gui(handler, 404, "not found", "text/plain; charset=utf-8")

    size = os.path.getsize(duong_dan)
    start, end, status = 0, size - 1, 200
    range_header = handler.headers.get("Range") if hasattr(handler, "headers") else None
    if range_header and range_header.startswith("bytes="):
        try:
            spec = range_header.split("=", 1)[1].split(",")[0].strip()
            s, e = spec.split("-", 1)
            if s:
                start = int(s)
            if e:
                end = min(int(e), size - 1)
            if start < 0 or start > end or start >= size:
                raise ValueError
            status = 206
        except Exception:  # noqa: BLE001
            start, end, status = 0, size - 1, 200

    length = end - start + 1
    handler.send_response(status)
    handler.send_header("Content-Type", "audio/mpeg")
    handler.send_header("Accept-Ranges", "bytes")
    handler.send_header("Content-Length", str(length))
    handler.send_header("Cache-Control", "public, max-age=604800")
    if status == 206:
        handler.send_header("Content-Range", f"bytes {start}-{end}/{size}")
    handler.end_headers()
    if getattr(handler, "command", "GET") != "HEAD":
        with open(duong_dan, "rb") as f:
            f.seek(start)
            con = length
            while con > 0:
                chunk = f.read(min(65536, con))
                if not chunk:
                    break
                handler.wfile.write(chunk)
                con -= len(chunk)
    return True


def _float_cskh(lang: str = "vi") -> str:
    label = _esc(_t(lang, "cskh"))
    return (f'<a class="float-cskh no-print" href="{CSKH_URL}" target="_blank" '
            f'rel="noopener noreferrer" title="{label}">{label}</a>')


def _js_chia_se(lang: str = "vi") -> str:
    copied = json.dumps(_t(lang, "share_copied"), ensure_ascii=False)
    prompt = json.dumps(_t(lang, "share_prompt"), ensure_ascii=False)
    return (
        "\n<script>\nfunction chiaSe(btn){\n"
        "  var url=location.href;\n"
        "  var done=function(){\n"
        f"    var old=btn.textContent; btn.textContent={copied};\n"
        "    setTimeout(function(){btn.textContent=old;},1800);\n"
        "  };\n"
        "  if(navigator.clipboard&&window.isSecureContext){\n"
        "    navigator.clipboard.writeText(url).then(done).catch(function(){\n"
        f"      window.prompt({prompt},url);\n"
        "    });\n"
        "  }else{\n"
        f"    window.prompt({prompt},url);\n"
        "  }\n"
        "  return false;\n"
        "}\nfunction guiTelegram(){\n"
        "  window.open('https://t.me/share/url?url='+\n"
        "    encodeURIComponent(location.href),'_blank');\n"
        "  return false;\n"
        "}\n</script>\n")


def _lightbox_html(lang: str = "vi") -> str:
    open_post = _esc(_t(lang, "tg_open_post"))
    close = _esc(_t(lang, "lightbox_close"))
    return f"""
<div class="lightbox" id="lightbox"
     onclick="if(event.target===this){{dongAnh();}}">
  <div class="lightbox-inner">
    <img id="lightbox-img" alt="">
    <div class="lightbox-bar">
      <a id="lightbox-link" href="#" target="_blank"
         rel="noopener noreferrer">{open_post}</a>
      <button type="button" onclick="dongAnh()">{close}</button>
    </div>
  </div>
</div>
<script>
function moAnh(el){{
  var lb=document.getElementById('lightbox');
  if(!lb)return true;
  document.getElementById('lightbox-img').src=
    el.getAttribute('data-src')||el.getAttribute('href');
  document.getElementById('lightbox-link').href=
    el.getAttribute('href')||'#';
  lb.classList.add('open');
  document.body.style.overflow='hidden';
  return false;
}}
function dongAnh(){{
  var lb=document.getElementById('lightbox');
  if(lb)lb.classList.remove('open');
  document.body.style.overflow='';
}}
document.addEventListener('keydown',function(e){{
  if(e.key==='Escape')dongAnh();
}});
</script>
"""



def _esc(value) -> str:
    return html.escape(str(value or ""), quote=True)


def _lay_du_lieu(ma: str):
    now = time.time()
    item = _CACHE.get(ma)
    if item and now - item[0] < CACHE_TTL:
        return item[1]
    dong, r = doc_dong(ma)
    if len(_CACHE) >= 200:
        for k, (ts, _) in list(_CACHE.items()):
            if now - ts >= CACHE_TTL:
                _CACHE.pop(k, None)
        if len(_CACHE) >= 300:
            _CACHE.clear()
    _CACHE[ma] = (now, (dong, r))
    return dong, r


def _thanh_ngon_ngu(ma: str, lang: str) -> str:
    items = []
    for code, label in NGON_NGU.items():
        active = " active" if code == lang else ""
        items.append(
            f'<a class="{active.strip()}" data-lang="{code}" '
            f'href="/bao-cao/{quote(ma)}?lang={code}" '
            f'onclick="nhoNgonNgu(this)">{label}</a>')
    return "".join(items)


def _item(label, value) -> str:
    text = str(value or "")
    if text.startswith(("http://", "https://")):
        val = (f'<a href="{_esc(text)}" target="_blank" '
               f'rel="noopener noreferrer">{_esc(text)}</a>')
    else:
        val = _esc(text)
    return (f'<div class="item"><span class="label">{_esc(label)}</span>'
            f'<span class="value">{val}</span></div>')


def _bang(header, rows, start: int, lang: str) -> str:
    out = ["<table><thead><tr>"]
    for i in (0, 1, 3):
        h = header[i] if i < len(header) else ""
        out.append(f"<th>{_esc(h)}</th>")
    out.append("</tr></thead><tbody>")
    for row in rows:
        cells = (row[start:start + 4] + [""] * 4)[:4]
        if not any(cells):
            continue
        res = str(cells[3]).strip()
        if "🟢" in res:
            cls = "ok"
        elif "🔴" in res:
            cls = "bad"
        elif "🟡" in res:
            cls = "mid"
        else:
            cls = ""
        if res:
            if " " in res:
                icon, nhan = res.split(" ", 1)
            else:
                icon, nhan = "", res
            icon_html = (f'<span class="res-icon">{_esc(icon)}</span> '
                         if icon else "")
            res_html = (f'<td class="res {cls}">{icon_html}'
                        f'{_esc(nhan)}</td>')
        else:
            res_html = '<td class="res"></td>'
        out.append("<tr>")
        out.append(f'<td class="num">{_esc(cells[0])}</td>')
        out.append(f"<td>{_esc(cells[1])}</td>")
        out.append(res_html)
        out.append("</tr>")
    out.append("</tbody></table>")
    return "".join(out)


def _gia_tri(value, la_link: bool = False) -> str:
    text = str(value or "")
    if la_link and text.startswith("http"):
        return (f'<a href="{_esc(text)}" target="_blank" '
                f'rel="noopener noreferrer">{_esc(text)}</a>')
    return _esc(text)


def _the_tg_photo(ma: str, kenh: str, mid: int, lang: str = "vi") -> str:
    link = f"https://t.me/{kenh}/{mid}"
    src = f"/anh-tg/{kenh}/{mid}"
    onerr = "onerror=\"this.closest('.tg-photo').style.display='none'\""
    alt = _esc(_t(lang, "photo_alt", code=f"{ma} - {mid}"))
    return (
        f'<a class="tg-photo" href="{link}" target="_blank" '
        f'rel="noopener noreferrer" data-src="{src}" '
        f'onclick="return moAnh(this);">'
        f'<img src="{src}" loading="lazy" '
        f'alt="{alt}" {onerr}></a>')


def _muc_do_available(ty_le: float):
    if ty_le >= 80:
        return "🟢", "lvl_great"
    if ty_le >= 50:
        return "🔵", "lvl_steady"
    if ty_le >= 20:
        return "🟡", "lvl_mid"
    return "🔴", "lvl_low"


def _thong_ke_available(ma: str) -> dict:
    """Thống kê số ngày Available theo tháng từ lúc bắt đầu làm.

    Một ngày được tính là Available khi lần cập nhật cuối trong ngày
    (phần tử đầu tiên của lịch sử trong ngày) có trạng thái Available.
    """
    try:
        ds, _ = du_lieu_len_ca.tong_hop()
    except Exception:  # noqa: BLE001
        ds = []
    ma_ch = du_lieu_len_ca.chuan_ma(ma)
    nv = next((x for x in ds
               if du_lieu_len_ca.chuan_ma(x.get("code")) == ma_ch), None)
    hist = nv.get("history", []) if nv else []
    hom_nay = datetime.now(du_lieu_len_ca.TZ_MANILA).date()
    theo_ngay = {}
    for h in hist:
        ngay = h.get("ngay") or ""
        if not ngay or ngay in theo_ngay:
            continue
        try:
            d = date.fromisoformat(ngay)
        except ValueError:
            continue
        if d > hom_nay:
            continue
        la_av = h.get("status", "").strip().lower() == "available"
        theo_ngay[ngay] = (d, la_av)
    if not theo_ngay:
        return {
            "co_du_lieu": False, "months": [], "max_cnt": 0,
            "ngay_available": 0, "tong_ngay": 0, "ty_le": 0,
            "bat_dau": "", "best": None,
        }
    cac_ngay = sorted(theo_ngay.values(), key=lambda x: x[0])
    bat_dau = cac_ngay[0][0]
    tong_ngay = (hom_nay - bat_dau).days + 1
    dem_thang = {}
    for d, la_av in cac_ngay:
        if la_av:
            key = f"{d.year:04d}-{d.month:02d}"
            dem_thang[key] = dem_thang.get(key, 0) + 1
    thang_list = []
    y, m = bat_dau.year, bat_dau.month
    while (y, m) <= (hom_nay.year, hom_nay.month) and len(thang_list) < 120:
        key = f"{y:04d}-{m:02d}"
        if m == 12:
            ny, nm = y + 1, 1
        else:
            ny, nm = y, m + 1
        dau_thang = date(y, m, 1)
        cuoi_thang = date(ny, nm, 1) - timedelta(days=1)
        seg_dau = max(dau_thang, bat_dau)
        seg_cuoi = min(cuoi_thang, hom_nay)
        da_qua = ((seg_cuoi - seg_dau).days + 1
                  if seg_cuoi >= seg_dau else 0)
        so_ngay = dem_thang.get(key, 0)
        ty_le = round(so_ngay * 100.0 / da_qua, 1) if da_qua else 0
        thang_list.append({
            "key": key, "label": f"{m:02d}/{y}", "so_ngay": so_ngay,
            "da_qua": da_qua, "ty_le": ty_le,
        })
        y, m = ny, nm
    tong_av = sum(x["so_ngay"] for x in thang_list)
    max_cnt = max((x["so_ngay"] for x in thang_list), default=0)
    best = max(thang_list, key=lambda x: (x["so_ngay"], x["key"]),
               default=None)
    if best and best["so_ngay"] <= 0:
        best = None
    return {
        "co_du_lieu": True, "months": thang_list, "max_cnt": max_cnt,
        "ngay_available": tong_av, "tong_ngay": tong_ngay,
        "ty_le": round(tong_av * 100.0 / tong_ngay, 1) if tong_ngay else 0,
        "bat_dau": bat_dau.strftime("%d/%m/%Y"), "best": best,
    }


def _bieu_do_available(ma: str, lang: str = "vi") -> str:
    st = _thong_ke_available(ma)
    if not st["co_du_lieu"]:
        return (
            '  <section class="card chart-card">\n'
            f'    <h2>{_esc(_t(lang, "stat_avail_title"))}</h2>\n'
            f'    <p class="note">{_esc(_t(lang, "no_history"))}</p>\n'
            '  </section>')
    max_cnt = max(1, st["max_cnt"])
    don_vi = _t(lang, "day_unit")
    bars = []
    rows = []
    for i, x in enumerate(st["months"], 1):
        if x["so_ngay"]:
            pct = max(4, round(x["so_ngay"] * 100.0 / max_cnt))
            cls = "bar-fill"
        else:
            pct, cls = 3, "bar-fill zero"
        tip = f"{x['label']}: {x['so_ngay']} {don_vi} ({x['ty_le']}%)"
        bars.append(
            f'<div class="bar-col" title="{_esc(tip)}">'
            f'<div class="bar-val">{x["so_ngay"]}</div>'
            f'<div class="bar-track"><div class="{cls}" '
            f'style="height:{pct}%"></div></div>'
            f'<div class="bar-lbl">{x["label"]}</div></div>')
        em, lk = _muc_do_available(x["ty_le"])
        rows.append(
            f'<tr><td class="num">{i}</td><td>{x["label"]}</td>'
            f'<td class="num"><b>{x["so_ngay"]}</b> {_esc(don_vi)}</td>'
            f'<td class="num">{x["da_qua"]}</td>'
            f'<td class="num">{x["ty_le"]}%</td>'
            f'<td><span class="lvl">{em} {_esc(_t(lang, lk))}</span></td></tr>')
    best = st["best"]
    best_txt = (f'{best["label"]} ({best["so_ngay"]} {don_vi})'
                if best else "—")
    return f"""  <section class="card chart-card">
    <h2>{_esc(_t(lang, "stat_avail_title"))}</h2>
    <p class="note">{_esc(_t(lang, "stat_avail_desc"))}</p>
    <div class="stats">
      <span class="stat">{_esc(_t(lang, "stat_start"))} <b>{st['bat_dau']}</b></span>
      <span class="stat">{_esc(_t(lang, "stat_total_days"))} <b>{st['ngay_available']}</b></span>
      <span class="stat">{_esc(_t(lang, "stat_rate"))} <b>{st['ty_le']}%</b></span>
      <span class="stat">{_esc(_t(lang, "stat_best_month"))} <b>{_esc(best_txt)}</b></span>
    </div>
    <div class="chart-bars">{''.join(bars)}</div>
    <p class="note">{_esc(_t(lang, "chart_rule"))}</p>
    <div class="chart-table-wrap">
      <table class="chart-table">
        <thead><tr>
          <th>{_esc(_t(lang, "th_no"))}</th>
          <th>{_esc(_t(lang, "th_month"))}</th>
          <th>{_esc(_t(lang, "th_days"))}</th>
          <th>{_esc(_t(lang, "th_elapsed"))}</th>
          <th>{_esc(_t(lang, "th_rate"))}</th>
          <th>{_esc(_t(lang, "th_level"))}</th>
        </tr></thead>
        <tbody>{''.join(rows)}</tbody>
      </table>
    </div>
  </section>"""


def _tt_an_toan(ma: str, visitor: str = "") -> dict:
    try:
        return tuong_tac.lay_trang_thai(ma, visitor)
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        return {
            "counts": {k: 0 for k in tuong_tac.REACTIONS}, "tong": 0,
            "cua_toi": "", "luu_count": 0, "da_luu": False,
        }


def _ma_truoc_sau(ma: str):
    try:
        ds, _ = du_lieu_len_ca.tong_hop()
    except Exception:  # noqa: BLE001
        ds = []
    codes = [str(nv.get("code")) for nv in ds if nv.get("code")]
    if not codes:
        return "", ""
    if ma in codes:
        i = codes.index(ma)
        return codes[i - 1] if i > 0 else codes[-1], codes[(i + 1) % len(codes)]
    try:
        mnum = int(str(ma))
        nums = sorted((int(c), c) for c in codes if c.isdigit())
        if nums:
            truoc = [c for n, c in nums if n < mnum]
            sau = [c for n, c in nums if n > mnum]
            return ((truoc[-1] if truoc else nums[-1][1]),
                    (sau[0] if sau else nums[0][1]))
    except ValueError:
        pass
    return codes[-1], codes[0]


def _thanh_tac_vu(ma: str, lang: str, tt: dict, so_da_luu: int,
                  truoc: str, sau: str) -> str:
    nut = []
    if truoc:
        nut.append(
            f'<a class="btn" href="/bao-cao/{quote(truoc)}?lang={lang}" '
            f'title="{_esc(_t(lang, "prev_tip"))}">'
            f'← {_esc(_t(lang, "prev_staff"))} '
            f'<small>{_esc(truoc)}</small></a>')
    if sau:
        nut.append(
            f'<a class="btn" href="/bao-cao/{quote(sau)}?lang={lang}" '
            f'title="{_esc(_t(lang, "next_tip"))}">'
            f'{_esc(_t(lang, "next_staff"))} → '
            f'<small>{_esc(sau)}</small></a>')
    luu = bool(tt.get("da_luu"))
    nut.append(
        f'<button type="button" class="btn save-btn{" active" if luu else ""}" '
        f'id="btn-luu" data-ma="{_esc(ma)}" '
        f'data-da-luu="{"1" if luu else "0"}" '
        f'data-nhan-luu="{_esc(_t(lang, "save_later"))}" '
        f'data-nhan-da-luu="{_esc(_t(lang, "saved_ok"))}" '
        f'onclick="luuXemSau(this)">'
        f'{_esc(_t(lang, "saved_ok" if luu else "save_later"))}</button>')
    nut.append(
        f'<a class="btn" id="link-da-luu" '
        f'href="{_esc(_url("/bao-cao/da-luu", lang))}">'
        f'{_esc(_t(lang, "saved_link_fmt", n=so_da_luu))}</a>')
    return '  <div class="action-bar no-print">' + "".join(nut) + "</div>"


def _khoi_cam_xuc(ma: str, lang: str, tt: dict) -> str:
    nut = []
    for code, emoji in tuong_tac.REACTIONS.items():
        n = tt["counts"].get(code, 0)
        active = " active" if tt.get("cua_toi") == code else ""
        label = _t(lang, "react_" + code)
        nut.append(
            f'<button type="button" class="react-btn{active}" '
            f'data-reaction="{code}" onclick="thaCamXuc(this)">'
            f'<span class="react-emoji">{emoji}</span> '
            f'{_esc(label)} <b class="react-count" data-count="{code}">'
            f'{n if n else ""}</b></button>')
    phan = []
    for code, emoji in tuong_tac.REACTIONS.items():
        n = tt["counts"].get(code, 0)
        if n:
            phan.append(
                f"{emoji} {_esc(_t(lang, 'react_' + code))}: <b>{n}</b>")
    if phan:
        tom_tat = _esc(_t(lang, "react_total_label")) + ": " + " · ".join(phan)
    else:
        tom_tat = _esc(_t(lang, "react_none"))
    if tt.get("cua_toi") in tuong_tac.REACTIONS:
        code = tt["cua_toi"]
        tom_tat += (f" · {_esc(_t(lang, 'react_my'))}: "
                    f"{tuong_tac.REACTIONS[code]} "
                    f"{_esc(_t(lang, 'react_' + code))}")
    if tt.get("luu_count"):
        tom_tat += (f" · 🔖 {_esc(_t(lang, 'react_save_label'))}: "
                    f"<b>{tt['luu_count']}</b>")
    return f"""  <section class="card react-card no-print">
    <h2>{_esc(_t(lang, 'react_title'))}</h2>
    <p class="note">{_esc(_t(lang, 'react_desc'))}</p>
    <div class="react-buttons" data-ma="{_esc(ma)}">{''.join(nut)}</div>
    <div class="react-summary" id="react-summary">{tom_tat}</div>
  </section>"""


def _trang_da_luu(visitor: str, lang: str = "vi") -> str:
    try:
        codes = tuong_tac.ds_da_luu(visitor)
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        codes = []
    try:
        trang_list = tuong_tac.ds_trang(visitor)
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        trang_list = []
    try:
        ds, _ = du_lieu_len_ca.tong_hop()
    except Exception:  # noqa: BLE001
        ds = []
    nv_map = {str(nv.get("code")): nv for nv in ds}
    cards = []
    for code in codes:
        nv = nv_map.get(code)
        if nv:
            cards.append(_the_nhan_vien(nv, lang))
        else:
            cards.append(
                f'<div class="card"><span class="staff-code">{_esc(code)}</span> '
                f'· <a href="{_esc(_url("/bao-cao/" + quote(code), lang))}">'
                f'{_esc(_t(lang, "view_report"))}</a></div>')
    if cards:
        cards_html = "".join(cards)
    else:
        cards_html = f'<div class="card">{_esc(_t(lang, "saved_empty"))}</div>'
    trang_rows = []
    for x in trang_list:
        path = str(x.get("duong_dan") or "/")
        tieu_de = str(x.get("tieu_de") or path)
        luc = str(x.get("luc") or "")
        trang_rows.append(
            f'<div class="saved-page-row">'
            f'<a href="{_esc(path)}">{_esc(tieu_de)}</a>'
            f'<small>{_esc(luc)} · {_esc(path)}</small></div>')
    if trang_rows:
        trang_html = ('<div class="saved-pages">'
                      + "".join(trang_rows) + '</div>')
    else:
        trang_html = (f'<p class="note">'
                      f'{_esc(_t(lang, "saved_pages_empty"))}</p>')
    top = _thanh_tren(
        "saved", lang,
        lambda c: _url("/bao-cao/da-luu", c),
        _url("/bao-cao/da-luu", lang))
    return f"""<!doctype html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{_esc(_t(lang, 'saved_title'))}</title>
<style>{CSS}</style>
</head>
<body>
<main class="page">
{top}
  <header class="head">
    <h1>📚 {_esc(_t(lang, 'saved_title'))}</h1>
    <p>{_esc(_t(lang, 'saved_desc'))}</p>
  </header>
  <section class="card">
    <h2>{_esc(_t(lang, 'saved_pages_h2'))}</h2>
    {trang_html}
  </section>
  <section class="card">
    <h2>{_esc(_t(lang, 'saved_reports_h2'))}</h2>
    <div class="grid" id="grid">{cards_html}</div>
  </section>
  <p class="foot">{_esc(_t(lang, 'foot'))}</p>
  {_float_cskh(lang)}
</main>
{JS_TRANG_CHU}
{JS_LUU_NGON_NGU}
</body>
</html>"""


def tao_html(ma: str, lang: str = "vi", visitor: str = "") -> str:
    if lang not in LANG:
        lang = "vi"
    dong, r = _lay_du_lieu(ma)
    rows = dung_trang_mot(ma, dong, r, lang)

    profile = []
    for i in range(4, 9):
        row = rows[i]
        if row[0]:
            profile.append(_item(row[0], row[1]))
        if len(row) > 5 and row[4]:
            profile.append(_item(row[4], row[5]))

    available_section = _bieu_do_available(ma, lang)
    truoc, sau = _ma_truoc_sau(ma)
    tt = _tt_an_toan(ma, visitor)
    try:
        so_da_luu = len(tuong_tac.ds_da_luu(visitor))
    except Exception:  # noqa: BLE001
        so_da_luu = 0
    thanh_tac_vu = _thanh_tac_vu(ma, lang, tt, so_da_luu, truoc, sau)
    khoi_cam_xuc = _khoi_cam_xuc(ma, lang, tt)
    header = rows[11][0:4]
    dich_vu = rows[12:24]

    price_html = _esc(rows[32][2]).replace("\n", "<br>")
    try:
        anh, anh_2 = du_lieu_len_ca.anh_theo_ma(ma)
    except Exception:  # noqa: BLE001
        anh, anh_2 = "", ""
    if anh or anh_2:
        avatar_alt = _esc(_t(lang, "photo_alt", code=ma))
        avatar_html = (
            f'<a href="/anh/{quote(ma)}/1" target="_blank" '
            f'rel="noopener"><img class="report-photo" '
            f'src="/anh/{quote(ma)}/1" loading="lazy" '
            f'alt="{avatar_alt}"></a>')
    else:
        avatar_html = '<span class="report-photo ph">👤</span>'
    try:
        tg_ids = du_lieu_len_ca.anh_tg_theo_ma(ma)
    except Exception:  # noqa: BLE001
        tg_ids = []
    tg_link = ""
    for x in (anh, anh_2):
        if x and x.startswith("http"):
            tg_link = x
            break
    if not tg_link and tg_ids:
        k0, id0 = tg_ids[0]
        tg_link = f"https://t.me/{k0}/{id0}"
    tg_buttons = ""
    if tg_link:
        tg_buttons += (
            f'<a class="tg-link" href="{_esc(tg_link)}" target="_blank" '
            f'rel="noopener noreferrer">'
            f'{_esc(_t(lang, "tg_open_post"))}</a>')
    if tg_ids:
        tg_buttons += (
            f'<a class="tg-link" href="#gallery">'
            f'{_esc(_t(lang, "tg_all_photos", n=len(tg_ids)))}</a>')
    if tg_ids:
        tg_items = "".join(
            _the_tg_photo(ma, k, mid, lang) for k, mid in tg_ids)
        gallery_html = (
            '  <section class="card" id="gallery">\n'
            f'    <h2>{_esc(_t(lang, "tg_gallery_h2", n=len(tg_ids)))}</h2>\n'
            f'    <p class="note">{_esc(_t(lang, "tg_gallery_note"))}</p>\n'
            f'    <div class="tg-grid">{tg_items}</div>\n'
            '  </section>')
    else:
        gallery_html = ""

    return f"""<!doctype html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{_esc(rows[0][0])}</title>
<style>{CSS}</style>
</head>
<body>
<main class="page">
  <div class="top">
    <div class="langs">{_thanh_ngon_ngu(ma, lang)}</div>
    <div class="langs no-print">
      <a href="{_esc(_url('/', lang))}">{_esc(_t(lang, 'nav_home'))}</a>
      <a href="{_esc(_url('/available', lang))}">{_esc(_t(lang, 'nav_avail'))}</a>
      <a href="{_esc(_url('/trang-chu-anh', lang))}">{_esc(_t(lang, 'nav_photos'))}</a>
      <a href="{_esc(_url('/bao-cao', lang))}">{_esc(_t(lang, 'nav_change_code'))}</a>
      <a href="{_esc(_url('/bao-cao/da-luu', lang))}">{_esc(_t(lang, 'nav_saved'))}</a>
      <a href="/bao-cao/{quote(ma)}?lang={lang}">{_esc(_t(lang, 'refresh'))}</a>
      <a href="#" onclick="return chiaSe(this);">{_esc(_t(lang, 'nav_share'))}</a>
      <a href="#" onclick="return guiTelegram();">{_esc(_t(lang, 'nav_tg'))}</a>
      <a href="#" onclick="window.print();return false;">{_esc(_t(lang, 'nav_print'))}</a>
    </div>
  </div>

  <header class="head">
    <div class="head-flex">
      {avatar_html}
      <div>
        <h1>{_esc(rows[0][0])}</h1>
        <p>{_esc(rows[1][0])}</p>
        {tg_buttons}
      </div>
    </div>
  </header>

  {thanh_tac_vu}
  {khoi_cam_xuc}

  <section class="card">
    <h2>{_esc(rows[3][0])}</h2>
    <div class="profile">{''.join(profile)}</div>
  </section>

  {available_section}

  <section class="card">
    <h2>{_esc(rows[10][0])}</h2>
    <div class="two">
      <div>{_bang(header, dich_vu, 0, lang)}</div>
      <div>{_bang(header, dich_vu, 4, lang)}</div>
    </div>
  </section>

  {gallery_html}

  <section class="card summary">
    <h2>{_esc(rows[25][0])}</h2>
    <div class="price"><b>{_esc(rows[32][0])}:</b><br>{price_html}</div>
  </section>

  <p class="foot">{_esc(_t(lang, 'foot'))}</p>
  {_float_cskh(lang)}
</main>
{_lightbox_html(lang)}
{_js_chia_se(lang)}
{JS_LUU_NGON_NGU}
{_js_tuong_tac(lang)}
<script>setTimeout(function(){{location.reload();}},300000);</script>
</body>
</html>"""


def tao_json(ma: str, lang: str = "vi") -> dict:
    if lang not in LANG:
        lang = "vi"
    dong, r = _lay_du_lieu(ma)
    rows = dung_trang_mot(ma, dong, r, lang)

    profile = []
    for i in range(4, 9):
        row = rows[i]
        if row[0]:
            profile.append({"label": row[0], "value": row[1]})
        if len(row) > 5 and row[4]:
            profile.append({"label": row[4], "value": row[5]})

    services = []
    for row in rows[12:24]:
        for start, block in ((0, "left"), (4, "right")):
            cells = (row[start:start + 4] + [""] * 4)[:4]
            if not any(cells):
                continue
            services.append({
                "no": cells[0], "service": cells[1], "answer": cells[2],
                "result": cells[3], "block": block,
            })

    summary = [{"label": rows[i][0], "value": rows[i][2]}
               for i in range(26, 30)]
    return {
        "code": ma,
        "language": lang,
        "available_stats": _thong_ke_available(ma),
        "source_tab": "SERVICE LIST",
        "source_row": dong,
        "title": rows[0][0],
        "subtitle": rows[1][0],
        "profile": profile,
        "services": services,
        "summary": summary,
        "warning": rows[30][2],
        "source_url": rows[31][2],
        "note": rows[32][2],
    }


JS_TRANG_CHU = """
<script>
(function(){
  var q=document.getElementById('q');
  var cards=[].slice.call(document.querySelectorAll('.staff'));
  var filter='all';
  var photo='all';
  var location='__all__';
  var timeFilter='all';
  var activeLoc=document.querySelector('[data-loc].active');
  if(activeLoc)location=activeLoc.getAttribute('data-loc');
  function cutOff(tg){
    var now=new Date();
    if(tg==='24h')return now.getTime()/1000-24*3600;
    if(tg==='36h')return now.getTime()/1000-36*3600;
    if(tg==='48h')return now.getTime()/1000-48*3600;
    if(tg==='tuan'){
      var x=new Date(now.getFullYear(),now.getMonth(),now.getDate());
      var wd=(x.getDay()+6)%7;
      x.setDate(x.getDate()-wd);
      return x.getTime()/1000;
    }
    if(tg==='thang'){
      return new Date(now.getFullYear(),now.getMonth(),1).getTime()/1000;
    }
    return 0;
  }
  function apply(){
    var text=(q&&q.value||'').trim().toLowerCase();
    var cut=cutOff(timeFilter);
    var n=0;
    cards.forEach(function(c){
      var okQ=!text||(c.getAttribute('data-search')||'').indexOf(text)>=0;
      var okF;
      if(filter==='stale'){
        okF=c.getAttribute('data-stale')==='1';
      }else{
        okF=filter==='all'||c.getAttribute('data-status')===filter;
      }
      var okP=photo==='all'||c.getAttribute('data-photo')===photo;
      var okL=location==='__all__'||c.getAttribute('data-location')===location;
      var last=parseFloat(c.getAttribute('data-last')||'0')||0;
      var okT=timeFilter==='all'||(last>0&&last>=cut);
      var show=okQ&&okF&&okP&&okL&&okT;
      c.style.display=show?'':'none';
      if(show)n++;
    });
    var el=document.getElementById('count');
    if(el)el.textContent=n;
    var empty=document.getElementById('empty-filter');
    if(empty)empty.style.display=(n===0&&cards.length)?'':'none';
  }
  if(q)q.addEventListener('input',apply);
  function bind(sel,attr,setter){
    [].slice.call(document.querySelectorAll(sel)).forEach(function(b){
      b.addEventListener('click',function(){
        [].slice.call(document.querySelectorAll(sel)).forEach(function(x){
          x.classList.remove('active');
        });
        b.classList.add('active');
        setter(b.getAttribute(attr));
        apply();
      });
    });
  }
  bind('[data-f]','data-f',function(v){filter=v;});
  bind('[data-p]','data-p',function(v){photo=v;});
  bind('[data-loc]','data-loc',function(v){location=v;});
  bind('[data-tg]','data-tg',function(v){timeFilter=v;});
  [].slice.call(document.querySelectorAll('[data-reset]')).forEach(function(b){
    b.addEventListener('click',function(){
      filter='all';photo='all';location='__all__';timeFilter='all';
      [].slice.call(document.querySelectorAll(
        '[data-f],[data-p],[data-loc],[data-tg]'))
        .forEach(function(x){x.classList.remove('active');});
      [].slice.call(document.querySelectorAll(
        '[data-f="all"],[data-p="all"],[data-loc="__all__"],[data-tg="all"]'))
        .forEach(function(x){x.classList.add('active');});
      apply();
    });
  });
  apply();
})();
</script>
"""

JS_AVAIL_LOC = """
<script>
(function(){
  function capNhat(loc){
    [].slice.call(document.querySelectorAll('a[href^="/available"]'))
      .forEach(function(a){
        var u=new URL(a.getAttribute('href'),location.origin);
        if(loc==='__all__'||!loc)u.searchParams.delete('loc');
        else u.searchParams.set('loc',loc);
        a.setAttribute('href',u.pathname+u.search+u.hash);
      });
    [].slice.call(document.querySelectorAll('input[name="loc"]'))
      .forEach(function(i){i.value=(loc==='__all__'||!loc)?'':loc;});
    var cur=new URL(location.href);
    if(loc==='__all__'||!loc)cur.searchParams.delete('loc');
    else cur.searchParams.set('loc',loc);
    if(window.history&&history.replaceState){
      history.replaceState(null,'',cur.pathname+cur.search+cur.hash);
    }
  }
  [].slice.call(document.querySelectorAll('[data-loc]')).forEach(function(b){
    if(b.tagName==='BUTTON'){
      b.addEventListener('click',function(){
        capNhat(b.getAttribute('data-loc'));
      });
    }
  });
  var act=document.querySelector('[data-loc].active');
  if(act)capNhat(act.getAttribute('data-loc'));
})();
</script>
"""

JS_TUONG_TAC = """
<script>
function _khachId(){
  var m=document.cookie.match(/(?:^|;\\s*)visitor_id=([A-Za-z0-9_-]+)/);
  if(m)return m[1];
  var v='k'+Math.random().toString(36).slice(2)+Date.now().toString(36);
  document.cookie='visitor_id='+v+'; path=/; max-age=31536000; SameSite=Lax';
  return v;
}
var TT_CFG=__TT_CFG__;
function _veTrangThai(tt){
  var khung=document.querySelector('.react-buttons');
  if(khung){
    var counts=tt.counts||{};
    Object.keys(TT_CFG.reactions).forEach(function(k){
      var el=khung.querySelector('[data-count="'+k+'"]');
      if(el)el.textContent=counts[k]?counts[k]:'';
      var b=khung.querySelector('[data-reaction="'+k+'"]');
      if(b)b.classList.toggle('active', tt.cua_toi===k);
    });
  }
  var sum=document.getElementById('react-summary');
  if(sum){
    var counts2=tt.counts||{};
    var parts=[];
    Object.keys(TT_CFG.reactions).forEach(function(k){
      var n=counts2[k]||0;
      if(n>0){var r=TT_CFG.reactions[k]; parts.push(r.emoji+' '+r.label+': <b>'+n+'</b>');}
    });
    var s=parts.length?(TT_CFG.tong+': '+parts.join(' · ')):TT_CFG.none;
    if(tt.cua_toi){var rc=TT_CFG.reactions[tt.cua_toi]; if(rc)s+=' · '+TT_CFG.my+': '+rc.emoji+' '+rc.label;}
    if((tt.luu_count||0)>0)s+=' · 🔖 '+TT_CFG.luu+': <b>'+tt.luu_count+'</b>';
    sum.innerHTML=s;
  }
  var btn=document.getElementById('btn-luu');
  if(btn){
    btn.setAttribute('data-da-luu', tt.da_luu?'1':'0');
    btn.classList.toggle('active', !!tt.da_luu);
    btn.innerHTML=tt.da_luu?btn.getAttribute('data-nhan-da-luu'):btn.getAttribute('data-nhan-luu');
  }
  var link=document.getElementById('link-da-luu');
  if(link&&TT_CFG.saved_link)link.innerHTML=TT_CFG.saved_link.replace('{n}', tt.luu_count||0);
}
function _goiTuongTac(viec, giaTri){
  var ma='';
  var khung=document.querySelector('.react-buttons');
  if(khung)ma=khung.getAttribute('data-ma')||'';
  if(!ma){var b=document.getElementById('btn-luu'); if(b)ma=b.getAttribute('data-ma')||'';}
  if(!ma)return Promise.reject();
  var q='ma='+encodeURIComponent(ma)+'&viec='+encodeURIComponent(viec)+
    '&gia_tri='+encodeURIComponent(giaTri)+'&v='+encodeURIComponent(_khachId());
  return fetch('/api/bao-cao/tuong-tac?'+q,{headers:{'Accept':'application/json'}})
    .then(function(r){return r.json();});
}
function thaCamXuc(btn){
  _goiTuongTac('thich',btn.getAttribute('data-reaction')||'').then(function(d){
    if(d&&d.ok)_veTrangThai(d.trang_thai||{}); else alert(TT_CFG.loi);
  }).catch(function(){alert(TT_CFG.loi);});
}
function luuXemSau(btn){
  var da=btn.getAttribute('data-da-luu')==='1';
  _goiTuongTac('luu', da?'bo':'luu').then(function(d){
    if(d&&d.ok)_veTrangThai(d.trang_thai||{}); else alert(TT_CFG.loi);
  }).catch(function(){alert(TT_CFG.loi);});
}
</script>
"""


def _js_tuong_tac(lang: str) -> str:
    cfg = {
        "reactions": {k: {"emoji": v, "label": _t(lang, "react_" + k)}
                      for k, v in tuong_tac.REACTIONS.items()},
        "tong": _t(lang, "react_total_label"),
        "luu": _t(lang, "react_save_label"),
        "none": _t(lang, "react_none"),
        "my": _t(lang, "react_my"),
        "loi": _t(lang, "react_err"),
        "saved_link": _t(lang, "saved_link_fmt"),
    }
    raw = json.dumps(cfg, ensure_ascii=False).replace("</", "<\\/")
    return JS_TUONG_TAC.replace("__TT_CFG__", raw)


def _luc(entry) -> str:
    dt = entry.get("dt")
    if dt:
        return dt.strftime("%d/%m %H:%M")
    return f"{entry.get('date', '')} {str(entry.get('time', ''))[:5]}".strip()


def _epoch(dt) -> int:
    if not dt:
        return 0
    try:
        return int(dt.replace(tzinfo=du_lieu_len_ca.TZ_MANILA).timestamp())
    except Exception:  # noqa: BLE001
        return 0


def _dong_lich_su(entry) -> str:
    emoji, label, _ = du_lieu_len_ca.trang_thai(entry.get("status"))
    loc = entry.get("location", "").strip()
    if loc.lower() in ("", "available", "not available"):
        loc = ""
    phan = [_luc(entry), f"{emoji} {label}"]
    if loc:
        phan.append(loc)
    text = " · ".join(phan)
    return f'<div title="{_esc(text)}">{_esc(text)}</div>'


def _avatar(nv, lang: str = "vi") -> str:
    code = nv["code"]
    if nv.get("anh") or nv.get("anh_2"):
        alt = _esc(_t(lang, "photo_alt", code=code))
        return (f'<img class="avatar" src="/anh/{quote(code)}/1" '
                f'loading="lazy" alt="{alt}">')
    return '<span class="avatar ph" aria-hidden="true">👤</span>'


def _the_nhan_vien(nv, lang: str = "vi") -> str:
    hist = nv.get("history", [])
    if hist:
        hist_html = ('<div class="hist">'
                     + "".join(_dong_lich_su(x) for x in hist[:3])
                     + "</div>")
    else:
        hist_html = (f'<div class="hist-empty">'
                     f'{_esc(_t(lang, "hist_empty"))}</div>')

    meta = f"📍 {_esc(nv['location'])}"
    if nv.get("last_dt"):
        meta += f" · 🕒 {nv['last_dt'].strftime('%d/%m %H:%M')}"
    elif nv.get("last_date"):
        meta += (f" · 🕒 {_esc(nv['last_date'])} "
                 f"{_esc(str(nv.get('last_time', ''))[:5])}")
    else:
        meta += f" · {_esc(_t(lang, 'no_shift'))}"

    action = (_t(lang, "view_report") if nv.get("co_ho_so")
              else _t(lang, "no_profile"))
    canh_bao = (
        f'<div class="warn">{_esc(_t(lang, "stale_warn"))}</div>'
        if nv.get("stale") else "")
    co_anh = "1" if (nv.get("anh") or nv.get("anh_2")) else "0"
    noi_dung = f"""
      <div class="staff-top">
        <div class="staff-head">
          {_avatar(nv, lang)}
          <span class="staff-code">{_esc(nv['code'])}</span>
        </div>
        <span class="badge {nv['status_key']}">{nv['emoji']} {_esc(nv['status'])}</span>
      </div>
      <div class="staff-meta">{meta}</div>
      {canh_bao}
      {hist_html}
      <div class="staff-action">{action}</div>"""
    search = (nv["code"] + " " + nv["location"] + " " +
              nv["status"]).lower()
    data = (f'data-code="{_esc(nv["code"])}" '
            f'data-status="{nv["status_key"]}" '
            f'data-photo="{co_anh}" '
            f'data-location="{_esc(_loc_nhan_vien(nv))}" '
            f'data-last="{_epoch(nv.get("last_dt"))}" '
            f'data-stale="{"1" if nv.get("stale") else "0"}" '
            f'data-search="{_esc(search)}"')
    if nv.get("co_ho_so"):
        return (f'<a class="staff {nv["status_key"]}" '
                f'href="/bao-cao/{quote(nv["code"])}?lang={lang}" '
                f'{data}>{noi_dung}</a>')
    return (f'<div class="staff {nv["status_key"]} disabled" '
            f'{data}>{noi_dung}</div>')


PLACEHOLDER_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="360" height="440">'
    '<rect width="100%" height="100%" rx="12" fill="#f2f2f2"/>'
    '<text x="50%" y="50%" text-anchor="middle" fill="#9aa0a6" '
    'font-size="20" font-family="Arial">Không có ảnh</text></svg>'
).encode("utf-8")

PLACEHOLDER_LOI_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="360" height="440">'
    '<rect width="100%" height="100%" rx="12" fill="#fdeaea"/>'
    '<text x="50%" y="42%" text-anchor="middle" fill="#a80810" '
    'font-size="86" font-weight="700" font-family="Arial">Ảnh</text>'
    '<text x="50%" y="61%" text-anchor="middle" fill="#a80810" '
    'font-size="86" font-weight="700" font-family="Arial">lỗi</text></svg>'
).encode("utf-8")


def _gui_anh(handler, code: str, n: str) -> bool:
    so = int(n) if str(n).isdigit() else 1
    if so not in (1, 2):
        so = 1
    data, ctype = du_lieu_anh.lay_anh(code, so)
    if data is None:
        try:
            anh, anh_2 = du_lieu_len_ca.anh_theo_ma(code)
        except Exception:  # noqa: BLE001
            anh, anh_2 = "", ""
        data = PLACEHOLDER_LOI_SVG if (anh or anh_2) else PLACEHOLDER_SVG
        ctype = "image/svg+xml; charset=utf-8"
    handler.send_response(200)
    handler.send_header("Content-Type", ctype)
    handler.send_header("Content-Length", str(len(data)))
    handler.send_header("Cache-Control", "public, max-age=604800")
    handler.send_header("X-Content-Type-Options", "nosniff")
    handler.end_headers()
    if getattr(handler, "command", "GET") != "HEAD":
        handler.wfile.write(data)
    return True


def _gui_anh_tg(handler, kenh: str, msg_id: str) -> bool:
    if kenh not in KENH_TG_CHO_PHEP:
        return _gui(handler, 404, "not found",
                    "text/plain; charset=utf-8")
    link = f"https://t.me/{kenh}/{msg_id}"
    data, ctype = du_lieu_anh.lay_anh_link(link)
    if data is None:
        return _gui(handler, 404, "image error",
                    "text/plain; charset=utf-8")
    handler.send_response(200)
    handler.send_header("Content-Type", ctype)
    handler.send_header("Content-Length", str(len(data)))
    handler.send_header("Cache-Control", "public, max-age=604800")
    handler.send_header("X-Content-Type-Options", "nosniff")
    handler.end_headers()
    if getattr(handler, "command", "GET") != "HEAD":
        handler.wfile.write(data)
    return True


def _the_nhan_vien_anh(nv, lang: str = "vi") -> str:
    code = nv["code"]
    link = nv.get("anh") or nv.get("anh_2")
    if not link:
        return ""
    src = f"/anh/{quote(code)}/1"
    photo_tip = _esc(_t(lang, "photo_tip"))
    photo_alt = _esc(_t(lang, "photo_alt", code=code))
    photos = (
        f'<div class="photo-grid single">'
        f'<a class="photo-wrap" href="{src}" target="_blank" '
        f'rel="noopener" title="{photo_tip}">'
        f'<img src="{src}" loading="lazy" '
        f'alt="{photo_alt}"></a></div>')

    hist = nv.get("history", [])
    if hist:
        hist_html = ('<div class="hist">'
                     + "".join(_dong_lich_su(x) for x in hist[:3])
                     + "</div>")
    else:
        hist_html = (f'<div class="hist-empty">'
                     f'{_esc(_t(lang, "hist_empty"))}</div>')

    meta = f"📍 {_esc(nv['location'])}"
    if nv.get("last_dt"):
        meta += f" · 🕒 {nv['last_dt'].strftime('%d/%m %H:%M')}"
    elif nv.get("last_date"):
        meta += (f" · 🕒 {_esc(nv['last_date'])} "
                 f"{_esc(str(nv.get('last_time', ''))[:5])}")
    else:
        meta += f" · {_esc(_t(lang, 'no_shift'))}"

    if nv.get("co_ho_so"):
        code_html = (f'<a class="staff-code" '
                     f'href="/bao-cao/{quote(code)}?lang={lang}">'
                     f'{_esc(code)}</a>')
        action = (f'<a class="staff-action" '
                  f'href="/bao-cao/{quote(code)}?lang={lang}">'
                  f'{_esc(_t(lang, "view_report"))}</a>')
    else:
        code_html = f'<span class="staff-code">{_esc(code)}</span>'
        action = (f'<span class="staff-action">'
                  f'{_esc(_t(lang, "no_profile"))}</span>')

    search = (code + " " + nv["location"] + " " + nv["status"]).lower()
    return f"""
    <div class="staff photo-card {nv['status_key']}"
         data-code="{_esc(code)}"
         data-status="{nv['status_key']}"
         data-location="{_esc(_loc_nhan_vien(nv))}"
         data-last="{_epoch(nv.get('last_dt'))}"
         data-search="{_esc(search)}">
      {photos}
      <div class="staff-top">
        {code_html}
        <span class="badge {nv['status_key']}">{nv['emoji']} {_esc(nv['status'])}</span>
      </div>
      <div class="staff-meta">{meta}</div>
      {hist_html}
      {action}
    </div>"""


def _trang_chu_anh(lang: str = "vi") -> str:
    try:
        ds, _ = du_lieu_len_ca.tong_hop()
        ds = [nv for nv in ds if nv.get("anh") or nv.get("anh_2")]
        loi = ""
    except Exception as exc:  # noqa: BLE001
        traceback.print_exc()
        ds = []
        loi = (f'<div class="notice">🔴 Không tải được dữ liệu ảnh: '
               f'{_esc(exc)}</div>')
    stats = {"tong": len(ds)}
    for key in ("available", "not-available", "rest-1", "rest-3",
                "off-duty", "menstruation", "none"):
        stats[key] = sum(1 for x in ds if x["status_key"] == key)
    cards = "".join(_the_nhan_vien_anh(nv, lang) for nv in ds)
    if not cards:
        cards = f'<div class="card">{_esc(_t(lang, "photos_empty"))}</div>'
    top = _thanh_tren(
        "photos", lang,
        lambda code: _url("/trang-chu-anh", code),
        _url("/trang-chu-anh", lang))
    tip = _esc(_t(lang, "chip_tip"))
    reset_tip = _esc(_t(lang, "reset_tip"))
    note = _t(lang, "note_photos", n=len(ds), total=len(ds))
    return f"""<!doctype html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{_esc(_t(lang, 'photos_title'))}</title>
<style>{CSS}</style>
</head>
<body>
<main class="page">
{top}
  <header class="head">
    <h1>{_esc(_t(lang, 'photos_h1'))}</h1>
    <p>{_esc(_t(lang, 'photos_desc'))}</p>
  </header>
  {loi}
  <div class="stats">
    <button type="button" class="stat chip-btn" data-reset="1" title="{reset_tip}">{_esc(_t(lang, 'stat_total'))} <b>{stats['tong']}</b></button>
    <button type="button" class="stat chip-btn" data-f="available" title="{tip}">{_esc(_t(lang, 'stat_avail'))} <b>{stats['available']}</b></button>
    <button type="button" class="stat chip-btn" data-f="not-available" title="{tip}">{_esc(_t(lang, 'stat_not'))} <b>{stats['not-available']}</b></button>
    <button type="button" class="stat chip-btn" data-f="rest-1" title="{tip}">{_esc(_t(lang, 'stat_rest1'))} <b>{stats['rest-1']}</b></button>
    <button type="button" class="stat chip-btn" data-f="rest-3" title="{tip}">{_esc(_t(lang, 'stat_rest3'))} <b>{stats['rest-3']}</b></button>
    <button type="button" class="stat chip-btn" data-f="off-duty" title="{tip}">{_esc(_t(lang, 'stat_off'))} <b>{stats['off-duty']}</b></button>
    <button type="button" class="stat chip-btn" data-f="menstruation" title="{tip}">{_esc(_t(lang, 'stat_men'))} <b>{stats['menstruation']}</b></button>
    <button type="button" class="stat chip-btn" data-f="none" title="{tip}">{_esc(_t(lang, 'stat_none'))} <b>{stats['none']}</b></button>
  </div>
  <section class="card">
    <div class="dash-tools">
      <input id="q" placeholder="{_esc(_t(lang, 'search_ph'))}">
    </div>
    <div class="filters">
      <button class="active" data-f="all">{_esc(_t(lang, 'f_all'))}</button>
      <button data-f="available">{_esc(_t(lang, 'stat_avail'))}</button>
      <button data-f="not-available">{_esc(_t(lang, 'stat_not'))}</button>
      <button data-f="rest-1">{_esc(_t(lang, 'stat_rest1'))}</button>
      <button data-f="rest-3">{_esc(_t(lang, 'stat_rest3'))}</button>
      <button data-f="off-duty">{_esc(_t(lang, 'stat_off'))}</button>
      <button data-f="menstruation">{_esc(_t(lang, 'stat_men'))}</button>
      <button data-f="none">{_esc(_t(lang, 'stat_none'))}</button>
    </div>
    <div class="filters" style="margin-top:8px">
      {_nut_loc_html(_dem_dia_diem(ds), lang)}
    </div>
    <div class="filters" style="margin-top:8px">
      {_nut_thoi_gian_html(lang)}
    </div>
    <p class="note">{note}</p>
  </section>
  <div class="grid" id="grid">{cards}</div>
  <div id="empty-filter" class="card" style="display:none">
    {_esc(_t(lang, 'empty_filter'))}</div>
  <p class="foot">{_esc(_t(lang, 'foot'))}</p>
  {_float_cskh(lang)}
</main>
{JS_TRANG_CHU}
{JS_LUU_NGON_NGU}
</body>
</html>"""


def _ngay_hien(ngay: str) -> str:
    try:
        y, m, d = ngay.split("-")
        return f"{d}/{m}/{y}"
    except ValueError:
        return ngay


def _loc_nhan_vien(nv) -> str:
    return (nv.get("location") or "").strip() or "—"


def _nut_loc_html(locs: dict, lang: str = "vi", active_loc: str = "") -> str:
    active_all = "" if active_loc and active_loc in locs else " active"
    nut = [
        f'<button type="button" class="stat chip-btn{active_all}" '
        f'data-loc="__all__" title="{_esc(_t(lang, "loc_all_tip"))}">'
        f'{_esc(_t(lang, "loc_all"))}</button>']
    for loc, n in sorted(locs.items(), key=lambda x: (-x[1], x[0]))[:12]:
        cls = " active" if loc == active_loc else ""
        nut.append(
            f'<button type="button" class="stat chip-btn{cls}" '
            f'data-loc="{_esc(loc)}" title="{_esc(_t(lang, "loc_tip"))}">'
            f'📍 {_esc(loc)} <b>{n}</b></button>')
    return "".join(nut)


def _nut_thoi_gian_html(lang: str = "vi") -> str:
    nut = [f'<button type="button" class="active" data-tg="all">'
           f'{_esc(_t(lang, "tg_all"))}</button>']
    for code in TG_HOP_LE:
        nut.append(
            f'<button type="button" data-tg="{code}">'
            f'{_esc(_t(lang, "tg_" + code))}</button>')
    return "".join(nut)


def _dem_dia_diem(ds) -> dict:
    locs = {}
    for nv in ds:
        loc = _loc_nhan_vien(nv)
        locs[loc] = locs.get(loc, 0) + 1
    return locs


def _loc_available(nv, entry) -> str:
    loc = entry.get("location", "").strip()
    if loc.lower() in ("", "available", "not available"):
        loc = nv.get("location", "")
    return loc or "—"


def _the_available(nv, entry, lang: str = "vi") -> str:
    code = nv["code"]
    loc = _loc_available(nv, entry)
    gio = (entry["dt"].strftime("%d/%m %H:%M")
           if entry.get("dt") else
           f"{entry.get('date', '')} {str(entry.get('time', ''))[:5]}".strip())
    day_hist = [h for h in nv.get("history", [])
                if h.get("ngay") == entry.get("ngay")][:3]
    if day_hist:
        hist_html = ('<div class="hist">'
                     + "".join(_dong_lich_su(x) for x in day_hist)
                     + "</div>")
    else:
        hist_html = ""
    if nv.get("co_ho_so"):
        tag = "a"
        attrs = f'href="/bao-cao/{quote(code)}?lang={lang}"'
        action = _t(lang, "view_report")
        extra = ""
    else:
        tag = "div"
        attrs = ""
        action = _t(lang, "no_profile")
        extra = " disabled"
    search = (code + " " + loc + " available").lower()
    return f"""
    <{tag} class="staff available{extra}" {attrs}
         data-code="{_esc(code)}" data-status="available"
         data-location="{_esc(loc)}"
         data-search="{_esc(search)}">
      <div class="staff-top">
        <div class="staff-head">
          {_avatar(nv, lang)}
          <span class="staff-code">{_esc(code)}</span>
        </div>
        <span class="badge available">🟢 Available</span>
      </div>
      <div class="staff-meta">📍 {_esc(loc)} · 🕒 {_esc(gio)}</div>
      {hist_html}
      <div class="staff-action">{_esc(action)}</div>
    </{tag}>"""


def _available_theo_moc(ds, bat_dau, ket_thuc):
    ket_qua = []
    for nv in ds:
        entry = next((h for h in nv.get("history", [])
                      if h.get("dt") is not None
                      and bat_dau <= h["dt"] <= ket_thuc), None)
        if (entry
                and entry.get("status", "").strip().lower() == "available"):
            ket_qua.append((nv, entry))
    ket_qua.sort(key=lambda x: (not x[0]["code"].isdigit(),
                                int(x[0]["code"])
                                if x[0]["code"].isdigit()
                                else x[0]["code"]))
    return ket_qua


def _moc_thoi_gian(tg: str):
    now = datetime.now(du_lieu_len_ca.TZ_MANILA).replace(tzinfo=None)
    if tg in ("24h", "36h", "48h"):
        return now - timedelta(hours=int(tg[:-1])), now
    if tg == "tuan":
        dau = now - timedelta(days=now.weekday())
        return dau.replace(hour=0, minute=0, second=0, microsecond=0), now
    dau = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    return dau, now


def _du_lieu_available(parsed, lang: str = "vi"):
    ds, _ = du_lieu_len_ca.tong_hop()
    ngay_list = du_lieu_len_ca.ds_ngay(ds)
    q = parse_qs(parsed.query)
    ngay = (q.get("ngay", [""])[0] or "").strip()
    tu = (q.get("tu", [""])[0] or "").strip()
    den = (q.get("den", [""])[0] or "").strip()
    tg = (q.get("tg", [""])[0] or "").strip().lower()
    if tg not in TG_HOP_LE:
        tg = ""
    loc_chon = (q.get("loc", [""])[0] or "").strip()
    loc_khoang = bool(tu or den) and not tg
    if tg:
        bat_dau, ket_thuc = _moc_thoi_gian(tg)
        ds_av = _available_theo_moc(ds, bat_dau, ket_thuc)
        nhan = _t(lang, "avail_tg_nhan_" + tg)
        mo_ta = _t(lang, "avail_tg_mo_ta_" + tg)
        csv_q = f"tg={quote(tg)}"
    elif loc_khoang:
        if ngay_list:
            if tu not in ngay_list:
                tu = min(ngay_list)
            if den not in ngay_list:
                den = max(ngay_list)
            if tu > den:
                tu, den = den, tu
        else:
            tu = den = ""
        ds_av = (du_lieu_len_ca.available_theo_khoang(ds, tu, den)
                 if tu else [])
        nhan = f"{_ngay_hien(tu) or '—'} → {_ngay_hien(den) or '—'}"
        mo_ta = _t(lang, "avail_mo_ta_range", nhan=nhan)
        csv_q = f"tu={quote(tu)}&den={quote(den)}"
    else:
        if ngay not in ngay_list:
            ngay = ngay_list[0] if ngay_list else ""
        ds_av = (du_lieu_len_ca.available_theo_ngay(ds, ngay)
                 if ngay else [])
        nhan = _ngay_hien(ngay) or "—"
        mo_ta = _t(lang, "avail_mo_ta_day", nhan=nhan)
        csv_q = f"ngay={quote(ngay)}" if ngay else ""
    locs_goc = {_loc_available(nv, e) for nv, e in ds_av}
    if loc_chon and loc_chon not in locs_goc:
        loc_chon = ""
    if loc_chon:
        ds_av = [(nv, e) for nv, e in ds_av
                 if _loc_available(nv, e) == loc_chon]
        csv_q = ((csv_q + "&") if csv_q else "") + f"loc={quote(loc_chon)}"
    return {
        "ngay_list": ngay_list, "ngay": ngay, "tu": tu, "den": den,
        "tg": tg, "loc": loc_chon, "loc_khoang": loc_khoang,
        "ds_av": ds_av, "nhan": nhan, "mo_ta": mo_ta,
        "csv_q": csv_q,
    }


def _trang_available(parsed, lang: str = "vi") -> str:
    try:
        d = _du_lieu_available(parsed, lang)
        ngay_list, ngay, tu, den, tg = (
            d["ngay_list"], d["ngay"], d["tu"], d["den"], d["tg"])
        loc_chon = d.get("loc", "")
        loc_khoang, ds_av = d["loc_khoang"], d["ds_av"]
        nhan, mo_ta, csv_q = d["nhan"], d["mo_ta"], d["csv_q"]
        loi = ""
    except Exception as exc:  # noqa: BLE001
        traceback.print_exc()
        ngay_list, ngay, tu, den, tg = [], "", "", "", ""
        loc_chon = ""
        loc_khoang, ds_av = False, []
        nhan, mo_ta, csv_q = "—", "—", ""
        loi = (f'<div class="notice">🔴 Không tải được dữ liệu: '
               f'{_esc(exc)}</div>')
    cur = {}
    if loc_khoang:
        cur = {"tu": tu, "den": den}
    elif tg:
        cur = {"tg": tg}
    elif ngay:
        cur = {"ngay": ngay}
    if loc_chon:
        cur["loc"] = loc_chon
    extra_loc = {"loc": loc_chon} if loc_chon else {}
    top = _thanh_tren(
        "available", lang,
        lambda code: _url("/available", code, **cur),
        _url("/available", lang, **cur))
    cards = "".join(_the_available(nv, e, lang) for nv, e in ds_av)
    if not cards:
        cards = f'<div class="card">{_esc(_t(lang, "avail_empty"))}</div>'
    options = "".join(
        f'<option value="{_esc(x)}"{" selected" if x == ngay else ""}>'
        f'{_esc(_ngay_hien(x))}</option>' for x in ngay_list)
    tu_sel = tu if loc_khoang else (min(ngay_list) if ngay_list else "")
    den_sel = den if loc_khoang else (max(ngay_list) if ngay_list else "")
    options_tu = "".join(
        f'<option value="{_esc(x)}"{" selected" if x == tu_sel else ""}>'
        f'{_esc(_ngay_hien(x))}</option>' for x in ngay_list)
    options_den = "".join(
        f'<option value="{_esc(x)}"{" selected" if x == den_sel else ""}>'
        f'{_esc(_ngay_hien(x))}</option>' for x in ngay_list)
    csv_href = "/available.csv" + (("?" + csv_q) if csv_q else "")
    locs = {}
    for nv, e in ds_av:
        loc = _loc_available(nv, e)
        locs[loc] = locs.get(loc, 0) + 1
    loc_chips = _nut_loc_html(locs, lang, loc_chon)
    tg_links = [
        f'<a class="btn{"" if tg else " active"}" '
        f'href="{_esc(_url("/available", lang, **extra_loc))}">'
        f'{_esc(_t(lang, "tg_all"))}</a>']
    for code in TG_HOP_LE:
        cls = " active" if tg == code else ""
        tg_links.append(
            f'<a class="btn{cls}" '
            f'href="{_esc(_url("/available", lang, tg=code, **extra_loc))}">'
            f'{_esc(_t(lang, "tg_" + code))}</a>')
    tg_html = "".join(tg_links)
    date_label = _t(lang, "stat_period") if tg else _t(lang, "stat_date")
    note_html = _t(lang, "note_avail", n=len(ds_av), total=len(ds_av),
                   mo_ta=_esc(mo_ta))
    return f"""<!doctype html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{_esc(_t(lang, 'avail_title'))}</title>
<style>{CSS}</style>
</head>
<body>
<main class="page">
{top}
  <header class="head">
    <h1>{_esc(_t(lang, 'avail_h1'))}</h1>
    <p>{_esc(_t(lang, 'avail_desc'))}</p>
  </header>
  {loi}
  <div class="stats">
    <span class="stat">{_esc(_t(lang, 'stat_avail'))} <b>{len(ds_av)}</b></span>
    <span class="stat">{_esc(date_label)} <b>{_esc(nhan)}</b></span>
    {loc_chips}
  </div>
  <section class="card">
    <div class="dash-tools">
      <form method="get" class="form" style="margin:0">
        <input type="hidden" name="lang" value="{lang}">
        <input type="hidden" name="loc" value="{_esc(loc_chon)}">
        <label for="ngay" style="font-weight:700;color:var(--muted)">{_esc(_t(lang, 'avail_one_day'))}</label>
        <select id="ngay" name="ngay" onchange="this.form.submit()">{options}</select>
        <noscript><button class="btn primary" type="submit">Xem</button></noscript>
      </form>
      <a class="btn" href="{_esc(_url('/available', lang))}">{_esc(_t(lang, 'btn_latest'))}</a>
      <a class="btn" href="{csv_href}">{_esc(_t(lang, 'btn_csv'))}</a>
    </div>
    <div class="dash-tools">
      <form method="get" class="form" style="margin:0">
        <input type="hidden" name="lang" value="{lang}">
        <input type="hidden" name="loc" value="{_esc(loc_chon)}">
        <label for="tu" style="font-weight:700;color:var(--muted)">{_esc(_t(lang, 'avail_from'))}</label>
        <select id="tu" name="tu">{options_tu}</select>
        <label for="den" style="font-weight:700;color:var(--muted)">{_esc(_t(lang, 'avail_to'))}</label>
        <select id="den" name="den">{options_den}</select>
        <button class="btn primary" type="submit">{_esc(_t(lang, 'btn_range'))}</button>
      </form>
      <input id="q" placeholder="{_esc(_t(lang, 'search_ph'))}">
    </div>
    <div class="filters no-print" style="margin-top:8px">
      {tg_html}
    </div>
    <p class="note">{note_html}</p>
  </section>
  <div class="grid">{cards}</div>
  <div id="empty-filter" class="card" style="display:none">
    {_esc(_t(lang, 'empty_filter'))}</div>
  <p class="foot">{_esc(_t(lang, 'foot'))}</p>
  {_float_cskh(lang)}
</main>
{JS_TRANG_CHU}
{JS_LUU_NGON_NGU}
{JS_AVAIL_LOC}
</body>
</html>"""


def _trang_chu(lang: str = "vi") -> str:
    try:
        ds, stats = du_lieu_len_ca.tong_hop()
        loi = ""
    except Exception as exc:  # noqa: BLE001
        traceback.print_exc()
        ds = []
        stats = {"tong": 0, "available": 0, "not-available": 0,
                 "rest-1": 0, "rest-3": 0, "off-duty": 0,
                 "menstruation": 0, "none": 0, "stale": 0}
        loi = (f'<div class="notice">🔴 Không tải được dữ liệu lên ca: '
               f'{_esc(exc)}</div>')
    cards = "".join(_the_nhan_vien(nv, lang) for nv in ds)
    if not cards:
        cards = ('<div class="card">Chưa có dữ liệu nhân viên.</div>')
    so_anh = sum(1 for nv in ds if nv.get("anh") or nv.get("anh_2"))
    so_stale = sum(1 for nv in ds if nv.get("stale"))
    top = _thanh_tren("home", lang,
                      lambda code: _url("/", code), _url("/", lang))
    tip = _esc(_t(lang, "chip_tip"))
    reset_tip = _esc(_t(lang, "reset_tip"))
    note = _t(lang, "note_staff", n=len(ds), total=len(ds))
    return f"""<!doctype html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{_esc(_t(lang, 'home_title'))}</title>
<style>{CSS}</style>
</head>
<body>
<main class="page">
{top}
  <header class="head">
    <h1>{_esc(_t(lang, 'home_h1'))}</h1>
    <p>{_esc(_t(lang, 'home_desc'))}</p>
  </header>
  {loi}
  <div class="stats">
    <button type="button" class="stat chip-btn" data-reset="1" title="{reset_tip}">{_esc(_t(lang, 'stat_total'))} <b>{stats['tong']}</b></button>
    <button type="button" class="stat chip-btn" data-f="available" title="{tip}">{_esc(_t(lang, 'stat_avail'))} <b>{stats['available']}</b></button>
    <button type="button" class="stat chip-btn" data-f="not-available" title="{tip}">{_esc(_t(lang, 'stat_not'))} <b>{stats['not-available']}</b></button>
    <button type="button" class="stat chip-btn" data-f="rest-1" title="{tip}">{_esc(_t(lang, 'stat_rest1'))} <b>{stats['rest-1']}</b></button>
    <button type="button" class="stat chip-btn" data-f="rest-3" title="{tip}">{_esc(_t(lang, 'stat_rest3'))} <b>{stats['rest-3']}</b></button>
    <button type="button" class="stat chip-btn" data-f="off-duty" title="{tip}">{_esc(_t(lang, 'stat_off'))} <b>{stats['off-duty']}</b></button>
    <button type="button" class="stat chip-btn" data-f="menstruation" title="{tip}">{_esc(_t(lang, 'stat_men'))} <b>{stats['menstruation']}</b></button>
    <button type="button" class="stat chip-btn" data-f="none" title="{tip}">{_esc(_t(lang, 'stat_none'))} <b>{stats['none']}</b></button>
    <button type="button" class="stat chip-btn" data-p="1" title="{tip}">{_esc(_t(lang, 'stat_photo'))} <b>{so_anh}</b></button>
    <button type="button" class="stat chip-btn" data-f="stale" title="{tip}">{_esc(_t(lang, 'stat_stale'))} <b>{so_stale}</b></button>
  </div>
  <section class="card">
    <div class="dash-tools">
      <input id="q" placeholder="{_esc(_t(lang, 'search_ph'))}">
    </div>
    <div class="filters">
      <button class="active" data-f="all">{_esc(_t(lang, 'f_all'))}</button>
      <button data-f="available">{_esc(_t(lang, 'stat_avail'))}</button>
      <button data-f="not-available">{_esc(_t(lang, 'stat_not'))}</button>
      <button data-f="rest-1">{_esc(_t(lang, 'stat_rest1'))}</button>
      <button data-f="rest-3">{_esc(_t(lang, 'stat_rest3'))}</button>
      <button data-f="off-duty">{_esc(_t(lang, 'stat_off'))}</button>
      <button data-f="menstruation">{_esc(_t(lang, 'stat_men'))}</button>
      <button data-f="none">{_esc(_t(lang, 'stat_none'))}</button>
      <button data-f="stale">{_esc(_t(lang, 'stat_stale'))}</button>
    </div>
    <div class="filters" style="margin-top:8px">
      <button class="active" data-p="all">{_esc(_t(lang, 'p_all'))}</button>
      <button data-p="1">{_esc(_t(lang, 'p1'))}</button>
      <button data-p="0">{_esc(_t(lang, 'p0'))}</button>
    </div>
    <div class="filters" style="margin-top:8px">
      {_nut_loc_html(_dem_dia_diem(ds), lang)}
    </div>
    <div class="filters" style="margin-top:8px">
      {_nut_thoi_gian_html(lang)}
    </div>
    <p class="note">{note}</p>
  </section>
  <div class="grid" id="grid">{cards}</div>
  <div id="empty-filter" class="card" style="display:none">
    {_esc(_t(lang, 'empty_filter'))}</div>
  <p class="foot">{_esc(_t(lang, 'foot'))}</p>
  {_float_cskh(lang)}
</main>
{JS_TRANG_CHU}
{JS_LUU_NGON_NGU}
</body>
</html>"""


def _trang_tra_cuu(lang: str = "vi") -> str:
    top = _thanh_tren("search", lang,
                      lambda code: _url("/bao-cao", code),
                      _url("/bao-cao", lang))
    return f"""<!doctype html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{_esc(_t(lang, 'search_title'))}</title>
<style>{CSS}</style>
</head>
<body>
<main class="page">
{top}
  <header class="head">
    <h1>{_esc(_t(lang, 'search_h1'))}</h1>
    <p>{_esc(_t(lang, 'search_desc'))}</p>
  </header>
  <section class="card">
    <h2>{_esc(_t(lang, 'search_h2'))}</h2>
    <form class="form" onsubmit="event.preventDefault();var m=document.getElementById('ma').value.trim();if(m)location.href='/bao-cao/'+encodeURIComponent(m)+'?lang={lang}';">
      <input id="ma" name="ma" inputmode="numeric" autocomplete="off"
             placeholder="{_esc(_t(lang, 'search_input_ph'))}" autofocus>
      <button class="btn primary" type="submit">{_esc(_t(lang, 'search_btn'))}</button>
    </form>
    <div class="chips">
      <a href="/bao-cao/806?lang=vi">806 · Tiếng Việt</a>
      <a href="/bao-cao/806?lang=en">806 · English</a>
      <a href="/bao-cao/806?lang=zh">806 · 中文</a>
      <a href="/bao-cao/806?lang=ko">806 · 한국어</a>
    </div>
    <p class="note">{_esc(_t(lang, 'search_note'))}</p>
  </section>
  <p class="foot">{_esc(_t(lang, 'foot'))}</p>
  {_float_cskh(lang)}
</main>
{JS_LUU_NGON_NGU}
</body>
</html>"""


def _trang_loi(ma: str, lang: str) -> str:
    tieu_de, noi_dung = LOI.get(lang, LOI["vi"])
    return f"""<!doctype html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{_esc(tieu_de)}</title>
<style>{CSS}</style>
</head>
<body>
<main class="page">
  <div class="top">
    <div class="langs">{_thanh_ngon_ngu(ma, lang)}</div>
    <div class="langs no-print">
      <a href="{_esc(_url('/', lang))}">{_esc(_t(lang, 'nav_home'))}</a>
    </div>
  </div>
  <header class="head">
    <h1>🔴 {_esc(tieu_de)}</h1>
    <p>{_esc(noi_dung.format(ma=ma))}</p>
  </header>
  <section class="card">
    <a class="btn primary" href="{_esc(_url('/bao-cao', lang))}">{_esc(_t(lang, 'back_search'))}</a>
  </section>
  <p class="foot">{_esc(_t(lang, 'foot'))}</p>
  {_float_cskh(lang)}
</main>
{JS_LUU_NGON_NGU}
</body>
</html>"""


def _xuat_csv(handler, parsed) -> bool:
    try:
        d = _du_lieu_available(parsed)
        ds_av = d["ds_av"]
        if d.get("tg"):
            ten = f"tg_{d['tg']}"
        elif d["loc_khoang"]:
            ten = f"{d['tu']}_{d['den']}"
        else:
            ten = d["ngay"]
        ten = (ten or "available").replace("/", "-")
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        ds_av, ten = [], "available"
    try:
        host = handler.headers.get("Host") or ""
    except Exception:  # noqa: BLE001
        host = ""
    base_url = f"https://{host}" if host else ""
    buf = io.StringIO()
    buf.write("\ufeff")
    writer = csv.writer(buf)
    writer.writerow(["Mã", "Địa điểm", "Trạng thái", "Ngày",
                     "Giờ cập nhật", "Liên kết báo cáo"])
    for nv, e in ds_av:
        code = nv["code"]
        loc = _loc_available(nv, e)
        ngay = e.get("ngay") or e.get("date") or ""
        gio = (e["dt"].strftime("%d/%m %H:%M") if e.get("dt")
               else f"{e.get('date', '')} "
                    f"{str(e.get('time', ''))[:5]}".strip())
        link = f"{base_url}/bao-cao/{quote(code)}"
        writer.writerow([code, loc, "Available", _ngay_hien(ngay),
                         gio, link])
    fname = f"available_{ten}.csv"
    return _gui(
        handler, 200, buf.getvalue(), "text/csv; charset=utf-8",
        {"Content-Disposition": f'attachment; filename="{fname}"'})


def _visitor_id(handler):
    """Lấy mã khách từ cookie visitor_id; chưa có thì tạo mới."""
    raw = ""
    try:
        raw = getattr(handler, "headers", {}).get("Cookie") or ""
    except Exception:  # noqa: BLE001
        raw = ""
    for phan in raw.split(";"):
        if "=" not in phan:
            continue
        k, v = phan.split("=", 1)
        if k.strip() == "visitor_id":
            v = v.strip()
            if re.fullmatch(r"[A-Za-z0-9_-]{6,48}", v):
                return v, False
    return secrets.token_urlsafe(12), True


def _api_tuong_tac(handler, parsed, visitor: str) -> bool:
    q = parse_qs(parsed.query)

    def _q(k):
        return (q.get(k, [""])[0] or "").strip()

    ma = _q("ma")[:20]
    khach = _q("v") or visitor
    viec = _q("viec").lower()
    gia_tri_raw = _q("gia_tri")
    gia_tri = gia_tri_raw.lower()
    try:
        if viec == "thich":
            tt = tuong_tac.thich(ma, khach, gia_tri)
            data = {"ok": True, "trang_thai": tt}
        elif viec == "luu":
            tt = tuong_tac.luu_xem_sau(ma, khach, gia_tri)
            data = {"ok": True, "trang_thai": tt}
        elif viec == "luu_trang":
            res = tuong_tac.luu_trang(khach, gia_tri_raw[:300],
                                      _q("tieu_de")[:160])
            data = {"ok": True, **res}
        else:
            raise ValueError("Việc không hợp lệ")
        status = 200
    except Exception as exc:  # noqa: BLE001
        print(f"⚠️ Tương tác lỗi: {str(exc)[:120]}")
        data = {"ok": False, "loi": "Không lưu được, vui lòng thử lại."}
        status = 400
    return _gui(handler, status, json.dumps(data, ensure_ascii=False),
                "application/json; charset=utf-8")


def _quick_bar(lang: str, visitor: str, duong_dan: str) -> str:
    try:
        da_luu = tuong_tac.da_luu_trang(visitor, duong_dan)
        so = len(tuong_tac.ds_trang(visitor))
    except Exception:  # noqa: BLE001
        da_luu, so = False, 0
    nhan = _t(lang, "da_luu_trang") if da_luu else _t(lang, "luu_trang")
    active = " active" if da_luu else ""
    home = _url("/", lang)
    bst = _url("/bao-cao/da-luu", lang)
    loi = _esc(_t(lang, "react_err"))
    return f"""<div class="quick-bar no-print" id="quick-bar" data-home="{_esc(home)}">
  <button type="button" class="qb-btn" onclick="quayLai()">{_esc(_t(lang, 'back_page'))}</button>
  <button type="button" class="qb-btn" onclick="tienToi()">{_esc(_t(lang, 'forward_page'))}</button>
  <button type="button" class="qb-btn{active}" id="qb-luu" data-luu="{_esc(_t(lang, 'luu_trang'))}" data-da-luu="{_esc(_t(lang, 'da_luu_trang'))}" data-loi="{loi}" onclick="luuTrang(this)">{_esc(nhan)}</button>
  <a class="qb-btn" id="qb-bst" href="{_esc(bst)}">{_esc(_t(lang, 'collection'))} (<span id="qb-count">{so}</span>)</a>
</div>
<script>
function quayLai(){{ if(history.length>1){{history.back();}}else{{var q=document.getElementById('quick-bar');location.href=(q&&q.getAttribute('data-home'))||'/';}} }}
function tienToi(){{ history.forward(); }}
function _qbKhach(){{ var m=document.cookie.match(/(?:^|;\\s*)visitor_id=([A-Za-z0-9_-]+)/); if(m)return m[1]; var v='k'+Math.random().toString(36).slice(2)+Date.now().toString(36); document.cookie='visitor_id='+v+'; path=/; max-age=31536000; SameSite=Lax'; return v; }}
function luuTrang(btn){{
  var path=location.pathname+location.search;
  var q='viec=luu_trang&gia_tri='+encodeURIComponent(path)+'&tieu_de='+encodeURIComponent(document.title)+'&v='+encodeURIComponent(_qbKhach());
  fetch('/api/bao-cao/tuong-tac?'+q,{{headers:{{'Accept':'application/json'}}}})
    .then(function(r){{return r.json();}}).then(function(d){{
      if(d&&d.ok){{
        btn.innerHTML=d.trang_da_luu?btn.getAttribute('data-da-luu'):btn.getAttribute('data-luu');
        btn.classList.toggle('active', !!d.trang_da_luu);
        var c=document.getElementById('qb-count'); if(c)c.textContent=d.so_trang||0;
      }} else {{ alert(btn.getAttribute('data-loi')||'Lỗi'); }}
    }}).catch(function(){{ alert(btn.getAttribute('data-loi')||'Lỗi'); }});
}}
</script>"""


def _gui(handler, status: int, body: str, content_type: str,
         extra_headers: dict | None = None) -> bool:
    if (content_type.startswith("text/html")
            and '<main class="page">' in body
            and 'class="quick-bar' not in body):
        lang_bar = getattr(handler, "_lang", "vi")
        if lang_bar not in LANG:
            lang_bar = "vi"
        try:
            bar = _quick_bar(lang_bar,
                             getattr(handler, "_visitor_id", ""),
                             getattr(handler, "_duong_dan_trang", "/"))
        except Exception:  # noqa: BLE001
            traceback.print_exc()
            bar = ""
        if bar:
            body = body.replace('<main class="page">',
                                '<main class="page">\n' + bar, 1)
    if (BAT_NHAC_NEN
            and content_type.startswith("text/html")
            and "</body>" in body
            and 'id="nhac-nen-audio"' not in body):
        body = body.replace("</body>", _nhac_nen_html() + "\n</body>", 1)
    raw = body.encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", content_type)
    handler.send_header("Content-Length", str(len(raw)))
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("X-Content-Type-Options", "nosniff")
    handler.send_header("Referrer-Policy", "no-referrer")
    for key, value in (extra_headers or {}).items():
        handler.send_header(key, value)
    if (content_type.startswith("text/html")
            and getattr(handler, "_visitor_moi", False)):
        visitor = getattr(handler, "_visitor_id", "")
        if visitor:
            handler.send_header(
                "Set-Cookie",
                f"visitor_id={visitor}; Path=/; Max-Age=31536000; SameSite=Lax")
        try:
            handler._visitor_moi = False
        except Exception:  # noqa: BLE001
            pass
    handler.end_headers()
    if getattr(handler, "command", "GET") != "HEAD":
        handler.wfile.write(raw)
    return True


def xu_ly(handler, parsed) -> bool:
    """Xử lý các đường dẫn /bao-cao và /api/bao-cao.

    Trả về True nếu đã trả lời; False để handler khác tiếp tục.
    """
    path = (parsed.path or "/").rstrip("/") or "/"
    lang = (parse_qs(parsed.query).get("lang", ["vi"])[0] or "vi").lower()
    if lang not in LANG:
        lang = "vi"
    visitor, visitor_moi = _visitor_id(handler)
    try:
        handler._visitor_id = visitor
        handler._visitor_moi = visitor_moi
        handler._lang = lang
        handler._duong_dan_trang = ((parsed.path or "/")
                                    + (("?" + parsed.query)
                                       if parsed.query else ""))
    except Exception:  # noqa: BLE001
        pass

    try:
        import web_cham_diem_quy_trinh
        if web_cham_diem_quy_trinh.xu_ly(handler, parsed):
            return True
    except Exception:  # noqa: BLE001
        traceback.print_exc()

    try:
        import web_phan_tich_kenh
        if web_phan_tich_kenh.xu_ly(handler, parsed):
            return True
    except Exception:  # noqa: BLE001
        traceback.print_exc()

    try:
        import web_meta_thanh_toan
        if web_meta_thanh_toan.xu_ly(handler, parsed):
            return True
    except Exception:  # noqa: BLE001
        traceback.print_exc()

    try:
        import web_meta_noi_dung
        if web_meta_noi_dung.xu_ly(handler, parsed):
            return True
    except Exception:  # noqa: BLE001
        traceback.print_exc()

    try:
        import web_meta_quang_cao
        if web_meta_quang_cao.xu_ly(handler, parsed):
            return True
    except Exception:  # noqa: BLE001
        traceback.print_exc()

    try:
        import web_khong_con
        if web_khong_con.xu_ly(handler, parsed):
            return True
    except Exception:  # noqa: BLE001
        traceback.print_exc()

    try:
        import web_tin_nhan_telegram
        if web_tin_nhan_telegram.xu_ly(handler, parsed):
            return True
    except Exception:  # noqa: BLE001
        traceback.print_exc()

    try:
        import web_100_nhom_cong_cu
        if web_100_nhom_cong_cu.xu_ly(handler, parsed):
            return True
    except Exception:  # noqa: BLE001
        traceback.print_exc()

    if path in ("/", "/trang-chu", "/home"):
        return _gui(handler, 200, _trang_chu(lang),
                    "text/html; charset=utf-8")

    if path in ("/available", "/len-ca-available"):
        return _gui(handler, 200, _trang_available(parsed, lang),
                    "text/html; charset=utf-8")

    if path in ("/available.csv", "/xuat-available.csv"):
        return _xuat_csv(handler, parsed)

    if path in ("/trang-chu-anh", "/album", "/co-anh"):
        return _gui(handler, 200, _trang_chu_anh(lang),
                    "text/html; charset=utf-8")

    if path.startswith("/anh-tg/"):
        phan = [p for p in path[len("/anh-tg/"):].split("/") if p]
        if len(phan) == 1 and phan[0].isdigit():
            kenh, mid = KENH_TG, phan[0]
        elif len(phan) >= 2 and phan[1].isdigit():
            kenh, mid = unquote(phan[0]), phan[1]
        else:
            return _gui(handler, 404, "not found",
                        "text/plain; charset=utf-8")
        if kenh not in KENH_TG_CHO_PHEP:
            return _gui(handler, 404, "not found",
                        "text/plain; charset=utf-8")
        return _gui_anh_tg(handler, kenh, mid)

    if path.startswith("/anh/"):
        phan = [p for p in path[len("/anh/"):].split("/") if p]
        if not phan:
            return _gui(handler, 404, "not found", "text/plain; charset=utf-8")
        code = unquote(phan[0]).strip()
        n = phan[1] if len(phan) > 1 else "1"
        return _gui_anh(handler, code, n)

    if path.startswith("/nhac/"):
        if not BAT_NHAC_NEN:
            return _gui(handler, 404, "not found",
                        "text/plain; charset=utf-8")
        return _gui_nhac(handler, unquote(path[len("/nhac/"):]))

    if path == "/bao-cao":
        return _gui(handler, 200, _trang_tra_cuu(lang),
                    "text/html; charset=utf-8")

    if path in ("/bao-cao/da-luu", "/bao-cao/xem-sau"):
        return _gui(handler, 200, _trang_da_luu(visitor, lang),
                    "text/html; charset=utf-8")

    if path == "/api/bao-cao/tuong-tac":
        return _api_tuong_tac(handler, parsed, visitor)

    if path.startswith("/bao-cao/"):
        ma = unquote(path[len("/bao-cao/"):]).strip()
        if not ma or len(ma) > 20:
            return _gui(handler, 200, _trang_tra_cuu(lang),
                        "text/html; charset=utf-8")
        try:
            body = tao_html(ma, lang, visitor)
        except SystemExit:
            return _gui(handler, 404, _trang_loi(ma, lang),
                        "text/html; charset=utf-8")
        except Exception:  # noqa: BLE001
            traceback.print_exc()
            return _gui(handler, 500, _trang_loi(ma, lang),
                        "text/html; charset=utf-8")
        return _gui(handler, 200, body, "text/html; charset=utf-8")

    if path.startswith("/api/bao-cao/"):
        ma = unquote(path[len("/api/bao-cao/"):]).strip()
        if not ma or len(ma) > 20:
            return _gui(handler, 400,
                        json.dumps({"error": "missing code"},
                                   ensure_ascii=False),
                        "application/json; charset=utf-8")
        try:
            data = tao_json(ma, lang)
        except SystemExit as exc:
            return _gui(handler, 404,
                        json.dumps({"error": str(exc)}, ensure_ascii=False),
                        "application/json; charset=utf-8")
        except Exception as exc:  # noqa: BLE001
            traceback.print_exc()
            return _gui(handler, 500,
                        json.dumps({"error": str(exc)}, ensure_ascii=False),
                        "application/json; charset=utf-8")
        return _gui(handler, 200, json.dumps(data, ensure_ascii=False),
                    "application/json; charset=utf-8")

    return False


class Handler(BaseHTTPRequestHandler):
    """Handler độc lập khi chạy `python web_bao_cao.py`."""

    server_version = "BaoCaoWeb/1.0"

    def do_GET(self):
        from urllib.parse import urlparse
        parsed = urlparse(self.path or "/")
        if not xu_ly(self, parsed):
            self.send_error(404)

    do_HEAD = do_GET

    def log_message(self, format, *args):
        return


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser(description="Web báo cáo nhân viên 24/7")
    p.add_argument("--port", type=int, default=int(os.getenv("PORT", "8080")))
    args = p.parse_args()
    srv = ThreadingHTTPServer(("0.0.0.0", args.port), Handler)
    print(f"🟢 Web báo cáo: http://127.0.0.1:{args.port}/bao-cao/806")
    srv.serve_forever()
