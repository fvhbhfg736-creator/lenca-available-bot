"""Bảng báo cáo chấm điểm quy trình và nhận xét khách cũ theo từng nhân viên.

ĐƯỜNG DẪN:
    /cham-diem-quy-trinh            -> bảng SOP + danh sách nhân viên có ảnh
    /cham-diem-quy-trinh/<mã>       -> chi tiết điểm quy trình + nhận xét khách cũ
    /api/cham-diem-quy-trinh        -> JSON tổng quan
    /api/cham-diem-quy-trinh/<mã>   -> JSON chi tiết một nhân viên

NGUỒN DỮ LIỆU:
    - SOP: Google Sheet 12cEX... (5 tab)
    - Chấm điểm 029 + phản hồi @jjdaly: Google Sheet 1hXbu...
    - Nhận xét khách cũ: Google Sheet Bao_Cao_Gui_Bao_Cao_Khach
    - Danh sách nhân viên + ảnh: du_lieu_len_ca.tong_hop()
"""

from __future__ import annotations

import html
import json
import os
import re
import time
import traceback
from datetime import datetime
from urllib.parse import parse_qs, quote, unquote, urlencode

import du_lieu_len_ca
from bao_cao_nhan_vien_806 import SCOPES, lay_gia_tri

SOP_SID = os.getenv("SOP_SHEET_ID",
                    "12cEXMBznw0Fm4_uoE6_Iyi1-gv5n_p4MH9b1qmdriQI")
JJDALY_SID = os.getenv("JJDALY_SHEET_ID",
                       "1hXbu4yqSljWlPV_NVeYkh5AUgtgSv29TBKXxgRfMtwE")
KHACH_SID = os.getenv("KHACH_FEEDBACK_SHEET_ID",
                      "1MC5qdafoLLF29NYqo1JGlU8vQYp8UscprXHWq6x1Uwo")
AYUMI_SID = os.getenv("AYUMI_SHEET_ID",
                       "1ZljQG1gSe7sBRkIZwxcdbONkWXUxgf9SeXwuQfqUVQI")
LIIIM_SID = os.getenv("LIIIM_SHEET_ID",
                      "19rp2t6uhhpnSEkQwA5zSpHpj-v-HSXw660IVRGbQ9W0")
IXEKIAL_SID = os.getenv("IXEKIAL_SHEET_ID",
                        "1R2Wb2KJ9TuVI9ERDiYzJRuD7nZJ93hTCWSavjr6jNus")
LEXI_SID = os.getenv("LEXI_SHEET_ID",
                      "1mQXXCq8Eqp_MW6u8YyBGjhlwVCgl2l4YT0oNN27dr6Q")
HARII_SID = os.getenv("HARII_SHEET_ID",
                       "19c1JVtsFxmDynd7tOyIoETP_vLNJ1PUk5u31L6Wb97I")
ROSIE_SID = os.getenv("ROSIE_SHEET_ID",
                       "1RMjCOZlQG_PMyWqmMo2UOxsM6U53fszmoUYJ0h4DMoE")
LUNA_SID = os.getenv("LUNA_SHEET_ID",
                      "1Kdcsj2EcvtlFqh-Y5aXQegAbBypJx34BxKA7smJFwMU")
YUMI_SID = os.getenv("YUMI_SHEET_ID",
                      "1tx8XpQo409zxS4PTKJvUv-l-tRSP_1GBoXYZRatVpgk")
ELY_SID = os.getenv("ELY_SHEET_ID",
                     "12XQ9H7EBa6p0u0znNQh3r5IpnXC3wuBO45ujq_o5GxQ")
IZELL_SID = os.getenv("IZELL_SHEET_ID",
                       "1Qk2vNV2UoXFLeuOXapsQ7WWOB6KyY1Ey3wqw6PBmNeo")
JJDALY_CODE = "029"
AYUMI_CODE = "291"
LIIIM_CODE = "805"
IXEKIAL_CODE = "486"
LEXI_CODE = "289"
HARII_CODE = "802"
ROSIE_CODE = "196"
LUNA_CODE = "633"
YUMI_CODE = "440"
ELY_CODE = "034"
IZELL_CODE = "002"
CACHE_SECONDS = int(os.getenv("CHAM_DIEM_CACHE_SECONDS", "120"))
TZ_NOW = datetime.now

SOP_URL = f"https://docs.google.com/spreadsheets/d/{SOP_SID}/edit"
JJDALY_URL = f"https://docs.google.com/spreadsheets/d/{JJDALY_SID}/edit"
AYUMI_URL = f"https://docs.google.com/spreadsheets/d/{AYUMI_SID}/edit"
LIIIM_URL = f"https://docs.google.com/spreadsheets/d/{LIIIM_SID}/edit"
IXEKIAL_URL = f"https://docs.google.com/spreadsheets/d/{IXEKIAL_SID}/edit"
LEXI_URL = f"https://docs.google.com/spreadsheets/d/{LEXI_SID}/edit"
HARII_URL = f"https://docs.google.com/spreadsheets/d/{HARII_SID}/edit"
ROSIE_URL = f"https://docs.google.com/spreadsheets/d/{ROSIE_SID}/edit"
LUNA_URL = f"https://docs.google.com/spreadsheets/d/{LUNA_SID}/edit"
YUMI_URL = f"https://docs.google.com/spreadsheets/d/{YUMI_SID}/edit"
ELY_URL = f"https://docs.google.com/spreadsheets/d/{ELY_SID}/edit"
IZELL_URL = f"https://docs.google.com/spreadsheets/d/{IZELL_SID}/edit"
KHACH_URL = f"https://docs.google.com/spreadsheets/d/{KHACH_SID}/edit"

