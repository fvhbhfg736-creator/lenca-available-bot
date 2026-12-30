"""Bot Telegram: khách xem ca và cập nhật ca của nhân viên.

BỐN NGÔN NGỮ: Việt – Anh – Trung – Hàn (mặc định theo ngôn ngữ Telegram).

PHẠM VI:
    - Đọc tab `update_attendance` và tab `Nhân viên` của Google Sheet.
    - Ghi dòng ca mới vào `update_attendance`, ghi nhật ký vào
      `Lich_Su_Chinh_Sua`.
    - KHÔNG hiển thị username, ID Telegram, số điện thoại hay link của nhân
      viên. Khách chỉ thấy mã, trạng thái, địa điểm và giờ.
    - Bot chạy 24/7: long polling + máy chủ `/health` để Render/UptimeRobot
      giữ dịch vụ luôn thức. Cùng máy chủ này phục vụ trang báo cáo nhân viên
      tại `/bao-cao` (4 ngôn ngữ, đọc trực tiếp từ Google Sheet).

CÁCH DÙNG:
    python telegram_ca_bot.py --check      # kiểm tra cấu hình + dữ liệu Sheet
    python telegram_ca_bot.py --selftest   # kiểm tra riêng tư + tiện ích
    python telegram_ca_bot.py              # chạy bot (cần telegram_ca_bot.env)
"""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import threading
import time
import traceback
import unicodedata
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone as dt_timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, unquote, urlparse
from zoneinfo import ZoneInfo

import requests
from google.oauth2 import service_account
from googleapiclient.discovery import build

from telegram_bot_send import api_call, read_env_file


BASE = Path(__file__).resolve().parent
CONFIG_FILE = BASE / "telegram_ca_bot.json"
SA_FILE = BASE / "fb_sheet_sa.json"
ENV_FILES = ("telegram_ca_bot.env", "telegram_bot.env", ".env")
SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]

CAU_HINH_MAC_DINH = {
    "spreadsheet_id": "103uW3heFVkI04ZztceLELQHSRqXJZhX85mkPg6oiIyA",
    "attendance_tab": "update_attendance",
    "staff_tab": "Nhân viên",
    "audit_tab": "Lich_Su_Chinh_Sua",
    "statuses": [
        "Available", "Not Available", "Rest 1 hour",
        "Rest 3 hour", "Off duty", "Menstruation",
    ],
    "statuses_cap_nhat": [
        "Available", "Not Available", "Rest 1 hour",
        "Rest 3 hour", "Off duty",
    ],
    "dia_diem_them": [],
    "cache_seconds": 60,
    "cooldown_seconds": 10,
    "page_size": 18,
    "timezone": "Asia/Manila",
    "language_mac_dinh": "vi",
    "admin_chat_ids": [],
}

# 7 màu (emoji tròn) dùng xuyên suốt giao diện.
EMOJI_TRANG_THAI = {
    "available": "🟢",
    "not available": "🔴",
    "rest 1 hour": "🟡",
    "rest 3 hour": "🟠",
    "off duty": "⚫",
    "menstruation": "🟣",
}

CO_NGON_NGU = {"vi": "🇻🇳", "en": "🇬🇧", "zh": "🇨🇳", "ko": "🇰🇷"}

