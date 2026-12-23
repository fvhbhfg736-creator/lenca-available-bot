"""Trang báo cáo 100 nhóm công cụ trên web lenca.

ĐƯỜNG DẪN:
    /100-nhom-cong-cu        -> trang 100 nhóm công cụ (5 tab lớn, bảng màu, MVP)
    /api/100-nhom-cong-cu    -> JSON dữ liệu đã tính sẵn

NGUỒN DỮ LIỆU:
    du_lieu_100_nhom_cong_cu.json (do tao_du_lieu_100_nhom_cong_cu.py đọc từ
    Google Sheet Bao_Cao_100_Nhom_Cong_Cu).
"""

from __future__ import annotations

import html
import json
import os
import re
import time
import traceback

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
JSON_FILE = os.path.join(BASE_DIR, "du_lieu_100_nhom_cong_cu.json")

ALIAS_TRANG = {
    "/100-nhom-cong-cu": "/100-nhom-cong-cu",
    "/nhom-cong-cu": "/100-nhom-cong-cu",
    "/cong-cu": "/100-nhom-cong-cu",
    "/100-cong-cu": "/100-nhom-cong-cu",
}

_CACHE = {"at": 0.0, "data": None}

MUC_DO_CLASS = {
    "🟢 Đã dùng": "md-ok",
    "🟡 Cần kiểm tra": "md-mid",
    "🟣 Gợi ý": "md-plan",
    "🔵 Thông tin": "md-info",
    "🟠 Cần làm": "md-do",
    "🔴 Cảnh báo": "md-bad",
    "🟤 Dữ liệu": "md-data",
}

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
.page{max-width:1220px;margin:0 auto;padding:18px}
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
.card h3{font-size:15px;margin:0 0 8px;color:#7a060c}
.muted{color:var(--muted);font-size:13px}
.note{background:var(--mid);border:1px solid #f0e2a8;border-left:5px solid #c79a00;
  border-radius:12px;padding:10px 14px;margin:10px 0;font-size:13px;color:var(--midtext)}
.cd-table-wrap{overflow-x:auto;border:1px solid var(--line);border-radius:10px}
.cd-table{width:100%;border-collapse:collapse;font-size:13px}
.cd-table th{background:#faf2f2;color:#7a060c;text-align:left;padding:8px 10px;
  border-bottom:1px solid var(--line);white-space:nowrap}
.cd-table td{padding:8px 10px;border-bottom:1px solid #f0f0f0;vertical-align:top}
.cd-table tr:last-child td{border-bottom:0}
.cd-table td.num,.cd-table th.num{text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}
.chip{display:inline-block;border:1px solid var(--line);border-radius:999px;
  padding:2px 8px;font-size:11px;background:#fafafa;color:#424242;margin-right:4px;white-space:nowrap}
.chip.md-ok{background:var(--ok);color:var(--oktext);border-color:#cfe8b8}
.chip.md-mid{background:var(--mid);color:var(--midtext);border-color:#f0e2a8}
.chip.md-plan{background:#f3e8ff;color:#6b21a8;border-color:#dcc4f5}
.chip.md-info{background:var(--info);color:var(--infotext);border-color:#dbe6ff}
.chip.md-do{background:#fff0e2;color:#a84a00;border-color:#f3cfa8}
.chip.md-bad{background:var(--bad);color:var(--badtext);border-color:#f5c7c7}
.chip.md-data{background:#f5ece3;color:#7a4a1e;border-color:#e3cfba}
code{background:#f5f1f1;border:1px solid #e9dede;border-radius:4px;
  padding:0 4px;font-size:12px;color:#7a060c}
.tools{display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin-bottom:10px}
.tools input,.tools select{border:1px solid var(--line);border-radius:999px;
  padding:9px 14px;font-size:14px;font-family:inherit;background:#fff}
.tools input{flex:1;min-width:220px;max-width:460px}
.kv{display:grid;grid-template-columns:220px 1fr;gap:6px 14px;font-size:14px}
.kv b{color:#7a060c;font-weight:600}
.pagebar{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:8px 0 12px;font-size:13px}
.btn{border:1px solid var(--line);background:#fff;color:var(--primary);border-radius:999px;
  padding:6px 12px;font-size:13px;font-weight:600}
.btn:hover{text-decoration:none;border-color:var(--primary2)}
.muc-luc{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:10px}
.muc-luc a{border:1px solid var(--line);background:#fff;color:var(--primary);
  padding:5px 11px;border-radius:999px;font-size:12px;font-weight:600}
.muc-luc a:hover{border-color:var(--primary2);text-decoration:none}
.foot{color:var(--muted);font-size:12px;text-align:center;margin:18px 0 8px}
@media(max-width:640px){
  .page{padding:12px}.head h1{font-size:20px}
  .kv{grid-template-columns:1fr;gap:2px}
}
"""

JS = """
<script>
(function(){
  var q = document.getElementById('nc-q');
  var md = document.getElementById('nc-md');
  var count = document.getElementById('nc-count');
  if(!q) return;
  function apply(){
    var kw = (q.value || '').trim().toLowerCase();
    var m = md ? md.value : '';
    var trs = document.querySelectorAll('tr[data-search]');
    var n = 0;
    for(var i = 0; i < trs.length; i++){
      var hay = trs[i].getAttribute('data-search') || '';
      var muc = trs[i].getAttribute('data-muc-do') || '';
      var ok = (!kw || hay.indexOf(kw) >= 0) && (!m || muc === m);
      trs[i].style.display = ok ? '' : 'none';
      if(ok) n++;
    }
    if(count) count.textContent = n;
  }
  q.addEventListener('input', apply);
  if(md) md.addEventListener('change', apply);
  apply();
})();
</script>
"""


def _esc(val) -> str:
    return html.escape("" if val is None else str(val), quote=True)


def _md(val: str) -> str:
    """Đổi `mã` thành thẻ code sau khi đã escape."""
    s = _esc(val)
    return re.sub(r"`([^`]+)`", r"<code>\1</code>", s)


def _tai_du_lieu() -> dict:
    now = time.time()
    try:
        mtime = os.path.getmtime(JSON_FILE)
    except OSError:
        mtime = 0.0
    if (_CACHE["data"] is not None and _CACHE["at"] >= mtime
            and now - _CACHE["at"] < 300):
        return _CACHE["data"]
    with open(JSON_FILE, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    _CACHE["data"] = data
    _CACHE["at"] = now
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
      <a href="/tin-nhan-telegram">💬 Tin nhắn Telegram</a>
      <a class="active" href="/100-nhom-cong-cu">🧰 100 nhóm công cụ</a>
    </div>
    <div class="langs">
      <a href="/100-nhom-cong-cu">↻ Làm mới</a>
    </div>
  </div>'''


def _bang(cot: list, dong: list[list], canh_phai: set[int] | None = None) -> str:
    canh_phai = canh_phai or set()
    h = ['<div class="cd-table-wrap"><table class="cd-table"><thead><tr>']
    for i, ten in enumerate(cot):
        cls = ' class="num"' if i in canh_phai else ""
        h.append(f"<th{cls}>{_esc(ten)}</th>")
    h.append("</tr></thead><tbody>")
    for r in dong:
        h.append("<tr>")
        for i, val in enumerate(r):
            cls = ' class="num"' if i in canh_phai else ""
            h.append(f"<td{cls}>{_md(val)}</td>")
        h.append("</tr>")
    h.append("</tbody></table></div>")
    return "".join(h)


def _bang_nhom(tab: dict) -> str:
    cot = tab.get("cot") or ["STT", "Mức độ", "Nhóm công cụ", "Việc làm được",
                             "Ví dụ thực tế trong dự án", "Ghi chú"]
    h = ['<div class="cd-table-wrap"><table class="cd-table"><thead><tr>']
    for i, ten in enumerate(cot):
        cls = ' class="num"' if i == 0 else ""
        h.append(f"<th{cls}>{_esc(ten)}</th>")
    h.append('</tr></thead><tbody>')
    for row in tab.get("dong") or []:
        row = list(row) + [""] * (6 - len(row))
        muc_do = row[1]
        cls_md = MUC_DO_CLASS.get(muc_do, "")
        hay = " ".join(row).lower()
        h.append(
            f'<tr data-muc-do="{_esc(muc_do)}" data-search="{_esc(hay)}">'
            f'<td class="num">{_esc(row[0])}</td>'
            f'<td><span class="chip {cls_md}">{_esc(muc_do)}</span></td>'
            f'<td><b>{_md(row[2])}</b></td>'
            f'<td>{_md(row[3])}</td>'
            f'<td>{_md(row[4])}</td>'
            f'<td>{_md(row[5])}</td>'
            '</tr>')
    h.append('</tbody></table></div>')
    return "".join(h)


def _trang(data: dict) -> str:
    nguon = data.get("nguon", {})
    theo_md = data.get("theo_muc_do", [])
    tabs = data.get("tabs", [])
    tong = data.get("tong_so_nhom", 0)

    tab_tong_quan = next((t for t in tabs if t.get("kieu") == "khoa_gia_tri"), {})
    tab_nhom = [t for t in tabs if t.get("kieu") == "nhom"]
    tab_mau = next((t for t in tabs if t.get("ten") == "Bang_Mau_7_Mau"), None)
    tab_mvp = next((t for t in tabs if t.get("ten") == "MVP_5_Dung_Cu"), None)
    tab_vidu = next((t for t in tabs if t.get("ten") == "Vi_Du_Doi_Thuong"), None)
    tab_hoi = next((t for t in tabs if t.get("ten") == "5_Cau_Hoi_Goi_Y"), None)

    the_md = "".join(
        f'<div class="stat"><b>{_esc(x.get("muc_do"))}</b>'
        f'<span>{_esc(x.get("so_nhom"))} nhóm công cụ</span></div>'
        for x in theo_md)
    stats = (
        '<div class="stats">'
        f'<div class="stat"><b>{_esc(tong)}</b>'
        '<span>🧰 Tổng số nhóm công cụ</span></div>'
        f'{the_md}'
        '</div>')

    kv_html = "".join(
        f'<b>{_esc(k)}</b><span>{_md(v)}</span>'
        for k, v in (tab_tong_quan.get("thong_tin") or []))
    if not kv_html:
        kv_html = '<span class="muted">Chưa có thông tin tổng quan.</span>'

    tuy_chon_md = "".join(
        f'<option value="{_esc(x.get("muc_do"))}">{_esc(x.get("muc_do"))}'
        f' ({_esc(x.get("so_nhom"))})</option>'
        for x in theo_md)
    tools = (
        '<div class="tools">'
        '<input id="nc-q" placeholder="🔎 Tìm nhóm công cụ, việc làm được, ví dụ, ghi chú…">'
        '<select id="nc-md"><option value="">Tất cả mức độ</option>'
        f'{tuy_chon_md}</select>'
        f'<span class="muted">Hiển thị <b id="nc-count">{tong}</b> / {tong} nhóm</span>'
        '</div>')

    muc_luc = "".join(
        f'<a href="#{_esc(t.get("ten"))}">{_esc(t.get("tieu_de") or t.get("ten"))}</a>'
        for t in tab_nhom)
    muc_luc += '<a href="#mau">🎨 Bảng màu 7 màu</a><a href="#mvp">⚡ MVP 5 dụng cụ</a>'

    khoi_nhom = []
    for t in tab_nhom:
        ten_tab = _esc(t.get("ten"))
        tieu_de = _esc(t.get("tieu_de") or t.get("ten"))
        ghi_chu = (f'<p class="muted">{_esc(t.get("ghi_chu"))}</p>'
                   if t.get("ghi_chu") else "")
        khoi_nhom.append(
            f'  <section class="card" id="{ten_tab}">'
            f'<h2>{tieu_de}</h2>{_bang_nhom(t)}{ghi_chu}</section>')
    khoi_nhom_html = "\n".join(khoi_nhom)

    phu = []
    if tab_mau:
        phu.append(
            '  <section class="card" id="mau">'
            '<h2>🎨 Bảng màu 7 màu trạng thái</h2>'
            f'{_bang(tab_mau.get("cot") or [], tab_mau.get("dong") or [], {0})}'
            '</section>')
    if tab_mvp:
        phu.append(
            '  <section class="card" id="mvp">'
            '<h2>⚡ 5 dụng cụ nên dùng ngay (Lean MVP)</h2>'
            f'{_bang(tab_mvp.get("cot") or [], tab_mvp.get("dong") or [], {0})}'
            '</section>')
    if tab_vidu:
        phu.append(
            '  <section class="card" id="vidu">'
            '<h2>🧸 Ví dụ đời thường</h2>'
            f'{_bang(tab_vidu.get("cot") or [], tab_vidu.get("dong") or [], {0})}'
            '</section>')
    if tab_hoi:
        phu.append(
            '  <section class="card" id="hoi">'
            '<h2>🟣 5 câu hỏi gợi ý tiếp theo (Kaizen + Lean MVP)</h2>'
            f'{_bang(tab_hoi.get("cot") or [], tab_hoi.get("dong") or [], {0})}'
            '</section>')
    phu_html = "\n".join(phu)

    sheet_url = nguon.get("sheet_url") or ""
    return f"""<!doctype html>
<html lang="vi">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>100 nhóm công cụ — Báo cáo tổng hợp</title>
<style>{CSS}</style>
</head>
<body>
<main class="page">
{_nav()}
  <header class="head">
    <h1>🧰 {_esc(nguon.get("tieu_de") or "Báo cáo 100 nhóm công cụ")}</h1>
    <p>{_esc(tong)} nhóm công cụ · {len(tab_nhom)} tab lớn · cập nhật từ Google Sheet
       lúc {_esc(data.get("cap_nhat") or "")}</p>
    <p>🟤 Nguồn: <i>{_esc(nguon.get("ten") or "")}</i> · xuất dữ liệu lúc
       {_esc(data.get("xuat_luc") or "")}</p>
  </header>
{stats}

  <div class="pagebar">
    {f'<a class="btn" href="{_esc(sheet_url)}" target="_blank" rel="noopener">📊 Mở báo cáo Google Sheet</a>' if sheet_url else ''}
    <a class="btn" href="/api/100-nhom-cong-cu" target="_blank" rel="noopener">🧩 Xem JSON</a>
    <a class="btn" href="/">🏠 Trang chủ</a>
  </div>

  <section class="card">
    <h2>📌 Tổng quan</h2>
    <div class="kv">{kv_html}</div>
  </section>

  <section class="card">
    <h2>🔎 Tìm và lọc 100 nhóm công cụ</h2>
    {tools}
    <div class="note">🟡 Gõ từ khóa hoặc chọn mức độ để lọc nhanh cả 100 nhóm
      công cụ; bảng trong từng tab bên dưới cũng lọc theo cùng điều kiện.</div>
  </section>

  <div class="muc-luc">{muc_luc}</div>

{khoi_nhom_html}

{phu_html}

  <p class="foot">
    Báo cáo 100 nhóm công cụ · nguồn Google Sheet <i>{_esc(nguon.get("ten") or "")}</i> ·
    🔒 Liên kết riêng tư, vui lòng không chia sẻ công khai.
  </p>
</main>
{JS}
</body>
</html>"""


def _json_api(data: dict) -> dict:
    return {
        "nguon": data.get("nguon", {}),
        "cap_nhat": data.get("cap_nhat", ""),
        "xuat_luc": data.get("xuat_luc", ""),
        "tong_so_nhom": data.get("tong_so_nhom", 0),
        "theo_muc_do": data.get("theo_muc_do", []),
        "nhom": data.get("nhom", []),
    }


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


def xu_ly(handler, parsed) -> bool:
    """Gắn vào web_bao_cao.xu_ly. Trả True nếu đã xử lý đường dẫn."""
    path = (parsed.path or "/").rstrip("/") or "/"
    la_api = (path == "/api/100-nhom-cong-cu"
              or path.startswith("/api/100-nhom-cong-cu/"))
    la_trang = (path in ALIAS_TRANG
                or path.startswith("/100-nhom-cong-cu/"))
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
            '<header class="head"><h1>🟡 Chưa đọc được dữ liệu 100 nhóm công cụ</h1>'
            f'<p>{_esc(str(exc))}</p></header>'
            '<section class="card"><a class="btn" href="/100-nhom-cong-cu">↻ Thử lại</a>'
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
            return

    p = argparse.ArgumentParser(description="Trang 100 nhóm công cụ")
    p.add_argument("--port", type=int, default=8095)
    a = p.parse_args()
    srv = ThreadingHTTPServer(("0.0.0.0", a.port), Handler)
    print(f"🟢 Mở http://127.0.0.1:{a.port}/100-nhom-cong-cu")
    srv.serve_forever()