# Mỗi phiếu chấm điểm = 1 Google Sheet 4 tab (hội thoại gốc, chấm điểm,
# nguyên nhân và hành động, quy tắc mới cho SOP).
PHIEU = [
    {
        "code": JJDALY_CODE,
        "sid": JJDALY_SID,
        "url": JJDALY_URL,
        "diem_tab": "2. Chấm điểm 029",
        "transcript_tab": "1. Phản hồi gốc",
        "batch": "Ca 22/12/2026 — 18C, East Tower, One Serendra, BGC",
        "customer": "@jjdaly (Telegram ID 7556629746)",
        "customer_rating": "≈ 2/5",
        "source_label": "Phản hồi khách @jjdaly - nhân viên 029",
        "transcript_title": "Phản hồi gốc của khách @jjdaly ngày 22/12/2026",
        "transcript_col": "Tiếng Trung gốc",
    },
    {
        "code": AYUMI_CODE,
        "sid": AYUMI_SID,
        "url": AYUMI_URL,
        "diem_tab": "2. Chấm điểm 291",
        "transcript_tab": "1. Hội thoại gốc",
        "batch": ("Hội thoại 10/08 → 20/12/2026 — 4 ca có khách "
                  "(10/08, 13/08, 23/08, 16/12)"),
        "customer": ("Điều phối @manila_xiuche2026 · "
                     "nhân viên @Ayumi1444 (ID 6305987008)"),
        "customer_rating": "— chưa có phản hồi khách",
        "source_label": ("Chấm điểm quy trình - nhân viên 291 "
                         "(@Ayumi1444) - 23/12/2026"),
        "transcript_title": ("Hội thoại gốc với điều phối @manila_xiuche2026 "
                             "(10/08–20/12/2026)"),
        "transcript_col": "Tiếng Anh gốc",
    },
    {
        "code": LIIIM_CODE,
        "sid": LIIIM_SID,
        "url": LIIIM_URL,
        "diem_tab": "2. Chấm điểm 805",
        "transcript_tab": "1. Hội thoại gốc",
        "batch": ("Hội thoại 05/11 → 18/12/2026 — 4 ca có khách "
                  "(04/12, 12/12, 14/12, 18/12)"),
        "customer": ("Điều phối @manila_xiuche2026 · "
                     "nhân viên @Liiim018 (ID 8602912621)"),
        "customer_rating": "— có 1 khiếu nại khách ngày 04/12",
        "source_label": ("Chấm điểm quy trình - nhân viên 805 "
                         "(@Liiim018) - 23/12/2026"),
        "transcript_title": ("Hội thoại gốc với điều phối @manila_xiuche2026 "
                             "(05/11–18/12/2026)"),
        "transcript_col": "Tiếng Anh gốc",
    },
    {
        "code": IXEKIAL_CODE,
        "sid": IXEKIAL_SID,
        "url": IXEKIAL_URL,
        "diem_tab": "2. Chấm điểm 486",
        "transcript_tab": "1. Hội thoại gốc",
        "batch": ("Hội thoại 03/04 → 21/12/2026 — 2 ca có khách "
                  "(09/04, 18/12)"),
        "customer": ("Điều phối @xiuche_gaigoi2025 · "
                     "nhân viên @ixekial (ID 6360408757)"),
        "customer_rating": "— chưa có phản hồi khách",
        "source_label": ("Chấm điểm quy trình - nhân viên 486 "
                         "(@ixekial) - 23/12/2026"),
        "transcript_title": ("Hội thoại gốc với điều phối @xiuche_gaigoi2025 "
                             "(03/04–21/12/2026)"),
        "transcript_col": "Tiếng Anh gốc",
    },
    {
        "code": LEXI_CODE,
        "sid": LEXI_SID,
        "url": LEXI_URL,
        "diem_tab": "2. Chấm điểm 289",
        "transcript_tab": "1. Hội thoại gốc",
        "batch": ("Hội thoại 19/03 → 21/12/2026 — 2 ca có khách "
                  "(09/12, 21/12) và 1 ca VIP bị hủy (12/12)"),
        "customer": ("Điều phối @xiuche_gaigoi2025 · "
                     "nhân viên @lexi006 (ID 8086934189)"),
        "customer_rating": "— chưa có phản hồi khách",
        "source_label": ("Chấm điểm quy trình - nhân viên 289 "
                         "(@lexi006) - 23/12/2026"),
        "transcript_title": ("Hội thoại gốc với điều phối @xiuche_gaigoi2025 "
                             "(19/03–21/12/2026)"),
        "transcript_col": "Tiếng Anh gốc",
    },
    {
        "code": HARII_CODE,
        "sid": HARII_SID,
        "url": HARII_URL,
        "diem_tab": "2. Chấm điểm 802",
        "transcript_tab": "1. Hội thoại gốc",
        "batch": ("Hội thoại 21/09 → 20/12/2026 — 5 ca có khách "
                  "(20/10, 04/11, 09/12, 13/12, 18/12)"),
        "customer": ("Điều phối @xiuche_gaigoi2025 · "
                     "nhân viên @Harii0109 (ID 8671806287)"),
        "customer_rating": "— có 1 phản ánh của khách ngày 18/12",
        "source_label": ("Chấm điểm quy trình - nhân viên 802 "
                         "(@Harii0109) - 23/12/2026"),
        "transcript_title": ("Hội thoại gốc với điều phối @xiuche_gaigoi2025 "
                             "(21/09–20/12/2026)"),
        "transcript_col": "Tiếng Anh gốc",
    },
    {
        "code": ROSIE_CODE,
        "sid": ROSIE_SID,
        "url": ROSIE_URL,
        "diem_tab": "2. Chấm điểm 196",
        "transcript_tab": "1. Hội thoại gốc",
        "batch": ("Hội thoại 14/02 → 23/12/2026 — 9 ca có khách "
                  "(16/05, 10/06, 23/06, 24/07, 05/08, 01/09, 29/10, 03/11, 04/12)"),
        "customer": ("Điều phối @xiuche_gaigoi2025 · "
                     "nhân viên @dnd_88888 (ID 8575817401)"),
        "customer_rating": "— nhiều lần được nhắc, có lúc bị đe chặn",
        "source_label": ("Chấm điểm quy trình - nhân viên 196 "
                         "(@dnd_88888) - 23/12/2026"),
        "transcript_title": ("Hội thoại gốc với điều phối @xiuche_gaigoi2025 "
                             "(14/02–23/12/2026)"),
        "transcript_col": "Tiếng Anh gốc",
    },
    {
        "code": LUNA_CODE,
        "sid": LUNA_SID,
        "url": LUNA_URL,
        "diem_tab": "2. Chấm điểm 633",
        "transcript_tab": "1. Hội thoại gốc",
        "batch": ("Hội thoại 22/06 → 19/12/2026 — 10 ca có khách "
                  "(30/06, 09/07, 13/07, 25/07, 01/08, 08/08, 11/08, 30/08, "
                  "28/09, 13/12)"),
        "customer": ("Điều phối @xiuche_gaigoi2025 · "
                     "nhân viên @Muning0720 (ID 5190092320)"),
        "customer_rating": "— có sự cố bỏ khách ngày 07/07",
        "source_label": ("Chấm điểm quy trình - nhân viên 633 "
                         "(@Muning0720) - 23/12/2026"),
        "transcript_title": ("Hội thoại gốc với điều phối @xiuche_gaigoi2025 "
                             "(22/06–19/12/2026)"),
        "transcript_col": "Tiếng Anh gốc",
    },
    {
        "code": YUMI_CODE,
        "sid": YUMI_SID,
        "url": YUMI_URL,
        "diem_tab": "2. Chấm điểm 440",
        "transcript_tab": "1. Hội thoại gốc",
        "batch": ("Hội thoại 09/01 → 18/12/2026 — 2 ca có khách "
                  "(13/11, 13/12) + phản hồi khách 04/12"),
        "customer": ("Điều phối @xiuche_gaigoi2025 / @manila_xiuche2026 · "
                     "nhân viên @yumiii0823 (ID 6569091672)"),
        "customer_rating": "— khách khen dịch vụ ngày 04/12",
        "source_label": ("Chấm điểm quy trình - nhân viên 440 "
                         "(@yumiii0823) - 23/12/2026"),
        "transcript_title": ("Hội thoại gốc với điều phối @xiuche_gaigoi2025 "
                             "và @manila_xiuche2026 (09/01–18/12/2026)"),
        "transcript_col": "Tiếng Anh gốc",
    },
    {
        "code": ELY_CODE,
        "sid": ELY_SID,
        "url": ELY_URL,
        "diem_tab": "2. Chấm điểm 034",
        "transcript_tab": "1. Hội thoại gốc",
        "batch": ("Hội thoại 08/03 → 12/08/2026 — 9 ca có khách "
                  "(12/03, 22/03, 30/03, 29/04, 30/04, 01/05, 23/05, 20/06, 11/08)"),
        "customer": ("Điều phối @manila_xiuche2026 · "
                     "nhân viên @fuck_u0029 (ID 8118600245)"),
        "customer_rating": "— chưa có phản hồi khách",
        "source_label": ("Chấm điểm quy trình - nhân viên 034 "
                         "(@fuck_u0029) - 23/12/2026"),
        "transcript_title": ("Hội thoại gốc với điều phối @manila_xiuche2026 "
                             "(08/03–12/08/2026)"),
        "transcript_col": "Tiếng Anh gốc",
    },
    {
        "code": IZELL_CODE,
        "sid": IZELL_SID,
        "url": IZELL_URL,
        "diem_tab": "2. Chấm điểm 002",
        "transcript_tab": "1. Hội thoại gốc",
        "batch": ("Hội thoại 28/05 → 14/07/2026 — 3 ca có khách "
                  "(18/06, 18/06, 09/07) + 1 ca hủy (30/05)"),
        "customer": ("Điều phối @manila_xiuche2026 · "
                     "nhân viên @izell_13 (ID 2035057679)"),
        "customer_rating": "— chưa có phản hồi khách",
        "source_label": ("Chấm điểm quy trình - nhân viên 002 "
                         "(@izell_13) - 23/12/2026"),
        "transcript_title": ("Hội thoại gốc với điều phối @manila_xiuche2026 "
                             "(28/05–14/07/2026)"),
        "transcript_col": "Tiếng Anh gốc",
    },
]