CHU = {
    "vi": {
        "ten_ngon_ngu": "Tiếng Việt",
        "tieu_de": "Ai đang lên ca?",
        "chao": "Chọn nút bên dưới để xem ca hoặc cập nhật thông tin.\nBot hoạt động 24/7.",
        "nut_available": "🟢 Đang Available",
        "nut_hom_nay": "📋 Tất cả hôm nay",
        "nut_dia_diem": "🏙️ Theo địa điểm",
        "nut_tra_cuu": "🔎 Tra cứu mã",
        "nut_cap_nhat": "✏️ Cập nhật ca",
        "nut_huong_dan": "ℹ️ Hướng dẫn",
        "nut_ngon_ngu": "🌐 Ngôn ngữ",
        "nut_quay_lai": "⬅️ Quay lại",
        "nut_truoc": "⬅️ Trước",
        "nut_sau": "Sau ➡️",
        "nut_huy": "❌ Huỷ",
        "nut_xac_nhan": "✅ Xác nhận",
        "nut_nhap_ma": "🔎 Nhập mã khác",
        "nut_anh": "📸 Ảnh nhân viên",
        "chon_dia_diem_anh": "📸 <b>Ảnh nhân viên</b>\nChọn địa điểm để xem ảnh.",
        "anh_tieu_de": "📸 <b>{dia_diem}</b> — {n} nhân viên có ảnh\nBấm vào mã để mở ảnh.",
        "luoi_anh_tieu_de": "📸 <b>{dia_diem}</b> — {n} nhân viên có ảnh\nTrang {trang}/{tong}.",
        "luoi_anh_goi_y": "Bấm mã bên dưới để xem chi tiết hoặc cập nhật.",
        "nut_xem_anh": "📸 Xem ảnh",
        "nut_anh_1": "📸 Ảnh 1",
        "nut_anh_2": "📸 Ảnh 2",
        "anh_goi_y": "📸 Bấm nút bên dưới để xem ảnh.",
        "khong_co_anh_dia_diem": "🟡 Địa điểm này chưa có nhân viên nào có ảnh.",
        "nut_doi_dia_diem": "🏙️ Đổi địa điểm",
        "nut_xem_ca": "🟢 Xem ca Available",
        "nut_cap_nhat_tiep": "✏️ Cập nhật tiếp",
        "nut_trang_chu": "🏠 Trang chủ",
        "hom_nay_trong": "📋 Hôm nay chưa có ai cập nhật ca.",
        "available_trong": "🟡 Hôm nay chưa có ai ở trạng thái Available.",
        "available_tieu_de": "🟢 <b>Đang Available hôm nay ({n})</b>",
        "hom_nay_tieu_de": "📋 <b>Ca hôm nay ({n} người)</b>",
        "chon_dia_diem": "🏙️ <b>Chọn địa điểm</b>\nBấm để xem nhân viên theo địa điểm.",
        "chon_dia_diem_cap_nhat": "✏️ <b>Cập nhật ca</b>\nChọn địa điểm của nhân viên cần cập nhật.",
        "dia_diem_tieu_de": "🏙️ <b>{dia_diem}</b> — {n} nhân viên",
        "cap_nhat_tai": "✏️ <b>Cập nhật ca tại {dia_diem}</b>\nChọn nhân viên:",
        "gui_ma": "🔎 Gửi mã nhân viên (ví dụ: 501):",
        "khong_thay_ma": "🔴 Không tìm thấy mã <b>{ma}</b>.",
        "khong_thay_ma_goi_y": "Kiểm tra lại mã hoặc bấm nút bên dưới.",
        "chi_tiet": "🆔 <b>Mã {ma}</b>\nTrạng thái: {emoji} <b>{trang_thai}</b>\nĐịa điểm: {dia_diem}\nCập nhật: {gio} · {ngay}",
        "chua_co_ca": "🆔 <b>Mã {ma}</b>\n🟡 Chưa có dữ liệu ca.",
        "chua_co_ca_ngan": "🟡 Chưa có ca",
        "trang_thai_hien_tai": "Trạng thái hiện tại: {emoji} <b>{trang_thai}</b> · {gio}",
        "chon_trang_thai": "✏️ <b>Mã {ma}</b>\n{trang_thai_hien_tai}\n\nChọn trạng thái mới:",
        "chon_dia_diem_sau": "🏙️ <b>Mã {ma}</b> → {emoji} <b>{trang_thai}</b>\nChọn địa điểm:",
        "xac_nhan": "✅ <b>Xác nhận cập nhật</b>\nMã: <b>{ma}</b>\nTrạng thái: {emoji} <b>{trang_thai}</b>\nĐịa điểm: <b>{dia_diem}</b>\nThời gian: {gio} · {ngay}",
        "da_huy": "❌ Đã huỷ. Không có thay đổi nào được ghi.",
        "cap_nhat_ok": "🟢 <b>Đã cập nhật ca</b>\nMã: <b>{ma}</b>\nTrạng thái: {emoji} <b>{trang_thai}</b>\nĐịa điểm: <b>{dia_diem}</b>\nThời gian: {gio} · {ngay}",
        "cap_nhat_loi": "🔴 Không ghi được lên Google Sheet. Vui lòng thử lại sau ít phút.",
        "cho_chut": "⏳ Vui lòng chờ {giay} giây rồi cập nhật tiếp.",
        "khong_hieu": "🟡 Tôi chưa hiểu. Gửi mã nhân viên hoặc bấm nút bên dưới.",
        "huong_dan": "ℹ️ <b>Hướng dẫn</b>\n• Bấm nút để xem ca.\n• Gửi mã (ví dụ 501) để tra cứu.\n• Bấm ✏️ để cập nhật ca.\n• Bot không hiển thị username nhân viên.\n• Bot hoạt động 24/7.",
        "trang_thai_khong_hop_le": "🔴 Trạng thái không hợp lệ.\nChọn một trong: {danh_sach}",
        "dia_diem_khong_hop_le": "🔴 Địa điểm không hợp lệ.\nChọn một trong: {danh_sach}",
        "cu_phap": "Cú pháp: <code>/capnhat 501 Available Pasay</code>",
        "ngon_ngu_tieu_de": "🌐 <b>Chọn ngôn ngữ</b>",
        "da_doi_ngon_ngu": "🟢 Đã đổi ngôn ngữ sang Tiếng Việt.",
        "id_cua_ban": "🆔 Chat ID của bạn: <code>{id}</code>",
        "con_lai": "… và {n} người khác.",
        "khong_co_du_lieu": "🟡 Chưa có dữ liệu.",
        "sheet_loi": "🔴 Không đọc được Google Sheet. Vui lòng thử lại sau ít phút.",
    },
    "en": {
        "ten_ngon_ngu": "English",
        "tieu_de": "Who is available?",
        "chao": "Tap a button to view or update a shift.\nThe bot runs 24/7.",
        "nut_available": "🟢 Available now",
        "nut_hom_nay": "📋 Today's shifts",
        "nut_dia_diem": "🏙️ By location",
        "nut_tra_cuu": "🔎 Search code",
        "nut_cap_nhat": "✏️ Update shift",
        "nut_huong_dan": "ℹ️ Help",
        "nut_ngon_ngu": "🌐 Language",
        "nut_quay_lai": "⬅️ Back",
        "nut_truoc": "⬅️ Prev",
        "nut_sau": "Next ➡️",
        "nut_huy": "❌ Cancel",
        "nut_xac_nhan": "✅ Confirm",
        "nut_nhap_ma": "🔎 Other code",
        "nut_anh": "📸 Staff photos",
        "chon_dia_diem_anh": "📸 <b>Staff photos</b>\nChoose a location to view photos.",
        "anh_tieu_de": "📸 <b>{dia_diem}</b> — {n} staff with photos\nTap a code to open the photo.",
        "luoi_anh_tieu_de": "📸 <b>{dia_diem}</b> — {n} staff with photos\nPage {trang}/{tong}.",
        "luoi_anh_goi_y": "Tap a code below to view details or update.",
        "nut_xem_anh": "📸 View photo",
        "nut_anh_1": "📸 Photo 1",
        "nut_anh_2": "📸 Photo 2",
        "anh_goi_y": "📸 Tap the button below to view photos.",
        "khong_co_anh_dia_diem": "🟡 No staff with photos at this location.",
        "nut_doi_dia_diem": "🏙️ Change location",
        "nut_xem_ca": "🟢 View available",
        "nut_cap_nhat_tiep": "✏️ Update another",
        "nut_trang_chu": "🏠 Home",
        "hom_nay_trong": "📋 No shifts reported today.",
        "available_trong": "🟡 No one is Available today.",
        "available_tieu_de": "🟢 <b>Available today ({n})</b>",
        "hom_nay_tieu_de": "📋 <b>Today's shifts ({n} staff)</b>",
        "chon_dia_diem": "🏙️ <b>Choose a location</b>\nTap to view staff by location.",
        "chon_dia_diem_cap_nhat": "✏️ <b>Update a shift</b>\nChoose the staff location.",
        "dia_diem_tieu_de": "🏙️ <b>{dia_diem}</b> — {n} staff",
        "cap_nhat_tai": "✏️ <b>Update shift at {dia_diem}</b>\nChoose a staff member:",
        "gui_ma": "🔎 Send the staff code (e.g., 501):",
        "khong_thay_ma": "🔴 Code <b>{ma}</b> not found.",
        "khong_thay_ma_goi_y": "Check the code or use the buttons below.",
        "chi_tiet": "🆔 <b>Code {ma}</b>\nStatus: {emoji} <b>{trang_thai}</b>\nLocation: {dia_diem}\nUpdated: {gio} · {ngay}",
        "chua_co_ca": "🆔 <b>Code {ma}</b>\n🟡 No shift data yet.",
        "chua_co_ca_ngan": "🟡 No shift yet",
        "trang_thai_hien_tai": "Current status: {emoji} <b>{trang_thai}</b> · {gio}",
        "chon_trang_thai": "✏️ <b>Code {ma}</b>\n{trang_thai_hien_tai}\n\nChoose the new status:",
        "chon_dia_diem_sau": "🏙️ <b>Code {ma}</b> → {emoji} <b>{trang_thai}</b>\nChoose a location:",
        "xac_nhan": "✅ <b>Confirm update</b>\nCode: <b>{ma}</b>\nStatus: {emoji} <b>{trang_thai}</b>\nLocation: <b>{dia_diem}</b>\nTime: {gio} · {ngay}",
        "da_huy": "❌ Cancelled. Nothing was written.",
        "cap_nhat_ok": "🟢 <b>Shift updated</b>\nCode: <b>{ma}</b>\nStatus: {emoji} <b>{trang_thai}</b>\nLocation: <b>{dia_diem}</b>\nTime: {gio} · {ngay}",
        "cap_nhat_loi": "🔴 Could not write to Google Sheet. Please try again later.",
        "cho_chut": "⏳ Please wait {giay}s before the next update.",
        "khong_hieu": "🟡 I did not understand. Send a staff code or use the buttons below.",
        "huong_dan": "ℹ️ <b>Help</b>\n• Tap a button to view shifts.\n• Send a code (e.g., 501) to look up.\n• Tap ✏️ to update a shift.\n• The bot never shows staff usernames.\n• The bot runs 24/7.",
        "trang_thai_khong_hop_le": "🔴 Invalid status.\nChoose one of: {danh_sach}",
        "dia_diem_khong_hop_le": "🔴 Invalid location.\nChoose one of: {danh_sach}",
        "cu_phap": "Syntax: <code>/capnhat 501 Available Pasay</code>",
        "ngon_ngu_tieu_de": "🌐 <b>Choose language</b>",
        "da_doi_ngon_ngu": "🟢 Language changed to English.",
        "id_cua_ban": "🆔 Your chat ID: <code>{id}</code>",
        "con_lai": "… and {n} more.",
        "khong_co_du_lieu": "🟡 No data yet.",
        "sheet_loi": "🔴 Could not read Google Sheet. Please try again later.",
    },
    "zh": {
        "ten_ngon_ngu": "中文",
        "tieu_de": "谁在岗？",
        "chao": "点击下方按钮查看或更新班次。\n机器人 24/7 在线。",
        "nut_available": "🟢 当前在岗",
        "nut_hom_nay": "📋 今日全部",
        "nut_dia_diem": "🏙️ 按地点",
        "nut_tra_cuu": "🔎 查询编号",
        "nut_cap_nhat": "✏️ 更新班次",
        "nut_huong_dan": "ℹ️ 帮助",
        "nut_ngon_ngu": "🌐 语言",
        "nut_quay_lai": "⬅️ 返回",
        "nut_truoc": "⬅️ 上一页",
        "nut_sau": "下一页 ➡️",
        "nut_huy": "❌ 取消",
        "nut_xac_nhan": "✅ 确认",
        "nut_nhap_ma": "🔎 其他编号",
        "nut_anh": "📸 员工照片",
        "chon_dia_diem_anh": "📸 <b>员工照片</b>\n选择地点查看照片。",
        "anh_tieu_de": "📸 <b>{dia_diem}</b> — {n} 位员工有照片\n点击编号打开照片。",
        "luoi_anh_tieu_de": "📸 <b>{dia_diem}</b> — {n} 位员工有照片\n第 {trang}/{tong} 页。",
        "luoi_anh_goi_y": "点击下方编号查看详情或更新。",
        "nut_xem_anh": "📸 查看照片",
        "nut_anh_1": "📸 照片 1",
        "nut_anh_2": "📸 照片 2",
        "anh_goi_y": "📸 点击下方按钮查看照片。",
        "khong_co_anh_dia_diem": "🟡 该地点暂无有照片的员工。",
        "nut_doi_dia_diem": "🏙️ 更改地点",
        "nut_xem_ca": "🟢 查看在岗",
        "nut_cap_nhat_tiep": "✏️ 继续更新",
        "nut_trang_chu": "🏠 首页",
        "hom_nay_trong": "📋 今天还没有班次更新。",
        "available_trong": "🟡 今天还没有人在岗。",
        "available_tieu_de": "🟢 <b>今日在岗 ({n})</b>",
        "hom_nay_tieu_de": "📋 <b>今日班次 ({n} 人)</b>",
        "chon_dia_diem": "🏙️ <b>选择地点</b>\n点击查看该地点的员工。",
        "chon_dia_diem_cap_nhat": "✏️ <b>更新班次</b>\n选择员工所在的地点。",
        "dia_diem_tieu_de": "🏙️ <b>{dia_diem}</b> — {n} 人",
        "cap_nhat_tai": "✏️ <b>更新 {dia_diem} 的班次</b>\n选择员工：",
        "gui_ma": "🔎 请发送员工编号（例如：501）：",
        "khong_thay_ma": "🔴 找不到编号 <b>{ma}</b>。",
        "khong_thay_ma_goi_y": "请检查编号或点击下方按钮。",
        "chi_tiet": "🆔 <b>编号 {ma}</b>\n状态：{emoji} <b>{trang_thai}</b>\n地点：{dia_diem}\n更新：{gio} · {ngay}",
        "chua_co_ca": "🆔 <b>编号 {ma}</b>\n🟡 暂无班次数据。",
        "chua_co_ca_ngan": "🟡 暂无班次",
        "trang_thai_hien_tai": "当前状态：{emoji} <b>{trang_thai}</b> · {gio}",
        "chon_trang_thai": "✏️ <b>编号 {ma}</b>\n{trang_thai_hien_tai}\n\n请选择新状态：",
        "chon_dia_diem_sau": "🏙️ <b>编号 {ma}</b> → {emoji} <b>{trang_thai}</b>\n请选择地点：",
        "xac_nhan": "✅ <b>确认更新</b>\n编号：<b>{ma}</b>\n状态：{emoji} <b>{trang_thai}</b>\n地点：<b>{dia_diem}</b>\n时间：{gio} · {ngay}",
        "da_huy": "❌ 已取消。没有写入任何内容。",
        "cap_nhat_ok": "🟢 <b>班次已更新</b>\n编号：<b>{ma}</b>\n状态：{emoji} <b>{trang_thai}</b>\n地点：<b>{dia_diem}</b>\n时间：{gio} · {ngay}",
        "cap_nhat_loi": "🔴 无法写入 Google Sheet。请稍后再试。",
        "cho_chut": "⏳ 请等待 {giay} 秒后再更新。",
        "khong_hieu": "🟡 我不明白。请发送员工编号或点击下方按钮。",
        "huong_dan": "ℹ️ <b>帮助</b>\n• 点击按钮查看班次。\n• 发送编号（例如 501）查询。\n• 点击 ✏️ 更新班次。\n• 机器人不会显示员工用户名。\n• 机器人 24/7 在线。",
        "trang_thai_khong_hop_le": "🔴 状态无效。\n请选择：{danh_sach}",
        "dia_diem_khong_hop_le": "🔴 地点无效。\n请选择：{danh_sach}",
        "cu_phap": "用法：<code>/capnhat 501 Available Pasay</code>",
        "ngon_ngu_tieu_de": "🌐 <b>选择语言</b>",
        "da_doi_ngon_ngu": "🟢 语言已切换为中文。",
        "id_cua_ban": "🆔 您的聊天 ID：<code>{id}</code>",
        "con_lai": "… 还有 {n} 人。",
        "khong_co_du_lieu": "🟡 暂无数据。",
        "sheet_loi": "🔴 无法读取 Google Sheet。请稍后再试。",
    },
    "ko": {
        "ten_ngon_ngu": "한국어",
        "tieu_de": "누가 근무 중인가요?",
        "chao": "아래 버튼을 눌러 근무 정보를 보거나 업데이트하세요.\n봇은 24/7 운영됩니다.",
        "nut_available": "🟢 현재 근무 중",
        "nut_hom_nay": "📋 오늘 전체",
        "nut_dia_diem": "🏙️ 지역별",
        "nut_tra_cuu": "🔎 번호 조회",
        "nut_cap_nhat": "✏️ 근무 업데이트",
        "nut_huong_dan": "ℹ️ 도움말",
        "nut_ngon_ngu": "🌐 언어",
        "nut_quay_lai": "⬅️ 뒤로",
        "nut_truoc": "⬅️ 이전",
        "nut_sau": "다음 ➡️",
        "nut_huy": "❌ 취소",
        "nut_xac_nhan": "✅ 확인",
        "nut_nhap_ma": "🔎 다른 번호",
        "nut_anh": "📸 직원 사진",
        "chon_dia_diem_anh": "📸 <b>직원 사진</b>\n지역을 선택해 사진을 보세요.",
        "anh_tieu_de": "📸 <b>{dia_diem}</b> — 사진이 있는 직원 {n}명\n번호를 눌러 사진을 여세요.",
        "luoi_anh_tieu_de": "📸 <b>{dia_diem}</b> — 사진이 있는 직원 {n}명\n{trang}/{tong} 페이지.",
        "luoi_anh_goi_y": "아래 번호를 눌러 상세 보기 또는 업데이트하세요.",
        "nut_xem_anh": "📸 사진 보기",
        "nut_anh_1": "📸 사진 1",
        "nut_anh_2": "📸 사진 2",
        "anh_goi_y": "📸 아래 버튼을 눌러 사진을 보세요.",
        "khong_co_anh_dia_diem": "🟡 이 지역에는 사진이 있는 직원이 없습니다.",
        "nut_doi_dia_diem": "🏙️ 지역 변경",
        "nut_xem_ca": "🟢 근무 중 보기",
        "nut_cap_nhat_tiep": "✏️ 계속 업데이트",
        "nut_trang_chu": "🏠 홈",
        "hom_nay_trong": "📋 오늘 업데이트된 근무가 없습니다.",
        "available_trong": "🟡 오늘 근무 중인 직원이 없습니다.",
        "available_tieu_de": "🟢 <b>오늘 근무 중 ({n})</b>",
        "hom_nay_tieu_de": "📋 <b>오늘 근무 ({n}명)</b>",
        "chon_dia_diem": "🏙️ <b>지역 선택</b>\n지역별 직원을 보려면 누르세요.",
        "chon_dia_diem_cap_nhat": "✏️ <b>근무 업데이트</b>\n직원의 지역을 선택하세요.",
        "dia_diem_tieu_de": "🏙️ <b>{dia_diem}</b> — {n}명",
        "cap_nhat_tai": "✏️ <b>{dia_diem} 근무 업데이트</b>\n직원을 선택하세요:",
        "gui_ma": "🔎 직원 번호를 보내세요 (예: 501):",
        "khong_thay_ma": "🔴 번호 <b>{ma}</b>를 찾을 수 없습니다.",
        "khong_thay_ma_goi_y": "번호를 확인하거나 아래 버튼을 누르세요.",
        "chi_tiet": "🆔 <b>번호 {ma}</b>\n상태: {emoji} <b>{trang_thai}</b>\n지역: {dia_diem}\n업데이트: {gio} · {ngay}",
        "chua_co_ca": "🆔 <b>번호 {ma}</b>\n🟡 근무 데이터가 없습니다.",
        "chua_co_ca_ngan": "🟡 근무 없음",
        "trang_thai_hien_tai": "현재 상태: {emoji} <b>{trang_thai}</b> · {gio}",
        "chon_trang_thai": "✏️ <b>번호 {ma}</b>\n{trang_thai_hien_tai}\n\n새 상태를 선택하세요:",
        "chon_dia_diem_sau": "🏙️ <b>번호 {ma}</b> → {emoji} <b>{trang_thai}</b>\n지역을 선택하세요:",
        "xac_nhan": "✅ <b>업데이트 확인</b>\n번호: <b>{ma}</b>\n상태: {emoji} <b>{trang_thai}</b>\n지역: <b>{dia_diem}</b>\n시간: {gio} · {ngay}",
        "da_huy": "❌ 취소되었습니다. 변경 사항이 없습니다.",
        "cap_nhat_ok": "🟢 <b>근무가 업데이트되었습니다</b>\n번호: <b>{ma}</b>\n상태: {emoji} <b>{trang_thai}</b>\n지역: <b>{dia_diem}</b>\n시간: {gio} · {ngay}",
        "cap_nhat_loi": "🔴 Google Sheet에 기록하지 못했습니다. 잠시 후 다시 시도하세요.",
        "cho_chut": "⏳ 다음 업데이트까지 {giay}초 기다려 주세요.",
        "khong_hieu": "🟡 이해하지 못했습니다. 직원 번호를 보내거나 아래 버튼을 누르세요.",
        "huong_dan": "ℹ️ <b>도움말</b>\n• 버튼을 눌러 근무를 확인하세요.\n• 번호(예: 501)를 보내 조회하세요.\n• ✏️를 눌러 근무를 업데이트하세요.\n• 봇은 직원 아이디를 표시하지 않습니다.\n• 봇은 24/7 운영됩니다.",
        "trang_thai_khong_hop_le": "🔴 잘못된 상태입니다.\n다음 중 하나를 선택하세요: {danh_sach}",
        "dia_diem_khong_hop_le": "🔴 잘못된 지역입니다.\n다음 중 하나를 선택하세요: {danh_sach}",
        "cu_phap": "사용법: <code>/capnhat 501 Available Pasay</code>",
        "ngon_ngu_tieu_de": "🌐 <b>언어 선택</b>",
        "da_doi_ngon_ngu": "🟢 언어가 한국어로 변경되었습니다.",
        "id_cua_ban": "🆔 채팅 ID: <code>{id}</code>",
        "con_lai": "… 외 {n}명.",
        "khong_co_du_lieu": "🟡 데이터가 없습니다.",
        "sheet_loi": "🔴 Google Sheet를 읽을 수 없습니다. 잠시 후 다시 시도하세요.",
    },
}

