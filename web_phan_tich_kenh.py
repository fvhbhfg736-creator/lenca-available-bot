"""Trang phân tích nội dung kênh Telegram @DAxiaolan1314 trên web lenca.

ĐƯỜNG DẪN:
    /phan-tich-kenh          -> trang phân tích 100 bài đăng gần nhất
    /api/phan-tich-kenh      -> JSON tổng quan

NGUỒN DỮ LIỆU:
    Google Sheet Bao_Cao_Phan_Tich_Kenh_Telegram
    (do phan_tich_kenh_telegram.py xuất lên, 13 tab).
"""

from __future__ import annotations

import html
import json
import os
import time
import traceback
from urllib.parse import parse_qs

from bao_cao_nhan_vien_806 import SCOPES, _SHEET_API_LOCK, _sheets_service

SID = os.getenv("KENH_TELEGRAM_SHEET_ID",
                "12aBYD_rz_b-sXClPNClWRg-JjSuALnnAsgDGb-HZfGo")
SID_YUANCHENG = os.getenv("KENH_YUANCHENG_SHEET_ID",
                         "1nLC-eZpvVK0DiezBpQvPckxFlcC1LayorqXZ0mWJHWk")
CACHE_SECONDS = int(os.getenv("KENH_TELEGRAM_CACHE_SECONDS", "300"))

KENH = {
    "daxiaolan1314": {
        "username": "DAxiaolan1314",
        "ten": "总部集团招聘频道—Linda-hr",
        "sid": SID,
    },
    "yuancheng266": {
        "username": "yuancheng266",
        "ten": "远程客服出款",
        "sid": SID_YUANCHENG,
    },
}
KENH_MAC_DINH = "daxiaolan1314"
ALIAS_TRANG = {
    "/phan-tich-kenh": KENH_MAC_DINH,
    "/kenh-telegram": KENH_MAC_DINH,
    "/phan-tich-kenh-telegram": KENH_MAC_DINH,
    "/kenh-daxiaolan1314": "daxiaolan1314",
}

TABS = [
    "Tổng quan", "Nội dung & Media", "Theo ngày", "Theo giờ", "Theo thứ",
    "Chủ đề", "Từ khóa", "Vị trí tuyển dụng", "Điều kiện & Lương",
    "Bài trùng lặp", "Liên kết & Liên hệ", "Bài nổi bật", "Toàn bộ bài đăng",
]

_CACHE = {"at": {}, "data": {}}

def _slug_trong(slug: str) -> str:
    s = (slug or "").strip().lower()
    for k, v in KENH.items():
        if s == k or s == v["username"].lower():
            return k
    return ""

def _sheet_url(slug: str) -> str:
    return f"https://docs.google.com/spreadsheets/d/{KENH[slug]['sid']}/edit"