_CACHE = {"at": 0.0, "data": None}

CSS_CD = """
:root{
  --primary:#a80810;--primary2:#c20811;
  --bg:#fbfbfb;--card:#ffffff;--line:#e6e6e6;
  --text:#2f2f2f;--muted:#69727d;
  --ok:#eef8e4;--oktext:#3f7a12;
  --bad:#fdeaea;--badtext:#a80810;
  --mid:#fff7dc;--midtext:#8a6d00;
  --info:#eef4ff;--infotext:#1d4ed8;
}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);line-height:1.45;
  font-family:"Roboto","Segoe UI","Noto Sans","Malgun Gothic","Microsoft YaHei",Arial,sans-serif}
a{color:var(--primary2);text-decoration:none}
a:hover{color:var(--primary);text-decoration:underline}
.page{max-width:1180px;margin:0 auto;padding:18px}
.top{display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap;align-items:center;margin-bottom:14px}
.langs{display:flex;gap:6px;flex-wrap:wrap}
.langs a{border:1px solid var(--line);background:#fff;color:var(--primary);
  padding:7px 11px;border-radius:999px;font-size:13px;font-weight:600}
.langs a:hover{border-color:var(--primary2);text-decoration:none}
.head{background:linear-gradient(135deg,#a80810,#c20811);color:#fff;
  border-radius:16px;padding:20px 22px;margin-bottom:14px}
.head h1{margin:0 0 6px;font-size:26px}
.head p{margin:0;opacity:.95;font-size:14px}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin:12px 0}
.stat{background:#fff;border:1px solid var(--line);border-radius:12px;padding:12px 14px}
.stat b{display:block;font-size:22px;color:var(--primary)}
.stat span{font-size:12px;color:var(--muted)}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;
  padding:16px 18px;margin-bottom:14px;box-shadow:0 2px 10px rgba(0,0,0,.03)}
.card h2{font-size:18px;margin:0 0 10px}
.card h3{font-size:15px;margin:14px 0 8px}
.muted{color:var(--muted);font-size:13px}
.cd-table-wrap{overflow-x:auto;border:1px solid var(--line);border-radius:10px}
.cd-table{width:100%;border-collapse:collapse;font-size:13px}
.cd-table th{background:#faf2f2;color:#7a060c;text-align:left;padding:8px 10px;
  border-bottom:1px solid var(--line);white-space:nowrap}
.cd-table td{padding:8px 10px;border-bottom:1px solid #f0f0f0;vertical-align:top}
.cd-table tr:last-child td{border-bottom:0}
.cd-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(175px,1fr));gap:12px}
.cd-item{display:flex;flex-direction:column;background:#fff;border:1px solid var(--line);
  border-radius:14px;overflow:hidden;color:var(--text)}
.cd-item:hover{border-color:var(--primary2);box-shadow:0 4px 16px rgba(168,8,16,.12);
  text-decoration:none;transform:translateY(-1px)}
.cd-photo{position:relative;background:#f2f2f2;aspect-ratio:3/4;overflow:hidden}
.cd-photo img{width:100%;height:100%;object-fit:cover;display:block}
.cd-ph{position:absolute;inset:0;display:none;align-items:center;justify-content:center;
  font-size:46px;color:#9aa0a6;background:#f2f2f2}
.cd-badge{position:absolute;left:8px;bottom:8px;background:rgba(255,255,255,.95);
  border-radius:999px;padding:3px 9px;font-size:12px;font-weight:700;border:1px solid rgba(0,0,0,.08)}
.cd-badge.ok{color:var(--oktext)}
.cd-badge.mid{color:var(--midtext)}
.cd-badge.bad{color:var(--badtext)}
.cd-badge.none{color:var(--muted)}
.cd-body{padding:10px 11px}
.cd-code{font-size:16px;font-weight:800}
.cd-meta{font-size:12px;color:var(--muted);margin-top:3px}
.cd-chips{display:flex;flex-wrap:wrap;gap:5px;margin-top:8px}
.chip{display:inline-block;border:1px solid var(--line);border-radius:999px;
  padding:2px 8px;font-size:11px;background:#fafafa;color:#424242}
.chip.fb{background:var(--info);color:var(--infotext);border-color:#dbe6ff}
.chip.sc{background:var(--bad);color:var(--badtext);border-color:#f5c7c7}
.chip.ok{background:var(--ok);color:var(--oktext);border-color:#cfe8b8}
.tools{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-bottom:10px}
.tools input{flex:1 1 220px;border:1px solid var(--line);border-radius:999px;padding:9px 14px;font-size:14px}
.filters{display:flex;gap:6px;flex-wrap:wrap}
.filters button{border:1px solid var(--line);background:#fff;color:var(--primary);
  border-radius:999px;padding:6px 11px;font-size:12px;font-weight:600;cursor:pointer}
.filters button.active{background:var(--primary);color:#fff;border-color:var(--primary)}
.profile{display:flex;gap:18px;flex-wrap:wrap;align-items:flex-start}
.big-photo{width:210px;max-width:100%;border-radius:14px;overflow:hidden;border:1px solid var(--line);background:#f2f2f2;aspect-ratio:3/4}
.big-photo img{width:100%;height:100%;object-fit:cover;display:block}
.profile-info{flex:1 1 280px}
.profile-info h2{font-size:24px;margin:0 0 6px}
.score-hero{display:flex;gap:18px;flex-wrap:wrap;align-items:center;
  background:#faf7f7;border:1px solid #f0dcdc;border-radius:14px;padding:16px;margin-bottom:12px}
.score-num{font-size:46px;font-weight:900;line-height:1}
.score-num.ok{color:var(--oktext)}.score-num.mid{color:var(--midtext)}.score-num.bad{color:var(--badtext)}
.grade{display:inline-block;border-radius:999px;padding:5px 12px;font-weight:700;font-size:13px}
.grade.ok{background:var(--ok);color:var(--oktext)}
.grade.mid{background:var(--mid);color:var(--midtext)}
.grade.bad{background:var(--bad);color:var(--badtext)}
.bar{background:#eee;border-radius:999px;height:8px;overflow:hidden;margin-top:4px}
.bar i{display:block;height:100%;background:var(--primary2)}
.bar.ok i{background:#5aa02c}.bar.mid i{background:#c79a00}.bar.bad i{background:#c20811}
.fb-list{display:grid;gap:10px}
.fb{border:1px solid var(--line);border-radius:12px;padding:12px 14px;background:#fff}
.fb-head{display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap;font-size:12px;color:var(--muted)}
.fb-text{margin:6px 0 0;font-size:14px}
.fb-good{border-left:4px solid #5aa02c}
.fb-mid{border-left:4px solid #c79a00}
.fb-bad{border-left:4px solid #c20811}
.actions-list{margin:0;padding-left:18px}
.actions-list li{margin:4px 0}
.foot{color:var(--muted);font-size:12px;text-align:center;margin:18px 0 8px}
details.sec summary{cursor:pointer;font-size:17px;font-weight:700;color:#7a060c;margin-bottom:8px}
@media(max-width:600px){.page{padding:12px}.head h1{font-size:21px}.big-photo{width:160px}}
"""

