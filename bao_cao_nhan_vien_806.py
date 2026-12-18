"""Báo cáo hồ sơ nhân viên theo mã số từ sheet SERVICE LIST.

NGUỒN : Google Sheet phản hồi form đăng ký nhân viên
        (tab `SERVICE LIST`, dòng có "What is your girl code number?").
ĐÍCH  : Google Sheet trong thư mục Drive `Bao_Cao_Quan_Ly`
        (qua sheet_reports.publish_data, chia sẻ Writer cho toàn bộ Gmail).

CÁCH DÙNG:
    python bao_cao_nhan_vien_806.py                 # 1 trang tiếng Việt
    python bao_cao_nhan_vien_806.py --ngon-ngu all  # 4 trang: Việt-Anh-Trung-Hàn
    python bao_cao_nhan_vien_806.py --ngon-ngu en   # 1 trang tiếng Anh
    python bao_cao_nhan_vien_806.py --day-du        # 5 tab chi tiết (tiếng Việt)
    python bao_cao_nhan_vien_806.py --ma 806 --dry-run
"""

import argparse
import json
import os
import re
import threading
import time
from collections import Counter
from datetime import datetime
from pathlib import Path

import httplib2
from google.oauth2.service_account import Credentials as SACred
from google_auth_httplib2 import AuthorizedHttp
from googleapiclient.discovery import build

try:  # Chỉ cần khi xuất báo cáo lên Google Sheet; web không bắt buộc.
    from sheet_reports import publish_data, share_file
except Exception:  # noqa: BLE001
    publish_data = None
    share_file = None

BASE = Path(__file__).resolve().parent
SA_FILE = Path(os.getenv("GOOGLE_CREDENTIALS_FILE",
                         str(BASE / "fb_sheet_sa.json")))
SA_JSON = os.getenv("GOOGLE_CREDENTIALS", "").strip()
SID = "1Oci943jIhOwW8thYim-crs4w6mAWk9cquTI-qkYLldU"
TAB = "SERVICE LIST"
URL = (f"https://docs.google.com/spreadsheets/d/{SID}/edit"
       f"#gid=1043204239")
URL_NGAN = f"https://docs.google.com/spreadsheets/d/{SID}/edit"
CSKH_URL = "https://t.me/manila_xiuche2026"
PRICE_LIST_VI = (
    "🇻🇳 Dịch vụ 1: 4000p/1 lần 60 phút 🇻🇳\n"
    "🇻🇳 Dịch vụ 2: 7000p/2 lần/3 tiếng 🇻🇳\n"
    "🇻🇳 Dịch vụ 3: 12000p/không giới hạn/8 tiếng 🇻🇳\n"
    "🇻🇳 Dịch vụ 4: 14000p/không giới hạn/12 giờ 🇻🇳"
)
PRICE_LIST_EN = (
    "🇻🇳 Service 1: 4000p / 1 time / 60 minutes 🇻🇳\n"
    "🇻🇳 Service 2: 7000p / 2 times / 3 hours 🇻🇳\n"
    "🇻🇳 Service 3: 12000p / unlimited / 8 hours 🇻🇳\n"
    "🇻🇳 Service 4: 14000p / unlimited / 12 hours 🇻🇳"
)
PRICE_LIST_ZH = (
    "🇻🇳 服务 1：4000p / 1 次 / 60 分钟 🇻🇳\n"
    "🇻🇳 服务 2：7000p / 2 次 / 3 小时 🇻🇳\n"
    "🇻🇳 服务 3：12000p / 不限次数 / 8 小时 🇻🇳\n"
    "🇻🇳 服务 4：14000p / 不限次数 / 12 小时 🇻🇳"
)
PRICE_LIST_KO = (
    "🇻🇳 서비스 1: 4000p / 1회 / 60분 🇻🇳\n"
    "🇻🇳 서비스 2: 7000p / 2회 / 3시간 🇻🇳\n"
    "🇻🇳 서비스 3: 12000p / 무제한 / 8시간 🇻🇳\n"
    "🇻🇳 서비스 4: 14000p / 무제한 / 12시간 🇻🇳"
)
SCOPES = ["https://www.googleapis.com/auth/spreadsheets.readonly"]


def _creds(scopes):
    """Ưu tiên JSON trong biến môi trường (Render), sau đó tới file."""
    if SA_JSON:
        return SACred.from_service_account_info(
            json.loads(SA_JSON), scopes=scopes)
    return SACred.from_service_account_file(str(SA_FILE), scopes=scopes)


_SERVICE_CACHE: dict = {}
_SERVICE_LOCK = threading.Lock()
_SHEET_API_LOCK = threading.Lock()
_BANG_CACHE: dict = {"at": 0.0, "data": None}
_BANG_LOCK = threading.Lock()
BANG_CACHE_SECONDS = int(os.getenv("BAO_CAO_BANG_CACHE_SECONDS", "300"))


def _sheets_service(scopes=None):
    """Tạo Sheets API có timeout, dùng chung 1 client cho mỗi bộ quyền."""
    key = tuple(scopes or SCOPES)
    with _SERVICE_LOCK:
        svc = _SERVICE_CACHE.get(key)
        if svc is not None:
            return svc
        creds = _creds(list(key))
        http = AuthorizedHttp(creds, http=httplib2.Http(timeout=20))
        svc = build("sheets", "v4", http=http, cache_discovery=False)
        _SERVICE_CACHE[key] = svc
        return svc


def lay_gia_tri(spreadsheet_id: str, rng: str, scopes=None) -> list:
    """Đọc một vùng Google Sheet; tuần tự hóa lời gọi để dùng chung client an toàn."""
    svc = _sheets_service(scopes or SCOPES)
    with _SHEET_API_LOCK:
        return svc.spreadsheets().values().get(
            spreadsheetId=spreadsheet_id, range=rng).execute().get(
                "values", [])

# Cột (0-based) -> nhãn hồ sơ
HO_SO = [
    (0, "Mã số nhân viên", "Mã số dùng để khách chọn"),
    (-1, "Liên hệ CSKH", "Vui lòng liên hệ CSKH"),
    (1, "Thời gian đăng ký", "Thời điểm gửi form"),
    (3, "Người giới thiệu", "Giá trị gốc trong form"),
    (5, "Ngày sinh", "Theo giấy tờ tùy thân"),
    (6, "Tuổi", "Tự khai"),
    (7, "Cân nặng", "Tự khai"),
    (8, "Chiều cao", "Tự khai"),
    (9, "Vòng ngực", "Tự khai"),
    (10, "Màu da", "Tự khai"),
    (11, "Số con", "Khách thường hỏi"),
    (12, "Vết rạn da", "Khách thường hỏi"),
    (13, "Công việc hiện tại", "Tự khai"),
    (14, "Công ty cũ", "Kinh nghiệm trước đây"),
    (15, "Thu nhập mong muốn", "Mỗi ngày"),
    (33, "Hình thức làm việc", "Ở nhà hay on call"),
    (43, "Địa điểm có thể tự đến", "Không cần đón"),
]

# Cột (0-based) -> (loại, nhóm, tên mục)
COT_LOI = "Dịch vụ cốt lõi"
XAC_MINH = "Xác minh dịch vụ"
THONG_TIN = "Thông tin khác"