CSS = """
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
.langs a.active{background:var(--primary);color:#fff;border-color:var(--primary)}
.langs a:hover{border-color:var(--primary2);text-decoration:none}
.head{background:linear-gradient(135deg,#a80810,#c20811);color:#fff;
  border-radius:16px;padding:20px 22px;margin-bottom:14px}
.head h1{margin:0 0 6px;font-size:26px}
.head p{margin:0;opacity:.95;font-size:14px}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin:12px 0}
.stat{background:#fff;border:1px solid var(--line);border-radius:12px;padding:12px 14px}
.stat b{display:block;font-size:21px;color:var(--primary)}
.stat span{font-size:12px;color:var(--muted)}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;
  padding:16px 18px;margin-bottom:14px;box-shadow:0 2px 10px rgba(0,0,0,.03)}
.card h2{font-size:18px;margin:0 0 10px}
.muted{color:var(--muted);font-size:13px}
.warn{background:var(--bad);border:1px solid #f5c7c7;border-left:5px solid var(--primary2);
  border-radius:12px;padding:12px 16px;margin-bottom:14px;font-size:14px}
.warn b{color:var(--badtext)}
.note{background:var(--mid);border:1px solid #f0e2a8;border-left:5px solid #c79a00;
  border-radius:12px;padding:10px 14px;margin:10px 0;font-size:13px;color:var(--midtext)}
.cd-table-wrap{overflow-x:auto;border:1px solid var(--line);border-radius:10px}
.cd-table{width:100%;border-collapse:collapse;font-size:13px}
.cd-table th{background:#faf2f2;color:#7a060c;text-align:left;padding:8px 10px;
  border-bottom:1px solid var(--line);white-space:nowrap}
.cd-table td{padding:8px 10px;border-bottom:1px solid #f0f0f0;vertical-align:top}
.cd-table tr:last-child td{border-bottom:0}
.grid2{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:14px}
.bar-row{display:grid;grid-template-columns:120px 1fr 56px;gap:8px;align-items:center;
  font-size:13px;margin:5px 0}
.bar-lbl{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;font-weight:600}
.bar-track{background:#f0eeee;border-radius:999px;height:12px;overflow:hidden}
.bar-fill{display:block;height:100%;background:linear-gradient(90deg,#c20811,#e04b52);border-radius:999px}
.bar-val{text-align:right;font-weight:700;color:var(--primary)}
.chip{display:inline-block;border:1px solid var(--line);border-radius:999px;
  padding:2px 8px;font-size:11px;background:#fafafa;color:#424242;margin-right:4px}
.chip.ok{background:var(--ok);color:var(--oktext);border-color:#cfe8b8}
.chip.bad{background:var(--bad);color:var(--badtext);border-color:#f5c7c7}
.chip.info{background:var(--info);color:var(--infotext);border-color:#dbe6ff}
.posts{display:grid;gap:10px}
.post{border:1px solid var(--line);border-radius:12px;padding:12px 14px;background:#fff}
.post-head{display:flex;gap:8px;flex-wrap:wrap;font-size:12px;color:var(--muted);margin-bottom:6px}
.post-body{white-space:pre-wrap;word-break:break-word;font-size:13px;margin:6px 0 0}
details.sec summary{cursor:pointer;font-size:17px;font-weight:700;color:#7a060c;margin-bottom:8px}
.tools input{width:100%;max-width:420px;border:1px solid var(--line);border-radius:999px;
  padding:9px 14px;font-size:14px;margin-bottom:10px}
.pagebar{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:8px 0 12px;font-size:13px}
.btn{border:1px solid var(--line);background:#fff;color:var(--primary);border-radius:999px;
  padding:6px 12px;font-size:13px;font-weight:600}
.btn:hover{text-decoration:none;border-color:var(--primary2)}
.foot{color:var(--muted);font-size:12px;text-align:center;margin:18px 0 8px}
@media(max-width:640px){
  .page{padding:12px}.head h1{font-size:20px}
  .bar-row{grid-template-columns:92px 1fr 44px;font-size:12px}
}
"""

JS = """
<script>
(function(){
  var q = document.getElementById('ptk-q');
  var list = document.getElementById('ptk-posts');
  var count = document.getElementById('ptk-count');
  if(!q || !list) return;
  function apply(){
    var kw = (q.value || '').trim().toLowerCase();
    var items = list.querySelectorAll('.post');
    var n = 0;
    for(var i = 0; i < items.length; i++){
      var hay = (items[i].getAttribute('data-search') || '');
      var ok = !kw || hay.indexOf(kw) >= 0;
      items[i].style.display = ok ? '' : 'none';
      if(ok) n++;
    }
    if(count) count.textContent = n;
  }
  q.addEventListener('input', apply);
})();
</script>
"""


# ----------------------------- Tiện ích -----------------------------
def _esc(val) -> str:
    return html.escape("" if val is None else str(val), quote=True)


def _so(val, mac_dinh=0.0) -> float:
    try:
        return float(str(val).replace(",", "").strip())
    except Exception:  # noqa: BLE001
        return mac_dinh