JS_CD = """
<script>
(function(){
  var q=document.getElementById('cd-q');
  var grid=document.getElementById('cd-grid');
  var count=document.getElementById('cd-count');
  var activeF='all';
  function apply(){
    if(!grid) return;
    var kw=(q&&q.value||'').trim().toLowerCase();
    var cards=grid.querySelectorAll('.cd-item');
    var n=0;
    for(var i=0;i<cards.length;i++){
      var c=cards[i];
      var okKw=!kw||(c.getAttribute('data-search')||'').indexOf(kw)>=0;
      var okF=activeF==='all'||
        (activeF==='scored'&&c.getAttribute('data-scored')==='1')||
        (activeF==='feedback'&&c.getAttribute('data-feedback')==='1')||
        (activeF==='photo'&&c.getAttribute('data-photo')==='1');
      var show=okKw&&okF;
      c.style.display=show?'':'none';
      if(show) n++;
    }
    if(count) count.textContent=n;
  }
  if(q) q.addEventListener('input', apply);
  var btns=document.querySelectorAll('.filters button[data-f]');
  for(var i=0;i<btns.length;i++){
    btns[i].addEventListener('click',function(){
      for(var j=0;j<btns.length;j++) btns[j].classList.remove('active');
      this.classList.add('active');
      activeF=this.getAttribute('data-f')||'all';
      apply();
    });
  }
  apply();
})();
function cdImgErr(el){
  el.style.display='none';
  if(el.nextElementSibling) el.nextElementSibling.style.display='flex';
}
</script>
"""


# ----------------------------- Tiện ích -----------------------------
def _esc(value) -> str:
    return html.escape(str(value or ""), quote=True)


def _url(path: str, lang: str, **params) -> str:
    q = {k: v for k, v in params.items() if v not in (None, "")}
    if lang:
        q["lang"] = lang
    return path + ("?" + urlencode(q) if q else "")


def _so(value, default=0):
    try:
        s = str(value or "").replace(",", "").replace("%", "").strip()
        if not s:
            return default
        return int(float(s))
    except Exception:
        return default


def _float(value, default=0.0):
    try:
        return float(str(value or "").replace(",", "").strip())
    except Exception:
        return default


def _tab(sid: str, tab: str):
    try:
        return lay_gia_tri(sid, f"'{tab}'!A1:Z800", SCOPES)
    except Exception:
        traceback.print_exc()
        return []


def _xep_loai(diem: int):
    if diem >= 90:
        return "A", "Xuất sắc", "ok"
    if diem >= 80:
        return "B", "Tốt", "ok"
    if diem >= 70:
        return "C", "Trung bình", "mid"
    return "D", "Chưa đạt", "bad"


# ----------------------------- Đọc dữ liệu -----------------------------
def _doc_khach() -> dict:
    """Nhận xét khách cũ từ báo cáo Bao_Cao_Gui_Bao_Cao_Khach."""
    rows = _tab(KHACH_SID, "Gui_Bao_Cao")
    if not rows:
        return {}
    headers = [str(x).strip() for x in rows[0]]

    def idx(name, default=-1):
        try:
            return headers.index(name)
        except ValueError:
            return default

    i_tg = idx("Thời gian", 0)
    i_phong = idx("Phòng", 1)
    i_khach = idx("Khách", 2)
    i_ma = idx("Mã NV", 3)
    i_ngay = idx("Ngày dịch vụ", 4)
    i_goi = idx("Gói", 5)
    i_trangthai = idx("Trạng thái", 9)
    i_phieu = idx("Phiếu", 8)
    i_ykien = idx("Ý kiến của khách", 11)
    i_traloi = idx("Thời gian khách trả lời", 12)

    by_code: dict[str, list] = {}
    for r in rows[1:]:
        if not r:
            continue
        ma = str(r[i_ma] if len(r) > i_ma else "").strip().removesuffix(".0")
        if not ma:
            continue
        ykien = str(r[i_ykien] if len(r) > i_ykien and i_ykien >= 0 else "").strip()
        by_code.setdefault(ma, []).append({
            "time": str(r[i_tg] if len(r) > i_tg else "").strip(),
            "room": str(r[i_phong] if len(r) > i_phong else "").strip(),
            "customer": str(r[i_khach] if len(r) > i_khach else "").strip(),
            "service_date": str(r[i_ngay] if len(r) > i_ngay else "").strip(),
            "package": str(r[i_goi] if len(r) > i_goi else "").strip(),
            "status": str(r[i_trangthai] if len(r) > i_trangthai else "").strip(),
            "voucher": str(r[i_phieu] if len(r) > i_phieu else "").strip(),
            "comment": ykien,
            "reply_time": str(r[i_traloi] if len(r) > i_traloi and i_traloi >= 0 else "").strip(),
            "source": "Bao_Cao_Gui_Bao_Cao_Khach",
            "url": KHACH_URL,
        })
    return by_code