DICH_VU = [
    (16, COT_LOI, "Nhóm dịch vụ", "Xuất tinh vào miệng"),
    (17, COT_LOI, "Nhóm dịch vụ", "Xuất tinh lên mặt"),
    (18, COT_LOI, "Nhóm dịch vụ", "Ăn trứng (bản dịch nội bộ: liếm trứng)"),
    (19, COT_LOI, "Nhóm dịch vụ", "Hôn"),
    (20, COT_LOI, "Nhóm dịch vụ", "Nuốt sâu (deep throat)"),
    (21, COT_LOI, "Nhóm dịch vụ", "Liếm mông"),
    (22, COT_LOI, "Nhóm dịch vụ", "Quan hệ qua đường hậu môn"),
    (23, COT_LOI, "Nhóm dịch vụ", "Tư thế 69 kèm BJ"),
    (24, COT_LOI, "Nhóm dịch vụ", "Chơi đồ chơi cùng khách"),
    (25, COT_LOI, "Nhóm dịch vụ", "Uống bia/rượu cùng khách"),
    (26, COT_LOI, "Nhóm dịch vụ", "Phục vụ 2 khách cùng lúc"),
    (27, COT_LOI, "Nhóm dịch vụ", "2 nhân viên phục vụ 1 khách"),
    (28, COT_LOI, "Nhóm thời gian", "Qua đêm 8 giờ"),
    (29, COT_LOI, "Nhóm thời gian", "Qua đêm 12 giờ"),
    (36, COT_LOI, "Nhóm thời gian", "Nhận khách trong 8 giờ"),
    (37, COT_LOI, "Nhóm thời gian", "Nhận khách trong 12 giờ"),
    (35, COT_LOI, "Nhóm an toàn", "BJ không dùng bao cao su"),
    (38, COT_LOI, "Nhóm an toàn", "Tắm chung với khách trước khi bắt đầu"),
    (45, XAC_MINH, "Nhóm xác minh", "BJ tốt và có kinh nghiệm?"),
    (46, XAC_MINH, "Nhóm xác minh", "BJ đến khi xuất vào miệng?"),
    (47, XAC_MINH, "Nhóm xác minh", "Massage khởi động trước khi quan hệ?"),
    (44, THONG_TIN, "Nhóm thông tin", "Đang niềng răng?"),
    (49, THONG_TIN, "Nhóm thông tin", "Sẵn sàng sang Trung Quốc nếu đủ điều kiện?"),
]

# Nhãn rút gọn cho bản in 1 trang (giữ đủ nghĩa, tránh xuống dòng)
TEN_NGAN = {
    18: "Ăn trứng",
    22: "Quan hệ qua hậu môn",
    38: "Tắm chung với khách trước",
    47: "Massage khởi động trước?",
    49: "Sẵn sàng sang Trung Quốc?",
}