def _link_tg(url: str) -> str:
    url = (url or "").strip()
    if url.startswith("https://t.me/"):
        return url
    return ""


def _doc_sheet(sid: str) -> dict:
    svc = _sheets_service(SCOPES)
    ranges = [f"'{ten}'!A1:Z2000" for ten in TABS]
    with _SHEET_API_LOCK:
        res = svc.spreadsheets().values().batchGet(
            spreadsheetId=sid, ranges=ranges).execute()
    out = {}
    for ten, vr in zip(TABS, res.get("valueRanges", [])):
        out[ten] = vr.get("values", [])
    return out


def _tach_khoi(rows: list) -> list:
    """Tách một tab thành các khối cách nhau bởi dòng trống."""
    khoi, hien = [], []
    for r in rows:
        if not any(str(c).strip() for c in r):
            if hien:
                khoi.append(hien)
                hien = []
        else:
            hien.append([str(c) for c in r])
    if hien:
        khoi.append(hien)
    return khoi


def _bang(rows: list, header: bool = True) -> str:
    rows = [r for r in rows if any(str(c).strip() for c in r)]
    if not rows:
        return '<p class="muted">Chưa có dữ liệu.</p>'
    h = ['<div class="cd-table-wrap"><table class="cd-table">']
    body = rows
    if header:
        h.append('<thead><tr>')
        h.extend(f'<th>{_esc(c)}</th>' for c in rows[0])
        h.append('</tr></thead>')
        body = rows[1:]
    h.append('<tbody>')
    for r in body:
        h.append('<tr>')
        h.extend(f'<td>{_esc(c)}</td>' for c in r)
        h.append('</tr>')
    h.append('</tbody></table></div>')
    return ''.join(h)


def _bang_bars(rows: list, ten_idx: int, gia_tri_idx: int, don_vi: str = "") -> str:
    rows = [r for r in rows if len(r) > max(ten_idx, gia_tri_idx)
            and str(r[ten_idx]).strip()]
    if not rows:
        return '<p class="muted">Chưa có dữ liệu.</p>'
    gia_tri = [_so(r[gia_tri_idx]) for r in rows]
    lon_nhat = max(gia_tri) or 1
    h = []
    for r, v in zip(rows, gia_tri):
        pct = min(100, max(0, v * 100 / lon_nhat))
        nhan = f'{v:g}{don_vi}'
        h.append(
            '<div class="bar-row">'
            f'<div class="bar-lbl" title="{_esc(r[ten_idx])}">{_esc(r[ten_idx])}</div>'
            f'<div class="bar-track"><span class="bar-fill" style="width:{pct:.1f}%"></span></div>'
            f'<div class="bar-val">{_esc(nhan)}</div>'
            '</div>')
    return ''.join(h)


def _parse_tong_quan(rows: list) -> tuple[dict, list]:
    kv: dict = {}
    thang: list = []
    dang_thang = False
    for r in rows:
        if not any(str(c).strip() for c in r):
            continue
        a = str(r[0]).strip()
        b = str(r[1]).strip() if len(r) > 1 else ""
        if a == "Tháng":
            dang_thang = True
            continue
        if dang_thang:
            if a and b:
                thang.append([a, b])
        elif a and b and a not in ("Mục", "Chỉ số theo tháng / nhịp đăng"):
            kv[a] = b
    return kv, thang


def _parse_bai_noi_bat(rows: list) -> list:
    ds = []
    for r in rows[1:]:
        if len(r) < 5 or not str(r[1]).strip():
            continue
        ds.append({
            "xem": str(r[1]).strip(),
            "thoi_gian": str(r[2]).strip(),
            "loai": str(r[3]).strip(),
            "noi_dung": str(r[4]),
            "link": _link_tg(r[5] if len(r) > 5 else ""),
        })
    return ds