def _doc_phieu(meta: dict) -> dict | None:
    """Đọc 1 phiếu chấm điểm 4 tab (029, 291...)."""
    code = meta["code"]
    sid = meta["sid"]
    url = meta["url"]
    diem_rows = _tab(sid, meta.get("diem_tab") or f"2. Chấm điểm {code}")
    criteria = []
    total_score = total_max = 0
    summary = ""
    grade_override = ""
    for r in diem_rows[1:]:
        if not r:
            continue
        name = str(r[0] if len(r) > 0 else "").strip()
        if not name:
            continue
        if name.upper().startswith("TỔNG"):
            total_max = _so(r[1] if len(r) > 1 else 0, 100)
            total_score = _so(r[2] if len(r) > 2 else 0)
            grade_override = " ".join(str(x).strip() for x in r[3:] if str(x).strip())
            continue
        if re.match(r"^\d+\.", name):
            pmax = _so(r[1] if len(r) > 1 else 0)
            pscore = _so(r[2] if len(r) > 2 else 0)
            evidence = str(r[3] if len(r) > 3 else "").strip()
            note = str(r[4] if len(r) > 4 else "").strip()
            criteria.append({
                "name": name, "max": pmax, "score": pscore,
                "evidence": evidence, "note": note,
            })
    if not criteria:
        return None
    if not total_max:
        total_max = sum(c["max"] for c in criteria) or 100
    if not total_score:
        total_score = sum(c["score"] for c in criteria)
    grade, grade_label, tone = _xep_loai(total_score)
    # Ghi đè nhãn nếu Sheet ghi rõ xếp loại D do lỗi nghiêm trọng.
    if grade_override and ("D" in grade_override or "không đạt" in grade_override.lower()):
        grade, grade_label, tone = "D", "Chưa đạt", "bad"
    score = {
        "code": code,
        "total": total_score,
        "max": total_max,
        "grade": grade,
        "grade_label": grade_label,
        "tone": tone,
        "criteria": criteria,
        "batch": meta.get("batch", ""),
        "customer": meta.get("customer", ""),
        "customer_rating": meta.get("customer_rating", "—"),
        "summary": grade_override or meta.get("summary", ""),
        "url": url,
        "source_label": meta.get("source_label", ""),
        "transcript_title": meta.get("transcript_title", ""),
        "transcript_col": meta.get("transcript_col", "Tiếng Trung gốc"),
    }

    # Hành động sửa
    hd_rows = _tab(sid, "3. Nguyên nhân và hành động")
    actions = []
    for r in hd_rows[1:]:
        if not r or not "".join(str(x) for x in r).strip():
            continue
        actions.append({
            "ma": str(r[0] if len(r) > 0 else "").strip(),
            "van_de": str(r[1] if len(r) > 1 else "").strip(),
            "nguyen_nhan": str(r[2] if len(r) > 2 else "").strip(),
            "hanh_dong": str(r[3] if len(r) > 3 else "").strip(),
            "ai": str(r[4] if len(r) > 4 else "").strip(),
            "han": str(r[5] if len(r) > 5 else "").strip(),
        })
    score["actions"] = actions

    # Quy tắc mới
    qt_rows = _tab(sid, "4. Quy tắc mới cho SOP")
    rules = []
    for r in qt_rows[1:]:
        if not r or not "".join(str(x) for x in r).strip():
            continue
        rules.append({
            "ma": str(r[0] if len(r) > 0 else "").strip(),
            "quy_tac": str(r[1] if len(r) > 1 else "").strip(),
            "vi_du": str(r[2] if len(r) > 2 else "").strip(),
        })
    score["rules"] = rules

    # Hội thoại / phản hồi gốc
    ph_rows = _tab(sid, meta.get("transcript_tab", "1. Phản hồi gốc"))
    transcript = []
    for r in ph_rows[1:]:
        if not r or not "".join(str(x) for x in r).strip():
            continue
        transcript.append({
            "time": str(r[0] if len(r) > 0 else "").strip(),
            "speaker": str(r[1] if len(r) > 1 else "").strip(),
            "zh": str(r[2] if len(r) > 2 else "").strip(),
            "vi": str(r[3] if len(r) > 3 else "").strip(),
            "note": str(r[4] if len(r) > 4 else "").strip(),
        })
    score["transcript"] = transcript
    return score


def _doc_jjdaly() -> tuple[dict, dict]:
    """Đọc toàn bộ các phiếu chấm điểm."""
    scores: dict[str, dict] = {}
    for meta in PHIEU:
        sc = _doc_phieu(meta)
        if sc:
            scores[meta["code"]] = sc
    return scores, scores.get(JJDALY_CODE, {})


def doc_du_lieu(force: bool = False) -> dict:
    now = time.time()
    if not force and _CACHE["data"] and now - _CACHE["at"] < CACHE_SECONDS:
        return _CACHE["data"]

    sop = {
        "muc_dich": _tab(SOP_SID, "1. Mục đích"),
        "quy_trinh": _tab(SOP_SID, "2. Quy trình"),
        "thang_diem": _tab(SOP_SID, "3. Thang điểm"),
        "cai_thien": _tab(SOP_SID, "4. Đánh giá - Phản hồi - Cải thiện"),
        "phan_hoi_jjdaly": _tab(SOP_SID, "5. Phản hồi khách @jjdaly"),
        "url": SOP_URL,
    }
    comments = _doc_khach()
    scores, jjdaly_score = _doc_jjdaly()
    if JJDALY_CODE in scores:
        # Gắn nhận xét @jjdaly vào lịch sử nhận xét khách cũ của 029.
        cm = {
            "time": "22/12/2026",
            "room": "18C",
            "customer": "@jjdaly",
            "service_date": "22/12/2026",
            "package": "1 lần / 60 phút · 4.000p",
            "status": "Khách chấm ≈ 2/5",
            "comment": "Không có massage (没有按摩); tạm được (一般般); "
                       "đã sinh con, dáng hơi biến dạng; nhưng vẫn hợp tác.",
            "reply_time": "22/12/2026",
            "source": "Phản hồi khách @jjdaly - nhân viên 029",
            "url": JJDALY_URL,
        }
        old = comments.get(JJDALY_CODE, [])
        comments[JJDALY_CODE] = [cm] + [x for x in old if x.get("customer") != "@jjdaly"]

    data = {
        "at": datetime.now().strftime("%d/%m/%Y %H:%M"),
        "sop": sop,
        "scores": scores,
        "comments": comments,
        "jjdaly": jjdaly_score,
    }
    _CACHE.update({"at": now, "data": data})
    return data


def _nhan_vien(data: dict):
    try:
        ds, stats = du_lieu_len_ca.tong_hop()
    except Exception:
        traceback.print_exc()
        return [], {}
    scores = data.get("scores", {})
    comments = data.get("comments", {})
    items = []
    for nv in ds:
        code = str(nv.get("code", "")).strip()
        co_anh = bool(nv.get("anh") or nv.get("anh_2"))
        sc = scores.get(code)
        cm = comments.get(code, [])
        so_nhan_xet = sum(1 for x in cm if (x.get("comment") or "").strip())
        if not (co_anh or sc or cm):
            continue
        items.append({
            "code": code,
            "location": nv.get("location") or "—",
            "status": nv.get("status") or "",
            "status_key": nv.get("status_key") or "none",
            "emoji": nv.get("emoji") or "⚪",
            "co_anh": co_anh,
            "score": sc,
            "comments": cm,
            "so_nhan_xet": so_nhan_xet,
            "so_phieu": len(cm),
            "co_ho_so": bool(nv.get("co_ho_so")),
        })
    items.sort(key=lambda x: (
        0 if x["score"] else 1,
        0 if x["so_nhan_xet"] else 1,
        not x["co_anh"],
        int(x["code"]) if x["code"].isdigit() else 999999,
        x["code"],
    ))
    return items, stats


# ----------------------------- HTML -----------------------------
def _nav(lang: str) -> str:
    def link(path, label):
        return f'<a href="{_esc(_url(path, lang))}">{label}</a>'
    return f"""  <div class="top">
    <div class="langs">
      {link('/', '🏠 Trang chủ')}
      {link('/available', '🟢 Available')}
      {link('/trang-chu-anh', '📸 Có ảnh')}
      {link('/bao-cao', '🔎 Tra cứu mã')}
      <a class="active" href="{_esc(_url('/cham-diem-quy-trinh', lang))}">📊 Chấm điểm quy trình</a>
      {link('/phan-tich-kenh', '📡 Phân tích kênh Telegram')}
    </div>
    <div class="langs">
      {link('/cham-diem-quy-trinh', '↻ Làm mới')}
    </div>
  </div>"""


def _bang(rows) -> str:
    if not rows or not any(any(str(c).strip() for c in r) for r in rows):
        return '<p class="muted">Chưa có dữ liệu.</p>'
    header = rows[0]
    body = rows[1:]
    h = ['<div class="cd-table-wrap"><table class="cd-table"><thead><tr>']
    h += [f'<th>{_esc(c)}</th>' for c in header]
    h.append('</tr></thead><tbody>')
    for r in body:
        if not any(str(c).strip() for c in r):
            continue
        h.append('<tr>')
        for i in range(len(header)):
            val = r[i] if i < len(r) else ""
            h.append(f'<td>{_esc(val)}</td>')
        h.append('</tr>')
    h.append('</tbody></table></div>')
    return "".join(h)