# Bản dịch cho 4 ngôn ngữ (mỗi ngôn ngữ 1 trang)
LANG = {
    "vi": {
        "title": "BÁO CÁO NHÂN VIÊN MÃ {ma}",
        "source": "Nguồn: tab {tab}, dòng {dong} · Lập lúc: {time}",
        "sec1": "1. HỒ SƠ CÁ NHÂN",
        "sec2": "2. DỊCH VỤ & GIỚI HẠN",
        "sec3": "3. TỔNG HỢP & LƯU Ý",
        "code": "Mã nhân viên",
        "age_dob": "Tuổi / Ngày sinh",
        "age_fmt": "{age} tuổi ({dob})",
        "contact": "Liên hệ CSKH",
        "contact_label": "Telegram/SĐT",
        "appearance": "Ngoại hình",
        "appearance_fmt": "{w} · {height_label} {h} · {skin}",
        "height_label": "cao",
        "verification": "cần xác minh",
        "skin": "nâu nhạt",
        "children_marks": "Số con / Rạn da",
        "children_fmt": "{n} con · Rạn da: {mark}",
        "work_type": "Hình thức",
        "on_call": "Trực theo cuộc gọi (on call)",
        "stay_in": "Ở nhà (stay in)",
        "little": "Ít",
        "fading": "Đang mờ",
        "location": "Địa điểm tự đến",
        "experience": "Kinh nghiệm",
        "no_experience": "Chưa có Nuru / dầu / Lingam",
        "strength": "Điểm mạnh",
        "body": "Dáng người",
        "referrer": "Người giới thiệu",
        "referrer_value": "Tốt bụng, thấu hiểu, biết yêu thương",
        "stt": "STT", "service": "Dịch vụ", "answer": "Trả lời",
        "result": "Kết luận",
        "yes": "Có", "no": "Không", "medium": "Trung bình",
        "none": "Chưa có", "photo": "Có ảnh",
        "nuru": "Nuru", "oil": "Dầu", "lingam": "Lingam",
        "months": "tháng",
        "experienced": "Có kinh nghiệm",
        "core": "Dịch vụ cốt lõi",
        "extra": "Xác minh bổ sung",
        "other": "Thông tin khác",
        "total_label": "Tổng đối chiếu",
        "warning_label": "Cảnh báo",
        "source_label": "Nguồn dữ liệu",
        "price_label": "Bảng báo giá",
        "price_list": PRICE_LIST_VI,
        "warning": ("Chiều cao '6cm', vòng ngực 'Yes', người giới thiệu "
                    "ghi mô tả, nơi on call 'Yes' — cần xác minh"),
        "warn_height": "Chiều cao '{v}' chưa hợp lý",
        "warn_chest": "Vòng ngực nhập '{v}'",
        "warn_referrer": "Người giới thiệu ghi mô tả, không phải mã số",
        "warn_oncall": "Nơi on call nhập '{v}'",
        "warn_age": "Ngày sinh và tuổi không khớp",
        "no_warning": "Không phát hiện ô nhập bất thường",
        "core_fmt": "🟢 Có {co}/{n} ({pct}%) · 🔴 Không {kh}/{n} · ⬜ Chưa có {none}/{n}",
        "extra_fmt": "🟢 Có {co} · 🔴 Không {kh} · 🟡 Trung bình {mid} · ⬜ Chưa có {none}",
        "other_fmt": "🟢 Có {co} · 🔴 Không {kh} · 🟡 Ảnh/Khác {mid} · ⬜ Chưa có {none}",
        "total_fmt": "{n} mục = 🟢 {co} + 🔴 {kh} + 🟡 {mid} + ⬜ {none} — khớp nguồn",
        "tab": "Báo cáo {ma}",
        "widths": [30, 165, 62, 66, 30, 165, 62, 66],
    },
    "en": {
        "title": "EMPLOYEE REPORT — CODE {ma}",
        "source": "Source: tab {tab}, row {dong} · Generated: {time}",
        "sec1": "1. PERSONAL PROFILE",
        "sec2": "2. SERVICES & LIMITS",
        "sec3": "3. SUMMARY & NOTES",
        "code": "Employee code",
        "age_dob": "Age / Date of birth",
        "age_fmt": "{age} years old ({dob})",
        "contact": "Customer service",
        "contact_label": "Telegram/Phone",
        "appearance": "Appearance",
        "appearance_fmt": "{w} · {height_label} {h} · {skin}",
        "height_label": "height",
        "verification": "needs verification",
        "skin": "light brown skin",
        "children_marks": "Children / Stretch marks",
        "children_fmt": "{n} child(ren) · Stretch marks: {mark}",
        "work_type": "Work type",
        "on_call": "On call",
        "stay_in": "Stay in",
        "little": "Little",
        "fading": "Fading",
        "location": "Self-arrival location",
        "experience": "Experience",
        "no_experience": "No Nuru / oil / Lingam experience",
        "strength": "Strength",
        "body": "Body figure",
        "referrer": "Referrer",
        "referrer_value": "Kind, understanding, caring",
        "stt": "No.", "service": "Service", "answer": "Answer",
        "result": "Result",
        "yes": "Yes", "no": "No", "medium": "Average",
        "none": "None yet", "photo": "Photo attached",
        "nuru": "Nuru", "oil": "Oil", "lingam": "Lingam",
        "months": "months",
        "experienced": "Experienced",
        "core": "Core services",
        "extra": "Additional verification",
        "other": "Other information",
        "total_label": "Cross-check total",
        "warning_label": "Warning",
        "source_label": "Data source",
        "price_label": "Price list",
        "price_list": PRICE_LIST_EN,
        "warning": ("Height '6cm', chest 'Yes', referrer is a description, "
                    "on-call place 'Yes' — needs verification"),
        "warn_height": "Height '{v}' looks invalid",
        "warn_chest": "Chest entered as '{v}'",
        "warn_referrer": "Referrer is a description, not a code",
        "warn_oncall": "On-call place entered as '{v}'",
        "warn_age": "Date of birth and age do not match",
        "no_warning": "No unusual entries detected",
        "core_fmt": "🟢 Yes {co}/{n} ({pct}%) · 🔴 No {kh}/{n} · ⬜ None {none}/{n}",
        "extra_fmt": "🟢 Yes {co} · 🔴 No {kh} · 🟡 Average {mid} · ⬜ None {none}",
        "other_fmt": "🟢 Yes {co} · 🔴 No {kh} · 🟡 Photo/Other {mid} · ⬜ None {none}",
        "total_fmt": "{n} items = 🟢 {co} + 🔴 {kh} + 🟡 {mid} + ⬜ {none} — matches source",
        "tab": "Report {ma} - EN",
        "widths": [30, 175, 62, 66, 30, 175, 62, 66],
    },
    "zh": {
        "title": "员工报告 — 编号 {ma}",
        "source": "来源：工作表 {tab}，第 {dong} 行 · 生成时间：{time}",
        "sec1": "1. 个人资料",
        "sec2": "2. 服务与限制",
        "sec3": "3. 汇总与注意事项",
        "code": "员工编号",
        "age_dob": "年龄 / 出生日期",
        "age_fmt": "{age} 岁（{dob}）",
        "contact": "客服联系",
        "contact_label": "Telegram/电话",
        "appearance": "外貌",
        "appearance_fmt": "{w} · {height_label} {h} · {skin}",
        "height_label": "身高",
        "verification": "需核实",
        "skin": "浅棕色皮肤",
        "children_marks": "子女 / 妊娠纹",
        "children_fmt": "{n} 个孩子 · 妊娠纹：{mark}",
        "work_type": "工作方式",
        "on_call": "待命（on call）",
        "stay_in": "住家（stay in）",
        "little": "轻微",
        "fading": "正在淡化",
        "location": "可自行到达地点",
        "experience": "经验",
        "no_experience": "无 Nuru / 精油 / Lingam 经验",
        "strength": "优势",
        "body": "身材",
        "referrer": "推荐人",
        "referrer_value": "善良、体贴、有爱心",
        "stt": "序号", "service": "服务", "answer": "回答",
        "result": "结论",
        "yes": "是", "no": "否", "medium": "一般", "none": "暂无",
        "photo": "附有照片",
        "nuru": "Nuru", "oil": "精油", "lingam": "Lingam",
        "months": "个月",
        "experienced": "有经验",
        "core": "核心服务",
        "extra": "补充核实",
        "other": "其他信息",
        "total_label": "核对合计",
        "warning_label": "警告",
        "source_label": "数据来源",
        "price_label": "价格表",
        "price_list": PRICE_LIST_ZH,
        "warning": ("身高填写“6cm”、胸围填写“Yes”、推荐人填写为描述、"
                    "待命地点填写“Yes”——需核实"),
        "warn_height": "身高“{v}”不合理",
        "warn_chest": "胸围填写为“{v}”",
        "warn_referrer": "推荐人填写为描述，而不是编号",
        "warn_oncall": "待命地点填写为“{v}”",
        "warn_age": "出生日期与年龄不一致",
        "no_warning": "未发现异常填写",
        "core_fmt": "🟢 是 {co}/{n}（{pct}%）· 🔴 否 {kh}/{n} · ⬜ 暂无 {none}/{n}",
        "extra_fmt": "🟢 是 {co} · 🔴 否 {kh} · 🟡 一般 {mid} · ⬜ 暂无 {none}",
        "other_fmt": "🟢 是 {co} · 🔴 否 {kh} · 🟡 照片/其他 {mid} · ⬜ 暂无 {none}",
        "total_fmt": "{n} 项 = 🟢 {co} + 🔴 {kh} + 🟡 {mid} + ⬜ {none} — 与来源一致",
        "tab": "报告 {ma} - 中文",
        "widths": [28, 150, 52, 58, 28, 150, 52, 58],
    },
    "ko": {
        "title": "직원 보고서 — 코드 {ma}",
        "source": "출처: {tab} 시트, {dong}행 · 생성: {time}",
        "sec1": "1. 개인 정보",
        "sec2": "2. 서비스 및 제한",
        "sec3": "3. 요약 및 유의 사항",
        "code": "직원 코드",
        "age_dob": "나이 / 생년월일",
        "age_fmt": "{age}세 ({dob})",
        "contact": "고객센터 연락",
        "contact_label": "Telegram/전화",
        "appearance": "외모",
        "appearance_fmt": "{w} · {height_label} {h} · {skin}",
        "height_label": "키",
        "verification": "확인 필요",
        "skin": "연한 갈색 피부",
        "children_marks": "자녀 / 튼살",
        "children_fmt": "자녀 {n}명 · 튼살: {mark}",
        "work_type": "근무 형태",
        "on_call": "온콜",
        "stay_in": "입주 (stay in)",
        "little": "약간",
        "fading": "희미해짐",
        "location": "직접 도착 가능 장소",
        "experience": "경험",
        "no_experience": "Nuru / 오일 / 링암 경험 없음",
        "strength": "장점",
        "body": "체형",
        "referrer": "추천인",
        "referrer_value": "착하고 이해심 많으며 다정함",
        "stt": "번호", "service": "서비스", "answer": "답변",
        "result": "결과",
        "yes": "예", "no": "아니오", "medium": "보통", "none": "아직 없음",
        "photo": "사진 첨부",
        "nuru": "Nuru", "oil": "오일", "lingam": "Lingam",
        "months": "개월",
        "experienced": "경험 있음",
        "core": "핵심 서비스",
        "extra": "추가 확인",
        "other": "기타 정보",
        "total_label": "대조 합계",
        "warning_label": "경고",
        "source_label": "데이터 출처",
        "price_label": "가격표",
        "price_list": PRICE_LIST_KO,
        "warning": ("키 '6cm', 가슴 'Yes', 추천인이 설명으로 기재됨, "
                    "온콜 장소 'Yes' — 확인 필요"),
        "warn_height": "키 '{v}' 값이 올바르지 않음",
        "warn_chest": "가슴 '{v}' 입력",
        "warn_referrer": "추천인이 코드가 아닌 설명으로 기재됨",
        "warn_oncall": "온콜 장소 '{v}' 입력",
        "warn_age": "생년월일과 나이가 일치하지 않음",
        "no_warning": "특이 입력 없음",
        "core_fmt": "🟢 예 {co}/{n} ({pct}%) · 🔴 아니오 {kh}/{n} · ⬜ 없음 {none}/{n}",
        "extra_fmt": "🟢 예 {co} · 🔴 아니오 {kh} · 🟡 보통 {mid} · ⬜ 없음 {none}",
        "other_fmt": "🟢 예 {co} · 🔴 아니오 {kh} · 🟡 사진/기타 {mid} · ⬜ 없음 {none}",
        "total_fmt": "{n}개 = 🟢 {co} + 🔴 {kh} + 🟡 {mid} + ⬜ {none} — 출처와 일치",
        "tab": "보고서 {ma} - 한국어",
        "widths": [30, 175, 58, 64, 30, 175, 58, 64],
    },
}

