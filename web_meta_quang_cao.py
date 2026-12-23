"""Trang phân tích quảng cáo Meta (Trung tâm quảng cáo) trên web lenca.

ĐƯỜNG DẪN:
    /meta-quang-cao        -> trang phân tích 22 quảng cáo mục tiêu Tin nhắn
    /api/meta-quang-cao    -> JSON dữ liệu đã tính sẵn

NGUỒN DỮ LIỆU:
    du_lieu_meta_quang_cao.json (do bao_cao_meta_quang_cao.py xuất từ file HTML
    "(4) Đào Clark - 修车 克拉克 _ Facebook.html").
    Báo cáo Google Sheet tương ứng: Bao_Cao_Meta_Quang_Cao.
"""

from __future__ import annotations

import html
import json
import os
import time
import traceback

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
JSON_FILE = os.path.join(BASE_DIR, "du_lieu_meta_quang_cao.json")

ALIAS_TRANG = {
    "/meta-quang-cao": "/meta-quang-cao",
    "/meta-ads": "/meta-quang-cao",
    "/quang-cao-meta": "/meta-quang-cao",
    "/meta-tat-ca-quang-cao": "/meta-quang-cao",
}

_CACHE = {"at": 0.0, "data": None}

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
  border-radius:16px;padding:20px 22px;margin-bottom:14px}
.head h1{margin:0 0 6px;font-size:26px}
.head p{margin:0;opacity:.95;font-size:14px}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:10px;margin:12px 0}
.stat{background:#fff;border:1px solid var(--line);border-radius:12px;padding:12px 14px}
.stat b{display:block;font-size:20px;color:var(--primary)}
.stat span{font-size:12px;color:var(--muted)}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;
  padding:16px 18px;margin-bottom:14px;box-shadow:0 2px 10px rgba(0,0,0,.03)}
.card h2{font-size:18px;margin:0 0 10px}
.muted{color:var(--muted);font-size:13px}
.warn{background:var(--bad);border:1px solid #f5c7c7;border-left:5px solid var(--primary2);
  border-radius:12px;padding:10px 14px;margin:10px 0;font-size:13px;color:var(--badtext)}
.note{background:var(--mid);border:1px solid #f0e2a8;border-left:5px solid #c79a00;
  border-radius:12px;padding:10px 14px;margin:10px 0;font-size:13px;color:var(--midtext)}
.cd-table-wrap{overflow-x:auto;border:1px solid var(--line);border-radius:10px}
.cd-table{width:100%;border-collapse:collapse;font-size:13px}
.cd-table th{background:#faf2f2;color:#7a060c;text-align:left;padding:8px 10px;
  border-bottom:1px solid var(--line);white-space:nowrap}