def _parse_bai_dang(rows: list) -> list:
    ds = []
    for r in rows[1:]:
        if len(r) < 11 or not str(r[0]).strip():
            continue
        ds.append({
            "stt": str(r[0]).strip(),
            "ma_tin": str(r[1]).strip(),
            "thoi_gian": str(r[2]).strip(),
            "thu": str(r[3]).strip(),
            "loai": str(r[4]).strip(),
            "do_dai": str(r[5]).strip(),
            "xem": str(r[6]).strip() if len(r) > 6 else "",
            "chuyen_tiep": str(r[7]).strip() if len(r) > 7 else "",
            "phan_ung": str(r[8]).strip() if len(r) > 8 else "",
            "noi_dung": str(r[10]) if len(r) > 10 else "",
            "link": _link_tg(r[11] if len(r) > 11 else ""),
        })
    return ds


def doc_du_lieu(force: bool = False, slug: str = KENH_MAC_DINH) -> dict:
    now = time.time()
    da_co = _CACHE["data"].get(slug)
    if not force and da_co and now - _CACHE["at"].get(slug, 0.0) < CACHE_SECONDS:
        return da_co
    raw = _doc_sheet(KENH[slug]["sid"])
    kv, thang = _parse_tong_quan(raw.get("Tổng quan", []))
    data = {
        "slug": slug,
        "at": time.strftime("%d/%m/%Y %H:%M"),
        "tong_quan": kv,
        "theo_thang": thang,
        "chu_de": raw.get("Chủ đề", []),
        "vi_tri": raw.get("Vị trí tuyển dụng", []),
        "tu_khoa": raw.get("Từ khóa", []),
        "theo_gio": raw.get("Theo giờ", []),
        "theo_thu": raw.get("Theo thứ", []),
        "theo_ngay": raw.get("Theo ngày", []),
        "noi_dung_media": raw.get("Nội dung & Media", []),
        "dieu_kien": raw.get("Điều kiện & Lương", []),
        "lien_ket": raw.get("Liên kết & Liên hệ", []),
        "trung_lap": raw.get("Bài trùng lặp", []),
        "bai_noi_bat": _parse_bai_noi_bat(raw.get("Bài nổi bật", [])),
        "bai_dang": _parse_bai_dang(raw.get("Toàn bộ bài đăng", [])),
    }
    _CACHE["data"][slug] = data
    _CACHE["at"][slug] = now
    return data


# ----------------------------- HTML -----------------------------
def _nav(slug: str) -> str:
    tab_kenh = []
    for key, info in KENH.items():
        cls = ' class="active"' if key == slug else ""
        tab_kenh.append(
            f'<a{cls} href="/phan-tich-kenh/{_esc(key)}">'
            f'@{_esc(info["username"])}</a>')
    return f'''  <div class="top">
    <div class="langs">
      <a href="/">🏠 Trang chủ</a>
      <a href="/available">🟢 Available</a>
      <a href="/trang-chu-anh">📸 Có ảnh</a>
      <a href="/bao-cao">🔎 Tra cứu mã</a>
      <a href="/cham-diem-quy-trinh">📊 Chấm điểm quy trình</a>
      <a href="/phan-tich-kenh">📡 Phân tích kênh Telegram</a>
    </div>
    <div class="langs">
      <a href="/phan-tich-kenh/{_esc(slug)}">↻ Làm mới</a>
    </div>
  </div>
  <div class="langs" style="margin-bottom:12px">{''.join(tab_kenh)}</div>'''