# Tên dịch vụ rút gọn theo ngôn ngữ
TEN_DV = {
    "en": {
        16: "Cum in mouth", 17: "Cum on face", 18: "Eat egg",
        19: "Kiss", 20: "Deep throat", 21: "Lick ass",
        22: "Anal sex", 23: "69 with BJ", 24: "Play toys with client",
        25: "Drink with client", 26: "Serve 2 clients at once",
        27: "2 girls for 1 client", 28: "Overnight 8 hours",
        29: "Overnight 12 hours", 36: "Accept 8-hour booking",
        37: "Accept 12-hour booking", 35: "BBBJ (no condom)",
        38: "Shower with client first", 45: "Good BJ & experienced?",
        46: "BJ until cum in mouth?", 47: "Warm-up massage first?",
        44: "Braces?", 49: "Willing to go to China?",
    },
    "zh": {
        16: "口内射精", 17: "面部射精", 18: "吃蛋",
        19: "接吻", 20: "深喉", 21: "舔臀",
        22: "肛交", 23: "69 式含口交", 24: "与客人使用玩具",
        25: "与客人喝酒", 26: "同时服务 2 位客人",
        27: "2 名员工服务 1 位客人", 28: "过夜 8 小时",
        29: "过夜 12 小时", 36: "接受 8 小时预约",
        37: "接受 12 小时预约", 35: "无套口交",
        38: "先与客人共浴", 45: "口交技术好且有经验？",
        46: "口交至口内射精？", 47: "先做热身按摩？",
        44: "正在戴牙套？", 49: "愿意去中国？",
    },
    "ko": {
        16: "입에 사정", 17: "얼굴에 사정", 18: "달걀 먹기",
        19: "키스", 20: "딥스로트", 21: "엉덩이 핥기",
        22: "항문 성교", 23: "69 자세 + 구강성교",
        24: "고객과 토이 플레이", 25: "고객과 술 마시기",
        26: "동시에 고객 2명 응대", 27: "직원 2명이 고객 1명 응대",
        28: "8시간 숙박", 29: "12시간 숙박",
        36: "8시간 예약 가능", 37: "12시간 예약 가능",
        35: "콘돔 없는 구강성교", 38: "고객과 함께 샤워",
        45: "구강성교 능숙 및 경험 있음?", 46: "입에 사정할 때까지 구강성교?",
        47: "사전 마사지 가능?", 44: "교정 중?",
        49: "중국 방문 의향?",
    },
}

# Cột (0-based) -> nhãn phần kinh nghiệm / kỹ năng
KINH_NGHIEM = [
    (30, "Kinh nghiệm massage Nuru", "Số tháng"),
    (31, "Kinh nghiệm massage dầu", "Số tháng"),
    (32, "Kinh nghiệm massage Lingam", "Số tháng"),
    (39, "Kỹ năng khác để thu hút khách", "Tự khai"),
    (40, "Điểm mạnh thu hút khách", "Tự khai"),
    (41, "Đề xuất với công ty", "Tự khai"),
    (42, "Nhận xét về các bạn khác", "Tự khai"),
    (48, "Lý do nghỉ công ty cũ", "Tự khai"),
]


def gon(s):
    return str(s or "").strip()


DICH = {
    "wala pa": "Chưa có",
    "non": "Không có",
    "none": "Không có",
    "yes": "Có",
    "no": "Không",
    "yes🔵": "Có",
    "no🔴": "Không",
    "light brown": "Nâu nhạt",
    "on call": "Trực theo cuộc gọi (on call)",
    "medium": "Trung bình",
    "yes my body shape": "Có — lợi thế dáng người",
    "body": "Dáng người",
    "kind understanding mapagmahal": "Tốt bụng, thấu hiểu, biết yêu thương",
    "dapat na maging mabait sa babae": "Cần đối xử tốt với khách nữ",
    "ang ugali": "Tính cách / thái độ",
    "7to10k": "7.000 – 10.000 (tiền địa phương mỗi ngày)",
}


def hien(s, kem_goc=False):
    """Dịch giá trị thường gặp; giữ nguyên bản gốc nếu cần đối chiếu."""
    v = gon(s)
    d = DICH.get(v.lower())
    if d and d != v:
        return f"{d} ({v})" if kem_goc else d
    return v or "(trống)"


def ngay_vn(s):
    """Đổi 12/13/2026 22:06:25 -> 13/12/2026 22:06:25."""
    s = gon(s)
    if "/" not in s:
        return s
    phan = s.split(" ")
    m, d, y = (phan[0].split("/") + ["", "", ""])[:3]
    gio = (" " + phan[1]) if len(phan) > 1 else ""
    return f"{d}/{m}/{y}{gio}"


def ket_luan(s):
    """Chuẩn hóa câu trả lời Có / Không / Chưa rõ."""
    t = gon(s).lower()
    if not t:
        return "⬜ Chưa trả lời"
    if t.startswith(("yes", "have", "vâng")) or t == "có":
        return "🟢 Có"
    if t.startswith(("no", "không")):
        return "🔴 Không"
    if "medium" in t or "trung bình" in t:
        return "🟡 Trung bình"
    if "wala" in t or "not" in t or "chưa" in t:
        return "⬜ Chưa có"
    return f"🟡 {gon(s)}"


def _lay_bang_theo_ma() -> dict:
    """Cache gọn: mã -> (dòng, hồ sơ mới nhất), không giữ toàn bộ bảng."""
    now = time.time()
    with _BANG_LOCK:
        data = _BANG_CACHE.get("data")
        if data is not None and now - _BANG_CACHE.get("at", 0.0) < BANG_CACHE_SECONDS:
            return data
        rows = lay_gia_tri(SID, f"'{TAB}'!A4:BA", SCOPES)
        data = {}
        for i, r in enumerate(rows, start=4):
            ma = gon(r[0] if r else "")
            if not ma:
                continue
            row = list(r) + [""] * (50 - len(r))
            cu = data.get(ma)
            if cu is None or gon(row[1]) >= gon(cu[1][1]):
                data[ma] = (i, row)
        _BANG_CACHE.update({"at": now, "data": data})
        return data


def doc_dong(ma):
    item = _lay_bang_theo_ma().get(gon(ma))
    if not item:
        raise SystemExit(f"❌ Không tìm thấy mã {ma} trong tab {TAB}")
    return item


def dem_dich_vu(r):
    dem = {}
    for c, loai, _, _ in DICH_VU:
        dem.setdefault(loai, Counter())[ket_luan(r[c])] += 1
    return dem


def tong_nhom(dem, loai):
    d = dem.get(loai, Counter())
    co = d.get("🟢 Có", 0)
    khong = d.get("🔴 Không", 0)
    tb = d.get("🟡 Trung bình", 0)
    return co, khong, tb, co + khong + tb


