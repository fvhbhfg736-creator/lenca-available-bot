"""Trang báo cáo tin nhắn Telegram 24 giờ trên web lenca.

ĐƯỜNG DẪN:
    /tin-nhan-telegram        -> trang báo cáo tin nhắn 24 giờ
    /api/tin-nhan-telegram    -> JSON tổng quan

NGUỒN DỮ LIỆU:
    du_lieu_tin_nhan_telegram.json (do tao_du_lieu_tin_nhan_telegram.py sinh từ
    kết quả kiem_tra_tin_nhan_24h.py).
    Báo cáo Google Sheet tương ứng: Tin nhắn Telegram 24h.
"""

from __future__ import annotations

import html
import json
import os
import time
import traceback
from datetime import datetime, timedelta, timezone

ICT = timezone(timedelta(hours=7))
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
JSON_FILE = os.path.join(BASE_DIR, "du_lieu_tin_nhan_telegram.json")

ALIAS_TRANG = {
    "/tin-nhan-telegram": "/tin-nhan-telegram",
    "/tin-nhan": "/tin-nhan-telegram",
    "/tin-nhan-24h": "/tin-nhan-telegram",
    "/tin-nhan-dien-thoai": "/tin-nhan-telegram",
}

_CACHE = {"at": 0.0, "mtime": 0.0, "data": None}

SEV_CLASS = {"🔴": "sev-0", "🟠": "sev-1", "🟡": "sev-2",
             "🟢": "sev-3", "🔵": "sev-4"}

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
.top{display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap;align-items:center;margin-bottom:10px}
.langs{display:flex;gap:6px;flex-wrap:wrap}
.langs a{border:1px solid var(--line);background:#fff;color:var(--primary);
  padding:7px 11px;border-radius:999px;font-size:13px;font-weight:600}