def _the_bai(b: dict) -> str:
    link = b.get("link") or ""
    link_html = (f'<a href="{_esc(link)}" target="_blank" rel="noopener">'
                 f'Mở bài trên Telegram →</a>') if link else ""
    xem = (f'<span class="chip info">👁 {_esc(b["xem"])} xem</span>'
           if b.get("xem") not in ("", "-1") else "")
    head = (
        f'<span class="chip">#{_esc(b.get("stt") or b.get("ma_tin"))}</span>'
        f'<span>🕒 {_esc(b["thoi_gian"])}</span>'
        f'<span>📅 {_esc(b.get("thu") or "")}</span>'
        f'<span>🟤 {_esc(b.get("loai") or "")}</span>'
        f'{xem}'
        f'<span>🔁 {_esc(b.get("chuyen_tiep") or "0")}</span>'
        f'<span>💬 {_esc(b.get("phan_ung") or "0")}</span>'
        f'<span>✏️ {_esc(b.get("do_dai") or "")} ký tự</span>'
    )
    noi_dung = b.get("noi_dung") or "(không có chữ)"
    if len(noi_dung) > 900:
        noi_dung = noi_dung[:899] + "…"
    search = f'{b.get("ma_tin", "")} {noi_dung}'.lower()
    return (
        f'<div class="post" data-search="{_esc(search)}">'
        f'<div class="post-head">{head}</div>'
        f'<div class="post-body">{_esc(noi_dung)}</div>'
        f'<div class="muted">{link_html}</div>'
        '</div>')


def _the_noi_bat(b: dict) -> str:
    noi_dung = b["noi_dung"].replace("\\n", " ")
    if len(noi_dung) > 220:
        noi_dung = noi_dung[:219] + "…"
    link = b.get("link") or ""
    link_html = (f'<a href="{_esc(link)}" target="_blank" rel="noopener">Mở bài →</a>'
                 if link else "")
    return (
        '<div class="post">'
        f'<div class="post-head"><span class="chip info">👁 {_esc(b["xem"])} xem</span>'
        f'<span>🕒 {_esc(b["thoi_gian"])}</span>'
        f'<span>🟤 {_esc(b["loai"])}</span></div>'
        f'<div class="post-body">{_esc(noi_dung)}</div>'
        f'<div class="muted">{link_html}</div>'
        '</div>')


def _khoi_dieu_kien(rows: list) -> str:
    khoi = _tach_khoi(rows)
    if not khoi:
        return '<p class="muted">Chưa có dữ liệu.</p>'
    h = ['<div class="grid2">']
    for k in khoi:
        dong_tieu_de = [r for r in k if r and str(r[0]).strip() not in ("Mục", "Giá trị")]
        if not dong_tieu_de:
            continue
        tieu_de = dong_tieu_de[0][0] if dong_tieu_de[0] else "Mục"
        cot = dong_tieu_de[0][1] if len(dong_tieu_de[0]) > 1 else ""
        dong = []
        for r in dong_tieu_de[1:]:
            gia_tri = str(r[0]).strip()
            so = str(r[1]).strip() if len(r) > 1 else ""
            if not gia_tri or gia_tri in ("Mục", "Giá trị"):
                continue
            dong.append((gia_tri, so))
        if not dong:
            continue
        h.append('<div class="card"><h2>🟡 ' + _esc(tieu_de) + '</h2>')
        if cot:
            h.append(f'<p class="muted">Cột: {_esc(cot)}</p>')
        h.append('<div class="cd-table-wrap"><table class="cd-table"><tbody>')
        for gia_tri, so in dong:
            h.append(f'<tr><td>{_esc(gia_tri)}</td>'
                     f'<td style="white-space:nowrap"><b>{_esc(so)}</b></td></tr>')
        h.append('</tbody></table></div></div>')
    h.append('</div>')
    return ''.join(h)