def _anh_html(code: str, css: str, ph_css: str, alt: str) -> str:
    return (f'<img src="/anh/{quote(code)}/1" loading="lazy" alt="{_esc(alt)}" '
            f'onerror="cdImgErr(this)"><span class="{ph_css}" aria-hidden="true">👤</span>')


def _the_nhan_vien(item: dict, lang: str) -> str:
    code = item["code"]
    sc = item["score"]
    if sc:
        badge = (f'<span class="cd-badge {sc["tone"]}">🏅 {sc["total"]}/{sc["max"]} '
                 f'· {sc["grade"]}</span>')
    elif item["so_nhan_xet"]:
        badge = '<span class="cd-badge mid">💬 Có nhận xét</span>'
    else:
        badge = '<span class="cd-badge none">Chưa chấm</span>'
    chips = []
    if item["co_anh"]:
        chips.append('<span class="chip">📷 Có ảnh</span>')
    if sc:
        chips.append(f'<span class="chip sc">🏅 {sc["total"]}/{sc["max"]}</span>')
    if item["so_nhan_xet"]:
        chips.append(f'<span class="chip fb">💬 {item["so_nhan_xet"]} nhận xét</span>')
    elif item["so_phieu"]:
        chips.append(f'<span class="chip">📨 {item["so_phieu"]} phiếu</span>')
    if item["co_ho_so"]:
        chips.append('<span class="chip ok">📄 Hồ sơ</span>')
    search = f'{code} {item["location"]} {item["status"]} '.lower()
    href = _url(f'/cham-diem-quy-trinh/{quote(code)}', lang)
    anh = _anh_html(code, "cd-photo", "cd-ph", f"Ảnh {code}") if item["co_anh"] else (
        '<div class="cd-photo"><span class="cd-ph" style="display:flex" aria-hidden="true">👤</span></div>')
    return f"""<a class="cd-item" href="{_esc(href)}"
      data-search="{_esc(search)}"
      data-scored="{"1" if sc else "0"}"
      data-feedback="{"1" if item["so_nhan_xet"] else "0"}"
      data-photo="{"1" if item["co_anh"] else "0"}">
      <div class="cd-photo">{anh}{badge}</div>
      <div class="cd-body">
        <div class="cd-code">Mã {_esc(code)}</div>
        <div class="cd-meta">📍 {_esc(item["location"])} · {item["emoji"]} {_esc(item["status"])}</div>
        <div class="cd-chips">{''.join(chips)}</div>
      </div>
    </a>"""


def _trang_danh_sach(data: dict, lang: str) -> str:
    items, _ = _nhan_vien(data)
    scored = [x for x in items if x["score"]]
    with_photo = sum(1 for x in items if x["co_anh"])
    total_comments = sum(x["so_nhan_xet"] for x in items)
    avg = round(sum(x["score"]["total"] for x in scored) / len(scored), 1) if scored else 0

    cards = "".join(_the_nhan_vien(x, lang) for x in items)
    sop = data.get("sop", {})
    return f"""<!doctype html>
<html lang="vi">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Bảng báo cáo chấm điểm quy trình</title>
<style>{CSS_CD}</style>
</head>
<body>
<main class="page">
{_nav(lang)}
  <header class="head">
    <h1>📊 Bảng báo cáo chấm điểm quy trình</h1>
    <p>Chuẩn SOP điều phối ca dịch vụ · Thang điểm 100 · Đánh giá – Phản hồi – Cải thiện.
       Bấm vào ảnh hoặc thẻ nhân viên để xem điểm quy trình và nhận xét khách cũ.</p>
  </header>

  <div class="stats">
    <div class="stat"><b>{len(items)}</b><span>Nhân viên hiển thị</span></div>
    <div class="stat"><b>{with_photo}</b><span>📷 Có ảnh</span></div>
    <div class="stat"><b>{len(scored)}</b><span>🏅 Đã chấm điểm quy trình</span></div>
    <div class="stat"><b>{avg if scored else '—'}</b><span>Điểm trung bình / 100</span></div>
    <div class="stat"><b>{total_comments}</b><span>💬 Nhận xét khách cũ</span></div>
    <div class="stat"><b>{_esc(data.get('at', ''))}</b><span>Cập nhật lúc</span></div>
  </div>

  <section class="card">
    <h2>👥 Danh sách nhân viên — bấm ảnh để xem nhận xét khách cũ</h2>
    <div class="tools">
      <input id="cd-q" placeholder="🔎 Tìm mã, địa điểm, trạng thái...">
      <div class="filters">
        <button class="active" data-f="all">Tất cả</button>
        <button data-f="scored">🏅 Có điểm</button>
        <button data-f="feedback">💬 Có nhận xét</button>
        <button data-f="photo">📷 Có ảnh</button>
      </div>
    </div>
    <p class="muted">Hiển thị <b id="cd-count">{len(items)}</b> / {len(items)} nhân viên.
       Mỗi thẻ có ảnh thật của nhân viên; bấm vào để xem điểm quy trình và toàn bộ nhận xét khách cũ.</p>
    <div class="cd-grid" id="cd-grid">{cards or '<div class="muted">Chưa có nhân viên.</div>'}</div>
  </section>

  <details class="card sec" open>
    <summary>🎯 1. Mục đích thật sự cần đạt</summary>
    {_bang(sop.get('muc_dich', []))}
  </details>

  <details class="card sec" open>
    <summary>🧭 2. Quy trình 10 bước (B0 → B9)</summary>
    {_bang(sop.get('quy_trinh', []))}
  </details>

  <details class="card sec" open>
    <summary>🏅 3. Thang điểm 100 và xếp loại</summary>
    {_bang(sop.get('thang_diem', []))}
  </details>

  <details class="card sec" open>
    <summary>🔄 4. Đánh giá – Phản hồi – Cải thiện (PDCA)</summary>
    {_bang(sop.get('cai_thien', []))}
  </details>

  <details class="card sec">
    <summary>💬 5. Phản hồi khách @jjdaly về nhân viên 029</summary>
    {_bang(sop.get('phan_hoi_jjdaly', []))}
  </details>

  <p class="foot">
    Nguồn động: <a href="{_esc(SOP_URL)}" target="_blank" rel="noopener">Google Sheet SOP</a> ·
    <a href="{_esc(KHACH_URL)}" target="_blank" rel="noopener">Google Sheet nhận xét khách</a> ·
    🔒 Liên kết riêng tư — vui lòng không chia sẻ công khai.
  </p>
</main>
{JS_CD}
</body>
</html>"""


def _diem_criteria_html(score: dict) -> str:
    n = len(score.get("criteria") or [])
    if not n:
        return '<p class="muted">Chưa có chi tiết tiêu chí.</p>'
    h = ['<div class="cd-table-wrap"><table class="cd-table"><thead><tr>'
         '<th>Nhóm tiêu chí</th><th>Điểm</th><th>Căn cứ / ghi chú</th></tr></thead><tbody>']
    for c in score["criteria"]:
        pct = (c["score"] / c["max"] * 100) if c["max"] else 0
        tone = "ok" if pct >= 80 else ("mid" if pct >= 60 else "bad")
        bar = f'<div class="bar {tone}"><i style="width:{min(max(pct,0),100):.0f}%"></i></div>'
        h.append(
            '<tr>'
            f'<td><b>{_esc(c["name"])}</b>{bar}</td>'
            f'<td style="white-space:nowrap"><b>{c["score"]}</b> / {c["max"]}</td>'
            f'<td>{_esc(c["evidence"])}'
            + (f'<div class="muted">📌 {_esc(c["note"])}</div>' if c.get("note") else "")
            + '</td></tr>')
    h.append('</tbody></table></div>')
    return "".join(h)