def dung_tabs(ma, dong, r):
    dem = dem_dich_vu(r)
    co, khong, trung_binh = 0, 0, 0
    for d in dem.values():
        co += d.get("🟢 Có", 0)
        khong += d.get("🔴 Không", 0)
        trung_binh += d.get("🟡 Trung bình", 0)
    tong_all = co + khong + trung_binh

    co1, khong1, _, n1 = tong_nhom(dem, COT_LOI)
    co2, khong2, tb2, _ = tong_nhom(dem, XAC_MINH)
    co3, khong3, _, _ = tong_nhom(dem, THONG_TIN)

    canh_bao = []
    cao = re.match(r"^(\d+(?:\.\d+)?)\s*cm$", gon(r[8]).lower())
    if cao and float(cao.group(1)) < 50:
        canh_bao.append(
            f"Chiều cao nhập '{gon(r[8])}' chưa hợp lý, cần xác minh lại")
    if gon(r[9]).lower() in ("yes", "no"):
        canh_bao.append("Vòng ngực nhập 'Yes', cần xác minh lại")
    if "kind understanding" in gon(r[3]).lower():
        canh_bao.append("Người giới thiệu ghi mô tả, không phải mã số")
    if gon(r[34]).lower() in ("yes", "no") and "on call" in gon(r[33]).lower():
        canh_bao.append("Nơi on call nhập 'Yes', cần xác minh địa điểm")
    ghi_chu = "; ".join(canh_bao) or "Không phát hiện ô nhập bất thường"

    hom_nay = datetime.now().strftime("%d/%m/%Y %H:%M")

    tong_quan = [
        [f"BÁO CÁO NHÂN VIÊN MÃ {ma}"],
        [f"Nguồn: tab {TAB}, dòng {dong} | Lập lúc: {hom_nay}"],
        [""],
        ["Hạng mục", "Thông tin", "Ghi chú"],
        ["Mã nhân viên", ma, "Mã khách dùng để chọn"],
        ["Thời gian đăng ký", ngay_vn(r[1]), "Lần đăng ký mới nhất"],
        ["Trạng thái hồ sơ", "🟢 Đã có hồ sơ", f"Tab {TAB}, dòng {dong}"],
        ["Tuổi / Ngày sinh", f"{gon(r[6])} tuổi ({ngay_vn(r[5])})", "Tự khai"],
        ["Liên hệ CSKH", CSKH_URL, "Vui lòng liên hệ CSKH"],
        ["Ngoại hình",
         (f"{gon(r[7])} | Cao {gon(r[8])} | "
          f"Ngực {'chưa rõ' if gon(r[9]).lower() in ('yes', 'no') else gon(r[9])} | "
          f"Da {hien(r[10])}"),
         "Một số ô cần xác minh"],
        ["Số con / Rạn da",
         f"{gon(r[11])} con | Rạn da: {hien(r[12])}", ""],
        ["Hình thức làm việc", hien(r[33]), "Ở nhà hay on call"],
        ["Địa điểm tự đến", gon(r[43]), "Không cần đón"],
        ["Kinh nghiệm", "Chưa có kinh nghiệm Nuru / dầu / Lingam",
         "Trả lời 'Wala pa' (chưa có)"],
        ["Dịch vụ cốt lõi",
         f"🟢 Có {co1}/{n1} | 🔴 Không {khong1}/{n1}",
         f"Chiếm {round(co1 * 100 / n1) if n1 else 0}% — câu 16–29, 35–38"],
        ["Xác minh bổ sung",
         f"🟢 Có {co2} | 🔴 Không {khong2} | 🟡 Trung bình {tb2}",
         "Câu 45–47"],
        ["Thông tin khác",
         f"🟢 Có {co3} | 🔴 Không {khong3}",
         "Niềng răng, sang Trung Quốc — không phải dịch vụ"],
        ["Tổng đã đối chiếu",
         f"{tong_all} mục = 🟢 {co} + 🔴 {khong} + 🟡 {trung_binh}",
         "Khớp giữa nguồn và báo cáo"],
        ["Điểm mạnh", hien(r[40]), "Tự khai"],
        ["Người giới thiệu", hien(r[3], kem_goc=True),
         "Giá trị gốc trong form"],
        ["Cảnh báo dữ liệu", ghi_chu, "Nên xác minh trực tiếp"],
        ["Nguồn dữ liệu", URL, f"Tab {TAB}, dòng {dong}"],
    ]

    ho_so = [
        [f"HỒ SƠ CÁ NHÂN — MÃ {ma}"],
        [""],
        ["STT", "Thông tin", "Giá trị", "Ghi chú"],
    ]
    for i, (c, nhan, ghi) in enumerate(HO_SO, 1):
        if c == -1:
            gia_tri = CSKH_URL
        elif c in (1, 5):
            gia_tri = ngay_vn(r[c])
        elif c == 3:
            gia_tri = hien(r[c], kem_goc=True)
        elif c == 9 and gon(r[c]).lower() in ("yes", "no"):
            gia_tri = f"Không hợp lệ (nhập '{gon(r[c])}')"
        else:
            gia_tri = hien(r[c])
        ho_so.append([str(i), nhan, gia_tri, ghi])

    dich_vu = [
        [f"DỊCH VỤ & GIỚI HẠN — MÃ {ma}"],
        [""],
        ["STT", "Loại", "Nhóm", "Dịch vụ", "Trả lời gốc", "Kết luận"],
    ]
    for i, (c, loai, nhom, ten) in enumerate(DICH_VU, 1):
        dich_vu.append(
            [str(i), loai, nhom, ten, gon(r[c]) or "(trống)",
             ket_luan(r[c])])

    kinh_nghiem = [
        [f"KINH NGHIỆM & KỸ NĂNG — MÃ {ma}"],
        [""],
        ["STT", "Hạng mục", "Nội dung", "Ghi chú"],
    ]
    for i, (c, nhan, ghi) in enumerate(KINH_NGHIEM, 1):
        if c == 48 and gon(r[c]).lower() in ("no", "no🔴", "không"):
            noi_dung = "Không rõ (trả lời 'No')"
        else:
            noi_dung = hien(r[c], kem_goc=(c in (30, 31, 32)))
        kinh_nghiem.append([str(i), nhan, noi_dung, ghi])

    nguon = [
        [f"NGUỒN DỮ LIỆU — MÃ {ma}"],
        [""],
        ["STT", "Mục", "Giá trị"],
        [1, "Google Sheet nguồn", URL],
        [2, "Tên sheet", "Phản hồi form đăng ký nhân viên"],
        [3, "Tab", TAB],
        [4, "Dòng dữ liệu", str(dong)],
        [5, "Thời gian đăng ký", ngay_vn(r[1])],
        [6, "Phương pháp", "Đọc trực tiếp bằng Google Sheets API"],
        [7, "Người lập báo cáo", "Zed Agent"],
        [8, "Ngày lập báo cáo", hom_nay],
        [9, "Bảng báo giá", PRICE_LIST_VI],
    ]

    return {
        "Tổng quan": tong_quan,
        "Hồ sơ cá nhân": ho_so,
        "Dịch vụ": dich_vu,
        "Kinh nghiệm & Kỹ năng": kinh_nghiem,
        "Nguồn dữ liệu": nguon,
    }


def tra_loi_hien(s, t):
    v = gon(s).lower()
    if v.startswith(("yes", "have", "vâng")) or v == "có":
        return t["yes"]
    if v.startswith(("no", "không")):
        return t["no"]
    if "medium" in v or "trung bình" in v:
        return t["medium"]
    if "wala" in v or "not" in v or "chưa" in v:
        return t["none"]
    return gon(s) or "—"