LENH = {
    "vi": [
        {"command": "start", "description": "Mở menu chính"},
        {"command": "ca", "description": "Xem ca đang Available"},
        {"command": "homnay", "description": "Xem tất cả ca hôm nay"},
        {"command": "tim", "description": "Tra cứu theo mã nhân viên"},
        {"command": "capnhat", "description": "Cập nhật ca"},
        {"command": "huongdan", "description": "Hướng dẫn sử dụng"},
    ],
    "en": [
        {"command": "start", "description": "Open the main menu"},
        {"command": "ca", "description": "View available shifts"},
        {"command": "homnay", "description": "View all shifts today"},
        {"command": "tim", "description": "Search by staff code"},
        {"command": "capnhat", "description": "Update a shift"},
        {"command": "huongdan", "description": "How to use the bot"},
    ],
    "zh": [
        {"command": "start", "description": "打开主菜单"},
        {"command": "ca", "description": "查看当前在岗"},
        {"command": "homnay", "description": "查看今日全部班次"},
        {"command": "tim", "description": "按员工编号查询"},
        {"command": "capnhat", "description": "更新班次"},
        {"command": "huongdan", "description": "使用说明"},
    ],
    "ko": [
        {"command": "start", "description": "메인 메뉴 열기"},
        {"command": "ca", "description": "현재 근무 중 보기"},
        {"command": "homnay", "description": "오늘 전체 근무 보기"},
        {"command": "tim", "description": "직원 번호로 조회"},
        {"command": "capnhat", "description": "근무 업데이트"},
        {"command": "huongdan", "description": "사용 안내"},
    ],
}

BOT_USERNAME = ""
THOI_DIEM_BAT_DAU = time.monotonic()
KHOI_TAO_LUC = datetime.now()


class LoiNguoiDung(Exception):
    """Lỗi hiển thị trực tiếp cho người dùng."""


# ----------------------------- Tiện ích -----------------------------
def e(text) -> str:
    return html.escape(str(text or ""), quote=False)


def bo_dau(text) -> str:
    s = str(text or "").replace("đ", "d").replace("Đ", "D")
    return "".join(
        c for c in unicodedata.normalize("NFD", s)
        if unicodedata.category(c) != "Mn"
    ).strip().lower()


def hien_thi_ma(raw) -> str:
    s = str(raw or "").strip()
    return re.sub(r"\.0+$", "", s)


def chuan_ma(raw) -> str:
    s = hien_thi_ma(raw)
    if re.fullmatch(r"\d+", s):
        return str(int(s))
    return s.lower()