def _hanh_dong_html(actions: list) -> str:
    if not actions:
        return ""
    h = ['<h3>🛠️ Hành động khắc phục</h3><div class="cd-table-wrap"><table class="cd-table"><thead><tr>'
         '<th>Mã</th><th>Vấn đề</th><th>Nguyên nhân gốc</th><th>Hành động sửa</th><th>Ai làm</th><th>Hạn</th>'
         '</tr></thead><tbody>']
    for a in actions:
        h.append(
            '<tr>'
            f'<td><b>{_esc(a["ma"])}</b></td>'
            f'<td>{_esc(a["van_de"])}</td>'
            f'<td>{_esc(a["nguyen_nhan"])}</td>'
            f'<td>{_esc(a["hanh_dong"])}</td>'
            f'<td>{_esc(a["ai"])}</td>'
            f'<td>{_esc(a["han"])}</td>'
            '</tr>')
    h.append('</tbody></table></div>')
    return "".join(h)


def _quy_tac_html(rules: list) -> str:
    if not rules:
        return ""
    h = ['<h3>📌 Quy tắc mới bổ sung SOP</h3><div class="cd-table-wrap"><table class="cd-table"><thead><tr>'
         '<th>Mã</th><th>Quy tắc</th><th>Ví dụ áp dụng</th></tr></thead><tbody>']
    for r in rules:
        h.append(f'<tr><td><b>{_esc(r["ma"])}</b></td><td>{_esc(r["quy_tac"])}</td>'
                 f'<td>{_esc(r["vi_du"])}</td></tr>')
    h.append('</tbody></table></div>')
    return "".join(h)


def _nhan_xet_html(comments: list) -> str:
    if not comments:
        return '<p class="muted">Chưa có nhận xét khách cũ về nhân viên này.</p>'
    out = ['<div class="fb-list">']
    for c in comments:
        text = (c.get("comment") or "").strip()
        if not text:
            cls = "fb"
            text_html = ('<p class="fb-text muted">📨 Đã gửi phiếu dịch vụ, '
                         'khách chưa trả lời.</p>')
        else:
            low = text.lower()
            if "tốt" in low or "ok" in low:
                cls = "fb fb-good"
            elif "không" in low or "chưa tốt" in low or "一般般" in text or "no massage" in low:
                cls = "fb fb-bad"
            else:
                cls = "fb fb-mid"
            text_html = f'<p class="fb-text">{_esc(text)}</p>'
        meta = []
        if c.get("customer"):
            meta.append(f'👤 {_esc(c["customer"])}')
        if c.get("service_date") or c.get("time"):
            meta.append(f'📅 {_esc(c.get("service_date") or c.get("time"))}')
        if c.get("room"):
            meta.append(f'🚪 Phòng {_esc(c["room"])}')
        if c.get("package"):
            meta.append(f'📦 {_esc(c["package"])}')
        if c.get("status"):
            meta.append(f'🏷️ {_esc(c["status"])}')
        if c.get("reply_time"):
            meta.append(f'🕒 Trả lời: {_esc(c["reply_time"])}')
        link = ""
        if c.get("url"):
            link = (f'<div class="muted"><a href="{_esc(c["url"])}" target="_blank" '
                    f'rel="noopener">📄 Xem báo cáo gốc</a></div>')
        out.append(
            f'<article class="{cls}">'
            f'<div class="fb-head"><span>{" · ".join(meta)}</span></div>'
            f'{text_html}{link}</article>')
    out.append('</div>')
    return "".join(out)


def _trang_chi_tiet(data: dict, code: str, lang: str) -> str:
    items, _ = _nhan_vien(data)
    item = next((x for x in items if x["code"] == code), None)
    if item is None:
        # Vẫn cho xem nếu có điểm hoặc nhận xét nhưng chưa có trong danh sách.
        item = {
            "code": code, "location": "—", "status": "", "status_key": "none",
            "emoji": "⚪", "co_anh": False,
            "score": data.get("scores", {}).get(code),
            "comments": data.get("comments", {}).get(code, []),
            "so_nhan_xet": sum(1 for x in data.get("comments", {}).get(code, [])
                              if (x.get("comment") or "").strip()),
            "so_phieu": len(data.get("comments", {}).get(code, [])),
            "co_ho_so": False,
        }
    sc = item["score"]
    if item["co_anh"]:
        photo = (f'<div class="big-photo">'
                 f'<img src="/anh/{quote(code)}/1" alt="Ảnh {_esc(code)}" '
                 f'onerror="cdImgErr(this)">'
                 f'<span class="cd-ph" aria-hidden="true">👤</span></div>')
    else:
        photo = ('<div class="big-photo"><span class="cd-ph" style="display:flex" '
                 'aria-hidden="true">👤</span></div>')

    source_url = (sc or {}).get("url") or JJDALY_URL
    source_label = (sc or {}).get("source_label") or "Phiếu chấm điểm quy trình"
    score_html = ""
    if sc:
        tone = sc["tone"]
        score_html = f"""
  <section class="card">
    <h2>🏅 Chấm điểm quy trình — {_esc(sc.get('batch', ''))}</h2>
    <div class="score-hero">
      <div class="score-num {tone}">{sc['total']}<span style="font-size:18px;color:#888">/{sc['max']}</span></div>
      <div>
        <span class="grade {tone}">Xếp loại {_esc(sc['grade'])} · {_esc(sc['grade_label'])}</span>
        <div class="muted" style="margin-top:6px">👤 Khách liên quan: {_esc(sc.get('customer', ''))}</div>
        <div class="muted">⭐ Khách chấm: {_esc(sc.get('customer_rating', '—'))}</div>
        <div class="muted">📝 {_esc(sc.get('summary', ''))}</div>
      </div>
    </div>
    {_diem_criteria_html(sc)}
    {_hanh_dong_html(sc.get('actions', []))}
    {_quy_tac_html(sc.get('rules', []))}
    <p class="muted" style="margin-top:10px">Nguồn điểm:
      <a href="{_esc(source_url)}" target="_blank" rel="noopener">{_esc(source_label)}</a>
    </p>
  </section>"""
    else:
        score_html = """
  <section class="card">
    <h2>🏅 Chấm điểm quy trình</h2>
    <p class="muted">Chưa có phiếu chấm điểm quy trình cho nhân viên này.
       Thang điểm chuẩn gồm 8 nhóm, tổng 100 điểm và 4 mức xếp loại A/B/C/D.
       Xem chi tiết tại <a href="/cham-diem-quy-trinh?lang=vi">bảng chấm điểm quy trình</a>.</p>
  </section>"""

    transcript_html = ""
    if sc and sc.get("transcript"):
        tr = sc["transcript"]
        cot_goc = sc.get("transcript_col") or "Nội dung gốc"
        tieu_de = sc.get("transcript_title") or "Hội thoại gốc"
        rows_html = []
        for t in tr:
            rows_html.append(
                '<tr>'
                f'<td style="white-space:nowrap">{_esc(t["time"])}</td>'
                f'<td>{_esc(t["speaker"])}</td>'
                f'<td>{_esc(t["zh"])}</td>'
                f'<td>{_esc(t["vi"])}</td>'
                f'<td>{_esc(t["note"])}</td>'
                '</tr>')
        transcript_html = f"""
  <details class="card sec">
    <summary>📨 {_esc(tieu_de)}</summary>
    <div class="cd-table-wrap"><table class="cd-table">
      <thead><tr><th>Giờ</th><th>Người nói</th><th>{_esc(cot_goc)}</th><th>Tiếng Việt</th><th>Điểm cần lưu</th></tr></thead>
      <tbody>{''.join(rows_html)}</tbody>
    </table></div>
    <p class="muted" style="margin-top:8px">
      Nguồn: <a href="{_esc(source_url)}" target="_blank" rel="noopener">Google Sheet báo cáo gốc</a>
    </p>
  </details>"""

    more = ""
    if item["co_ho_so"]:
        more = (f'<p><a class="btn" style="display:inline-block;border:1px solid #e6e6e6;'
                f'border-radius:999px;padding:8px 14px;font-weight:700" '
                f'href="{_esc(_url(f"/bao-cao/{quote(code)}", lang))}">📄 Xem hồ sơ đầy đủ →</a></p>')
    back = f'<p><a href="{_esc(_url("/cham-diem-quy-trinh", lang))}">← Quay lại bảng chấm điểm</a></p>'

    return f"""<!doctype html>
<html lang="vi">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Mã {_esc(code)} — Chấm điểm quy trình và nhận xét khách cũ</title>
<style>{CSS_CD}</style>
</head>
<body>
<main class="page">
{_nav(lang)}
  {back}
  <section class="card">
    <div class="profile">
      {photo}
      <div class="profile-info">
        <h2>Mã {_esc(code)}</h2>
        <div class="muted">📍 {_esc(item['location'])} · {item['emoji']} {_esc(item['status'] or 'Chưa lên ca')}</div>
        <div class="cd-chips" style="margin-top:10px">
          {('<span class="chip">📷 Có ảnh</span>' if item['co_anh'] else '')}
          {('<span class="chip sc">🏅 Điểm quy trình: ' + str(sc['total']) + '/' + str(sc['max']) + '</span>' if sc else '<span class="chip">🏅 Chưa chấm điểm</span>')}
          {('<span class="chip fb">💬 ' + str(item['so_nhan_xet']) + ' nhận xét khách cũ</span>' if item['so_nhan_xet'] else '<span class="chip">💬 Chưa có nhận xét</span>')}
        </div>
        {more}
      </div>
    </div>
  </section>
  {score_html}
  <section class="card">
    <h2>💬 Nhận xét của khách cũ về nhân viên {_esc(code)}</h2>
    {_nhan_xet_html(item['comments'])}
    <p class="muted" style="margin-top:10px">
      Toàn bộ báo cáo nhận xét khách:
      <a href="{_esc(KHACH_URL)}" target="_blank" rel="noopener">Google Sheet Bao_Cao_Gui_Bao_Cao_Khach</a>
    </p>
  </section>
  {transcript_html}
  <p class="foot">
    Nguồn động: <a href="{_esc(SOP_URL)}" target="_blank" rel="noopener">Google Sheet SOP</a> ·
    🔒 Liên kết riêng tư — vui lòng không chia sẻ công khai.
  </p>
</main>
{JS_CD}
</body>
</html>"""