def ket_luan_lang(s, t):
    v = gon(s).lower()
    if not v:
        return f"⬜ {t['none']}"
    if v.startswith(("http://", "https://")):
        return f"🟡 {t.get('photo', 'Có ảnh')}"
    if v.startswith(("yes", "have", "vâng")) or v == "có":
        return f"🟢 {t['yes']}"
    if v.startswith(("no", "không")):
        return f"🔴 {t['no']}"
    if "medium" in v or "trung bình" in v:
        return f"🟡 {t['medium']}"
    if "wala" in v or "not" in v or "chưa" in v:
        return f"⬜ {t['none']}"
    return f"🟡 {gon(s)}"


def _so_do(value, don_vi):
    s = gon(value)
    if re.fullmatch(r"\d+(?:\.\d+)?", s):
        return s + don_vi
    return s


def mo_ta_da(value, lang):
    v = gon(value).lower()
    if lang == "vi":
        if v in ("fairskin", "fair skin", "fair", "white", "white skin"):
            return "da trắng"
        if v == "light brown":
            return "da nâu nhạt"
        if v == "tan":
            return "da rám nắng"
        if v == "brown":
            return "da nâu"
    else:
        ban = {
            "en": {"fair": "fair skin", "white": "white skin",
                   "light brown": "light brown skin", "tan": "tan skin",
                   "brown": "brown skin"},
            "zh": {"fair": "白皙皮肤", "white": "白皙皮肤",
                   "light brown": "浅棕色皮肤", "tan": "小麦色皮肤",
                   "brown": "棕色皮肤"},
            "ko": {"fair": "밝은 피부", "white": "흰 피부",
                   "light brown": "연한 갈색 피부", "tan": "태닝한 피부",
                   "brown": "갈색 피부"},
        }.get(lang, {})
        if v in ("fairskin", "fair skin", "fair"):
            return ban.get("fair", gon(value))
        if v in ("white", "white skin"):
            return ban.get("white", gon(value))
        if v in ban:
            return ban[v]
    return gon(value)


def mo_ta_ran_da(value, t):
    v = gon(value).lower()
    if not v or v in ("no", "none", "0", "false", "n/a", "nothing",
                      "no stretch marks"):
        return t["no"]
    if v in ("yes", "true", "1"):
        return t["yes"]
    if v in ("little", "light", "a little bit", "slight"):
        return t["little"]
    if "fad" in v:
        return t["fading"]
    return gon(value)


def so_con(value):
    v = gon(value)
    m = re.search(r"\d+", v)
    if m:
        return m.group(0)
    if not v or v.lower() in ("none", "no", "no children", "n/a"):
        return "0"
    return v


def mo_ta_hinh_thuc(value, t):
    v = gon(value).lower()
    if "on call" in v or v in ("oncall", "on-call"):
        return t["on_call"]
    if "stay" in v:
        return t["stay_in"]
    return gon(value) or t["none"]


def _co_kinh_nghiem(value):
    v = gon(value).lower()
    if not v:
        return False
    return not any(x in v for x in (
        "wala", "not", "none", "no experience", "dont have", "don't have",
        "không", "chưa", "no have"))


def _so_thang(value, t):
    v = gon(value)
    m = re.search(r"(\d+(?:\.\d+)?)", v)
    if m:
        return f"{m.group(1)} {t['months']}"
    if v.lower() in ("yes", "có", "vâng"):
        return t["experienced"]
    return v


def mo_ta_kinh_nghiem(r, t):
    parts = []
    for c, label in ((30, t["nuru"]), (31, t["oil"]), (32, t["lingam"])):
        if _co_kinh_nghiem(r[c]):
            parts.append(f"{label}: {_so_thang(r[c], t)}")
        else:
            parts.append(f"{label}: {t['none']}")
    return " · ".join(parts)


def _gia_tri(value, lang, t):
    v = gon(value)
    low = v.lower()
    ban = {
        "body": {"vi": "Dáng người", "en": "Body figure",
                 "zh": "身材", "ko": "체형"},
        "kind understanding mapagmahal": {
            "vi": "Tốt bụng, thấu hiểu, biết yêu thương",
            "en": "Kind, understanding, caring",
            "zh": "善良、体贴、有爱心",
            "ko": "착하고 이해심 많으며 다정함"},
        "none": {"vi": "Không có", "en": "None", "zh": "无", "ko": "없음"},
        "non": {"vi": "Không có", "en": "None", "zh": "无", "ko": "없음"},
    }
    if low in ban:
        return ban[low].get(lang, v)
    return v or t["none"]


def _trang_thai(value):
    if "🟢" in value:
        return "ok"
    if "🔴" in value:
        return "bad"
    if "🟡" in value:
        return "mid"
    return "none"


def dem_dich_vu_lang(r, t):
    dem = {}
    for c, loai, _, _ in DICH_VU:
        k = _trang_thai(ket_luan_lang(r[c], t))
        dem.setdefault(loai, Counter())[k] += 1
    return dem


def tong_nhom_lang(dem, loai):
    d = dem.get(loai, Counter())
    ok = d.get("ok", 0)
    bad = d.get("bad", 0)
    mid = d.get("mid", 0)
    none = d.get("none", 0)
    return ok, bad, mid, none, ok + bad + mid + none