def _trang(data: dict) -> str:
    kv = data["tong_quan"]
    ten_kenh = kv.get("Tên kênh", "Kênh Telegram")
    username = kv.get("Username", "")
    bai_dang = data["bai_dang"]
    bai_noi_bat = data["bai_noi_bat"]

    # Khối theo ngày: bỏ cột trống, đảo mới nhất lên trước
    theo_ngay = list(reversed(data["theo_ngay"]))
    khoi_ngay = _bang(theo_ngay)

    # Từ khóa: chỉ lấy 30 dòng đầu cho gọn
    tu_khoa = data["tu_khoa"][:31]

    # Liên kết & liên hệ: khối 1 tín hiệu, khối 2 tên miền
    lien_ket_khoi = _tach_khoi(data["lien_ket"])
    tin_hieu = lien_ket_khoi[0] if lien_ket_khoi else []
    ten_mien = lien_ket_khoi[1] if len(lien_ket_khoi) > 1 else []

    # Vị trí: lấy 25 dòng đầu
    vi_tri = data["vi_tri"][:26]
    vi_tri_bars = _bang_bars(vi_tri[1:], 1, 3, " bài") if len(vi_tri) > 1 else ""
    chu_de_bars = _bang_bars(data["chu_de"][1:], 0, 1, " bài") if len(data["chu_de"]) > 1 else ""
    thang_bars = _bang_bars(data["theo_thang"], 0, 1, " bài")
    gio_bars = _bang_bars(data["theo_gio"][1:], 0, 1, " bài") if len(data["theo_gio"]) > 1 else ""
    thu_bars = _bang_bars(data["theo_thu"][1:], 0, 1, " bài") if len(data["theo_thu"]) > 1 else ""

    # Nội dung & Media: 2 khối (ngôn ngữ + loại media)
    noi_dung_media = _tach_khoi(data["noi_dung_media"])
    khoi_ngon_ngu = _bang(noi_dung_media[0]) if noi_dung_media else ""
    khoi_media = _bang(noi_dung_media[1]) if len(noi_dung_media) > 1 else ""

    # Trùng lặp: bảng có link mã tin
    trung_lap_html = _bang(data["trung_lap"]) if len(data["trung_lap"]) > 1 else \
        '<p class="muted">Không có bài trùng lặp.</p>'

    # Toàn bộ bài đăng: đảo mới nhất lên trước (sheet đã sắp mới nhất trước)
    bai_html = "".join(_the_bai(b) for b in bai_dang) or \
        '<p class="muted">Chưa có bài đăng.</p>'
    noi_bat_html = "".join(_the_noi_bat(b) for b in bai_noi_bat) or \
        '<p class="muted">Chưa có bài nổi bật.</p>'

    # Tổng quan dạng bảng (bỏ các dòng đã hiển thị trên thẻ số liệu)
    bo_qua = {"Tên kênh", "Username", "Số bài phân tích", "Từ ngày", "Đến ngày"}
    dong_tq = ''.join(
        f'<tr><td>{_esc(k)}</td><td><b>{_esc(v)}</b></td></tr>'
        for k, v in kv.items() if k not in bo_qua)

    slug = data.get("slug") or KENH_MAC_DINH
    kenh_url = kv.get("Liên kết") or f"https://t.me/{username.lstrip('@')}"
    sheet_url = _sheet_url(slug)

    return f"""<!doctype html>
<html lang="vi">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Phân tích kênh Telegram @{_esc(username.lstrip('@'))}</title>
<style>{CSS}</style>
</head>
<body>
<main class="page">
{_nav(slug)}
  <header class="head">
    <h1>📡 Phân tích kênh Telegram {_esc(ten_kenh)}</h1>
    <p>{_esc(username)} · {_esc(kv.get("Số bài phân tích", "100"))} bài gần nhất ·
       từ {_esc(kv.get("Từ ngày", "—"))} đến {_esc(kv.get("Đến ngày", "—"))} ·
       tự động đọc từ Google Sheet, cập nhật lúc {_esc(data["at"])}.</p>
  </header>

  <div class="warn">
    🔴 <b>Lưu ý rủi ro nội dung:</b> kênh tuyển dụng nhân sự cho mảng vận hành
    game cá cược ở nước ngoài; bài đăng dùng nhiều tiêu chí loại trừ theo vùng miền,
    quốc tịch, dân tộc, giới tính, tuổi và trả lương bằng USDT.
    Mã địa điểm (TH, SLK, KJY, DB, PH…) <b>chưa có bảng giải mã chính thức</b> —
    chỉ suy đoán. Nội dung trong bài giữ nguyên văn tiếng Trung để đối chiếu.
  </div>

  <div class="stats">
    <div class="stat"><b>{_esc(kv.get("Số bài phân tích", "—"))}</b><span>Bài phân tích</span></div>
    <div class="stat"><b>{_esc(kv.get("Số ngày có bài", "—"))}</b><span>Ngày có bài</span></div>
    <div class="stat"><b>{_esc(kv.get("Bài / ngày có bài", "—"))}</b><span>Bài / ngày có bài</span></div>
    <div class="stat"><b>{_esc(kv.get("Lượt xem trung bình", "—"))}</b><span>Lượt xem trung bình</span></div>
    <div class="stat"><b>{_esc(kv.get("Lượt xem cao nhất", "—"))}</b><span>Lượt xem cao nhất</span></div>
    <div class="stat"><b>{_esc(kv.get("Tổng chuyển tiếp", "—"))}</b><span>Tổng chuyển tiếp</span></div>
    <div class="stat"><b>{_esc(kv.get("Độ dài trung bình (ký tự)", "—"))}</b><span>Ký tự / bài</span></div>
    <div class="stat"><b>{_esc(kv.get("Số bài nằm trong nhóm trùng", "0"))}</b><span>Bài trùng lặp</span></div>
  </div>

  <section class="card">
    <h2>📊 1. Chủ đề nội dung (một bài có thể thuộc nhiều nhóm)</h2>
    <div class="grid2">
      <div>{chu_de_bars or '<p class="muted">Chưa có dữ liệu.</p>'}</div>
      <div>{_bang(data["chu_de"])}</div>
    </div>
  </section>

  <div class="grid2">
    <section class="card">
      <h2>🗓 2. Nhịp đăng theo tháng</h2>
      {thang_bars}
    </section>
    <section class="card">
      <h2>🕒 3. Giờ đăng (GMT+8)</h2>
      {gio_bars}
      <h2 style="margin-top:14px">📅 4. Ngày trong tuần</h2>
      {thu_bars}
    </section>
  </div>

  <section class="card">
    <h2>💼 5. Vị trí tuyển dụng nhiều nhất</h2>
    <div class="grid2">
      <div>{vi_tri_bars}</div>
      <div>{_bang(vi_tri)}</div>
    </div>
  </section>

  <section class="card">
    <h2>💰 6. Điều kiện &amp; lương (gộp theo nhóm)</h2>
    {_khoi_dieu_kien(data["dieu_kien"])}
  </section>

  <div class="grid2">
    <section class="card">
      <h2>🧠 7. Cụm từ khóa tiếng Trung hàng đầu</h2>
      {_bang(tu_khoa)}
    </section>
    <section class="card">
      <h2>🏷 8. Ngôn ngữ &amp; loại nội dung</h2>
      {khoi_ngon_ngu}
      <div style="margin-top:12px">{khoi_media}</div>
      <h2 style="margin-top:14px">🔗 9. Liên kết &amp; liên hệ</h2>
      {_bang(tin_hieu, header=False)}
      <div style="margin-top:10px">{_bang(ten_mien, header=False) if ten_mien else '<p class="muted">Không có tên miền / liên kết ngoài trong 100 bài.</p>'}</div>
    </section>
  </div>

  <details class="card sec" open>
    <summary>📋 10. Tổng quan chỉ số</summary>
    <div class="cd-table-wrap"><table class="cd-table"><tbody>{dong_tq}</tbody></table></div>
  </details>

  <details class="card sec">
    <summary>📈 11. Chỉ số theo từng ngày (mới nhất trước)</summary>
    {khoi_ngay}
  </details>

  <details class="card sec" open>
    <summary>⭐ 12. Bài đăng nổi bật (lượt xem cao nhất)</summary>
    <div class="posts">{noi_bat_html}</div>
  </details>

  <details class="card sec">
    <summary>🔁 13. Bài đăng trùng lặp</summary>
    {trung_lap_html}
  </details>

  <details class="card sec" open>
    <summary>🗂 14. Toàn bộ {len(bai_dang)} bài đăng</summary>
    <div class="tools">
      <input id="ptk-q" placeholder="🔎 Tìm theo nội dung hoặc mã tin…">
      <p class="muted">Hiển thị <b id="ptk-count">{len(bai_dang)}</b> / {len(bai_dang)} bài.</p>
    </div>
    <div class="posts" id="ptk-posts">{bai_html}</div>
  </details>

  <div class="pagebar">
    <a class="btn" href="{_esc(kenh_url)}" target="_blank" rel="noopener">📡 Mở kênh trên Telegram</a>
    <a class="btn" href="{_esc(sheet_url)}" target="_blank" rel="noopener">📊 Mở báo cáo Google Sheet</a>
  </div>

  <p class="foot">
    Nguồn động: Google Sheet <i>Bao_Cao_Phan_Tich_Kenh_Telegram</i> ·
    🔒 Liên kết riêng tư — vui lòng không chia sẻ công khai.
  </p>
</main>
{JS}
</body>
</html>"""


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