# ----------------------------- Gửi phản hồi -----------------------------
def _gui(handler, status: int, body: str, content_type: str) -> bool:
    raw = body.encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", content_type)
    handler.send_header("Content-Length", str(len(raw)))
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("X-Content-Type-Options", "nosniff")
    handler.end_headers()
    if getattr(handler, "command", "GET") != "HEAD":
        handler.wfile.write(raw)
    return True


def _json_api(data: dict, code: str = "") -> dict:
    items, stats = _nhan_vien(data)
    if code:
        item = next((x for x in items if x["code"] == code), None)
        if item is None:
            return {}
        return {
            "code": item["code"], "location": item["location"],
            "status": item["status"], "has_photo": item["co_anh"],
            "score": item["score"], "comments": item["comments"],
            "comment_count": item["so_nhan_xet"],
        }
    return {
        "generated_at": data.get("at"),
        "total": len(items), "stats": stats,
        "employees": [
            {
                "code": x["code"], "location": x["location"],
                "status": x["status"], "has_photo": x["co_anh"],
                "score_total": x["score"]["total"] if x["score"] else None,
                "score_grade": x["score"]["grade"] if x["score"] else None,
                "comment_count": x["so_nhan_xet"],
            }
            for x in items
        ],
    }


def xu_ly(handler, parsed) -> bool:
    """Gắn vào web_bao_cao.xu_ly. Trả True nếu đã xử lý đường dẫn."""
    path = (parsed.path or "/").rstrip("/") or "/"
    lang = (parse_qs(parsed.query).get("lang", ["vi"])[0] or "vi").lower()
    if lang not in ("vi", "en", "zh", "ko"):
        lang = "vi"

    la_trang = path in ("/cham-diem-quy-trinh", "/quy-trinh-cham-diem",
                        "/sop-cham-diem")
    la_chi_tiet = path.startswith("/cham-diem-quy-trinh/")
    la_api = path == "/api/cham-diem-quy-trinh"
    la_api_chi_tiet = path.startswith("/api/cham-diem-quy-trinh/")
    if not (la_trang or la_chi_tiet or la_api or la_api_chi_tiet):
        return False

    try:
        if la_api or la_api_chi_tiet:
            data = doc_du_lieu()
            code = ""
            if la_api_chi_tiet:
                code = unquote(path[len("/api/cham-diem-quy-trinh/"):]).strip()
            payload = _json_api(data, code)
            if not payload:
                return _gui(handler, 404,
                            json.dumps({"error": "Không tìm thấy nhân viên"},
                                       ensure_ascii=False),
                            "application/json; charset=utf-8")
            return _gui(handler, 200, json.dumps(payload, ensure_ascii=False),
                        "application/json; charset=utf-8")

        data = doc_du_lieu()
        if la_trang:
            return _gui(handler, 200, _trang_danh_sach(data, lang),
                        "text/html; charset=utf-8")
        code = unquote(path[len("/cham-diem-quy-trinh/"):]).strip()
        if not code or len(code) > 20:
            return _gui(handler, 404, _trang_danh_sach(data, lang),
                        "text/html; charset=utf-8")
        return _gui(handler, 200, _trang_chi_tiet(data, code, lang),
                    "text/html; charset=utf-8")
    except Exception as exc:  # noqa: BLE001
        traceback.print_exc()
        if la_api or la_api_chi_tiet:
            return _gui(handler, 500,
                        json.dumps({"error": str(exc)}, ensure_ascii=False),
                        "application/json; charset=utf-8")
        return _gui(handler, 500,
                    f'<html><body><h2>Lỗi trang chấm điểm</h2>'
                    f'<pre>{_esc(exc)}</pre></body></html>',
                    "text/html; charset=utf-8")


if __name__ == "__main__":
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from urllib.parse import urlparse

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if not xu_ly(self, urlparse(self.path or "/")):
                self.send_error(404)
        do_HEAD = do_GET
        def log_message(self, fmt, *args):
            return

    port = int(os.getenv("PORT", "8099"))
    print(f"Chạy thử: http://127.0.0.1:{port}/cham-diem-quy-trinh")
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()