def dung_trang_mot(ma, dong, r, lang="vi"):
    """Dựng báo cáo 1 trang cho 1 ngôn ngữ."""
    t = LANG[lang]
    ten_dv = TEN_DV.get(lang, {})
    dem = dem_dich_vu_lang(r, t)
    co1, khong1, _, none1, n1 = tong_nhom_lang(dem, COT_LOI)
    co2, khong2, mid2, none2, _ = tong_nhom_lang(dem, XAC_MINH)
    co3, khong3, mid3, none3, _ = tong_nhom_lang(dem, THONG_TIN)
    co = sum(d.get("ok", 0) for d in dem.values())
    khong = sum(d.get("bad", 0) for d in dem.values())
    mid = sum(d.get("mid", 0) for d in dem.values())
    none = sum(d.get("none", 0) for d in dem.values())
    tong_all = co + khong + mid + none
    hom_nay = datetime.now().strftime("%d/%m/%Y %H:%M")

    canh_bao = []
    h_raw = gon(r[8])
    h = _so_do(h_raw, "cm")
    cao = re.match(r"^(\d+(?:\.\d+)?)\s*cm$", h.lower())
    if cao and float(cao.group(1)) < 50:
        h = f"{h} ({t['verification']})"
        canh_bao.append(t["warn_height"].format(v=h_raw))
    if gon(r[9]).lower() in ("yes", "no"):
        canh_bao.append(t["warn_chest"].format(v=gon(r[9])))
    if "kind understanding" in gon(r[3]).lower():
        canh_bao.append(t["warn_referrer"])
    if gon(r[34]).lower() in ("yes", "no") and "on call" in gon(r[33]).lower():
        canh_bao.append(t["warn_oncall"].format(v=gon(r[34])))
    dob = gon(r[5]).split("/")
    age_match = re.search(r"\d+", gon(r[6]))
    if len(dob) == 3 and age_match:
        try:
            dob_year = int(dob[2])
            age = int(age_match.group(0))
            if abs((datetime.now().year - dob_year) - age) > 1:
                canh_bao.append(t["warn_age"])
        except ValueError:
            pass
    canh_bao_text = "; ".join(canh_bao) or t["no_warning"]

    w = _so_do(r[7], "kg")
    skin = mo_ta_da(r[10], lang)
    ngoai_hinh = t["appearance_fmt"].format(
        w=w or t["none"], h=h or t["none"], height_label=t["height_label"],
        skin=skin or t["none"])
    n_con = so_con(r[11])
    mark = mo_ta_ran_da(r[12], t)
    if lang == "en":
        child_word = "child" if n_con == "1" else "children"
        so_con_text = f"{n_con} {child_word} · Stretch marks: {mark}"
    else:
        so_con_text = t["children_fmt"].format(n=n_con, mark=mark)
    tuoi = t["age_fmt"].format(age=gon(r[6]), dob=ngay_vn(r[5]))
    lien_he = CSKH_URL

    rows = [
        [t["title"].format(ma=ma), "", "", "", "", "", "", ""],
        [t["source"].format(tab=TAB, dong=dong, time=hom_nay),
         "", "", "", "", "", "", ""],
        [""] * 8,
        [t["sec1"], "", "", "", "", "", "", ""],
        [t["code"], ma, "", "", t["age_dob"], tuoi, "", ""],
        [t["contact"], lien_he, "", "", t["appearance"], ngoai_hinh,
         "", ""],
        [t["children_marks"], so_con_text, "", "", t["work_type"],
         mo_ta_hinh_thuc(r[33], t), "", ""],
        [t["location"], gon(r[43]) or t["none"], "", "",
         t["experience"], mo_ta_kinh_nghiem(r, t), "", ""],
        [t["strength"], _gia_tri(r[40], lang, t), "", "",
         t["referrer"], _gia_tri(r[3], lang, t), "", ""],
        [""] * 8,
        [t["sec2"], "", "", "", "", "", "", ""],
        [t["stt"], t["service"], t["answer"], t["result"],
         t["stt"], t["service"], t["answer"], t["result"]],
    ]

    trai, phai = DICH_VU[:12], DICH_VU[12:]
    for k in range(max(len(trai), len(phai))):
        hang = [""] * 8
        if k < len(trai):
            c, _, _, ten = trai[k]
            ten_hien = ten_dv.get(c) or TEN_NGAN.get(c, ten)
            if c == 44 and not gon(r[c]):
                hang[0:4] = [str(k + 1), ten_hien, "", ""]
            else:
                hang[0:4] = [str(k + 1), ten_hien,
                             tra_loi_hien(r[c], t), ket_luan_lang(r[c], t)]
        if k < len(phai):
            c, _, _, ten = phai[k]
            ten_hien = ten_dv.get(c) or TEN_NGAN.get(c, ten)
            if c == 44 and not gon(r[c]):
                hang[4:8] = [str(len(trai) + k + 1), ten_hien, "", ""]
            else:
                hang[4:8] = [str(len(trai) + k + 1), ten_hien,
                             tra_loi_hien(r[c], t), ket_luan_lang(r[c], t)]
        rows.append(hang)

    rows += [
        [""] * 8,
        [t["sec3"], "", "", "", "", "", "", ""],
        [t["core"], "",
         t["core_fmt"].format(
             co=co1, n=n1, pct=round(co1 * 100 / n1) if n1 else 0,
             kh=khong1, none=none1),
         "", "", "", "", ""],
        [t["extra"], "",
         t["extra_fmt"].format(co=co2, kh=khong2, mid=mid2, none=none2),
         "", "", "", "", ""],
        [t["other"], "",
         t["other_fmt"].format(co=co3, kh=khong3, mid=mid3, none=none3),
         "", "", "", "", ""],
        [t["total_label"], "",
         t["total_fmt"].format(n=tong_all, co=co, kh=khong, mid=mid,
                               none=none),
         "", "", "", "", ""],
        [t["warning_label"], "", canh_bao_text, "", "", "", "", ""],
        [t["source_label"], "", URL_NGAN, "", "", "", "", ""],
        [t["price_label"], "", t["price_list"], "", "", "", "", ""],
    ]
    return rows