.langs a.active{background:var(--primary);color:#fff;border-color:var(--primary)}
.langs a:hover{border-color:var(--primary2);text-decoration:none}
.head{background:linear-gradient(135deg,#a80810,#c20811);color:#fff;
  border-radius:16px;padding:20px 22px;margin-bottom:14px;
  box-shadow:0 8px 24px rgba(168,8,16,.20)}
.head h1{margin:0 0 6px;font-size:26px}
.head p{margin:2px 0;opacity:.95;font-size:14px}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:10px;margin:12px 0}
.stat{background:#fff;border:1px solid var(--line);border-radius:12px;padding:12px 14px}
.stat b{display:block;font-size:21px;color:var(--primary)}
.stat span{font-size:12px;color:var(--muted)}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;
  padding:16px 18px;margin-bottom:14px;box-shadow:0 2px 10px rgba(0,0,0,.03)}
.card h2{font-size:18px;margin:0 0 10px;color:#7a060c}
.muted{color:var(--muted);font-size:13px}
.note{background:var(--mid);border:1px solid #f0e2a8;border-left:5px solid #c79a00;
  border-radius:12px;padding:10px 14px;margin:10px 0;font-size:13px;color:var(--midtext)}
.warn{background:var(--bad);border:1px solid #f5c7c7;border-left:5px solid var(--primary2);
  border-radius:12px;padding:10px 14px;margin:10px 0;font-size:13px;color:var(--badtext);font-weight:600}
.cd-table-wrap{overflow-x:auto;border:1px solid var(--line);border-radius:10px}
.cd-table{width:100%;border-collapse:collapse;font-size:13px}
.cd-table th{background:#faf2f2;color:#7a060c;text-align:left;padding:8px 10px;
  border-bottom:1px solid var(--line);white-space:nowrap}
.cd-table td{padding:8px 10px;border-bottom:1px solid #f0f0f0;vertical-align:top}
.cd-table tr:last-child td{border-bottom:0}
.cd-table td.num,.cd-table th.num{text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}
.chip{display:inline-block;border:1px solid var(--line);border-radius:999px;
  padding:2px 8px;font-size:11px;background:#fafafa;color:#424242;margin-right:4px;white-space:nowrap}
.chip.sev-0{background:var(--bad);color:var(--badtext);border-color:#f5c7c7}
.chip.sev-1{background:#fff0e2;color:#a84a00;border-color:#f3cfa8}
.chip.sev-2{background:var(--mid);color:var(--midtext);border-color:#f0e2a8}
.chip.sev-3{background:var(--ok);color:var(--oktext);border-color:#cfe8b8}
.chip.sev-4{background:var(--info);color:var(--infotext);border-color:#dbe6ff}
.bar-row{display:grid;grid-template-columns:110px 1fr 46px;gap:8px;align-items:center;
  font-size:12px;margin:4px 0}
.bar-lbl{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;font-weight:600}
.bar-track{background:#f0eeee;border-radius:999px;height:11px;overflow:hidden}
.bar-fill{display:block;height:100%;background:linear-gradient(90deg,#c20811,#e04b52);border-radius:999px}
.bar-val{text-align:right;font-weight:700;color:var(--primary)}
.tools{display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin-bottom:10px}
.tools input,.tools select{border:1px solid var(--line);border-radius:999px;
  padding:9px 14px;font-size:14px;font-family:inherit;background:#fff}
.tools input{flex:1;min-width:220px;max-width:440px}
.msg{white-space:pre-wrap;word-break:break-word;overflow-wrap:anywhere}
.pagebar{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:8px 0 12px;font-size:13px}
.btn{border:1px solid var(--line);background:#fff;color:var(--primary);border-radius:999px;
  padding:6px 12px;font-size:13px;font-weight:600}
.btn:hover{text-decoration:none;border-color:var(--primary2)}
.foot{color:var(--muted);font-size:12px;text-align:center;margin:18px 0 8px}
@media(max-width:640px){
  .page{padding:12px}.head h1{font-size:20px}
  .bar-row{grid-template-columns:84px 1fr 38px;font-size:11px}
}
"""

JS = """
<script>
(function(){
  var q = document.getElementById('tn-q');
  var acc = document.getElementById('tn-acc');
  var list = document.getElementById('tn-list');
  var count = document.getElementById('tn-count');
  if(!q || !list) return;
  function apply(){
    var kw = (q.value || '').trim().toLowerCase();
    var a = acc ? acc.value : '';
    var rows = list.querySelectorAll('tr[data-search]');
    var n = 0;
    for(var i = 0; i < rows.length; i++){
      var hay = rows[i].getAttribute('data-search') || '';
      var okKw = !kw || hay.indexOf(kw) >= 0;
      var okAcc = !a || rows[i].getAttribute('data-acc') === a;
      var ok = okKw && okAcc;
      rows[i].style.display = ok ? '' : 'none';
      if(ok) n++;
    }
    if(count) count.textContent = n;
  }
  q.addEventListener('input', apply);
  if(acc) acc.addEventListener('change', apply);
})();
</script>
"""


# ----------------------------- Tiện ích -----------------------------
def _esc(val) -> str:
    return html.escape("" if val is None else str(val), quote=True)


def _so(x) -> str:
    try:
        return f"{int(x or 0):,}".replace(",", ".")
    except (TypeError, ValueError):
        return "0"


def _tai_du_lieu() -> dict:
    now = time.time()
    try:
        mtime = os.path.getmtime(JSON_FILE)
    except OSError:
        mtime = 0.0
    if (_CACHE["data"] is not None and _CACHE["mtime"] == mtime
            and now - _CACHE["at"] < 300):
        return _CACHE["data"]
    with open(JSON_FILE, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    _CACHE["data"] = data
    _CACHE["at"] = now
    _CACHE["mtime"] = mtime
    return data


def _nav() -> str:
    return '''  <div class="top">
    <div class="langs">
      <a href="/">🏠 Trang chủ</a>
      <a href="/available">🟢 Available</a>
      <a href="/trang-chu-anh">📸 Có ảnh</a>
      <a href="/bao-cao">🔎 Tra cứu mã</a>
      <a href="/cham-diem-quy-trinh">📊 Chấm điểm quy trình</a>
      <a href="/phan-tich-kenh">📡 Phân tích kênh Telegram</a>
      <a href="/meta-thanh-toan">💳 Thanh toán Meta</a>
      <a href="/meta-video">📹 Meta video</a>
      <a href="/meta-bai-viet">📝 Meta bài viết</a>
      <a href="/meta-trang">📈 Meta trang</a>
      <a href="/meta-quang-cao">📣 Meta quảng cáo</a>
      <a class="active" href="/tin-nhan-telegram">💬 Tin nhắn Telegram</a>
    </div>
    <div class="langs">
      <a href="/tin-nhan-telegram">↻ Làm mới</a>
    </div>
  </div>'''


def _tuoi_gio(data: dict) -> float:
    try:
        moc = datetime.strptime(
            str(data.get("tao_luc") or ""),
            "%d/%m/%Y %H:%M:%S").replace(tzinfo=ICT)
        return (datetime.now(ICT) - moc).total_seconds() / 3600.0
    except Exception:
        return 0.0


def _link(url: str, nhan: str = "Mở") -> str:
    if not url:
        return "—"
    return (f'<a href="{_esc(url)}" target="_blank" rel="noopener noreferrer">'
            f'{_esc(nhan)}</a>')


def _bang_tong_quan(data: dict) -> str:
    tq = data.get("tong_quan", {})
    dong = []
    for i, a in enumerate(tq.get("theo_tai_khoan", []), start=1):
        dong.append(
            "<tr>"
            f"<td class=\"num\">{i}</td>"
            f"<td><b>{_esc(a.get('username'))}</b></td>"
            f"<td class=\"num\">{_so(a.get('tin_rieng'))}</td>"
            f"<td class=\"num\">{_so(a.get('tin_nhom'))}</td>"
            f"<td class=\"num\">{_so(a.get('bai_kenh'))}</td>"
            f"<td class=\"num\">{_so(a.get('so_nguoi_nhan'))}</td>"
            f"<td class=\"num\">{_so(a.get('loi'))}</td>"
            "</tr>")
    return (
        '<div class="cd-table-wrap"><table class="cd-table">'
        "<thead><tr><th class=\"num\">STT</th><th>Tài khoản nhận</th>"
        "<th class=\"num\">Tin riêng</th><th class=\"num\">Tin nhóm</th>"
        "<th class=\"num\">Bài kênh</th><th class=\"num\">Người nhắn</th>"
        "<th class=\"num\">Lỗi</th></tr></thead>"
        f"<tbody>{''.join(dong)}</tbody></table></div>")


def _bang_nguoi_gui(data: dict) -> str:
    dong = []
    for i, x in enumerate(data.get("nguoi_gui", []), start=1):
        muc = x.get("muc_do", "🔵")
        cls = SEV_CLASS.get(muc, "sev-4")
        uname = f"@{x.get('username')}" if x.get("username") else "—"
        thoigian = ""
        if x.get("tu") and x.get("den"):
            t1 = x["tu"][6:16] if len(x["tu"]) >= 16 else x["tu"]
            t2 = x["den"][6:16] if len(x["den"]) >= 16 else x["den"]
            thoigian = f"{t1} – {t2}"
        dong.append(
            "<tr>"
            f"<td class=\"num\">{i}</td>"
            f"<td><span class=\"chip {cls}\">{_esc(muc)} {_esc(x.get('nhom_muc_do'))}</span></td>"
            f"<td>{_esc(x.get('tai_khoan'))}</td>"
            f"<td><b>{_esc(x.get('nguoi_gui'))}</b></td>"
            f"<td>{_esc(uname)}</td>"
            f"<td class=\"num\">{_so(x.get('so_tin'))}</td>"
            f"<td>{_esc(thoigian)}</td>"
            f"<td>{_esc(x.get('noi_dung_chinh'))}</td>"
            f"<td>{_link(x.get('link'))}</td>"
            "</tr>")
    return (
        '<div class="cd-table-wrap"><table class="cd-table">'
        "<thead><tr><th class=\"num\">STT</th><th>Mức độ</th>"
        "<th>Tài khoản nhận</th><th>Người gửi</th><th>Username</th>"
        "<th class=\"num\">Số tin</th><th>Thời gian (UTC+7)</th>"
        "<th>Nội dung chính</th><th>Link</th></tr></thead>"
        f"<tbody>{''.join(dong)}</tbody></table></div>")


def _bang_dang_chu_y(data: dict) -> str:
    dong = []
    for i, x in enumerate(data.get("tin_dang_chu_y", []), start=1):
        muc = x.get("muc_do", "🔵")
        cls = SEV_CLASS.get(muc, "sev-4")
        dong.append(
            "<tr>"
            f"<td class=\"num\">{i}</td>"
            f"<td><span class=\"chip {cls}\">{_esc(muc)}</span></td>"
            f"<td>{_esc(x.get('thoi_gian'))}</td>"
            f"<td>{_esc(x.get('tai_khoan'))}</td>"
            f"<td><b>{_esc(x.get('nguoi_gui'))}</b></td>"
            f"<td>{_esc(x.get('noi_dung'))}</td>"
            f"<td>{_link(x.get('link'))}</td>"
            "</tr>")
    return (
        '<div class="cd-table-wrap"><table class="cd-table">'
        "<thead><tr><th class=\"num\">STT</th><th>Mức độ</th><th>Thời gian</th>"
        "<th>Tài khoản nhận</th><th>Người gửi</th><th>Nội dung cần chú ý</th>"
        "<th>Link</th></tr></thead>"
        f"<tbody>{''.join(dong)}</tbody></table></div>")


def _bars_gio(data: dict) -> str:
    rows = data.get("theo_gio", [])
    lon = max([int(r.get("so_tin") or 0) for r in rows] or [0])
    h = []
    for r in rows:
        n = int(r.get("so_tin") or 0)
        rong = round(n * 100 / lon) if lon else 0
        h.append(
            '<div class="bar-row">'
            f'<div class="bar-lbl">{_esc(r.get("nhan"))}</div>'
            f'<div class="bar-track"><span class="bar-fill" style="width:{rong}%"></span></div>'
            f'<div class="bar-val">{_so(n)}</div>'
            '</div>')
    return "".join(h)


def _bang_tin_nhan(data: dict) -> str:
    ds = data.get("tin_nhan", [])
    accs = [a.get("username") for a in
            data.get("tong_quan", {}).get("theo_tai_khoan", [])]
    opts = ['<option value="">Tất cả tài khoản</option>']
    for a in accs:
        if a:
            opts.append(f'<option value="@{_esc(a)}">@{_esc(a)}</option>')

    dong = []
    for i, m in enumerate(ds, start=1):
        uname = f"@{m.get('username')}" if m.get("username") else "—"
        noi_dung = m.get("noi_dung") or ""
        if not noi_dung and m.get("media"):
            noi_dung = f"[{m.get('media')}]"
        hay = " ".join([
            str(m.get("thoi_gian") or ""),
            str(m.get("nguoi_gui") or ""),
            str(uname),
            str(noi_dung),
            str(m.get("tai_khoan") or ""),
        ]).lower()
        dong.append(
            f'<tr data-acc="{_esc(m.get("tai_khoan"))}" data-search="{_esc(hay)}">'
            f"<td class=\"num\">{i}</td>"
            f"<td style=\"white-space:nowrap\">{_esc(m.get('thoi_gian'))}</td>"
            f"<td style=\"white-space:nowrap\">{_esc(m.get('tai_khoan'))}</td>"
            f"<td><b>{_esc(m.get('nguoi_gui'))}</b><br>"
            f"<span class=\"muted\">{_esc(uname)}</span></td>"
            f"<td class=\"msg\">{_esc(noi_dung)}</td>"
            f"<td>{_link(m.get('link'))}</td>"
            "</tr>")
    return (
        f'<div class="tools">'
        f'<input id="tn-q" placeholder="🔎 Tìm theo tên, username, nội dung…">'
        f'<select id="tn-acc">{"".join(opts)}</select>'
        f'<span class="muted">Hiển thị <b id="tn-count">{len(ds)}</b> / {len(ds)} tin</span>'
        f'</div>'
        '<div class="cd-table-wrap"><table class="cd-table">'
        "<thead><tr><th class=\"num\">STT</th><th>Thời gian</th>"
        "<th>Tài khoản nhận</th><th>Người gửi</th><th>Nội dung</th>"
        "<th>Link</th></tr></thead>"
        f'<tbody id="tn-list">{"".join(dong)}</tbody></table></div>')


def _trang(data: dict) -> str:
    tq = data.get("tong_quan", {})
    nguon = data.get("nguon", {})
    nguoi = data.get("nguoi_gui", [])

    so_do = sum(1 for x in nguoi if x.get("muc_do") == "🔴")
    so_cam = sum(1 for x in nguoi if x.get("muc_do") == "🟠")
    so_vang = sum(1 for x in nguoi if x.get("muc_do") == "🟡")

    stats = f'''
  <div class="stats">
    <div class="stat"><b>{_so(tq.get("so_tin_rieng"))}</b>
      <span>💬 Tin nhắn riêng nhận</span></div>
    <div class="stat"><b>{_so(tq.get("so_nguoi_nhan"))}</b>
      <span>👥 Người nhắn</span></div>
    <div class="stat"><b>{_so(tq.get("so_tin_nhom"))}</b>
      <span>👥 Tin trong nhóm</span></div>
    <div class="stat"><b>{_so(tq.get("so_bai_kenh"))}</b>
      <span>📡 Bài đăng kênh</span></div>
    <div class="stat"><b>🔴 {so_do} · 🟠 {so_cam} · 🟡 {so_vang}</b>
      <span>🚦 Cần phản hồi / điều phối / lưu ý</span></div>
  </div>'''

    sheet_url = nguon.get("sheet_url", "")
    tuoi = _tuoi_gio(data)
    canh_bao = ""
    if tuoi > 36:
        canh_bao = (
            f'<div class="warn">🔴 Dữ liệu đã quá {int(tuoi)} giờ chưa cập nhật - '
            'kiểm tra lại lịch chạy tự động trên máy tính.</div>')
    return f'''<!doctype html>
<html lang="vi">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Tin nhắn Telegram {data.get("so_gio", 24)} giờ — Báo cáo</title>
<style>{CSS}</style>
</head>
<body>
<main class="page">
{_nav()}
  <header class="head">
    <h1>💬 Tin nhắn Telegram {_esc(data.get("so_gio", 24))} giờ qua</h1>
    <p>🟤 Khung thời gian: {_esc(data.get("tu_luc"))} → {_esc(data.get("den_luc"))} (giờ Việt Nam UTC+7)</p>
    <p>🟢 Cập nhật lúc: {_esc(data.get("tao_luc"))} · Hai tài khoản: @xiuche_gaigoi2025 và @manila_xiuche2026</p>
  </header>

  {stats}
  {canh_bao}

  <div class="note">
    🟡 Chỉ tính <b>tin nhắn riêng nhận vào</b>; tin nhóm và bài kênh được đếm riêng.
    Nội dung nhạy cảm được giữ nguyên trong bảng chi tiết — cân nhắc khi chia sẻ.
  </div>

  <div class="pagebar">
    {f'<a class="btn" href="{_esc(sheet_url)}" target="_blank" rel="noopener">📊 Mở báo cáo Google Sheet</a>' if sheet_url else ''}
    <a class="btn" href="/api/tin-nhan-telegram" target="_blank" rel="noopener">🔗 API JSON</a>
    <a class="btn" href="/">🏠 Trang chủ</a>
  </div>

  <section class="card">
    <h2>📊 Tổng quan theo tài khoản</h2>
    {_bang_tong_quan(data)}
  </section>

  <section class="card">
    <h2>🟠 Tin nhắn riêng theo người gửi</h2>
    <p class="muted">Sắp xếp từ mức cần xử lý gấp đến thông tin thông thường.</p>
    {_bang_nguoi_gui(data)}
  </section>

  <section class="card">
    <h2>🔴 Tin nhắn đáng chú ý cần xem ngay</h2>
    {_bang_dang_chu_y(data)}
  </section>

  <section class="card">
    <h2>📈 Phân bố tin nhắn riêng theo giờ</h2>
    {_bars_gio(data)}
  </section>

  <section class="card">
    <h2>🗂 Toàn bộ tin nhắn riêng ({_so(tq.get("so_tin_rieng"))} tin)</h2>
    {_bang_tin_nhan(data)}
  </section>

  <p class="foot">
    Nguồn: <i>{_esc(nguon.get("json"))}</i> · {_esc(nguon.get("ghi_chu"))}<br>
    🔒 Liên kết riêng tư, vui lòng không chia sẻ công khai.
  </p>
</main>
{JS}
</body>
</html>'''


# ----------------------------- HTTP -----------------------------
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
        "tao_luc": data.get("tao_luc"),
        "tu_luc": data.get("tu_luc"),
        "den_luc": data.get("den_luc"),
        "so_gio": data.get("so_gio"),
        "tong_quan": data.get("tong_quan", {}),
        "nguoi_gui": data.get("nguoi_gui", []),
        "tin_dang_chu_y": data.get("tin_dang_chu_y", []),
        "theo_gio": data.get("theo_gio", []),
        "so_tin_nhan": len(data.get("tin_nhan", [])),
    }


def xu_ly(handler, parsed) -> bool:
    """Gắn vào web_bao_cao.xu_ly. Trả True nếu đã xử lý đường dẫn."""
    path = (parsed.path or "/").rstrip("/") or "/"
    la_api = (path == "/api/tin-nhan-telegram"
              or path.startswith("/api/tin-nhan-telegram/"))
    la_trang = (path in ALIAS_TRANG
                or path.startswith("/tin-nhan-telegram/"))
    if not (la_trang or la_api):
        return False

    try:
        data = _tai_du_lieu()
        if la_api:
            return _gui(handler, 200,
                        json.dumps(_json_api(data), ensure_ascii=False),
                        "application/json; charset=utf-8")
        return _gui(handler, 200, _trang(data), "text/html; charset=utf-8")
    except Exception as exc:  # noqa: BLE001
        traceback.print_exc()
        body = (
            '<!doctype html><html lang="vi"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>Chưa đọc được dữ liệu</title>'
            f'<style>{CSS}</style></head><body><main class="page">'
            '<header class="head"><h1>🟡 Chưa đọc được dữ liệu tin nhắn Telegram</h1>'
            f'<p>{_esc(str(exc))}</p></header>'
            '<section class="card"><a class="btn" href="/tin-nhan-telegram">↻ Thử lại</a>'
            ' <a class="btn" href="/">🏠 Trang chủ</a></section></main></body></html>')
        return _gui(handler, 200, body, "text/html; charset=utf-8")


if __name__ == "__main__":
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from urllib.parse import urlparse
    import argparse

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            parsed = urlparse(self.path or "/")
            if not xu_ly(self, parsed):
                self.send_error(404)

        do_HEAD = do_GET

        def log_message(self, fmt, *args):
            pass

    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8099)
    args = ap.parse_args()
    print(f"🟢 Mở http://127.0.0.1:{args.port}/tin-nhan-telegram")
    ThreadingHTTPServer(("127.0.0.1", args.port), Handler).serve_forever()