def _json_api(data: dict) -> dict:
    return {
        "kenh": data.get("slug"),
        "generated_at": data["at"],
        "tong_quan": data["tong_quan"],
        "theo_thang": data["theo_thang"],
        "chu_de": data["chu_de"][1:],
        "vi_tri": data["vi_tri"][1:26],
        "bai_noi_bat": data["bai_noi_bat"],
        "so_bai": len(data["bai_dang"]),
    }


def xu_ly(handler, parsed) -> bool:
    """Gắn vào web_bao_cao.xu_ly. Trả True nếu đã xử lý đường dẫn."""
    path = (parsed.path or "/").rstrip("/") or "/"
    la_api = path in ("/api/phan-tich-kenh",) or path.startswith("/api/phan-tich-kenh/")
    la_trang = path in ALIAS_TRANG or path.startswith("/phan-tich-kenh/")
    if not (la_trang or la_api):
        return False

    if la_api:
        slug_txt = path[len("/api/phan-tich-kenh"):].strip("/")
    else:
        slug_txt = ALIAS_TRANG.get(path) or path[len("/phan-tich-kenh/"):].strip("/")
    slug = _slug_trong(slug_txt) if slug_txt not in ALIAS_TRANG.values() else slug_txt
    if not slug:
        # Đường dẫn lạ: về kênh mặc định để người dùng không gặp trang trắng.
        slug = KENH_MAC_DINH

    try:
        data = doc_du_lieu(slug=slug)
        if la_api:
            return _gui(handler, 200, json.dumps(_json_api(data), ensure_ascii=False),
                        "application/json; charset=utf-8")
        return _gui(handler, 200, _trang(data), "text/html; charset=utf-8")
    except Exception as exc:  # noqa: BLE001
        traceback.print_exc()
        body = (
            '<!doctype html><html lang="vi"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>Chưa đọc được dữ liệu</title>'
            f'<style>{CSS}</style></head><body><main class="page">'
            '<header class="head"><h1>🟡 Chưa đọc được dữ liệu phân tích kênh</h1>'
            f'<p>{_esc(str(exc))}</p></header>'
            '<section class="card"><a class="btn" href="/phan-tich-kenh">↻ Thử lại</a>'
            ' <a class="btn" href="/">🏠 Trang chủ</a></section></main></body></html>')
        # Hạ về HTTP 200 để không bị cắt nội dung lỗi; trang vẫn báo rõ cho người dùng.
        return _gui(handler, 200, body, "text/html; charset=utf-8")
