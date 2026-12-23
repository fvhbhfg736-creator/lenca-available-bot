"""Trang phân tích Hoạt động thanh toán Meta Business Suite trên web lenca.

ĐƯỜNG DẪN:
    /meta-thanh-toan        -> trang phân tích báo cáo thanh toán
    /api/meta-thanh-toan    -> JSON dữ liệu đã tính sẵn

NGUỒN DỮ LIỆU:
    du_lieu_meta_thanh_toan.json (do bao_cao_meta_thanh_toan.py xuất từ
    file HTML "Meta Business Suite.html" đã lưu của trang Hoạt động thanh toán).
    Báo cáo tương ứng trên Google Sheet: Bao_Cao_Meta_Thanh_Toan.
"""

from __future__ import annotations

import html
import json
import os
import time
import traceback

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
JSON_FILE = os.path.join(BASE_DIR, "du_lieu_meta_thanh_toan.json")

ALIAS_TRANG = {
    "/meta-thanh-toan": "/meta-thanh-toan",
    "/meta": "/meta-thanh-toan",
    "/thanh-toan-meta": "/meta-thanh-toan",
    "/hoa-don-meta": "/meta-thanh-toan",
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
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:10px;margin:12px 0}
.stat{background:#fff;border:1px solid var(--line);border-radius:12px;padding:12px 14px}
.stat b{display:block;font-size:20px;color:var(--primary)}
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
.cd-table td.num,.cd-table th.num{text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}
.grid2{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:14px}
.bar-row{display:grid;grid-template-columns:120px 1fr 96px;gap:8px;align-items:center;
  font-size:13px;margin:5px 0}
.bar-lbl{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;font-weight:600}
.bar-track{background:#f0eeee;border-radius:999px;height:12px;overflow:hidden}
.bar-fill{display:block;height:100%;background:linear-gradient(90deg,#c20811,#e04b52);border-radius:999px}
.bar-val{text-align:right;font-weight:700;color:var(--primary);font-size:12px}
.chip{display:inline-block;border:1px solid var(--line);border-radius:999px;
  padding:2px 8px;font-size:11px;background:#fafafa;color:#424242;margin-right:4px}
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
  .bar-row{grid-template-columns:92px 1fr 82px;font-size:12px}
}
"""

JS = """
<script>
(function(){
  var q = document.getElementById('mtt-q');
  var list = document.getElementById('mtt-list');
  var count = document.getElementById('mtt-count');
  if(!q || !list) return;
  function apply(){
    var kw = (q.value || '').trim().toLowerCase();
    var items = list.querySelectorAll('tbody tr');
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
    """Số tiền theo định dạng Việt Nam: 8230.29 -> '8.230,29'."""
    try:
        v = float(x or 0)
    except (TypeError, ValueError):
        v = 0.0
    return f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _so(x) -> str:
    try:
        return f"{int(x):,}".replace(",", ".")
    except (TypeError, ValueError):
        return _esc(x)


def _tai_du_lieu() -> dict:
    """Đọc JSON đã tính sẵn, có bộ nhớ đệm theo thời gian sửa file."""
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
    """Dựng bảng HTML. canh_phai: chỉ số cột canh phải."""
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


def _bang_bars(rows: list, nhan_key: str, gia_tri_key: str, don_vi: str = "") -> str:
    """Biểu đồ thanh ngang đơn giản bằng HTML/CSS."""
    if not rows:
        return '<p class="muted">Chưa có dữ liệu.</p>'
    lon_nhat = max((abs(float(r.get(gia_tri_key) or 0)) for r in rows), default=0) or 1
    h = []
    for r in rows:
        val = float(r.get(gia_tri_key) or 0)
        rong = max(2, round(abs(val) / lon_nhat * 100, 1))
        nhan = _tien(val) if "₱" in don_vi else _so(val)
        h.append(
            '<div class="bar-row">'
            f'<div class="bar-lbl">{_esc(r.get(nhan_key, ""))}</div>'
            f'<div class="bar-track"><span class="bar-fill" style="width:{rong}%">'
            '</span></div>'
            f'<div class="bar-val">{nhan}{don_vi}</div>'
            '</div>')
    return "".join(h)


def _nav() -> str:
    return f'''  <div class="top">
    <div class="langs">
      <a href="/">🏠 Trang chủ</a>
      <a href="/available">🟢 Available</a>
      <a href="/trang-chu-anh">📸 Có ảnh</a>
      <a href="/bao-cao">🔎 Tra cứu mã</a>
      <a href="/cham-diem-quy-trinh">📊 Chấm điểm quy trình</a>
      <a href="/phan-tich-kenh">📡 Phân tích kênh Telegram</a>
      <a class="active" href="/meta-thanh-toan">💳 Thanh toán Meta</a>
    </div>
    <div class="langs">
      <a href="/meta-thanh-toan">↻ Làm mới</a>
    </div>
  </div>'''


def _trang(data: dict) -> str:
    n = data.get("nguon", {})
    tq = data.get("tong_quan", {})
    theo_thang = data.get("theo_thang", [])
    theo_pt = data.get("theo_phuong_thuc", [])
    theo_tt = data.get("theo_trang_thai", [])
    lon_nhat = data.get("lon_nhat", [])[:10]
    that_bai = data.get("that_bai", [])
    giao_dich = data.get("giao_dich", [])
    nhan_xet = data.get("nhan_xet", [])

    tien_te = n.get("tien_te") or "PHP"

    # 1. Thẻ chỉ số
    stats = f'''
  <div class="stats">
    <div class="stat"><b>{_tien(tq.get("chi_quang_cao"))} ₱</b>
      <span>🔴 Chi quảng cáo ({_so(tq.get("so_lan_chi"))} lần)</span></div>
    <div class="stat"><b>{_tien(tq.get("nap_thanh_cong"))} ₱</b>
      <span>🟢 Nạp thành công ({_so(tq.get("so_lan_nap"))} lần)</span></div>
    <div class="stat"><b>{_tien(tq.get("that_bai"))} ₱</b>
      <span>🔴 Thất bại ({_so(tq.get("so_lan_that_bai"))} lần)</span></div>
    <div class="stat"><b>{_tien(tq.get("chenh_lech_nap_chi"))} ₱</b>
      <span>🟡 Chênh lệch nạp - chi</span></div>
    <div class="stat"><b>{_tien(tq.get("ty_le_nap_tren_chi"))}%</b>
      <span>🔵 Tỷ lệ nạp / chi</span></div>
    <div class="stat"><b>{_tien(tq.get("so_du_hien_tai"))} ₱</b>
      <span>🟡 Số dư trả trước hiện tại</span></div>
    <div class="stat"><b>{_so(tq.get("so_ngay_co_chi"))}</b>
      <span>🔵 Ngày có chi tiêu</span></div>
    <div class="stat"><b>{_tien(tq.get("tb_chi_moi_ngay_co_chi"))} ₱</b>
      <span>🔵 Chi trung bình mỗi ngày có chi</span></div>
  </div>'''

    # 2. Nhận xét tự động
    nhan_xet_html = "".join(
        f'<div class="dong"><span>🟠</span><span>{_esc(m)}</span></div>'
        for m in nhan_xet) or '<p class="muted">Chưa có nhận xét.</p>'

    # 3. Theo tháng
    thang_dong = []
    for d in theo_thang:
        thang_dong.append([
            _esc(d.get("thang")),
            _so(d.get("so_giao_dich")),
            _so(d.get("so_ngay_co_chi")),
            _tien(d.get("chi_quang_cao")),
            _tien(d.get("nap_thanh_cong")),
            _tien(d.get("that_bai")),
            _tien(d.get("tong_phat_sinh")),
        ])
    thang_dong.append([
        "<b>TỔNG</b>", f"<b>{_so(len(giao_dich))}</b>",
        f"<b>{_so(tq.get('so_ngay_co_chi'))}</b>",
        f"<b>{_tien(tq.get('chi_quang_cao'))}</b>",
        f"<b>{_tien(tq.get('nap_thanh_cong'))}</b>",
        f"<b>{_tien(tq.get('that_bai'))}</b>",
        f"<b>{_tien(float(tq.get('chi_quang_cao') or 0) + float(tq.get('nap_thanh_cong') or 0) + float(tq.get('that_bai') or 0))}</b>",
    ])
    thang_bang = _bang(
        ["Tháng", "Số giao dịch", "Ngày có chi", "Chi quảng cáo (₱)",
         "Nạp thành công (₱)", "Thất bại (₱)", "Tổng phát sinh (₱)"],
        thang_dong, canh_phai={1, 2, 3, 4, 5, 6})
    thang_bars = _bang_bars(theo_thang, "thang", "chi_quang_cao", " ₱")

    # 4. Theo phương thức
    pt_dong = [[
        _esc(d.get("phuong_thuc")),
        _so(d.get("so_giao_dich")),
        _tien(d.get("chi_quang_cao")),
        _tien(d.get("nap_thanh_cong")),
        _tien(d.get("that_bai")),
        _tien(d.get("tong")),
        f'{_tien(d.get("ty_trong"))}%',
    ] for d in theo_pt]
    pt_bang = _bang(
        ["Phương thức", "Số giao dịch", "Chi quảng cáo (₱)",
         "Nạp thành công (₱)", "Thất bại (₱)", "Tổng (₱)", "Tỷ trọng"],
        pt_dong, canh_phai={1, 2, 3, 4, 5, 6})
    pt_bars = _bang_bars(theo_pt, "phuong_thuc", "tong", " ₱")

    # 5. Theo trạng thái
    y_nghia = {
        "Đã thanh toán": "Tiền quảng cáo đã trừ từ Số dư trả trước",
        "Đã nạp tiền": "Tiền đã nạp thành công vào Số dư trả trước",
        "Không thành công": "Nạp tiền thất bại, tiền chưa bị trừ",
    }
    tt_dong = [[
        _esc(d.get("trang_thai")),
        _so(d.get("so_giao_dich")),
        _tien(d.get("tong_tien")),
        f'{_tien(d.get("ty_le_so_luong"))}%',
        _esc(y_nghia.get(d.get("trang_thai"), "")),
    ] for d in theo_tt]
    tt_bang = _bang(
        ["Trạng thái", "Số giao dịch", "Tổng tiền (₱)", "Tỷ lệ số lượng", "Ý nghĩa"],
        tt_dong, canh_phai={1, 2, 3})

    # 6. Top 10 giao dịch lớn nhất
    lon_dong = [[
        _so(i),
        _esc(g.get("ngay")),
        _tien(g.get("so_tien")),
        _esc(g.get("phuong_thuc")),
        _esc(g.get("trang_thai")),
    ] for i, g in enumerate(lon_nhat, 1)]
    lon_bang = _bang(
        ["STT", "Ngày", "Số tiền (₱)", "Phương thức", "Trạng thái"],
        lon_dong, canh_phai={0, 2})

    # 7. Giao dịch thất bại
    if that_bai:
        loi_dong = [[
            _so(i),
            _esc(g.get("ma")),
            _esc(g.get("ngay")),
            _tien(g.get("so_tien")),
            _esc(g.get("phuong_thuc")),
        ] for i, g in enumerate(that_bai, 1)]
        loi_bang = _bang(
            ["STT", "Mã giao dịch", "Ngày", "Số tiền (₱)", "Phương thức"],
            loi_dong, canh_phai={0, 3})
    else:
        loi_bang = '<p class="muted">Không có giao dịch thất bại.</p>'

    # 8. Toàn bộ giao dịch (có tìm kiếm)
    gd_dong = []
    for i, g in enumerate(giao_dich, 1):
        loai = g.get("loai") or ""
        cls_chip = ("chip bad" if g.get("trang_thai") == "Không thành công"
                    else "chip ok" if g.get("trang_thai") == "Đã nạp tiền"
                    else "chip info")
        hay = f'{g.get("ma")} {g.get("ngay")} {g.get("phuong_thuc")} {g.get("trang_thai")} {g.get("hoa_don")}'.lower()
        gd_dong.append(
            f'<tr data-search="{_esc(hay)}">'
            f'<td class="num">{_so(i)}</td>'
            f'<td>{_esc(g.get("ma"))}</td>'
            f'<td>{_esc(g.get("ngay"))}</td>'
            f'<td>{_esc(loai)}</td>'
            f'<td class="num">{_tien(g.get("so_tien"))}</td>'
            f'<td>{_esc(g.get("phuong_thuc"))}</td>'
            f'<td><span class="{cls_chip}">{_esc(g.get("trang_thai"))}</span></td>'
            f'<td>{_esc(g.get("hoa_don"))}</td>'
            '</tr>')
    gd_bang = (
        '<div class="cd-table-wrap"><table class="cd-table"><thead><tr>'
        '<th class="num">STT</th><th>Mã giao dịch</th><th>Ngày</th><th>Loại</th>'
        '<th class="num">Số tiền (₱)</th><th>Phương thức</th>'
        '<th>Trạng thái</th><th>Hóa đơn VAT</th>'
        '</tr></thead><tbody id="mtt-list">'
        + "".join(gd_dong) +
        '</tbody></table></div>')

    return f"""<!doctype html>
<html lang="vi">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Phân tích thanh toán Meta — {_esc(n.get("tai_khoan") or "")}</title>
<style>{CSS}</style>
</head>
<body>
<main class="page">
{_nav()}
  <header class="head">
    <h1>💳 Phân tích thanh toán Meta Business Suite</h1>
    <p>Tài khoản quảng cáo <b>{_esc(n.get("tai_khoan") or "—")}</b>
       ({_esc(n.get("id_tai_khoan") or "—")}) ·
       {_esc(n.get("so_giao_dich") or 0)} giao dịch ·
       từ {_esc(n.get("tu_ngay") or "—")} đến {_esc(n.get("den_ngay") or "—")} ·
       tiền tệ {_esc(tien_te)}</p>
    <p>🟤 Nguồn: tệp <i>{_esc(n.get("tep_nguon") or "")}</i> · xuất lúc {_esc(n.get("xuat_luc") or "")}</p>
  </header>
{stats}

  <section class="card">
    <h2>🧠 1. Nhận xét nhanh</h2>
    <div class="ghi-chu">{nhan_xet_html}</div>
  </section>

  <section class="card">
    <h2>🗓 2. Theo tháng</h2>
    <div class="grid2">
      <div>{thang_bars}</div>
      <div>{thang_bang}</div>
    </div>
    <p class="muted">Cột số tiền tính bằng {_esc(tien_te)}. Biểu đồ bên trái là chi quảng cáo theo tháng.</p>
  </section>

  <section class="card">
    <h2>💳 3. Theo phương thức thanh toán</h2>
    <div class="grid2">
      <div>{pt_bars}</div>
      <div>{pt_bang}</div>
    </div>
  </section>

  <div class="grid2">
    <section class="card">
      <h2>🏷 4. Theo trạng thái giao dịch</h2>
      {tt_bang}
    </section>
    <section class="card">
      <h2>⭐ 5. Top 10 giao dịch lớn nhất</h2>
      {lon_bang}
    </section>
  </div>

  <section class="card">
    <h2>🔴 6. Giao dịch không thành công</h2>
    {loi_bang}
    <div class="note">🟡 Các giao dịch này tiền chưa bị trừ. Nếu là nạp tiền để chạy
      quảng cáo thì nên thử lại hoặc kiểm tra hạn mức / phương thức thanh toán.</div>
  </section>

  <details class="card sec" open>
    <summary>📋 7. Toàn bộ {len(giao_dich)} giao dịch</summary>
    <div class="tools">
      <input id="mtt-q" placeholder="🔎 Tìm theo mã giao dịch, ngày, phương thức, trạng thái…">
      <p class="muted">Hiển thị <b id="mtt-count">{len(giao_dich)}</b> / {len(giao_dich)} giao dịch.</p>
    </div>
    {gd_bang}
  </details>

  <div class="pagebar">
    <a class="btn" href="/api/meta-thanh-toan" target="_blank" rel="noopener">🧩 Xem JSON</a>
    <a class="btn" href="https://business.facebook.com/latest/billing_hub/payment_activity/" target="_blank" rel="noopener">💳 Mở Meta Business Suite</a>
  </div>

  <p class="foot">
    Báo cáo phân tích Hoạt động thanh toán · nguồn Google Sheet <i>Bao_Cao_Meta_Thanh_Toan</i> ·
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
        "theo_thang": data.get("theo_thang", []),
        "theo_phuong_thuc": data.get("theo_phuong_thuc", []),
        "theo_trang_thai": data.get("theo_trang_thai", []),
        "nhan_xet": data.get("nhan_xet", []),
        "lon_nhat": data.get("lon_nhat", [])[:10],
        "that_bai": data.get("that_bai", []),
        "so_giao_dich": len(data.get("giao_dich", [])),
    }


def xu_ly(handler, parsed) -> bool:
    """Gắn vào web_bao_cao.xu_ly. Trả True nếu đã xử lý đường dẫn."""
    path = (parsed.path or "/").rstrip("/") or "/"
    la_api = (path == "/api/meta-thanh-toan"
              or path.startswith("/api/meta-thanh-toan/"))
    la_trang = (path in ALIAS_TRANG
                or path.startswith("/meta-thanh-toan/"))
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
            '<header class="head"><h1>🟡 Chưa đọc được dữ liệu thanh toán Meta</h1>'
            f'<p>{_esc(str(exc))}</p></header>'
            '<section class="card"><a class="btn" href="/meta-thanh-toan">↻ Thử lại</a>'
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

    p = argparse.ArgumentParser(description="Trang phân tích thanh toán Meta")
    p.add_argument("--port", type=int, default=8090)
    a = p.parse_args()
    srv = ThreadingHTTPServer(("0.0.0.0", a.port), Handler)
    print(f"🟢 Mở http://127.0.0.1:{a.port}/meta-thanh-toan")
    srv.serve_forever()