def chuan_ngay(raw) -> str:
    s = str(raw or "").strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(s, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return ""


def chuan_gio(raw) -> str:
    s = str(raw or "").strip()
    m = re.fullmatch(r"(\d{1,2}):(\d{2})(?::(\d{2}))?", s)
    if not m:
        return ""
    return f"{int(m.group(1)):02d}:{m.group(2)}:{m.group(3) or '00'}"


def hien_thi_ngay(ngay: str) -> str:
    try:
        return datetime.strptime(ngay, "%Y-%m-%d").strftime("%d/%m/%Y")
    except ValueError:
        return ngay


def emoji_trang_thai(trang_thai: str) -> str:
    return EMOJI_TRANG_THAI.get(bo_dau(trang_thai), "⚪")


@dataclass(frozen=True)
class Ca:
    code: str
    hien_thi: str
    trang_thai: str
    dia_diem: str
    ngay: str
    gio: str
    dong: int
    username: str = field(default="", repr=False)

    @property
    def khoa(self):
        return (self.ngay, self.gio)


def dong_ca(ca: Ca) -> str:
    return f"• {emoji_trang_thai(ca.trang_thai)} <b>{e(ca.hien_thi)}</b> · {e(ca.dia_diem)} · {ca.gio[:5]}"


def tao_chi_tiet(ca: Ca, chu: dict) -> str:
    return chu["chi_tiet"].format(
        ma=e(ca.hien_thi),
        emoji=emoji_trang_thai(ca.trang_thai),
        trang_thai=e(ca.trang_thai),
        dia_diem=e(ca.dia_diem),
        gio=ca.gio[:5],
        ngay=hien_thi_ngay(ca.ngay),
    )


# ----------------------------- Đọc/ghi Sheet -----------------------------
class KhoSheet:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.sid = os.getenv("SPREADSHEET_ID", "").strip() or cfg["spreadsheet_id"]
        self.tab_ca = cfg["attendance_tab"]
        self.tab_nv = cfg["staff_tab"]
        self.tab_audit = cfg.get("audit_tab") or ""
        self.cache_seconds = int(cfg.get("cache_seconds", 60))
        self.dia_diem_them = [x for x in cfg.get("dia_diem_them", []) if x]
        try:
            self.tz = ZoneInfo(cfg.get("timezone") or "Asia/Manila")
        except Exception:  # noqa: BLE001
            self.tz = dt_timezone(timedelta(hours=8))
        self._status_map = {bo_dau(s): s for s in cfg["statuses"]}
        self._status_keys = set(self._status_map)
        self._lock = threading.Lock()
        self._svc = None
        self._lan_doc = 0.0
        self._danh_sach_ca = None
        self._moi_nhat = {}
        self._nhan_vien = {}

    # --- Kết nối ---
    def _dich_vu(self):
        if self._svc is not None:
            return self._svc
        raw = (os.getenv("GOOGLE_CREDENTIALS", "").strip()
               or os.getenv("GOOGLE_SERVICE_ACCOUNT_JSON", "").strip())
        if raw:
            try:
                info = json.loads(raw)
            except json.JSONDecodeError as exc:
                raise SystemExit(f"🔴 GOOGLE_CREDENTIALS không phải JSON hợp lệ: {exc}")
            creds = service_account.Credentials.from_service_account_info(
                info, scopes=SCOPES)
        else:
            path = Path(os.getenv("GOOGLE_CREDENTIALS_FILE", str(SA_FILE)))
            if not path.exists():
                raise SystemExit(
                    "🔴 Không thấy thông tin Service Account.\n"
                    "   Đặt biến GOOGLE_CREDENTIALS (nội dung JSON) hoặc "
                    "đặt file fb_sheet_sa.json cạnh mã nguồn."
                )
            creds = service_account.Credentials.from_service_account_file(
                str(path), scopes=SCOPES)
        self._svc = build("sheets", "v4", credentials=creds,
                          cache_discovery=False)
        return self._svc

    def _doc_tab(self, svc, tab: str, vung: str):
        res = svc.spreadsheets().values().get(
            spreadsheetId=self.sid, range=f"'{tab}'!{vung}").execute()
        return res.get("values", [])

    def _chuan_trang_thai(self, raw):
        return self._status_map.get(bo_dau(raw))

    # --- Nạp dữ liệu (có bộ nhớ đệm) ---
    def _lay_du_lieu(self):
        with self._lock:
            now = time.monotonic()
            if (self._danh_sach_ca is not None
                    and now - self._lan_doc < self.cache_seconds):
                return
            svc = self._dich_vu()
            try:
                nv_rows = self._doc_tab(svc, self.tab_nv, "A1:AZ")
            except Exception as exc:  # noqa: BLE001
                print(f"🟡 Không đọc được tab {self.tab_nv}: {exc}")
                nv_rows = []
            try:
                ca_rows = self._doc_tab(svc, self.tab_ca, "A1:G")
            except Exception as exc:
                if self._danh_sach_ca is not None:
                    print(f"🟡 Lỗi đọc Sheet, dùng dữ liệu cũ: {exc}")
                    self._lan_doc = now
                    return
                raise

            nhan_vien = {}
            header = nv_rows[0] if nv_rows else []

            def _tim_cot(ten):
                for i, h in enumerate(header):
                    if bo_dau(h).strip() == bo_dau(ten).strip():
                        return i
                return None

            idx_anh = _tim_cot("Link ảnh")
            idx_anh2 = _tim_cot("Link ảnh 2 (Cũ)")
            if idx_anh is None:
                idx_anh = 5
            if idx_anh2 is None:
                idx_anh2 = 7

            def _o(row, idx):
                if idx is None or idx >= len(row):
                    return ""
                return row[idx].strip()

            for row in nv_rows[1:]:
                if not row:
                    continue
                ma_raw = row[0].strip() if len(row) > 0 else ""
                if not ma_raw:
                    continue
                key = chuan_ma(ma_raw)
                if not key:
                    continue
                nhan_vien[key] = {
                    "hien_thi": hien_thi_ma(ma_raw),
                    "dia_diem": row[1].strip() if len(row) > 1 else "",
                    "username": row[2].strip() if len(row) > 2 else "",
                    "anh": _o(row, idx_anh),
                    "anh_2": _o(row, idx_anh2),
                }

            ds = []
            for i, row in enumerate(ca_rows[1:], start=2):
                if not row:
                    continue
                row = list(row) + [""] * (6 - len(row))
                ma_raw = row[0].strip()
                if not ma_raw or bo_dau(ma_raw) == "ma":
                    continue
                if bo_dau(ma_raw) in ("not found", "khong tim thay",
                                      "none", "n/a", "na"):
                    continue
                trang_thai = self._chuan_trang_thai(row[1])
                if not trang_thai:
                    continue
                dia_diem = row[2].strip()
                if not dia_diem or bo_dau(dia_diem) in self._status_keys:
                    continue
                ngay = chuan_ngay(row[4])
                gio = chuan_gio(row[5])
                if not ngay or not gio:
                    continue
                key = chuan_ma(ma_raw)
                if not key:
                    continue
                nv = nhan_vien.get(key) or {}
                ds.append(Ca(
                    code=key,
                    hien_thi=nv.get("hien_thi") or hien_thi_ma(ma_raw),
                    trang_thai=trang_thai,
                    dia_diem=dia_diem,
                    ngay=ngay,
                    gio=gio,
                    dong=i,
                    username=nv.get("username") or row[3].strip(),
                ))

            moi = {}
            for ca in ds:
                cu = moi.get(ca.code)
                if cu is None or ca.khoa >= cu.khoa:
                    moi[ca.code] = ca

            self._nhan_vien = nhan_vien
            self._danh_sach_ca = ds
            self._moi_nhat = moi
            self._lan_doc = now

    def _xoa_dem(self):
        with self._lock:
            self._lan_doc = 0.0

    # --- Truy vấn ---
    def moi_nhat(self) -> dict:
        self._lay_du_lieu()
        with self._lock:
            return dict(self._moi_nhat)

    def tim(self, ma):
        return self.moi_nhat().get(chuan_ma(ma))

    def thong_tin_nhan_vien(self, ma):
        self._lay_du_lieu()
        with self._lock:
            nv = self._nhan_vien.get(chuan_ma(ma))
            if not nv:
                return None
            return {
                "hien_thi": nv["hien_thi"],
                "dia_diem": nv["dia_diem"],
                "anh": nv.get("anh", ""),
                "anh_2": nv.get("anh_2", ""),
            }

    def anh_cua(self, ma):
        self._lay_du_lieu()
        with self._lock:
            nv = self._nhan_vien.get(chuan_ma(ma)) or {}
            return nv.get("anh") or nv.get("anh_2") or ""

    def ca_hom_nay(self):
        hom_nay = datetime.now(self.tz).strftime("%Y-%m-%d")
        return [ca for ca in self.moi_nhat().values() if ca.ngay == hom_nay]

    def dia_diem_thong_ke(self):
        dem = Counter(ca.dia_diem for ca in self.moi_nhat().values())
        for loc in self.dia_diem_them:
            dem.setdefault(loc, 0)
        return sorted(dem.items(), key=lambda x: (-x[1], bo_dau(x[0])))

    def ds_dia_diem(self):
        return [loc for loc, _ in self.dia_diem_thong_ke()]

    def chuan_dia_diem(self, raw):
        for loc in self.ds_dia_diem():
            if bo_dau(loc) == bo_dau(raw):
                return loc
        return None

    def theo_dia_diem(self, loc: str):
        items = [ca for ca in self.moi_nhat().values()
                 if ca.dia_diem == loc]
        return sorted(items, key=lambda ca: ca.khoa, reverse=True)

    def dia_diem_anh_thong_ke(self):
        dem = Counter()
        for ca in self.moi_nhat().values():
            if self.anh_cua(ca.code):
                dem[ca.dia_diem] += 1
        return sorted(dem.items(), key=lambda x: (-x[1], bo_dau(x[0])))

    def theo_dia_diem_co_anh(self, loc: str):
        ket_qua = []
        for ca in self.theo_dia_diem(loc):
            nv = self.thong_tin_nhan_vien(ca.code) or {}
            anh = nv.get("anh") or ""
            anh_2 = nv.get("anh_2") or ""
            if anh or anh_2:
                ket_qua.append((ca, anh, anh_2))
        return ket_qua

    # --- Ghi ---
    def ghi_ca(self, ma, trang_thai: str, dia_diem: str, nguon: str):
        key = chuan_ma(ma)
        ca_cu = self.moi_nhat().get(key)
        with self._lock:
            nv = dict(self._nhan_vien.get(key) or {})
        if not nv and not ca_cu:
            return None

        hien = nv.get("hien_thi") or (ca_cu.hien_thi if ca_cu else hien_thi_ma(ma))
        username = nv.get("username") or (ca_cu.username if ca_cu else "")
        now = datetime.now(self.tz)
        ngay = now.strftime("%Y-%m-%d")
        gio = now.strftime("%H:%M:%S")

        svc = self._dich_vu()
        try:
            res = svc.spreadsheets().values().append(
                spreadsheetId=self.sid,
                range=f"'{self.tab_ca}'!A:F",
                valueInputOption="RAW",
                insertDataOption="INSERT_ROWS",
                body={"values": [[hien, trang_thai, dia_diem, username,
                                  ngay, gio]]},
            ).execute()
        finally:
            self._xoa_dem()

        updated = ((res.get("updates") or {}).get("updatedRange") or "")
        m = re.search(r"!A(\d+):", updated)
        dong = int(m.group(1)) if m else None

        if self.tab_audit:
            cu = ""
            if ca_cu:
                cu = (f"{ca_cu.trang_thai} · {ca_cu.dia_diem} · "
                      f"{ca_cu.ngay} {ca_cu.gio}")
            moi = f"{trang_thai} · {dia_diem}"
            try:
                svc.spreadsheets().values().append(
                    spreadsheetId=self.sid,
                    range=f"'{self.tab_audit}'!A:F",
                    valueInputOption="RAW",
                    insertDataOption="INSERT_ROWS",
                    body={"values": [[
                        now.strftime("%d/%m/%Y %H:%M:%S"), nguon,
                        self.tab_ca,
                        f"A{dong}:F{dong}" if dong else "",
                        cu, moi,
                    ]]},
                ).execute()
            except Exception as exc:  # noqa: BLE001
                print(f"🟡 Không ghi được nhật ký: {exc}")

        return {
            "ma": hien,
            "trang_thai": trang_thai,
            "dia_diem": dia_diem,
            "ngay": ngay,
            "gio": gio,
            "dong": dong,
        }


# ----------------------------- Cấu hình -----------------------------
def nap_cau_hinh() -> dict:
    cfg = dict(CAU_HINH_MAC_DINH)
    if CONFIG_FILE.exists():
        try:
            cfg.update(json.loads(CONFIG_FILE.read_text(encoding="utf-8")))
        except json.JSONDecodeError as exc:
            raise SystemExit(f"🔴 {CONFIG_FILE.name} không phải JSON hợp lệ: {exc}")
    if os.getenv("SPREADSHEET_ID", "").strip():
        cfg["spreadsheet_id"] = os.getenv("SPREADSHEET_ID", "").strip()
    # Bảo đảm trạng thái khách được phép chọn luôn nằm trong danh sách hiển thị.
    for st in cfg.get("statuses_cap_nhat", []):
        if st not in cfg["statuses"]:
            cfg["statuses"].append(st)
    return cfg


def nap_token(explicit=None) -> str:
    if explicit:
        p = Path(explicit)
        if not p.exists():
            raise SystemExit(f"🔴 Không thấy file token: {p}")
        token = read_env_file(p).get("TELEGRAM_BOT_TOKEN", "").strip()
        if token:
            return token
        raise SystemExit(f"🔴 File {p} thiếu dòng TELEGRAM_BOT_TOKEN=...")

    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    if token:
        return token
    for name in ENV_FILES:
        path = BASE / name
        if path.exists():
            token = read_env_file(path).get("TELEGRAM_BOT_TOKEN", "").strip()
            if token:
                return token
    raise SystemExit(
        "🔴 Chưa có TELEGRAM_BOT_TOKEN.\n"
        "   Tạo file telegram_ca_bot.env:\n"
        "       TELEGRAM_BOT_TOKEN=123456:ABC-token-cua-ban\n"
        "   Hoặc đặt biến môi trường TELEGRAM_BOT_TOKEN."
    )


# ----------------------------- Máy chủ /health -----------------------------
class HealthHandler(BaseHTTPRequestHandler):
    server_version = "LenCaBot/1.0"

    def _tra_loi(self, body: bytes, status: int = 200):
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def do_GET(self):
        parsed = urlparse(self.path or "/")
        path = parsed.path.rstrip("/") or "/"
        if (path in ("/", "/trang-chu", "/home", "/trang-chu-anh",
                    "/album", "/co-anh", "/available",
                    "/len-ca-available", "/available.csv",
                    "/xuat-available.csv",
                    "/len-ca-khong-con", "/khong-con",
                    "/available-khong-con", "/len-ca-khong-con.csv",
                    "/api/len-ca-khong-con")
                or path in ("/bao-cao", "/cham-diem-quy-trinh",
                             "/api/cham-diem-quy-trinh",
                             "/phan-tich-kenh", "/kenh-telegram",
                             "/phan-tich-kenh-telegram", "/kenh-daxiaolan1314",
                             "/api/phan-tich-kenh",
                             "/meta-thanh-toan", "/meta",
                             "/thanh-toan-meta", "/hoa-don-meta",
                             "/api/meta-thanh-toan",
                             "/meta-video", "/meta-noi-dung",
                             "/meta-bai-viet", "/meta-bai-dang",
                             "/meta-trang", "/meta-page",
                             "/api/meta-video", "/api/meta-bai-viet",
                             "/api/meta-trang",
                             "/meta-quang-cao", "/meta-ads",
                             "/quang-cao-meta", "/meta-tat-ca-quang-cao",
                             "/api/meta-quang-cao",
                             "/tin-nhan-telegram", "/tin-nhan",
                             "/tin-nhan-24h", "/tin-nhan-dien-thoai",
                             "/api/tin-nhan-telegram",
                             "/100-nhom-cong-cu", "/nhom-cong-cu",
                             "/cong-cu", "/100-cong-cu",
                             "/api/100-nhom-cong-cu")
                or path.startswith(("/bao-cao/", "/api/bao-cao/",
                                    "/anh/", "/anh-tg/", "/nhac/",
                                    "/cham-diem-quy-trinh/",
                                    "/api/cham-diem-quy-trinh/",
                                    "/phan-tich-kenh/",
                                    "/api/phan-tich-kenh/",
                                    "/meta-thanh-toan/",
                                    "/api/meta-thanh-toan/",
                                    "/meta-video/", "/meta-bai-viet/",
                                    "/meta-trang/", "/api/meta-video/",
                                    "/api/meta-bai-viet/",
                                    "/api/meta-trang/",
                                    "/meta-quang-cao/",
                                    "/api/meta-quang-cao/",
                                    "/tin-nhan-telegram/",
                                    "/api/tin-nhan-telegram/",
                                    "/100-nhom-cong-cu/",
                                    "/api/100-nhom-cong-cu/"))):
            try:
                from web_bao_cao import xu_ly
                if xu_ly(self, parsed):
                    return
            except Exception:  # noqa: BLE001
                traceback.print_exc()
            self._tra_loi(b'{"status":"not_found"}', 404)
            return
        if path not in ("/", "/health", "/healthz"):
            self._tra_loi(b'{"status":"not_found"}', 404)
            return
        body = json.dumps({
            "status": "ok",
            "bot": BOT_USERNAME,
            "report": "/bao-cao",
            "khong_con": "/len-ca-khong-con",
            "cham_diem": "/cham-diem-quy-trinh",
            "phan_tich_kenh": "/phan-tich-kenh",
            "meta_thanh_toan": "/meta-thanh-toan",
            "meta_video": "/meta-video",
            "meta_bai_viet": "/meta-bai-viet",
            "meta_trang": "/meta-trang",
            "meta_quang_cao": "/meta-quang-cao",
            "tin_nhan_telegram": "/tin-nhan-telegram",
            "nhom_cong_cu": "/100-nhom-cong-cu",
            "uptime_seconds": int(time.monotonic() - THOI_DIEM_BAT_DAU),
            "started_at": KHOI_TAO_LUC.isoformat(timespec="seconds"),
        }, ensure_ascii=False).encode("utf-8")
        self._tra_loi(body)

    def do_HEAD(self):
        self.do_GET()

    def log_message(self, format, *args):
        return


def bat_health_server() -> bool:
    port = os.getenv("PORT", "").strip()
    if not port:
        print("🟡 Không có biến PORT — bỏ qua máy chủ /health (chạy local).")
        return False
    try:
        port_int = int(port)
    except ValueError:
        print(f"🔴 PORT không hợp lệ: {port}")
        return False
    srv = ThreadingHTTPServer(("0.0.0.0", port_int), HealthHandler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    print(f"🟢 Máy chủ /health đang chạy ở cổng {port_int}.")
    return True


def bat_tu_giu_song() -> bool:
    url = (os.getenv("RENDER_EXTERNAL_URL", "").strip()
           or os.getenv("SELF_PING_URL", "").strip()).rstrip("/")
    if not url:
        return False

    def vong_lap():
        while True:
            time.sleep(600)
            try:
                requests.get(url + "/health", timeout=20)
            except requests.RequestException:
                pass

    threading.Thread(target=vong_lap, daemon=True).start()
    print(f"🟢 Tự giữ sống mỗi 10 phút: {url}/health")
    return True


# ----------------------------- Bot -----------------------------
class Bot:
    def __init__(self, cfg: dict, kho: KhoSheet):
        self.cfg = cfg
        self.kho = kho
        self.session = requests.Session()
        self._anh_cache = {}       # link t.me -> (url_anh, thời điểm)
        self.token = ""
        self._nguoi_dung = {}      # chat_id (str) -> mã ngôn ngữ
        self._cho_ma = {}          # chat_id -> "xem" | "capnhat"
        self._lan_ghi = {}         # user id -> thời điểm ghi gần nhất
        self._tep_nguoi_dung = BASE / "logs" / "telegram_ca_bot_users.json"
        self._nap_nguoi_dung()

    # --- Lưu ngôn ngữ ---
    def _nap_nguoi_dung(self):
        if not self._tep_nguoi_dung.exists():
            return
        try:
            data = json.loads(self._tep_nguoi_dung.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        for key, lang in data.items():
            if lang in CHU:
                self._nguoi_dung[str(key)] = lang

    def _luu_nguoi_dung(self):
        try:
            self._tep_nguoi_dung.parent.mkdir(parents=True, exist_ok=True)
            self._tep_nguoi_dung.write_text(
                json.dumps(self._nguoi_dung, ensure_ascii=False, indent=2),
                encoding="utf-8")
        except OSError:
            pass

    def _ngon_ngu(self, chat_id, from_user=None) -> str:
        key = str(chat_id)
        if key in self._nguoi_dung:
            return self._nguoi_dung[key]
        lang = self.cfg.get("language_mac_dinh", "vi")
        code = str((from_user or {}).get("language_code") or "").lower()
        if code.startswith("vi"):
            lang = "vi"
        elif code.startswith("zh"):
            lang = "zh"
        elif code.startswith("ko"):
            lang = "ko"
        elif code.startswith("en"):
            lang = "en"
        self._nguoi_dung[key] = lang
        return lang

    def _t(self, chat_id) -> dict:
        return CHU[self._nguoi_dung.get(str(chat_id),
                                         self.cfg.get("language_mac_dinh", "vi"))]

    # --- Gọi Telegram ---
    def _goi(self, method, **params):
        return api_call(self.session, self.token, method, **params)

    def _tra_loi(self, chat_id, text, keyboard=None, parse_mode="HTML"):
        params = {
            "chat_id": chat_id,
            "text": str(text)[:4090],
            "disable_web_page_preview": True,
        }
        if parse_mode:
            params["parse_mode"] = parse_mode
        if keyboard:
            params["reply_markup"] = {"inline_keyboard": keyboard}
        ok, _, err = self._goi("sendMessage", **params)
        if not ok:
            desc = str((err or {}).get("description", "")).lower()
            if parse_mode and "parse" in desc:
                params.pop("parse_mode", None)
                ok, _, err = self._goi("sendMessage", **params)
            if not ok:
                print(f"🟡 Không gửi được tin cho {chat_id}: {err}")

    def _sua(self, chat_id, message_id, text, keyboard=None):
        if not message_id:
            self._tra_loi(chat_id, text, keyboard)
            return
        params = {
            "chat_id": chat_id,
            "message_id": message_id,
            "text": str(text)[:4090],
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        }
        if keyboard:
            params["reply_markup"] = {"inline_keyboard": keyboard}
        ok, _, err = self._goi("editMessageText", **params)
        if ok:
            return
        desc = str((err or {}).get("description", "")).lower()
        if "not modified" in desc:
            return
        self._tra_loi(chat_id, text, keyboard)

    # --- Nút ---
    @staticmethod
    def _nut(text, data):
        return {"text": str(text)[:64], "callback_data": str(data)[:64]}

    @staticmethod
    def _nut_url(text, url):
        return {"text": str(text)[:64], "url": str(url)}

    @staticmethod
    def _luoi(buttons, moi_hang=2):
        return [buttons[i:i + moi_hang]
                for i in range(0, len(buttons), moi_hang)]

    def _kb_home(self, t):
        return [
            [self._nut(t["nut_available"], "m:avail"),
             self._nut(t["nut_hom_nay"], "m:today")],
            [self._nut(t["nut_dia_diem"], "m:loc"),
             self._nut(t["nut_tra_cuu"], "m:nhap")],
            [self._nut(t["nut_cap_nhat"], "m:upd"),
             self._nut(t["nut_huong_dan"], "m:help")],
            [self._nut(t["nut_anh"], "m:photos"),
             self._nut(t["nut_ngon_ngu"], "m:lang")],
        ]

    def _kb_dia_diem(self, t, mode):
        tien_to = "u" if mode == "capnhat" else "l"
        buttons = [
            self._nut(f"{loc} ({n})",
                      f"{tien_to}:loc:{quote(loc, safe='')}:0")
            for loc, n in self.kho.dia_diem_thong_ke()
        ]
        rows = self._luoi(buttons)
        if mode == "capnhat":
            rows.append([self._nut(t["nut_nhap_ma"], "m:nhapupd")])
        rows.append([self._nut(t["nut_quay_lai"], "m:home")])
        return rows

    def _kb_danh_sach(self, t, items, loc, page, mode):
        size = int(self.cfg.get("page_size", 18))
        bat_dau = page * size
        slice_items = items[bat_dau:bat_dau + size]
        rows = []
        for ca in slice_items:
            if mode == "capnhat":
                data = f"u:pick:{ca.code}:{quote(loc, safe='')}"
            else:
                data = f"l:code:{ca.code}"
            row = [self._nut(
                f"{ca.hien_thi} · {ca.trang_thai}", data)]
            anh = self.kho.anh_cua(ca.code)
            if anh.startswith("http"):
                row.append(self._nut_url("📸", anh))
            rows.append(row)
        nav = []
        q = quote(loc, safe="")
        tien_to = "u" if mode == "capnhat" else "l"
        if page > 0:
            nav.append(self._nut(t["nut_truoc"],
                                 f"{tien_to}:loc:{q}:{page - 1}"))
        if bat_dau + size < len(items):
            nav.append(self._nut(t["nut_sau"],
                                 f"{tien_to}:loc:{q}:{page + 1}"))
        if nav:
            rows.append(nav)
        rows.append([self._nut(t["nut_quay_lai"],
                               "m:upd" if mode == "capnhat" else "m:loc")])
        return rows

    def _kb_trang_thai(self, t, code, loc):
        buttons = [
            self._nut(f"{emoji_trang_thai(st)} {st}",
                      f"u:st:{code}:{idx}:{quote(loc, safe='')}")
            for idx, st in enumerate(self.cfg["statuses_cap_nhat"])
        ]
        rows = self._luoi(buttons)
        back = (f"u:loc:{quote(loc, safe='')}:0" if loc != "-"
                else "m:upd")
        rows.append([self._nut(t["nut_quay_lai"], back)])
        return rows

    def _kb_xac_nhan(self, t, code, st_idx, loc):
        q = quote(loc, safe="")
        return [
            [self._nut(t["nut_xac_nhan"], f"u:ok:{code}:{st_idx}:{q}")],
            [self._nut(t["nut_doi_dia_diem"], f"u:locpick:{code}:{st_idx}"),
             self._nut(t["nut_huy"], "u:cancel")],
        ]

    def _kb_sau_cap_nhat(self, t):
        return [
            [self._nut(t["nut_xem_ca"], "m:avail"),
             self._nut(t["nut_cap_nhat_tiep"], "m:upd")],
            [self._nut(t["nut_trang_chu"], "m:home")],
        ]

    def _kb_ngon_ngu(self, t):
        rows = []
        for code in ("vi", "en", "zh", "ko"):
            rows.append([self._nut(
                f"{CO_NGON_NGU[code]} {CHU[code]['ten_ngon_ngu']}",
                f"l:lang:{code}")])
        rows.append([self._nut(t["nut_quay_lai"], "m:home")])
        return rows

    def _kb_anh(self, t, anh, anh_2):
        buttons = []
        if anh and anh_2:
            buttons.append(self._nut_url(t["nut_anh_1"], anh))
            buttons.append(self._nut_url(t["nut_anh_2"], anh_2))
        elif anh:
            buttons.append(self._nut_url(t["nut_xem_anh"], anh))
        elif anh_2:
            buttons.append(self._nut_url(t["nut_xem_anh"], anh_2))
        return [buttons] if buttons else []

    # --- Nội dung ---
    def _trang_chu(self, chat_id):
        t = self._t(chat_id)
        return (f"🤖 <b>{t['tieu_de']}</b>\n\n{t['chao']}",
                self._kb_home(t))

    def _ds_available(self, chat_id):
        t = self._t(chat_id)
        items = [ca for ca in self.kho.ca_hom_nay()
                 if ca.trang_thai == "Available"]
        items.sort(key=lambda ca: ca.khoa, reverse=True)
        if not items:
            return (t["available_trong"],
                    [[self._nut(t["nut_cap_nhat"], "m:upd")],
                     [self._nut(t["nut_trang_chu"], "m:home")]])
        lines = [t["available_tieu_de"].format(n=len(items)), ""]
        for ca in items[:35]:
            lines.append(dong_ca(ca))
        if len(items) > 35:
            lines.append(t["con_lai"].format(n=len(items) - 35))
        return ("\n".join(lines),
                [[self._nut(t["nut_anh"], "m:photos")],
                 [self._nut(t["nut_trang_chu"], "m:home")],
                 [self._nut(t["nut_cap_nhat"], "m:upd")]])

    def _ds_hom_nay(self, chat_id):
        t = self._t(chat_id)
        items = self.kho.ca_hom_nay()
        if not items:
            return (t["hom_nay_trong"],
                    [[self._nut(t["nut_cap_nhat"], "m:upd")],
                     [self._nut(t["nut_trang_chu"], "m:home")]])
        lines = [t["hom_nay_tieu_de"].format(n=len(items)), ""]
        tong_dong = 0
        for st in self.cfg["statuses"]:
            nhom = [ca for ca in items if ca.trang_thai == st]
            if not nhom:
                continue
            nhom.sort(key=lambda ca: (ca.hien_thi, ca.khoa))
            lines.append(f"{emoji_trang_thai(st)} <b>{e(st)}</b> ({len(nhom)})")
            for ca in nhom[:12]:
                lines.append(f"   • <b>{e(ca.hien_thi)}</b> · "
                             f"{e(ca.dia_diem)} · {ca.gio[:5]}")
                tong_dong += 1
            if len(nhom) > 12:
                lines.append("   " + t["con_lai"].format(n=len(nhom) - 12))
            lines.append("")
            if tong_dong >= 36:
                lines.append(t["con_lai"].format(n=max(0, len(items) - tong_dong)))
                break
        return ("\n".join(lines).strip(),
                [[self._nut(t["nut_trang_chu"], "m:home")],
                 [self._nut(t["nut_dia_diem"], "m:loc")]])

    def _menu_dia_diem(self, chat_id, mode):
        t = self._t(chat_id)
        if not self.kho.dia_diem_thong_ke():
            return (t["khong_co_du_lieu"],
                    [[self._nut(t["nut_quay_lai"], "m:home")]])
        text = (t["chon_dia_diem_cap_nhat"] if mode == "capnhat"
                else t["chon_dia_diem"])
        return (text, self._kb_dia_diem(t, mode))

    def _ds_theo_dia_diem(self, chat_id, loc, page, mode):
        t = self._t(chat_id)
        canon = self.kho.chuan_dia_diem(loc)
        if not canon:
            raise LoiNguoiDung(t["dia_diem_khong_hop_le"].format(
                danh_sach=", ".join(self.kho.ds_dia_diem())))
        items = self.kho.theo_dia_diem(canon)
        if not items:
            return (t["khong_co_du_lieu"],
                    [[self._nut(t["nut_quay_lai"],
                                "m:upd" if mode == "capnhat" else "m:loc")]])
        tieu_de = (t["cap_nhat_tai"].format(dia_diem=e(canon))
                   if mode == "capnhat"
                   else t["dia_diem_tieu_de"].format(
                       dia_diem=e(canon), n=len(items)))
        return (tieu_de, self._kb_danh_sach(t, items, canon, page, mode))

    def _menu_anh(self, chat_id):
        t = self._t(chat_id)
        items = self.kho.dia_diem_anh_thong_ke()
        if not items:
            return (t["khong_co_anh_dia_diem"],
                    [[self._nut(t["nut_quay_lai"], "m:home")]])
        buttons = [
            self._nut(f"{loc} ({n})", f"p:loc:{quote(loc, safe='')}:0")
            for loc, n in items
        ]
        rows = self._luoi(buttons)
        rows.append([self._nut(t["nut_quay_lai"], "m:home")])
        return t["chon_dia_diem_anh"], rows

    def _giai_anh(self, link):
        """Đổi link t.me/... thành URL ảnh trực tiếp (cache 6 giờ)."""
        if not link or "t.me/" not in link:
            return ""
        now = time.monotonic()
        cu = self._anh_cache.get(link)
        if cu and now - cu[1] < (6 * 3600 if cu[0] else 900):
            return cu[0]
        url = ""
        try:
            resp = requests.get(
                link, params={"embed": "1"}, timeout=15,
                headers={"User-Agent": "Mozilla/5.0"})
            if resp.status_code == 200:
                html = resp.text
                urls = re.findall(
                    r"background-image:url\([\"']?"
                    r"(https://cdn\d+\.telesco\.pe/file/[^\"'\)]+)"
                    r"[\"']?\)",
                    html)
                if urls:
                    url = urls[0]
                else:
                    for pat in (
                        r'property="og:image"[^>]*content="([^"]+)"',
                        r'content="([^"]+)"[^>]*property="og:image"',
                    ):
                        m = re.search(pat, html)
                        if m:
                            url = m.group(1)
                            break
        except requests.RequestException as exc:
            print(f"🟡 Không lấy được ảnh {link}: {exc}")
        self._anh_cache[link] = (url, now)
        return url

    def _gui_luoi_anh(self, chat_id, message_id, loc, page, t):
        canon = self.kho.chuan_dia_diem(loc)
        if not canon:
            raise LoiNguoiDung(t["dia_diem_khong_hop_le"].format(
                danh_sach=", ".join(self.kho.ds_dia_diem())))
        items = self.kho.theo_dia_diem_co_anh(canon)
        if not items:
            self._sua(chat_id, message_id, t["khong_co_anh_dia_diem"],
                      [[self._nut(t["nut_quay_lai"], "m:photos")]])
            return
        size = 10
        tong_trang = max(1, (len(items) + size - 1) // size)
        page = max(0, min(page, tong_trang - 1))
        bat_dau = page * size
        slice_items = items[bat_dau:bat_dau + size]

        with ThreadPoolExecutor(max_workers=min(10, len(slice_items))) as pool:
            urls = list(pool.map(
                lambda x: self._giai_anh(x[1] or x[2]), slice_items))

        media = []
        for (ca, anh, anh_2), url in zip(slice_items, urls):
            if not url:
                continue
            media.append({
                "type": "photo",
                "media": url,
                "caption": (f"📸 <b>{e(ca.hien_thi)}</b> · "
                            f"{e(ca.trang_thai)} · {e(ca.dia_diem)}"),
                "parse_mode": "HTML",
            })

        q = quote(canon, safe="")
        nav = []
        if page > 0:
            nav.append(self._nut(t["nut_truoc"], f"p:loc:{q}:{page - 1}"))
        if page + 1 < tong_trang:
            nav.append(self._nut(t["nut_sau"], f"p:loc:{q}:{page + 1}"))
        header = t["luoi_anh_tieu_de"].format(
            dia_diem=e(canon), n=len(items),
            trang=page + 1, tong=tong_trang)
        rows = [nav] if nav else []
        rows.append([self._nut(t["nut_quay_lai"], "m:photos")])
        self._sua(chat_id, message_id, header, rows)

        if len(media) >= 2:
            ok, _, err = self._goi("sendMediaGroup", chat_id=chat_id,
                                   media=media)
            if not ok:
                print(f"🟡 sendMediaGroup lỗi: {err}")
                self._gui_luoi_anh_nut(chat_id, canon, slice_items, t)
                return
        elif len(media) == 1:
            item = media[0]
            self._goi("sendPhoto", chat_id=chat_id, photo=item["media"],
                      caption=item["caption"], parse_mode="HTML")
        else:
            self._gui_luoi_anh_nut(chat_id, canon, slice_items, t)
            return

        buttons = [
            self._nut(f"{ca.hien_thi} · {ca.trang_thai}",
                      f"l:code:{ca.code}")
            for ca, _, _ in slice_items
        ]
        rows2 = self._luoi(buttons)
        if nav:
            rows2.append(nav)
        rows2.append([self._nut(t["nut_quay_lai"], "m:photos")])
        self._tra_loi(
            chat_id,
            header + "\n" + t["luoi_anh_goi_y"],
            rows2)

    def _gui_luoi_anh_nut(self, chat_id, canon, items, t):
        buttons = []
        for ca, anh, anh_2 in items:
            link = anh or anh_2
            if not link.startswith("http"):
                continue
            buttons.append(self._nut_url(
                f"📸 {ca.hien_thi} · {ca.trang_thai}", link))
        if not buttons:
            self._tra_loi(chat_id, t["khong_co_anh_dia_diem"],
                          [[self._nut(t["nut_quay_lai"], "m:photos")]])
            return
        rows = self._luoi(buttons)
        rows.append([self._nut(t["nut_quay_lai"], "m:photos")])
        self._tra_loi(
            chat_id,
            t["anh_tieu_de"].format(dia_diem=e(canon), n=len(items)),
            rows)

    def _chi_tiet(self, chat_id, ma):
        t = self._t(chat_id)
        ca = self.kho.tim(ma)
        if ca is None:
            nv = self.kho.thong_tin_nhan_vien(ma)
            if nv is None:
                return (t["khong_thay_ma"].format(ma=e(hien_thi_ma(ma)))
                        + "\n" + t["khong_thay_ma_goi_y"],
                        [[self._nut(t["nut_trang_chu"], "m:home")]])
            code = chuan_ma(ma)
            text = t["chua_co_ca"].format(ma=e(nv["hien_thi"]))
            rows = self._kb_anh(t, nv.get("anh", ""), nv.get("anh_2", ""))
            if rows:
                text += "\n" + t["anh_goi_y"]
            rows.append([self._nut(t["nut_cap_nhat"],
                                   f"u:pick:{code}:-")])
            rows.append([self._nut(t["nut_trang_chu"], "m:home")])
            return text, rows
        nv = self.kho.thong_tin_nhan_vien(ca.code) or {}
        text = tao_chi_tiet(ca, t)
        rows = self._kb_anh(t, nv.get("anh", ""), nv.get("anh_2", ""))
        if rows:
            text += "\n" + t["anh_goi_y"]
        rows.append([self._nut(t["nut_cap_nhat"],
                               f"u:pick:{ca.code}:{quote(ca.dia_diem, safe='')}")])
        rows.append([self._nut(t["nut_trang_chu"], "m:home")])
        return text, rows

    def _chon_trang_thai(self, chat_id, ma, loc):
        t = self._t(chat_id)
        ca = self.kho.tim(ma)
        if ca is None:
            nv = self.kho.thong_tin_nhan_vien(ma)
            if nv is None:
                raise LoiNguoiDung(t["khong_thay_ma"].format(
                    ma=e(hien_thi_ma(ma))))
            code = chuan_ma(ma)
            hien = nv["hien_thi"]
            loc = loc if loc != "-" else (nv["dia_diem"] or "-")
            hien_tai = t["chua_co_ca_ngan"]
        else:
            code = ca.code
            hien = ca.hien_thi
            loc = loc if loc != "-" else ca.dia_diem
            hien_tai = t["trang_thai_hien_tai"].format(
                emoji=emoji_trang_thai(ca.trang_thai),
                trang_thai=e(ca.trang_thai), gio=ca.gio[:5])
        text = t["chon_trang_thai"].format(ma=e(hien),
                                           trang_thai_hien_tai=hien_tai)
        return text, self._kb_trang_thai(t, code, loc)

    def _xac_nhan(self, chat_id, code, st_idx, loc):
        t = self._t(chat_id)
        statuses = self.cfg["statuses_cap_nhat"]
        if not (0 <= st_idx < len(statuses)):
            raise LoiNguoiDung(t["trang_thai_khong_hop_le"].format(
                danh_sach=", ".join(statuses)))
        trang_thai = statuses[st_idx]
        if loc == "-":
            text = t["chon_dia_diem_sau"].format(
                ma=e(hien_thi_ma(code)),
                emoji=emoji_trang_thai(trang_thai),
                trang_thai=e(trang_thai))
            return text, self._kb_chon_dia_diem_sau(t, code, st_idx)
        canon = self.kho.chuan_dia_diem(loc)
        if not canon:
            raise LoiNguoiDung(t["dia_diem_khong_hop_le"].format(
                danh_sach=", ".join(self.kho.ds_dia_diem())))
        ca = self.kho.tim(code)
        hien = ca.hien_thi if ca else hien_thi_ma(code)
        now = datetime.now(self.kho.tz)
        text = t["xac_nhan"].format(
            ma=e(hien), emoji=emoji_trang_thai(trang_thai),
            trang_thai=e(trang_thai), dia_diem=e(canon),
            gio=now.strftime("%H:%M"), ngay=now.strftime("%d/%m/%Y"))
        return text, self._kb_xac_nhan(t, code, st_idx, canon)

    def _kb_chon_dia_diem_sau(self, t, code, st_idx):
        buttons = [
            self._nut(f"{loc} ({n})",
                      f"u:ok:{code}:{st_idx}:{quote(loc, safe='')}")
            for loc, n in self.kho.dia_diem_thong_ke()
        ]
        rows = self._luoi(buttons)
        rows.append([self._nut(t["nut_huy"], "u:cancel")])
        return rows

    # --- Ghi ca ---
    def _con_cho(self, uid):
        last = self._lan_ghi.get(uid, 0.0)
        con = float(self.cfg.get("cooldown_seconds", 10)) - (
            time.monotonic() - last)
        return int(con + 0.999) if con > 0 else 0

    def _nguon(self, from_user, uid):
        # Chỉ ghi ID Telegram (không ghi tên) để giảm lộ dữ liệu cá nhân.
        uid = (from_user or {}).get("id") or uid
        return f"Telegram {uid}"

    def _thuc_hien_ghi(self, chat_id, message_id, code, st_idx, loc,
                       from_user, uid):
        t = self._t(chat_id)
        con = self._con_cho(uid)
        if con:
            raise LoiNguoiDung(t["cho_chut"].format(giay=con))
        statuses = self.cfg["statuses_cap_nhat"]
        if not (0 <= st_idx < len(statuses)):
            raise LoiNguoiDung(t["trang_thai_khong_hop_le"].format(
                danh_sach=", ".join(statuses)))
        trang_thai = statuses[st_idx]
        canon = self.kho.chuan_dia_diem(loc)
        if not canon:
            raise LoiNguoiDung(t["dia_diem_khong_hop_le"].format(
                danh_sach=", ".join(self.kho.ds_dia_diem())))
        try:
            kq = self.kho.ghi_ca(code, trang_thai, canon,
                                 self._nguon(from_user, uid))
        except Exception as exc:
            print(f"🔴 Lỗi ghi ca: {exc}")
            raise LoiNguoiDung(t["cap_nhat_loi"]) from exc
        if not kq:
            raise LoiNguoiDung(t["khong_thay_ma"].format(
                ma=e(hien_thi_ma(code))))
        self._lan_ghi[uid] = time.monotonic()
        self._cho_ma.pop(chat_id, None)
        text = t["cap_nhat_ok"].format(
            ma=e(kq["ma"]),
            emoji=emoji_trang_thai(trang_thai),
            trang_thai=e(trang_thai),
            dia_diem=e(kq["dia_diem"]),
            gio=kq["gio"][:5],
            ngay=hien_thi_ngay(kq["ngay"]),
        )
        self._sua(chat_id, message_id, text, self._kb_sau_cap_nhat(t))

    # --- Xử lý tin nhắn ---
    def _xu_ly_tin_nhan(self, msg):
        chat = msg.get("chat") or {}
        chat_id = chat.get("id")
        if chat_id is None:
            return
        from_user = msg.get("from") or {}
        uid = from_user.get("id", chat_id)
        lang = self._ngon_ngu(chat_id, from_user)
        t = CHU[lang]
        text = (msg.get("text") or "").strip()

        if not text:
            self._tra_loi(chat_id, t["khong_hieu"], self._kb_home(t))
            return

        if text.startswith("/"):
            cmd, _, rest = text.partition(" ")
            cmd = cmd[1:].split("@")[0].lower()
            rest = rest.strip()

            if cmd in ("start", "menu", "home"):
                self._cho_ma.pop(chat_id, None)
                self._tra_loi(chat_id, *self._trang_chu(chat_id))
            elif cmd in ("ca", "available"):
                self._tra_loi(chat_id, *self._ds_available(chat_id))
            elif cmd in ("homnay", "today"):
                self._tra_loi(chat_id, *self._ds_hom_nay(chat_id))
            elif cmd in ("anh", "photos", "hinh"):
                self._tra_loi(chat_id, *self._menu_anh(chat_id))
            elif cmd in ("tim", "ma", "search"):
                if rest:
                    self._tra_loi(chat_id, *self._chi_tiet(chat_id, rest))
                else:
                    self._cho_ma[chat_id] = "xem"
                    self._tra_loi(
                        chat_id, t["gui_ma"],
                        [[self._nut(t["nut_quay_lai"], "m:home")]])
            elif cmd in ("capnhat", "update"):
                self._lenh_cap_nhat(chat_id, rest, from_user, uid)
            elif cmd in ("huongdan", "help"):
                self._tra_loi(chat_id, t["huong_dan"], self._kb_home(t))
            elif cmd in ("ngonngu", "language", "lang"):
                self._tra_loi(chat_id, t["ngon_ngu_tieu_de"],
                              self._kb_ngon_ngu(t))
            elif cmd == "id":
                self._tra_loi(chat_id,
                              t["id_cua_ban"].format(id=chat_id))
            else:
                self._tra_loi(chat_id, t["khong_hieu"], self._kb_home(t))
            return

        # Người dùng đang được hỏi mã
        if chat_id in self._cho_ma:
            muc_dich = self._cho_ma.pop(chat_id)
            ma = text.split()[0]
            try:
                if muc_dich == "capnhat":
                    self._tra_loi(chat_id,
                                  *self._chon_trang_thai(chat_id, ma, "-"))
                else:
                    self._tra_loi(chat_id, *self._chi_tiet(chat_id, ma))
            except LoiNguoiDung as exc:
                self._tra_loi(chat_id, str(exc), self._kb_home(t))
            return

        if re.fullmatch(r"\d+", text):
            self._tra_loi(chat_id, *self._chi_tiet(chat_id, text))
            return

        loc = self.kho.chuan_dia_diem(text)
        if loc:
            self._tra_loi(chat_id,
                          *self._ds_theo_dia_diem(chat_id, loc, 0, "xem"))
            return

        self._tra_loi(chat_id, t["khong_hieu"], self._kb_home(t))

    def _lenh_cap_nhat(self, chat_id, rest, from_user, uid):
        t = self._t(chat_id)
        parts = rest.split()
        if len(parts) < 2:
            self._tra_loi(chat_id, t["cu_phap"], self._kb_home(t))
            return
        ma = parts[0]
        con_lai = " ".join(parts[1:])
        statuses = sorted(self.cfg["statuses_cap_nhat"],
                          key=len, reverse=True)
        trang_thai = None
        loc_text = ""
        for st in statuses:
            if bo_dau(con_lai).startswith(bo_dau(st)):
                trang_thai = st
                loc_text = con_lai[len(st):].strip()
                break
        if not trang_thai:
            self._tra_loi(chat_id, t["trang_thai_khong_hop_le"].format(
                danh_sach=", ".join(self.cfg["statuses_cap_nhat"])),
                self._kb_home(t))
            return

        ca = self.kho.tim(ma)
        nv = self.kho.thong_tin_nhan_vien(ma)
        if ca is None and nv is None:
            self._tra_loi(chat_id, t["khong_thay_ma"].format(
                ma=e(hien_thi_ma(ma))), self._kb_home(t))
            return

        if loc_text:
            loc = self.kho.chuan_dia_diem(loc_text)
            if not loc:
                self._tra_loi(chat_id, t["dia_diem_khong_hop_le"].format(
                    danh_sach=", ".join(self.kho.ds_dia_diem())),
                    self._kb_home(t))
                return
        elif ca is not None:
            loc = ca.dia_diem
        else:
            self._tra_loi(chat_id, t["cu_phap"], self._kb_home(t))
            return

        con = self._con_cho(uid)
        if con:
            self._tra_loi(chat_id, t["cho_chut"].format(giay=con))
            return
        try:
            kq = self.kho.ghi_ca(ma, trang_thai, loc,
                                 self._nguon(from_user, uid))
        except Exception as exc:  # noqa: BLE001
            print(f"🔴 Lỗi ghi ca: {exc}")
            self._tra_loi(chat_id, t["cap_nhat_loi"])
            return
        if not kq:
            self._tra_loi(chat_id, t["khong_thay_ma"].format(
                ma=e(hien_thi_ma(ma))))
            return
        self._lan_ghi[uid] = time.monotonic()
        self._tra_loi(chat_id, t["cap_nhat_ok"].format(
            ma=e(kq["ma"]),
            emoji=emoji_trang_thai(trang_thai),
            trang_thai=e(trang_thai),
            dia_diem=e(kq["dia_diem"]),
            gio=kq["gio"][:5],
            ngay=hien_thi_ngay(kq["ngay"])),
            self._kb_sau_cap_nhat(t))

    # --- Xử lý nút bấm ---
    def _xu_ly_callback(self, cq):
        cq_id = cq.get("id")
        data = cq.get("data") or ""
        msg = cq.get("message") or {}
        chat_id = (msg.get("chat") or {}).get("id")
        message_id = msg.get("message_id")
        from_user = cq.get("from") or {}
        uid = from_user.get("id")
        if chat_id is None:
            self._goi("answerCallbackQuery", callback_query_id=cq_id)
            return

        lang = self._ngon_ngu(chat_id, from_user)
        t = CHU[lang]
        parts = data.split(":")

        try:
            if parts[0] == "m":
                self._xu_ly_menu(chat_id, message_id, parts, t)
            elif parts[0] == "l" and len(parts) >= 3:
                self._xu_ly_lien_ket(chat_id, message_id, parts, t)
            elif parts[0] == "u":
                self._xu_ly_cap_nhat(chat_id, message_id, parts, t,
                                     from_user, uid)
            elif parts[0] == "p":
                self._xu_ly_anh(chat_id, message_id, parts, t)
            else:
                raise LoiNguoiDung(t["khong_hieu"])
            self._goi("answerCallbackQuery", callback_query_id=cq_id)
        except LoiNguoiDung as exc:
            self._goi("answerCallbackQuery", callback_query_id=cq_id,
                      text=str(exc)[:200], show_alert=True)
        except Exception as exc:  # noqa: BLE001
            print(f"🔴 Lỗi xử lý nút {data!r}: {exc}")
            traceback.print_exc()
            self._goi("answerCallbackQuery", callback_query_id=cq_id,
                      text=t["sheet_loi"], show_alert=True)

    def _xu_ly_menu(self, chat_id, message_id, parts, t):
        muc = parts[1] if len(parts) > 1 else ""
        if muc == "home":
            text, kb = self._trang_chu(chat_id)
            self._sua(chat_id, message_id, text, kb)
        elif muc == "avail":
            self._sua(chat_id, message_id, *self._ds_available(chat_id))
        elif muc == "today":
            self._sua(chat_id, message_id, *self._ds_hom_nay(chat_id))
        elif muc == "loc":
            self._sua(chat_id, message_id,
                      *self._menu_dia_diem(chat_id, "xem"))
        elif muc == "upd":
            self._sua(chat_id, message_id,
                      *self._menu_dia_diem(chat_id, "capnhat"))
        elif muc == "help":
            self._sua(chat_id, message_id, t["huong_dan"],
                      self._kb_home(t))
        elif muc == "photos":
            self._sua(chat_id, message_id, *self._menu_anh(chat_id))
        elif muc == "lang":
            self._sua(chat_id, message_id, t["ngon_ngu_tieu_de"],
                      self._kb_ngon_ngu(t))
        elif muc in ("nhap", "nhapupd"):
            self._cho_ma[chat_id] = (
                "capnhat" if muc == "nhapupd" else "xem")
            self._sua(chat_id, message_id, t["gui_ma"],
                      [[self._nut(t["nut_quay_lai"], "m:home")]])
        else:
            raise LoiNguoiDung(t["khong_hieu"])

    def _xu_ly_lien_ket(self, chat_id, message_id, parts, t):
        loai = parts[1]
        if loai == "lang" and len(parts) >= 3:
            lang = parts[2]
            if lang not in CHU:
                raise LoiNguoiDung(t["khong_hieu"])
            self._nguoi_dung[str(chat_id)] = lang
            self._luu_nguoi_dung()
            t_moi = CHU[lang]
            self._sua(chat_id, message_id,
                      f"{t_moi['da_doi_ngon_ngu']}\n\n"
                      f"🤖 <b>{t_moi['tieu_de']}</b>\n\n{t_moi['chao']}",
                      self._kb_home(t_moi))
        elif loai == "loc" and len(parts) >= 4:
            loc = unquote(parts[2])
            page = int(parts[3])
            self._sua(chat_id, message_id,
                      *self._ds_theo_dia_diem(chat_id, loc, page, "xem"))
        elif loai == "code" and len(parts) >= 3:
            self._sua(chat_id, message_id,
                      *self._chi_tiet(chat_id, parts[2]))
        else:
            raise LoiNguoiDung(t["khong_hieu"])

    def _xu_ly_anh(self, chat_id, message_id, parts, t):
        loai = parts[1] if len(parts) > 1 else ""
        if loai == "loc" and len(parts) >= 4:
            loc = unquote(parts[2])
            page = int(parts[3])
            self._gui_luoi_anh(chat_id, message_id, loc, page, t)
            return
        raise LoiNguoiDung(t["khong_hieu"])

    def _xu_ly_cap_nhat(self, chat_id, message_id, parts, t,
                        from_user, uid):
        loai = parts[1] if len(parts) > 1 else ""
        if loai == "cancel":
            self._sua(chat_id, message_id, t["da_huy"],
                      [[self._nut(t["nut_trang_chu"], "m:home")]])
            return
        if loai == "loc" and len(parts) >= 4:
            loc = unquote(parts[2])
            page = int(parts[3])
            self._sua(chat_id, message_id,
                      *self._ds_theo_dia_diem(chat_id, loc, page, "capnhat"))
            return
        if loai == "pick" and len(parts) >= 4:
            code = parts[2]
            loc = unquote(parts[3])
            self._sua(chat_id, message_id,
                      *self._chon_trang_thai(chat_id, code, loc))
            return
        if loai == "st" and len(parts) >= 5:
            code = parts[2]
            st_idx = int(parts[3])
            loc = unquote(parts[4])
            self._sua(chat_id, message_id,
                      *self._xac_nhan(chat_id, code, st_idx, loc))
            return
        if loai == "locpick" and len(parts) >= 4:
            code = parts[2]
            st_idx = int(parts[3])
            statuses = self.cfg["statuses_cap_nhat"]
            if not (0 <= st_idx < len(statuses)):
                raise LoiNguoiDung(t["trang_thai_khong_hop_le"].format(
                    danh_sach=", ".join(statuses)))
            trang_thai = statuses[st_idx]
            text = t["chon_dia_diem_sau"].format(
                ma=e(hien_thi_ma(code)),
                emoji=emoji_trang_thai(trang_thai),
                trang_thai=e(trang_thai))
            self._sua(chat_id, message_id, text,
                      self._kb_chon_dia_diem_sau(t, code, st_idx))
            return
        if loai == "ok" and len(parts) >= 5:
            code = parts[2]
            st_idx = int(parts[3])
            loc = unquote(parts[4])
            self._thuc_hien_ghi(chat_id, message_id, code, st_idx, loc,
                                from_user, uid)
            return
        raise LoiNguoiDung(t["khong_hieu"])

    # --- Đăng ký lệnh + chạy ---
    def _dat_lenh(self):
        for lang, cmds in LENH.items():
            kwargs: dict = {"commands": cmds}
            if lang != self.cfg.get("language_mac_dinh", "vi"):
                kwargs["language_code"] = lang
            ok, _, err = self._goi("setMyCommands", **kwargs)
            if not ok:
                print(f"🟡 Không đặt được lệnh cho {lang}: {err}")

    def chay(self, token):
        global BOT_USERNAME
        self.token = token
        ok, me, err = self._goi("getMe")
        if not ok:
            raise SystemExit(f"🔴 Token không hợp lệ: {err}")
        BOT_USERNAME = (me or {}).get("username", "")
        print(f"🟢 Bot @{BOT_USERNAME} đã kết nối Telegram.")
        if not os.getenv("WEBHOOK_URL", "").strip():
            self._goi("deleteWebhook", drop_pending_updates=False)
        self._dat_lenh()
        bat_health_server()
        bat_tu_giu_song()
        print("🟢 Bot đang chạy. Nhấn Ctrl+C để dừng.")

        offset = 0
        while True:
            ok, res, err = api_call(
                self.session, token, "getUpdates",
                offset=offset, timeout=25,
                allowed_updates=["message", "callback_query"])
            if not ok:
                code = (err or {}).get("code")
                if code == 409:
                    print("🟡 Có tiến trình khác dùng cùng token; "
                          "chờ 15 giây rồi thử lại.")
                    time.sleep(15)
                    continue
                if code == 429:
                    cho = ((err or {}).get("parameters") or {}).get(
                        "retry_after", 3)
                    time.sleep(float(cho) + 1)
                    continue
                print(f"🟡 Lỗi getUpdates: {err}")
                time.sleep(3)
                continue

            for upd in res or []:
                offset = max(offset, int(upd.get("update_id", 0)) + 1)
                try:
                    if "callback_query" in upd:
                        self._xu_ly_callback(upd["callback_query"])
                    elif "message" in upd:
                        self._xu_ly_tin_nhan(upd["message"])
                except Exception as exc:  # noqa: BLE001
                    print(f"🔴 Lỗi xử lý update: {exc}")
                    traceback.print_exc()


# ----------------------------- Kiểm tra -----------------------------
def chay_kiem_tra(kho: KhoSheet, cfg: dict) -> int:
    try:
        kho._lay_du_lieu()
    except Exception as exc:  # noqa: BLE001
        print(f"🔴 Không đọc được Google Sheet: {exc}")
        return 1

    moi = kho.moi_nhat()
    hom_nay = kho.ca_hom_nay()
    print(f"🟢 Kết nối Sheet thành công: {kho.sid}")
    print(f"🟤 Nhân viên trong tab '{kho.tab_nv}': {len(kho._nhan_vien)}")
    co_anh = sum(1 for nv in kho._nhan_vien.values()
                 if nv.get("anh") or nv.get("anh_2"))
    print(f"🟤 Nhân viên có ảnh: {co_anh}")
    print(f"🟤 Dòng ca đã đọc: {len(kho._danh_sach_ca or [])}")
    print(f"🟤 Mã có dữ liệu ca: {len(moi)}")
    print(f"🟤 Dòng ca hôm nay: {len(hom_nay)}")
    print(f"🟤 Quyền cập nhật cho khách: "
          f"{', '.join(cfg['statuses_cap_nhat'])}")
    print("🏙️ Địa điểm (số nhân viên có ca gần nhất):")
    for loc, n in kho.dia_diem_thong_ke():
        print(f"   • {loc}: {n}")
    print("🟢 Một vài ca mới nhất (không có username):")
    for ca in sorted(moi.values(), key=lambda x: x.khoa,
                     reverse=True)[:5]:
        print(f"   • {ca.hien_thi} · {ca.trang_thai} · "
              f"{ca.dia_diem} · {ca.ngay} {ca.gio[:5]}")
    return 0


def chay_tu_kiem_tra(kho: KhoSheet, cfg: dict) -> int:
    loi = []

    def kiem(ten, dieu_kien):
        if dieu_kien:
            print(f"🟢 {ten}")
        else:
            print(f"🔴 {ten}")
            loi.append(ten)

    kiem("Chuẩn hóa mã 501.0 -> 501", chuan_ma("501.0") == "501")
    kiem("Chuẩn hóa mã 074 -> 74", chuan_ma("074") == "74")
    kiem("Hiển thị mã giữ số 0 đầu", hien_thi_ma("074") == "074")
    kiem("Chuẩn hóa ngày 16/04/2026",
         chuan_ngay("16/04/2026") == "2026-04-16")
    kiem("Chuẩn hóa giờ 9:05 -> 09:05:00",
         chuan_gio("9:05") == "09:05:00")
    kiem("Bỏ dấu tiếng Việt",
         bo_dau("Parañaque") == "paranaque")

    ca = Ca(code="501", hien_thi="501", trang_thai="Available",
            dia_diem="Pasay", ngay="2026-12-13", gio="15:19:20",
            dong=2, username="@bi_mat_nhan_vien")
    hien = (dong_ca(ca) + tao_chi_tiet(ca, CHU["vi"])
            + tao_chi_tiet(ca, CHU["en"])
            + tao_chi_tiet(ca, CHU["zh"])
            + tao_chi_tiet(ca, CHU["ko"]))
    kiem("Không lộ username trong tin nhắn", "@bi_mat_nhan_vien" not in hien)
    kiem("Không lộ username trong repr", "@bi_mat_nhan_vien" not in repr(ca))
    kiem("Bốn ngôn ngữ có đủ khóa",
         all(set(CHU["vi"]) == set(CHU[lg]) for lg in ("en", "zh", "ko")))
    kiem("Mã trạng thái có emoji",
         emoji_trang_thai("Available") == "🟢"
         and emoji_trang_thai("Off duty") == "⚫")

    try:
        kho._lay_du_lieu()
        kiem(f"Đọc Sheet: {len(kho.moi_nhat())} mã có ca",
             len(kho.moi_nhat()) > 0)
        co_anh = sum(1 for nv in kho._nhan_vien.values()
                     if nv.get("anh") or nv.get("anh_2"))
        kiem(f"Đọc ảnh nhân viên: {co_anh} người có ảnh", co_anh > 0)
    except Exception as exc:  # noqa: BLE001
        print(f"🔴 Không đọc được Sheet: {exc}")
        loi.append("Đọc Sheet")

    if loi:
        print(f"\n🔴 Tự kiểm tra thất bại: {len(loi)} mục.")
        return 1
    print("\n🟢 Tự kiểm tra đạt toàn bộ.")
    return 0


# ----------------------------- CLI -----------------------------
def main():
    p = argparse.ArgumentParser(
        description="Bot Telegram xem và cập nhật ca làm việc (4 ngôn ngữ)")
    p.add_argument("--check", action="store_true",
                   help="Kiểm tra cấu hình và đọc thử Google Sheet")
    p.add_argument("--selftest", action="store_true",
                   help="Kiểm tra riêng tư, chuẩn hóa và đọc Sheet")
    p.add_argument("--token-file", default=None,
                   help="File .env chứa TELEGRAM_BOT_TOKEN")
    args = p.parse_args()

    cfg = nap_cau_hinh()
    kho = KhoSheet(cfg)
    if args.check:
        return chay_kiem_tra(kho, cfg)
    if args.selftest:
        return chay_tu_kiem_tra(kho, cfg)

    token = nap_token(args.token_file)
    bot = Bot(cfg, kho)
    try:
        bot.chay(token)
    except KeyboardInterrupt:
        print("\n🔴 Đã dừng bot.")
        return 130
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