.cd-table td{padding:8px 10px;border-bottom:1px solid #f0f0f0;vertical-align:top}
.cd-table tr:last-child td{border-bottom:0}
.cd-table td.num,.cd-table th.num{text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}
.grid2{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:14px}
.bar-row{display:grid;grid-template-columns:140px 1fr 96px;gap:8px;align-items:center;
  font-size:13px;margin:5px 0}
.bar-lbl{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;font-weight:600}
.bar-track{background:#f0eeee;border-radius:999px;height:12px;overflow:hidden}
.bar-fill{display:block;height:100%;background:linear-gradient(90deg,#c20811,#e04b52);border-radius:999px}
.bar-val{text-align:right;font-weight:700;color:var(--primary);font-size:12px}
.chip{display:inline-block;border:1px solid var(--line);border-radius:999px;
  padding:2px 8px;font-size:11px;background:#fafafa;color:#424242;margin-right:4px;white-space:nowrap}
.chip.ok{background:var(--ok);color:var(--oktext);border-color:#cfe8b8}
.chip.bad{background:var(--bad);color:var(--badtext);border-color:#f5c7c7}
.chip.info{background:var(--info);color:var(--infotext);border-color:#dbe6ff}
.chip.mid{background:var(--mid);color:var(--midtext);border-color:#f0e2a8}
details.sec summary{cursor:pointer;font-size:17px;font-weight:700;color:#7a060c;margin-bottom:8px}
.tools input{width:100%;max-width:420px;border:1px solid var(--line);border-radius:999px;
  padding:9px 14px;font-size:14px;margin-bottom:10px}
.pagebar{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:8px 0 12px;font-size:13px}
.btn{border:1px solid var(--line);background:#fff;color:var(--primary);border-radius:999px;
  padding:6px 12px;font-size:13px;font-weight:600}
.btn:hover{text-decoration:none;border-color:var(--primary2)}
.foot{color:var(--muted);font-size:12px;text-align:center;margin:18px 0 8px}
.ghi-chu{display:grid;gap:8px}
.ghi-chu .dong{display:flex;gap:8px;align-items:flex-start;font-size:14px}
@media(max-width:640px){
  .page{padding:12px}.head h1{font-size:20px}
  .bar-row{grid-template-columns:104px 1fr 82px;font-size:12px}
}
"""

JS = """
<script>
(function(){
  var q = document.getElementById('mtt-ads-q');
  var list = document.getElementById('mtt-ads-list');
  var count = document.getElementById('mtt-ads-count');
  if(!q || !list) return;
  function apply(){
    var kw = (q.value || '').trim().toLowerCase();
    var items = list.querySelectorAll('tr[data-search]');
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


def _tien(x) -> str:
    try:
        v = float(x or 0)
    except (TypeError, ValueError):
        v = 0.0
    return f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _so(x) -> str:
    try:
        return f"{int(round(float(x))):,}".replace(",", ".")
    except (TypeError, ValueError):
        return _esc(x)


def _pct(x) -> str:
    try:
        return f"{float(x or 0):.1f}".replace(".", ",") + "%"
    except (TypeError, ValueError):
        return _esc(x)


def _tai_du_lieu() -> dict:
    now = time.time()
    try:
        mtime = os.path.getmtime(JSON_FILE)
    except OSError:
        mtime = 0.0
    if _CACHE["data"] is not None and _CACHE["at"] >= mtime and now - _CACHE["at"] < 300:
        return _CACHE["data"]
    with open(JSON_FILE, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    _CACHE["data"] = data
    _CACHE["at"] = now
    return data


def _bang(cot: list, dong: list, canh_phai: set[int] | None = None) -> str:
    canh_phai = canh_phai or set()
    h = ['<div class="cd-table-wrap"><table class="cd-table"><thead><tr>']
    for i, ten in enumerate(cot):
        cls = ' class="num"' if i in canh_phai else ""
        h.append(f'<th{cls}>{_esc(ten)}</th>')
    h.append('</tr></thead><tbody>')
    for r in dong:
        h.append('<tr>')
        for i, val in enumerate(r):
            cls = ' class="num"' if i in canh_phai else ""
            h.append(f'<td{cls}>{val}</td>')
        h.append('</tr>')
    h.append('</tbody></table></div>')
    return "".join(h)


def _bars(rows: list, nhan_key: str, gia_tri_key: str, kieu: str = "tien") -> str:
    if not rows:
        return '<p class="muted">Chưa có dữ liệu.</p>'
    lon_nhat = max((abs(float(r.get(gia_tri_key) or 0)) for r in rows), default=0) or 1
    h = []
    for r in rows:
        val = float(r.get(gia_tri_key) or 0)
        rong = max(2, round(abs(val) / lon_nhat * 100, 1))
        nhan = _tien(val) if kieu == "tien" else _so(val)
        h.append(
            '<div class="bar-row">'
            f'<div class="bar-lbl">{_esc(r.get(nhan_key, ""))}</div>'
            f'<div class="bar-track"><span class="bar-fill" style="width:{rong}%">'
            '</span></div>'
            f'<div class="bar-val">{nhan}</div>'
            '</div>')
    return "".join(h)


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
      <a class="active" href="/meta-quang-cao">📣 Meta quảng cáo</a>
    </div>
    <div class="langs">
      <a href="/meta-quang-cao">↻ Làm mới</a>
    </div>
  </div>'''


def _chip_trang_thai(tt: str) -> str:
    cls = {"Đang hoạt động": "chip ok", "Đã tạm dừng": "chip mid",
           "Bị từ chối": "chip bad"}.get(tt, "chip info")
    return f'<span class="{cls}">{_esc(tt)}</span>'


def _trang(data: dict) -> str:
    n = data.get("nguon", {})
    tq = data.get("tong_quan", {})
    theo_tt = data.get("theo_trang_thai", [])
    theo_ngay = data.get("theo_ngay", [])
    theo_nd = data.get("theo_noi_dung", [])
    quang_cao = data.get("quang_cao", [])
    nhan_xet = data.get("nhan_xet", [])

    so_tt = {x["trang_thai"]: x["so_quang_cao"] for x in theo_tt}
    ngan_sach = ", ".join(_tien(x) + " ₱" for x in tq.get("ngan_sach_ngay", []))

    stats = f'''
  <div class="stats">
    <div class="stat"><b>{_so(tq.get("so_quang_cao"))}</b>
      <span>📣 Quảng cáo ({_so(so_tt.get("Đang hoạt động", 0))} đang chạy · {_so(so_tt.get("Đã tạm dừng", 0))} tạm dừng · {_so(so_tt.get("Bị từ chối", 0))} bị từ chối)</span></div>
    <div class="stat"><b>{_tien(tq.get("tong_chi_tieu"))} ₱</b>
      <span>🔴 Tổng chi tiêu</span></div>
    <div class="stat"><b>{_so(tq.get("tong_luot_xem"))}</b>
      <span>🔵 Tổng lượt xem</span></div>
    <div class="stat"><b>{_so(tq.get("tong_nguoi_tiep_can"))}</b>
      <span>👥 Người tiếp cận</span></div>
    <div class="stat"><b>{_so(tq.get("tong_tro_chuyen"))}</b>
      <span>🟢 Bắt đầu trò chuyện</span></div>
    <div class="stat"><b>{_tien(tq.get("chi_phi_moi_tro_chuyen"))} ₱</b>
      <span>🟠 Chi phí / trò chuyện</span></div>
    <div class="stat"><b>{_tien(tq.get("cpm_tb"))} ₱</b>
      <span>🟡 CPM (1.000 lượt xem)</span></div>
    <div class="stat"><b>{_esc(ngan_sach)}</b>
      <span>🔵 Ngân sách / ngày</span></div>
  </div>'''

    nhan_xet_html = "".join(
        f'<div class="dong"><span>🟠</span><span>{_esc(m)}</span></div>'
        for m in nhan_xet) or '<p class="muted">Chưa có nhận xét.</p>'

    tt_bang = _bang(
        ["Trạng thái", "Số quảng cáo", "Chi tiêu (₱)", "Tỷ lệ chi tiêu",
         "Lượt xem", "Tiếp cận", "Trò chuyện"],
        [[_chip_trang_thai(x["trang_thai"]), _so(x["so_quang_cao"]),
          _tien(x["chi_tieu"]), _pct(x["ty_le_chi_tieu"]),
          _so(x["luot_xem"]), _so(x["nguoi_tiep_can"]),
          _so(x["tro_chuyen"])] for x in theo_tt],
        canh_phai={1, 2, 3, 4, 5, 6})
    tt_bars = _bars(theo_tt, "trang_thai", "chi_tieu", "tien")

    ngay_bang = _bang(
        ["Ngày", "Số quảng cáo", "Chi tiêu (₱)", "Lượt xem", "Tiếp cận",
         "Trò chuyện"],
        [[_esc(x["ngay"]), _so(x["so_quang_cao"]), _tien(x["chi_tieu"]),
          _so(x["luot_xem"]), _so(x["nguoi_tiep_can"]), _so(x["tro_chuyen"])]
         for x in theo_ngay],
        canh_phai={1, 2, 3, 4, 5})
    ngay_bars = _bars(theo_ngay, "ngay", "chi_tieu", "tien")

    nd_bang = _bang(
        ["Nội dung (creative)", "Số quảng cáo", "Chi tiêu (₱)", "Lượt xem",
         "Tiếp cận", "Trò chuyện"],
        [[_esc(x["noi_dung"]), _so(x["so_quang_cao"]), _tien(x["chi_tieu"]),
          _so(x["luot_xem"]), _so(x["nguoi_tiep_can"]), _so(x["tro_chuyen"])]
         for x in theo_nd],
        canh_phai={1, 2, 3, 4, 5})
    nd_short = [{"nhan": (x["noi_dung"] or "")[:28] or "(trống)",
                 "chi": x["chi_tieu"]} for x in theo_nd]
    nd_bars = _bars(nd_short, "nhan", "chi", "tien")

    top_dong = []
    for i, q in enumerate(data.get("top_chi", []), 1):
        cpc = round(q["chi_tieu"] / q["tro_chuyen"], 2) if q["tro_chuyen"] else 0
        top_dong.append([
            _so(i), _chip_trang_thai(q["trang_thai"]), _esc(q["ngay"]),
            _esc(q["noi_dung"] or "(không có nội dung)"),
            _so(q["luot_xem"]), _so(q["tro_chuyen"]),
            _tien(q["chi_tieu"]), _tien(cpc) if cpc else "—",
        ])
    top_bang = _bang(
        ["STT", "Trạng thái", "Ngày", "Nội dung", "Lượt xem", "Trò chuyện",
         "Chi tiêu (₱)", "Chi phí/trò chuyện (₱)"],
        top_dong, canh_phai={0, 4, 5, 6, 7})

    # Toàn bộ quảng cáo
    ds = []
    for i, q in enumerate(quang_cao, 1):
        cpc = round(q["chi_tieu"] / q["tro_chuyen"], 2) if q["tro_chuyen"] else 0
        cpm = round(q["chi_tieu"] / q["luot_xem"] * 1000, 2) if q["luot_xem"] else 0
        hay = (f'{q["trang_thai"]} {q["ngay"]} {q["noi_dung"]} '
               f'{q["kenh_telegram"]}').lower()
        kenh = (f'<a href="https://t.me/{_esc(q["kenh_telegram"])}" '
                f'target="_blank" rel="noopener">@{_esc(q["kenh_telegram"])}</a>'
                if q["kenh_telegram"] else "")
        ds.append(
            f'<tr data-search="{_esc(hay)}">'
            f'<td class="num">{_so(i)}</td>'
            f'<td>{_chip_trang_thai(q["trang_thai"])}</td>'
            f'<td>{_esc(q["ngay"])}</td>'
            f'<td>{_esc(q["noi_dung"] or "(không có nội dung)")}</td>'
            f'<td>{kenh}</td>'
            f'<td class="num">{_so(q["luot_xem"])}</td>'
            f'<td class="num">{_so(q["nguoi_tiep_can"])}</td>'
            f'<td class="num">{_so(q["tro_chuyen"])}</td>'
            f'<td class="num">{_tien(q["chi_tieu"])}</td>'
            f'<td class="num">{_tien(q["ngan_sach_ngay"])}</td>'
            f'<td class="num">{_tien(cpc) if cpc else "—"}</td>'
            f'<td class="num">{_tien(cpm) if cpm else "—"}</td>'
            '</tr>')
    tat_ca = (
        '<div class="tools"><input id="mtt-ads-q" '
        'placeholder="🔎 Tìm theo trạng thái, ngày, nội dung, kênh Telegram…">'
        f'<p class="muted">Hiển thị <b id="mtt-ads-count">{len(quang_cao)}</b> / '
        f'{len(quang_cao)} quảng cáo.</p></div>'
        '<div class="cd-table-wrap"><table class="cd-table"><thead><tr>'
        '<th class="num">STT</th><th>Trạng thái</th><th>Ngày</th>'
        '<th>Nội dung</th><th>Kênh Telegram</th>'
        '<th class="num">Lượt xem</th><th class="num">Tiếp cận</th>'
        '<th class="num">Trò chuyện</th><th class="num">Chi tiêu (₱)</th>'
        '<th class="num">Ngân sách/ngày (₱)</th>'
        '<th class="num">Chi phí/trò chuyện (₱)</th>'
        '<th class="num">CPM (₱)</th>'
        '</tr></thead><tbody id="mtt-ads-list">' + "".join(ds) +
        '</tbody></table></div>')

    return f"""<!doctype html>
<html lang="vi">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Phân tích quảng cáo Meta — {_esc(n.get("trang") or "")}</title>
<style>{CSS}</style>
</head>
<body>
<main class="page">
{_nav()}
  <header class="head">
    <h1>📣 Phân tích quảng cáo Meta — {_esc(n.get("trang") or "")}</h1>
    <p>{_so(tq.get("so_quang_cao"))} quảng cáo mục tiêu Tin nhắn · tổng chi tiêu
       {_tien(tq.get("tong_chi_tieu"))} ₱ · xuất lúc {_esc(n.get("xuat_luc") or "")}</p>
    <p>🟤 Nguồn: <i>{_esc(n.get("tep_nguon") or "")}</i> · trang
       {_esc(n.get("ten") or "")} (ID Page {_esc(n.get("id_trang") or "")})</p>
  </header>
{stats}

  <section class="card">
    <h2>🧠 1. Nhận xét nhanh</h2>
    <div class="ghi-chu">{nhan_xet_html}</div>
  </section>

  <section class="card">
    <h2>🎯 2. Theo trạng thái quảng cáo</h2>
    <div class="grid2">
      <div>{tt_bars}</div>
      <div>{tt_bang}</div>
    </div>
    <div class="warn">🔴 Có quảng cáo bị từ chối hoặc đã tạm dừng nhưng vẫn đã chi tiêu —
      nên vào Trình quản lý quảng cáo xem lý do từ chối để sửa nội dung / nhắm mục tiêu.</div>
  </section>

  <section class="card">
    <h2>🗓 3. Theo ngày (ngày tạo / ngày hiển thị trên thẻ quảng cáo)</h2>
    <div class="grid2">
      <div>{ngay_bars}</div>
      <div>{ngay_bang}</div>
    </div>
  </section>

  <section class="card">
    <h2>🧩 4. Theo nội dung (creative)</h2>
    <div class="grid2">
      <div>{nd_bars}</div>
      <div>{nd_bang}</div>
    </div>
    <div class="note">🟡 Nội dung chi nhiều nhất cũng là nội dung tạo nhiều cuộc trò chuyện nhất
      → nên tiếp tục dùng mẫu này và thử thêm biến thể mới.</div>
  </section>

  <section class="card">
    <h2>⭐ 5. Top 10 quảng cáo chi nhiều nhất</h2>
    {top_bang}
  </section>

  <details class="card sec" open>
    <summary>📋 6. Toàn bộ {len(quang_cao)} quảng cáo</summary>
    {tat_ca}
  </details>

  <div class="pagebar">
    <a class="btn" href="/api/meta-quang-cao" target="_blank" rel="noopener">🧩 Xem JSON</a>
    <a class="btn" href="https://web.facebook.com/61592601392427/ad_center/?section=all_promotions" target="_blank" rel="noopener">📣 Mở Trung tâm quảng cáo</a>
    <a class="btn" href="/meta-thanh-toan">💳 Trang thanh toán Meta</a>
    <a class="btn" href="/meta-bai-viet">📝 Trang bài viết Meta</a>
  </div>

  <p class="foot">
    Báo cáo phân tích quảng cáo Meta · nguồn Google Sheet <i>Bao_Cao_Meta_Quang_Cao</i> ·
    🔒 Liên kết riêng tư, vui lòng không chia sẻ công khai.
  </p>
</main>
{JS}
</body>
</html>"""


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
        "nguon": data.get("nguon", {}),
        "tong_quan": data.get("tong_quan", {}),
        "theo_trang_thai": data.get("theo_trang_thai", []),
        "theo_ngay": data.get("theo_ngay", []),
        "theo_noi_dung": data.get("theo_noi_dung", []),
        "nhan_xet": data.get("nhan_xet", []),
        "top_chi": data.get("top_chi", [])[:10],
        "so_quang_cao": len(data.get("quang_cao", [])),
    }


def xu_ly(handler, parsed) -> bool:
    """Gắn vào web_bao_cao.xu_ly. Trả True nếu đã xử lý đường dẫn."""
    path = (parsed.path or "/").rstrip("/") or "/"
    la_api = (path == "/api/meta-quang-cao"
              or path.startswith("/api/meta-quang-cao/"))
    la_trang = (path in ALIAS_TRANG
                or path.startswith("/meta-quang-cao/"))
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
            '<header class="head"><h1>🟡 Chưa đọc được dữ liệu quảng cáo Meta</h1>'
            f'<p>{_esc(str(exc))}</p></header>'
            '<section class="card"><a class="btn" href="/meta-quang-cao">↻ Thử lại</a>'
            ' <a class="btn" href="/">🏠 Trang chủ</a></section></main></body></html>')
        # Hạ về HTTP 200 để không bị cắt nội dung lỗi; trang vẫn báo rõ cho người dùng.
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

    p = argparse.ArgumentParser(description="Trang phân tích quảng cáo Meta")
    p.add_argument("--port", type=int, default=8094)
    a = p.parse_args()
    srv = ThreadingHTTPServer(("0.0.0.0", a.port), Handler)
    print(f"🟢 Mở http://127.0.0.1:{a.port}/meta-quang-cao")
    srv.serve_forever()