def dinh_dang_trang_mot(sid, tab, rows, widths):
    """Kẻ khung, gộp ô, tô màu để báo cáo gọn đúng 1 trang."""
    svc = _sheets_service(["https://www.googleapis.com/auth/spreadsheets"])
    meta = svc.spreadsheets().get(
        spreadsheetId=sid, fields="sheets.properties").execute()
    sh = next(s for s in meta["sheets"]
              if s["properties"]["title"] == tab)
    gid = sh["properties"]["sheetId"]

    xanh_dam = {"red": 0.1216, "green": 0.3059, "blue": 0.4745}
    xanh_nhat = {"red": 0.851, "green": 0.886, "blue": 0.953}
    xam = {"red": 0.937, "green": 0.937, "blue": 0.937}
    trang = {"red": 1.0, "green": 1.0, "blue": 1.0}
    xanh_la = {"red": 0.776, "green": 0.937, "blue": 0.808}
    do = {"red": 1.0, "green": 0.78, "blue": 0.808}
    vang = {"red": 1.0, "green": 0.92, "blue": 0.612}
    xam_chu = {"red": 0.35, "green": 0.35, "blue": 0.35}
    vien_xam = {"red": 0.75, "green": 0.75, "blue": 0.75}
    le = {"red": 0.97, "green": 0.98, "blue": 1.0}

    def rg(r1, r2, c1, c2):
        return {"sheetId": gid, "startRowIndex": r1, "endRowIndex": r2,
                "startColumnIndex": c1, "endColumnIndex": c2}

    def cell(r1, r2, c1, c2, fmt):
        return {"repeatCell": {
            "range": rg(r1, r2, c1, c2),
            "cell": {"userEnteredFormat": fmt},
            "fields": "userEnteredFormat(" + ",".join(fmt) + ")"}}

    def gop(r1, r2, c1, c2):
        return {"mergeCells": {"range": rg(r1, r2, c1, c2),
                                "mergeType": "MERGE_ALL"}}

    def bo_vien(r1, r2, c1, c2):
        return {"updateBorders": {
            "range": rg(r1, r2, c1, c2),
            "top": {"style": "SOLID", "color": vien_xam},
            "bottom": {"style": "SOLID", "color": vien_xam},
            "left": {"style": "SOLID", "color": vien_xam},
            "right": {"style": "SOLID", "color": vien_xam},
            "innerHorizontal": {"style": "SOLID", "color": vien_xam},
            "innerVertical": {"style": "SOLID", "color": vien_xam}}}

    reqs = [
        {"updateSheetProperties": {
            "properties": {"sheetId": gid,
                           "gridProperties": {"frozenRowCount": 0,
                                              "frozenColumnCount": 0,
                                              "rowCount": len(rows),
                                              "columnCount": 8,
                                              "hideGridlines": True},
                           "tabColor": xanh_dam},
            "fields": ("gridProperties.frozenRowCount,"
                       "gridProperties.frozenColumnCount,"
                       "gridProperties.rowCount,"
                       "gridProperties.columnCount,"
                       "gridProperties.hideGridlines,tabColor")}},
        cell(0, 1, 0, 8, {
            "backgroundColor": trang, "horizontalAlignment": "CENTER",
            "verticalAlignment": "MIDDLE",
            "textFormat": {"bold": True, "fontSize": 16,
                           "foregroundColor": xanh_dam}}),
        cell(1, 2, 0, 8, {
            "horizontalAlignment": "CENTER", "verticalAlignment": "MIDDLE",
            "textFormat": {"italic": True, "fontSize": 9,
                           "foregroundColor": xam_chu}}),
    ]

    for r in (3, 10, 25):
        reqs.append(cell(r, r + 1, 0, 8, {
            "backgroundColor": xanh_dam,
            "horizontalAlignment": "CENTER",
            "verticalAlignment": "MIDDLE",
            "textFormat": {"bold": True, "fontSize": 11,
                           "foregroundColor": trang}}))

    reqs.append(cell(11, 12, 0, 8, {
        "backgroundColor": xanh_nhat,
        "horizontalAlignment": "CENTER", "verticalAlignment": "MIDDLE",
        "textFormat": {"bold": True}, "wrapStrategy": "WRAP"}))

    for r in range(4, 9):
        for c in (0, 4):
            reqs.append(cell(r, r + 1, c, c + 1, {
                "backgroundColor": xam, "verticalAlignment": "MIDDLE",
                "textFormat": {"bold": True}}))
        reqs.append(cell(r, r + 1, 1, 4, {
            "verticalAlignment": "MIDDLE", "wrapStrategy": "WRAP"}))
        reqs.append(cell(r, r + 1, 5, 8, {
            "verticalAlignment": "MIDDLE", "wrapStrategy": "WRAP"}))

    for r in range(12, 24):
        if (r - 12) % 2 == 1:
            reqs.append(cell(r, r + 1, 0, 8, {"backgroundColor": le}))
        for c in (0, 2, 3, 4, 6, 7):
            reqs.append(cell(r, r + 1, c, c + 1, {
                "horizontalAlignment": "CENTER",
                "verticalAlignment": "MIDDLE"}))
        for c in (1, 5):
            reqs.append(cell(r, r + 1, c, c + 1, {
                "verticalAlignment": "MIDDLE", "wrapStrategy": "WRAP"}))

    for r in range(12, 24):
        for c in (3, 7):
            v = str(rows[r][c]) if c < len(rows[r]) else ""
            if "🟢" in v:
                bg = xanh_la
            elif "🔴" in v:
                bg = do
            elif "🟡" in v:
                bg = vang
            else:
                continue
            reqs.append(cell(r, r + 1, c, c + 1, {
                "backgroundColor": bg, "horizontalAlignment": "CENTER",
                "verticalAlignment": "MIDDLE",
                "textFormat": {"bold": True}}))

    for r in range(26, 33):
        reqs.append(cell(r, r + 1, 0, 2, {
            "backgroundColor": xam, "verticalAlignment": "MIDDLE",
            "textFormat": {"bold": True}}))
        reqs.append(cell(r, r + 1, 2, 8, {
            "verticalAlignment": "MIDDLE", "wrapStrategy": "WRAP"}))
    reqs.append(cell(32, 33, 2, 8, {
        "textFormat": {"italic": True, "fontSize": 9,
                       "foregroundColor": xam_chu}}))

    reqs += [bo_vien(4, 9, 0, 8), bo_vien(11, 24, 0, 8),
             bo_vien(26, 33, 0, 8)]

    for r1, r2, c1, c2 in ((0, 1, 0, 8), (1, 2, 0, 8), (3, 4, 0, 8),
                           (10, 11, 0, 8), (25, 26, 0, 8)):
        reqs.append(gop(r1, r2, c1, c2))
    for r in range(4, 9):
        reqs.append(gop(r, r + 1, 1, 4))
        reqs.append(gop(r, r + 1, 5, 8))
    for r in range(26, 33):
        reqs.append(gop(r, r + 1, 0, 2))
        reqs.append(gop(r, r + 1, 2, 8))

    for c, w in enumerate(widths):
        reqs.append({"updateDimensionProperties": {
            "range": {"sheetId": gid, "dimension": "COLUMNS",
                      "startIndex": c, "endIndex": c + 1},
            "properties": {"pixelSize": w}, "fields": "pixelSize"}})

    cao_do = {0: 32, 1: 18, 2: 4, 3: 24, 4: 22, 5: 22, 6: 22, 7: 22,
              8: 28, 9: 4, 10: 24, 11: 24, 24: 4, 25: 24, 26: 20, 27: 20,
              28: 20, 29: 20, 30: 40, 31: 22, 32: 80}
    for r in range(12, 24):
        cao_do[r] = 26
    for r, h in cao_do.items():
        reqs.append({"updateDimensionProperties": {
            "range": {"sheetId": gid, "dimension": "ROWS",
                      "startIndex": r, "endIndex": r + 1},
            "properties": {"pixelSize": h}, "fields": "pixelSize"}})

    for i in range(0, len(reqs), 200):
        svc.spreadsheets().batchUpdate(
            spreadsheetId=sid,
            body={"requests": reqs[i:i + 200]}).execute()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--ma", default="806", help="Mã nhân viên cần báo cáo")
    p.add_argument("--ngon-ngu", default="vi",
                   choices=["vi", "en", "zh", "ko", "all"],
                   help="Ngôn ngữ: vi, en, zh, ko hoặc all (4 trang)")
    p.add_argument("--day-du", action="store_true",
                   help="Xuất 5 tab chi tiết (mặc định: 1 trang gọn)")
    p.add_argument("--dry-run", action="store_true",
                   help="Chỉ in ra, không xuất lên Google Sheet")
    args = p.parse_args()
    ma = gon(args.ma)

    if args.day_du and args.ngon_ngu != "vi":
        raise SystemExit("❌ Chế độ --day-du chỉ hỗ trợ tiếng Việt")

    dong, r = doc_dong(ma)
    print(f"📄 Mã {ma}: tab {TAB}, dòng {dong}")
    print(f"   Telegram: {gon(r[2])} | SĐT: {gon(r[4])}")
    print(f"   Tuổi: {gon(r[6])} | Cân nặng: {gon(r[7])}")

    key = f"Bao_Cao_Nhan_Vien_{ma}"
    ten_file = f"Bao_Cao_Nhan_Vien_{ma}"

    if publish_data is None or share_file is None:
        raise SystemExit(
            "❌ Thiếu module sheet_reports/openpyxl — chỉ dùng được giao diện web.")

    if args.day_du:
        tabs = dung_tabs(ma, dong, r)
        print("   Chế độ: 5 tab chi tiết")
        if args.dry_run:
            for ten, rows in tabs.items():
                print(f"\n===== {ten} =====")
                for row in rows:
                    print(row)
            return
        entry = publish_data(ten_file, tabs, key=key)
    else:
        langs = list(LANG) if args.ngon_ngu == "all" else [args.ngon_ngu]
        pages = []
        for lang in langs:
            tab = LANG[lang]["tab"].format(ma=ma)
            rows = dung_trang_mot(ma, dong, r, lang)
            pages.append((tab, rows, LANG[lang]["widths"]))
        print(f"   Chế độ: 1 trang × {len(pages)} ngôn ngữ")
        for tab, rows, _ in pages:
            print(f"   - {tab}: {len(rows)} dòng")
        if args.dry_run:
            for tab, rows, _ in pages:
                print(f"\n===== {tab} =====")
                for row in rows:
                    print(row)
            return
        tabs = {tab: rows for tab, rows, _ in pages}
        entry = publish_data(ten_file, tabs, key=key)
        for tab, rows, widths in pages:
            dinh_dang_trang_mot(entry["id"], tab, rows, widths)

    share_file(entry["id"], role="writer", owner_email=entry.get("owner"))
    print(f"🔗 Mở báo cáo: {entry.get('url')}")


if __name__ == "__main__":
    main()
