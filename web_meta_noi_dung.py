"""3 trang phân tích nội dung Meta trên web lenca.

ĐƯỜNG DẪN:
    /meta-video        -> hiệu suất video (33 video gần nhất)
    /meta-bai-viet     -> hiệu suất bài viết (35 bài)
    /meta-trang        -> page theo ngày (tương tác, thu nhập, phản hồi)
    /api/meta-video, /api/meta-bai-viet, /api/meta-trang -> JSON

NGUỒN DỮ LIỆU:
    du_lieu_meta_noi_dung.json (do bao_cao_meta_noi_dung.py xuất từ 3 file CSV
    Meta Business Suite).
"""

from __future__ import annotations

import html
import json
import os
import time
import traceback

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
JSON_FILE = os.path.join(BASE_DIR, "du_lieu_meta_noi_dung.json")

TRANG = {
    "video": {
        "duong_dan": "/meta-video",
        "alias": ("/meta-video", "/meta-noi-dung"),
        "api": "/api/meta-video",
        "tieu_de": "Phân tích video Meta",
        "icon": "📹",
    },
    "bai_viet": {
        "duong_dan": "/meta-bai-viet",
        "alias": ("/meta-bai-viet", "/meta-bai-dang"),
        "api": "/api/meta-bai-viet",
        "tieu_de": "Phân tích bài viết Meta",
        "icon": "📝",
    },
    "trang": {
        "duong_dan": "/meta-trang",
        "alias": ("/meta-trang", "/meta-page"),
        "api": "/api/meta-trang",
        "tieu_de": "Phân tích Page Meta theo ngày",
        "icon": "📈",
    },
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
.subnav{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:12px}
.subnav a{border:1px solid var(--line);background:#fff;color:var(--primary);
  padding:8px 14px;border-radius:10px;font-size:14px;font-weight:700}
.subnav a.active{background:var(--primary);color:#fff;border-color:var(--primary)}
.subnav a:hover{border-color:var(--primary2);text-decoration:none}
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
.note{background:var(--mid);border:1px solid #f0e2a8;border-left:5px solid #c79a00;
  border-radius:12px;padding:10px 14px;margin:10px 0;font-size:13px;color:var(--midtext)}
.warn{background:var(--bad);border:1px solid #f5c7c7;border-left:5px solid var(--primary2);
  border-radius:12px;padding:10px 14px;margin:10px 0;font-size:13px;color:var(--badtext)}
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
  var q = document.getElementById('mnd-q');
  var list = document.getElementById('mnd-list');
  var count = document.getElementById('mnd-count');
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


def _bars(rows: list, nhan_key: str, gia_tri_key: str, kieu: str = "so",
          don_vi: str = "") -> str:
    """Biểu đồ thanh ngang: kieu = 'so' | 'tien' | 'pct'."""
    if not rows:
        return '<p class="muted">Chưa có dữ liệu.</p>'
    lon_nhat = max((abs(float(r.get(gia_tri_key) or 0)) for r in rows), default=0) or 1
    h = []
    for r in rows:
        val = float(r.get(gia_tri_key) or 0)
        rong = max(2, round(abs(val) / lon_nhat * 100, 1))
        if kieu == "tien":
            nhan = _tien(val)
        elif kieu == "pct":
            nhan = _pct(val)
        else:
            nhan = _so(val)
        h.append(
            '<div class="bar-row">'
            f'<div class="bar-lbl">{_esc(r.get(nhan_key, ""))}</div>'
            f'<div class="bar-track"><span class="bar-fill" style="width:{rong}%">'
            '</span></div>'
            f'<div class="bar-val">{nhan}{don_vi}</div>'
            '</div>')
    return "".join(h)


def _nav(active: str) -> str:
    def lnk(path: str, nhan: str) -> str:
        cls = ' class="active"' if path == active else ""
        return f'<a{cls} href="{path}">{nhan}</a>'

    return f'''  <div class="top">
    <div class="langs">
      <a href="/">🏠 Trang chủ</a>
      <a href="/available">🟢 Available</a>
      <a href="/trang-chu-anh">📸 Có ảnh</a>
      <a href="/bao-cao">🔎 Tra cứu mã</a>
      <a href="/cham-diem-quy-trinh">📊 Chấm điểm quy trình</a>
      <a href="/phan-tich-kenh">📡 Phân tích kênh Telegram</a>
      <a href="/meta-thanh-toan">💳 Thanh toán Meta</a>
      {lnk('/meta-video', '📹 Meta video')}
      {lnk('/meta-bai-viet', '📝 Meta bài viết')}
      {lnk('/meta-trang', '📈 Meta trang')}
    </div>
    <div class="langs">
      <a href="{active}">↻ Làm mới</a>
    </div>
  </div>
  <div class="subnav">
    {lnk('/meta-video', '📹 Video')}
    {lnk('/meta-bai-viet', '📝 Bài viết')}
    {lnk('/meta-trang', '📈 Page theo ngày')}
  </div>'''


def _nhan_xet_block(muc: list) -> str:
    if not muc:
        return '<p class="muted">Chưa có nhận xét.</p>'
    return '<div class="ghi-chu">' + "".join(
        f'<div class="dong"><span>🟠</span><span>{_esc(m)}</span></div>'
        for m in muc) + '</div>'


def _nhan_khau_bang(nhan_khau: dict) -> str:
    if not nhan_khau:
        return '<p class="muted">Chưa có dữ liệu nhân khẩu.</p>'
    tuoi_all = sorted({a for v in nhan_khau.values() for a in v})
    cot = ["Giới tính"] + tuoi_all + ["Tổng"]
    dong = []
    for gt in sorted(nhan_khau):
        row = [("Nam" if gt == "M" else "Nữ" if gt == "F" else gt)]
        for a in tuoi_all:
            row.append(_so((nhan_khau[gt] or {}).get(a, 0)))
        row.append("<b>" + _so(sum((nhan_khau[gt] or {}).values())) + "</b>")
        dong.append(row)
    return _bang(cot, dong, canh_phai=set(range(1, len(cot))))


def _nhan_khau_bars(nhan_khau: dict) -> str:
    if not nhan_khau:
        return ""
    nhom = {}
    for v in nhan_khau.values():
        for a, b in (v or {}).items():
            nhom[a] = nhom.get(a, 0) + int(b or 0)
    rows = [{"nhom": k, "luot": v} for k, v in
            sorted(nhom.items(), key=lambda kv: -kv[1])]
    return _bars(rows, "nhom", "luot", "so")


def _giu_chan_html(giu_chan: list) -> str:
    if not giu_chan:
        return '<p class="muted">Chưa có dữ liệu giữ chân người xem.</p>'
    ra = []
    for nhan in ("Tất cả lượt xem", "Xem ≥ 15 giây"):
        loc = [x for x in giu_chan if x.get("nhan") == nhan]
        if not loc:
            continue
        # Hiển thị mỗi quãng chia đều cho gọn: quãng >=5 thì giữ lại các mốc 0,5,10…
        moc = [x for x in loc
               if x["quang"] == 0 or x["quang"] % 5 == 0 or x["quang"] == loc[-1]["quang"]]
        dong = [[_esc(x["quang"]), _pct(x["phan_tram"]), _so(x["so_mau"])]
                for x in moc]
        ra.append(f'<h3 style="font-size:15px;margin:12px 0 6px">🔵 {_esc(nhan)}</h3>')
        ra.append(_bang(["Quãng (giây)", "% người xem còn lại", "Số mẫu"],
                        dong, canh_phai={0, 1, 2}))
        ra.append('<div style="margin-top:8px">' + _bars(
            [{"quang": f"Q{x['quang']}", "pt": x["phan_tram"]} for x in moc],
            "quang", "pt", "pct") + '</div>')
    return "".join(ra)


def _trang_vo(active: str, noi_dung: str, tieu_de: str) -> str:
    return f"""<!doctype html>
<html lang="vi">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{_esc(tieu_de)}</title>
<style>{CSS}</style>
</head>
<body>
<main class="page">
{_nav(active)}
{noi_dung}
</main>
{JS}
</body>
</html>"""


# ----------------------------- Trang VIDEO -----------------------------
def _trang_video(d: dict) -> str:
    n = d.get("nguon", {})
    x = d.get("video", {})
    tq = x.get("tong_quan", {})
    video = x.get("video", [])

    stats = f'''
  <div class="stats">
    <div class="stat"><b>{_so(tq.get("so_video"))}</b><span>📹 Số video</span></div>
    <div class="stat"><b>{_so(tq.get("luot_xem_3s"))}</b><span>🔵 Lượt xem ≥ 3 giây</span></div>
    <div class="stat"><b>{_so(tq.get("luot_xem_1p"))}</b><span>🟡 Lượt xem ≥ 1 phút</span></div>
    <div class="stat"><b>{_tien(tq.get("gio_xem"))} giờ</b><span>🟢 Tổng thời gian xem</span></div>
    <div class="stat"><b>{_tien(tq.get("giay_xem_tb_moi_luot"))} giây</b><span>🔵 TB mỗi lượt xem</span></div>
    <div class="stat"><b>{_tien(tq.get("thoi_luong_tb"))} giây</b><span>🟤 Thời lượng video TB</span></div>
    <div class="stat"><b>{_so(tq.get("tuong_tac"))}</b><span>🟢 Tương tác (❤️ {_so(tq.get("cam_xuc"))} · 💬 {_so(tq.get("binh_luan"))} · 🔁 {_so(tq.get("chia_se"))})</span></div>
    <div class="stat"><b>{_pct(tq.get("ty_le_tuong_tac"))}</b><span>🟡 Tỷ lệ tương tác / lượt xem</span></div>
  </div>'''

    nguon_bang = _bang(
        ["Nguồn xem", "Giây xem", "Tỷ trọng"],
        [[_esc(u["nguon"]), _tien(u["giay_xem"]), _pct(u["ty_trong"])]
         for u in x.get("nguon_xem", [])],
        canh_phai={1, 2})
    nguon_bars = _bars(
        [{"nguon": u["nguon"], "pt": u["ty_trong"]}
         for u in x.get("nguon_xem", [])],
        "nguon", "pt", "pct")

    thoi_luong_bang = _bang(
        ["Nhóm thời lượng", "Số video", "Lượt xem ≥ 3s", "Tổng giây xem",
         "Giây xem TB/lượt"],
        [[_esc(r["nhom"]), _so(r["so_video"]), _so(r["luot_xem_3s"]),
          _tien(r["giay_xem"]), _tien(r["giay_xem_tb"])]
         for r in x.get("thoi_luong", [])],
        canh_phai={1, 2, 3, 4})
    thoi_luong_bars = _bars(
        [{"nhom": r["nhom"], "lx": r["luot_xem_3s"]} for r in x.get("thoi_luong", [])],
        "nhom", "lx", "so")

    thang_bang = _bang(
        ["Tháng đăng", "Số video", "Lượt xem ≥ 3s", "Tổng giây xem"],
        [[_esc(r["thang"]), _so(r["so_video"]), _so(r["luot_xem_3s"]),
          _tien(r["giay_xem"])] for r in x.get("theo_thang", [])],
        canh_phai={1, 2, 3})
    thang_bars = _bars(
        [{"thang": r["thang"], "lx": r["luot_xem_3s"]} for r in x.get("theo_thang", [])],
        "thang", "lx", "so")

    top_dong = []
    for i, g in enumerate(x.get("top", []), 1):
        top_dong.append([
            _so(i), _esc(g.get("id")), _esc(g.get("ngay_dang")),
            _so(g.get("thoi_luong")), _so(g.get("luot_xem_3s")),
            _so(g.get("luot_xem_1p")), _tien(g.get("giay_xem")),
            _tien(g.get("giay_xem_tb")),
            _so(g.get("cam_xuc")), _so(g.get("binh_luan")),
            _so(g.get("chia_se")),
        ])
    top_bang = _bang(
        ["STT", "ID video", "Ngày đăng", "Dài (giây)", "Xem ≥ 3s",
         "Xem ≥ 1p", "Giây xem", "TB/lượt", "❤️", "💬", "🔁"],
        top_dong, canh_phai={0, 3, 4, 5, 6, 7, 8, 9, 10})

    quoc_gia = x.get("quoc_gia", [])
    qg_bang = _bang(
        ["Quốc gia", "Lượt xem ≥ 3s", "Tỷ trọng"],
        [[_esc(r["quoc_gia"]), _so(r["luot_xem_3s"]), _pct(r["ty_trong"])]
         for r in quoc_gia], canh_phai={1, 2}) if quoc_gia else \
        '<p class="muted">Chưa có dữ liệu quốc gia.</p>'

    # Toàn bộ video có ô tìm kiếm
    ds = []
    for i, g in enumerate(video, 1):
        hay = f'{g.get("id")} {g.get("ngay_dang")} {g.get("thoi_luong")}'.lower()
        ds.append(
            f'<tr data-search="{_esc(hay)}">'
            f'<td class="num">{_so(i)}</td>'
            f'<td>{_esc(g.get("id"))}</td>'
            f'<td>{_esc(g.get("ngay_dang"))}</td>'
            f'<td class="num">{_so(g.get("thoi_luong"))}</td>'
            f'<td class="num">{_so(g.get("luot_xem_3s"))}</td>'
            f'<td class="num">{_so(g.get("luot_xem_1p"))}</td>'
            f'<td class="num">{_tien(g.get("giay_xem"))}</td>'
            f'<td class="num">{_tien(g.get("giay_xem_tb"))}</td>'
            f'<td class="num">{_so(g.get("cam_xuc"))}</td>'
            f'<td class="num">{_so(g.get("binh_luan"))}</td>'
            f'<td class="num">{_so(g.get("chia_se"))}</td>'
            '</tr>')
    tat_ca = (
        '<div class="tools"><input id="mnd-q" placeholder="🔎 Tìm theo ID video, ngày đăng…">'
        f'<p class="muted">Hiển thị <b id="mnd-count">{len(video)}</b> / {len(video)} video.</p></div>'
        '<div class="cd-table-wrap"><table class="cd-table"><thead><tr>'
        '<th class="num">STT</th><th>ID video</th><th>Ngày đăng</th>'
        '<th class="num">Dài (giây)</th><th class="num">Xem ≥ 3s</th>'
        '<th class="num">Xem ≥ 1p</th><th class="num">Giây xem</th>'
        '<th class="num">TB/lượt</th><th class="num">❤️</th>'
        '<th class="num">💬</th><th class="num">🔁</th>'
        '</tr></thead><tbody id="mnd-list">' + "".join(ds) + '</tbody></table></div>')

    noi_dung = f'''
  <header class="head">
    <h1>📹 Phân tích video Meta — {_esc(n.get("trang") or "")}</h1>
    <p>{_so(tq.get("so_video"))} video · đăng từ {_esc(x.get("nguon", {}).get("tu_ngay") or "—")}
       đến {_esc(x.get("nguon", {}).get("den_ngay") or "—")} ·
       xuất lúc {_esc(n.get("xuat_luc") or "")}</p>
    <p>🟤 Nguồn: {_esc(x.get("nguon", {}).get("tep") or "")}</p>
  </header>
{stats}
  <section class="card">
    <h2>🧠 1. Nhận xét nhanh</h2>
    {_nhan_xet_block(x.get("nhan_xet", []))}
  </section>

  <section class="card">
    <h2>🧭 2. Nguồn lượt xem (giây xem)</h2>
    <div class="grid2">
      <div>{nguon_bars}</div>
      <div>{nguon_bang}</div>
    </div>
    <div class="note">🟡 Phần lớn thời gian xem đến từ bài viết đã quảng cáo → nội dung
      sống chủ yếu nhờ ngân sách quảng cáo, cần tăng lượng xem tự nhiên (đề xuất, người theo dõi).</div>
  </section>

  <div class="grid2">
    <section class="card">
      <h2>⏱ 3. Nhóm theo thời lượng video</h2>
      {thoi_luong_bars}
      <div style="margin-top:10px">{thoi_luong_bang}</div>
    </section>
    <section class="card">
      <h2>🗓 4. Theo tháng đăng</h2>
      {thang_bars}
      <div style="margin-top:10px">{thang_bang}</div>
    </section>
  </div>

  <section class="card">
    <h2>⭐ 5. Top 10 video xem nhiều nhất</h2>
    {top_bang}
  </section>

  <section class="card">
    <h2>👥 6. Khán giả</h2>
    <div class="grid2">
      <div>
        <h3 style="font-size:15px;margin:0 0 6px">🔵 Nhân khẩu (lượt xem ≥ 3 giây)</h3>
        {_nhan_khau_bars(x.get("nhan_khau", {}))}
        <div style="margin-top:10px">{_nhan_khau_bang(x.get("nhan_khau", {}))}</div>
      </div>
      <div>
        <h3 style="font-size:15px;margin:0 0 6px">🌍 Quốc gia</h3>
        {qg_bang}
      </div>
    </div>
  </section>

  <details class="card sec">
    <summary>📉 7. Tỷ lệ giữ chân người xem theo quãng</summary>
    {_giu_chan_html(x.get("giu_chan", []))}
  </details>

  <details class="card sec" open>
    <summary>📋 8. Toàn bộ {len(video)} video</summary>
    {tat_ca}
  </details>

  <div class="pagebar">
    <a class="btn" href="/api/meta-video" target="_blank" rel="noopener">🧩 Xem JSON</a>
    <a class="btn" href="/meta-thanh-toan">💳 Trang thanh toán Meta</a>
    <a class="btn" href="/meta-bai-viet">📝 Trang bài viết Meta</a>
    <a class="btn" href="/meta-trang">📈 Trang Page theo ngày</a>
  </div>
  <p class="foot">Nguồn: 3 file CSV Meta Business Suite · báo cáo Google Sheet
    <i>Bao_Cao_Meta_Video</i> · 🔒 Liên kết riêng tư, vui lòng không chia sẻ công khai.</p>'''
    return _trang_vo("/meta-video", noi_dung, f"Phân tích video Meta — {n.get('trang') or ''}")


# ----------------------------- Trang BÀI VIẾT -----------------------------
def _trang_bai_viet(d: dict) -> str:
    n = d.get("nguon", {})
    x = d.get("bai_viet", {})
    tq = x.get("tong_quan", {})
    bai = x.get("bai_viet", [])

    stats = f'''
  <div class="stats">
    <div class="stat"><b>{_so(tq.get("so_bai"))}</b><span>📝 Số bài viết</span></div>
    <div class="stat"><b>{_so(tq.get("luot_xem"))}</b><span>🔵 Lượt xem</span></div>
    <div class="stat"><b>{_so(tq.get("nguoi_xem"))}</b><span>👥 Người xem</span></div>
    <div class="stat"><b>{_so(tq.get("click"))}</b><span>🟠 Tổng lượt click</span></div>
    <div class="stat"><b>{_so(tq.get("click_lien_ket"))}</b><span>🟢 Click vào liên kết</span></div>
    <div class="stat"><b>{_tien(tq.get("gio_xem"))} giờ</b><span>🟢 Tổng thời gian xem</span></div>
    <div class="stat"><b>{_so(tq.get("tuong_tac"))}</b><span>🟢 Tương tác (❤️ {_so(tq.get("cam_xuc"))} · 💬 {_so(tq.get("binh_luan"))} · 🔁 {_so(tq.get("chia_se"))})</span></div>
    <div class="stat"><b>{_pct(tq.get("ty_le_click_lien_ket"))}</b><span>🟡 Tỷ lệ click liên kết / lượt xem</span></div>
  </div>'''

    nguon_lx = x.get("theo_nguon_xem", [])
    nguon_lx_bang = _bang(
        ["Nguồn lượt xem", "Lượt xem", "Tỷ trọng"],
        [[_esc(u["nguon"]), _so(u["luot_xem"]), _pct(u["ty_trong"])] for u in nguon_lx],
        canh_phai={1, 2})
    nguon_lx_bars = _bars(
        [{"nguon": u["nguon"], "lx": u["luot_xem"]} for u in nguon_lx],
        "nguon", "lx", "so")
    nguon_giay = _bang(
        ["Nguồn (giây xem)", "Giây xem", "Tỷ trọng"],
        [[_esc(u["nguon"]), _tien(u["giay_xem"]), _pct(u["ty_trong"])]
         for u in x.get("nguon_xem", [])], canh_phai={1, 2})

    loai_bang = _bang(
        ["Loại bài", "Số bài", "Lượt xem", "Tổng giây xem", "Tương tác",
         "Click liên kết"],
        [[_esc(r["loai_bai"]), _so(r["so_bai"]), _so(r["luot_xem"]),
          _tien(r["giay_xem"]), _so(r["tuong_tac"]), _so(r["click_lien_ket"])]
         for r in x.get("theo_loai", [])],
        canh_phai={1, 2, 3, 4, 5})

    thang_bang = _bang(
        ["Tháng đăng", "Số bài", "Lượt xem", "Tương tác", "Click liên kết"],
        [[_esc(r["thang"]), _so(r["so_bai"]), _so(r["luot_xem"]),
          _so(r["tuong_tac"]), _so(r["click_lien_ket"])]
         for r in x.get("theo_thang", [])], canh_phai={1, 2, 3, 4})
    thang_bars = _bars(
        [{"thang": r["thang"], "lx": r["luot_xem"]} for r in x.get("theo_thang", [])],
        "thang", "lx", "so")

    top_dong = []
    for i, g in enumerate(x.get("top", []), 1):
        link = g.get("lien_ket") or ""
        link_html = (f'<a href="{_esc(link)}" target="_blank" rel="noopener">Mở bài →</a>'
                     if link else "")
        top_dong.append([
            _so(i), _esc(g.get("ngay_dang")), _esc(g.get("loai_bai")),
            _so(g.get("luot_xem")), _so(g.get("nguoi_xem")),
            _so(g.get("click_lien_ket")), _so(g.get("tuong_tac")),
            _tien(g.get("giay_xem_tb")), link_html,
        ])
    top_bang = _bang(
        ["STT", "Ngày đăng", "Loại", "Lượt xem", "Người xem", "Click link",
         "Tương tác", "TB giây/lượt", "Liên kết"],
        top_dong, canh_phai={0, 3, 4, 5, 6, 7})

    quoc_gia = x.get("quoc_gia", [])
    qg_bang = _bang(
        ["Quốc gia", "Lượt xem ≥ 3s", "Tỷ trọng"],
        [[_esc(r["quoc_gia"]), _so(r["luot_xem_3s"]), _pct(r["ty_trong"])]
         for r in quoc_gia], canh_phai={1, 2}) if quoc_gia else \
        '<p class="muted">Chưa có dữ liệu quốc gia.</p>'

    ds = []
    for i, g in enumerate(bai, 1):
        link = g.get("lien_ket") or ""
        link_html = (f'<a href="{_esc(link)}" target="_blank" rel="noopener">Mở →</a>'
                     if link else "")
        hay = (f'{g.get("id")} {g.get("ngay_dang")} {g.get("loai_bai")} '
               f'{g.get("tieu_de")} {g.get("noi_dung")}').lower()
        ds.append(
            f'<tr data-search="{_esc(hay)}">'
            f'<td class="num">{_so(i)}</td>'
            f'<td>{_esc(g.get("ngay_dang"))}</td>'
            f'<td>{_esc(g.get("loai_bai"))}</td>'
            f'<td class="num">{_so(g.get("luot_xem"))}</td>'
            f'<td class="num">{_so(g.get("nguoi_xem"))}</td>'
            f'<td class="num">{_so(g.get("luot_xem_3s"))}</td>'
            f'<td class="num">{_tien(g.get("giay_xem"))}</td>'
            f'<td class="num">{_so(g.get("click"))}</td>'
            f'<td class="num">{_so(g.get("click_lien_ket"))}</td>'
            f'<td class="num">{_so(g.get("cam_xuc"))}</td>'
            f'<td class="num">{_so(g.get("binh_luan"))}</td>'
            f'<td class="num">{_so(g.get("chia_se"))}</td>'
            f'<td>{link_html}</td>'
            '</tr>')
    tat_ca = (
        '<div class="tools"><input id="mnd-q" placeholder="🔎 Tìm theo ngày, loại bài, tiêu đề…">'
        f'<p class="muted">Hiển thị <b id="mnd-count">{len(bai)}</b> / {len(bai)} bài.</p></div>'
        '<div class="cd-table-wrap"><table class="cd-table"><thead><tr>'
        '<th class="num">STT</th><th>Ngày đăng</th><th>Loại</th>'
        '<th class="num">Lượt xem</th><th class="num">Người xem</th>'
        '<th class="num">Xem ≥ 3s</th><th class="num">Giây xem</th>'
        '<th class="num">Click</th><th class="num">Click link</th>'
        '<th class="num">❤️</th><th class="num">💬</th><th class="num">🔁</th>'
        '<th>Liên kết</th>'
        '</tr></thead><tbody id="mnd-list">' + "".join(ds) + '</tbody></table></div>')

    noi_dung = f'''
  <header class="head">
    <h1>📝 Phân tích bài viết Meta — {_esc(n.get("trang") or "")}</h1>
    <p>{_so(tq.get("so_bai"))} bài viết · đăng từ {_esc(x.get("nguon", {}).get("tu_ngay") or "—")}
       đến {_esc(x.get("nguon", {}).get("den_ngay") or "—")} ·
       xuất lúc {_esc(n.get("xuat_luc") or "")}</p>
    <p>🟤 Nguồn: {_esc(x.get("nguon", {}).get("tep") or "")}</p>
  </header>
{stats}
  <section class="card">
    <h2>🧠 1. Nhận xét nhanh</h2>
    {_nhan_xet_block(x.get("nhan_xet", []))}
  </section>

  <section class="card">
    <h2>🧭 2. Nguồn lượt xem: tự nhiên hay quảng cáo</h2>
    <div class="grid2">
      <div>{nguon_lx_bars}</div>
      <div>{nguon_lx_bang}</div>
    </div>
    <h3 style="font-size:15px;margin:12px 0 6px">🔵 Thời gian xem theo nguồn</h3>
    {nguon_giay}
  </section>

  <div class="grid2">
    <section class="card">
      <h2>🗂 3. Theo loại bài</h2>
      {loai_bang}
    </section>
    <section class="card">
      <h2>🗓 4. Theo tháng đăng</h2>
      {thang_bars}
      <div style="margin-top:10px">{thang_bang}</div>
    </section>
  </div>

  <section class="card">
    <h2>⭐ 5. Top 10 bài viết xem nhiều nhất</h2>
    {top_bang}
  </section>

  <section class="card">
    <h2>👥 6. Khán giả</h2>
    <div class="grid2">
      <div>
        <h3 style="font-size:15px;margin:0 0 6px">🔵 Nhân khẩu (lượt xem ≥ 3 giây)</h3>
        {_nhan_khau_bars(x.get("nhan_khau", {}))}
        <div style="margin-top:10px">{_nhan_khau_bang(x.get("nhan_khau", {}))}</div>
      </div>
      <div>
        <h3 style="font-size:15px;margin:0 0 6px">🌍 Quốc gia</h3>
        {qg_bang}
      </div>
    </div>
  </section>

  <details class="card sec">
    <summary>📉 7. Tỷ lệ giữ chân người xem theo quãng</summary>
    {_giu_chan_html(x.get("giu_chan", []))}
  </details>

  <details class="card sec" open>
    <summary>📋 8. Toàn bộ {len(bai)} bài viết</summary>
    {tat_ca}
  </details>

  <div class="pagebar">
    <a class="btn" href="/api/meta-bai-viet" target="_blank" rel="noopener">🧩 Xem JSON</a>
    <a class="btn" href="/meta-video">📹 Trang video Meta</a>
    <a class="btn" href="/meta-trang">📈 Trang Page theo ngày</a>
    <a class="btn" href="/meta-thanh-toan">💳 Trang thanh toán Meta</a>
  </div>
  <p class="foot">Nguồn: 3 file CSV Meta Business Suite · báo cáo Google Sheet
    <i>Bao_Cao_Meta_Bai_Viet</i> · 🔒 Liên kết riêng tư, vui lòng không chia sẻ công khai.</p>'''
    return _trang_vo("/meta-bai-viet", noi_dung,
                     f"Phân tích bài viết Meta — {n.get('trang') or ''}")


# ----------------------------- Trang PAGE -----------------------------
def _trang_trang(d: dict) -> str:
    n = d.get("nguon", {})
    x = d.get("trang", {})
    tq = x.get("tong_quan", {})
    cao_nhat = tq.get("ngay_cao_nhat") or {}

    stats = f'''
  <div class="stats">
    <div class="stat"><b>{_so(tq.get("so_ngay"))}</b><span>📅 Số ngày dữ liệu</span></div>
    <div class="stat"><b>{_so(tq.get("tuong_tac"))}</b><span>🟢 Tổng lượt tương tác</span></div>
    <div class="stat"><b>{_so(tq.get("ngay_co_tuong_tac"))}</b><span>🟡 Ngày có tương tác</span></div>
    <div class="stat"><b>{_tien(tq.get("tb_ngay_co_tuong_tac"))}</b><span>🔵 TB tương tác / ngày có</span></div>
    <div class="stat"><b>{_so(cao_nhat.get("tuong_tac"))}</b><span>🔴 Ngày cao nhất ({_esc(cao_nhat.get("ngay") or "—")})</span></div>
    <div class="stat"><b>{_tien(tq.get("thu_nhap"))} USD</b><span>🟤 Thu nhập ước tính</span></div>
    <div class="stat"><b>{_so(tq.get("phan_hoi_tieu_cuc"))}</b><span>🟢 Phản hồi tiêu cực</span></div>
    <div class="stat"><b>{_esc(tq.get("tu_ngay") or "—")}</b><span>🔵 Từ ngày</span></div>
  </div>'''

    thang_bang = _bang(
        ["Tháng", "Số ngày", "Ngày có tương tác", "Tổng tương tác", "Thu nhập (USD)"],
        [[_esc(r["thang"]), _so(r["so_ngay"]), _so(r["ngay_co_tuong_tac"]),
          _so(r["tuong_tac"]), _tien(r["thu_nhap"])]
         for r in x.get("theo_thang", [])], canh_phai={1, 2, 3, 4})
    thang_bars = _bars(
        [{"thang": r["thang"], "tt": r["tuong_tac"]} for r in x.get("theo_thang", [])],
        "thang", "tt", "so")

    top_dong = [
        [_so(i), _esc(r["ngay"]), _so(r["tuong_tac"])]
        for i, r in enumerate(x.get("top_ngay", []), 1)]
    top_bang = _bang(["STT", "Ngày", "Lượt tương tác"], top_dong,
                     canh_phai={0, 2})

    ds = []
    for i, r in enumerate(x.get("theo_ngay", []), 1):
        hay = r.get("ngay", "").lower()
        ds.append(
            f'<tr data-search="{_esc(hay)}">'
            f'<td class="num">{_so(i)}</td>'
            f'<td>{_esc(r.get("ngay"))}</td>'
            f'<td class="num">{_so(r.get("tuong_tac"))}</td>'
            f'<td class="num">{_tien(r.get("thu_nhap_trong_luong"))}</td>'
            f'<td class="num">{_tien(r.get("thu_nhap_sao"))}</td>'
            f'<td class="num">{_so(r.get("phan_hoi_tieu_cuc"))}</td>'
            '</tr>')
    tat_ca = (
        '<div class="tools"><input id="mnd-q" placeholder="🔎 Tìm theo ngày (vd 12/2026)…">'
        f'<p class="muted">Hiển thị <b id="mnd-count">{len(ds)}</b> / {len(ds)} ngày.</p></div>'
        '<div class="cd-table-wrap"><table class="cd-table"><thead><tr>'
        '<th class="num">STT</th><th>Ngày</th><th class="num">Lượt tương tác</th>'
        '<th class="num">Thu nhập trong luồng (USD)</th>'
        '<th class="num">Thu nhập từ Sao (USD)</th>'
        '<th class="num">Phản hồi tiêu cực</th>'
        '</tr></thead><tbody id="mnd-list">' + "".join(ds) + '</tbody></table></div>')

    noi_dung = f'''
  <header class="head">
    <h1>📈 Phân tích Page Meta theo ngày — {_esc(n.get("trang") or "")}</h1>
    <p>{_so(tq.get("so_ngay"))} ngày · từ {_esc(tq.get("tu_ngay") or "—")}
       đến {_esc(tq.get("den_ngay") or "—")} ·
       xuất lúc {_esc(n.get("xuat_luc") or "")}</p>
    <p>🟤 Nguồn: {_esc(x.get("nguon", {}).get("tep") or "")}</p>
  </header>
{stats}
  <section class="card">
    <h2>🧠 1. Nhận xét nhanh</h2>
    {_nhan_xet_block(x.get("nhan_xet", []))}
  </section>

  <section class="card">
    <h2>🗓 2. Tương tác theo tháng</h2>
    {thang_bars}
    <div style="margin-top:10px">{thang_bang}</div>
    <div class="note">🟡 Phần lớn tháng không có tương tác; tương tác chỉ tập trung ở
      một số ngày có bài đăng. Đây là tương tác tự nhiên của Page, không tính quảng cáo.</div>
  </section>

  <div class="grid2">
    <section class="card">
      <h2>⭐ 3. Top 10 ngày tương tác cao nhất</h2>
      {top_bang}
    </section>
    <section class="card">
      <h2>💰 4. Thu nhập &amp; phản hồi tiêu cực</h2>
      <p>Thu nhập ước tính từ quảng cáo trong luồng: <b>{_tien(tq.get("thu_nhap"))} USD</b></p>
      <p>Tổng số phản hồi tiêu cực: <b>{_so(tq.get("phan_hoi_tieu_cuc"))}</b></p>
      <div class="warn">🔴 Page chưa có thu nhập từ Meta (0 USD). Muốn kiếm tiền cần bật
        chương trình kiếm tiền theo nội dung (in-stream ads / Stars) và đạt đủ điều kiện.</div>
    </section>
  </div>

  <details class="card sec" open>
    <summary>📋 5. Toàn bộ {len(ds)} ngày</summary>
    {tat_ca}
  </details>

  <div class="pagebar">
    <a class="btn" href="/api/meta-trang" target="_blank" rel="noopener">🧩 Xem JSON</a>
    <a class="btn" href="/meta-video">📹 Trang video Meta</a>
    <a class="btn" href="/meta-bai-viet">📝 Trang bài viết Meta</a>
    <a class="btn" href="/meta-thanh-toan">💳 Trang thanh toán Meta</a>
  </div>
  <p class="foot">Nguồn: 3 file CSV Meta Business Suite · báo cáo Google Sheet
    <i>Bao_Cao_Meta_Trang</i> · 🔒 Liên kết riêng tư, vui lòng không chia sẻ công khai.</p>'''
    return _trang_vo("/meta-trang", noi_dung,
                     f"Phân tích Page Meta theo ngày — {n.get('trang') or ''}")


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


def _json_api(data: dict, khoa: str) -> dict:
    x = data.get(khoa, {})
    return {
        "nguon": data.get("nguon", {}),
        "trang": x.get("nguon", {}),
        "tong_quan": x.get("tong_quan", {}),
        "nhan_xet": x.get("nhan_xet", []),
        "nguon_xem": x.get("nguon_xem", []),
        "theo_thang": x.get("theo_thang", []),
        "nhan_khau": x.get("nhan_khau", {}),
        "quoc_gia": x.get("quoc_gia", []),
        "top": x.get("top", []),
        "top_ngay": x.get("top_ngay", []),
        "so_muc": len(x.get(khoa) or x.get("theo_ngay") or []),
    }


def _xac_dinh(path: str) -> tuple[str, bool]:
    """Trả (khoá trang, là_api) hoặc ('', False)."""
    for khoa, info in TRANG.items():
        if path == info["api"] or path.startswith(info["api"] + "/"):
            return khoa, True
        if path in info["alias"] or any(path.startswith(a + "/") for a in info["alias"]):
            return khoa, False
    return "", False


def xu_ly(handler, parsed) -> bool:
    """Gắn vào web_bao_cao.xu_ly. Trả True nếu đã xử lý đường dẫn."""
    path = (parsed.path or "/").rstrip("/") or "/"
    khoa, la_api = _xac_dinh(path)
    if not khoa:
        return False

    try:
        data = _tai_du_lieu()
        if la_api:
            return _gui(handler, 200,
                        json.dumps(_json_api(data, khoa), ensure_ascii=False),
                        "application/json; charset=utf-8")
        if khoa == "video":
            body = _trang_video(data)
        elif khoa == "bai_viet":
            body = _trang_bai_viet(data)
        else:
            body = _trang_trang(data)
        return _gui(handler, 200, body, "text/html; charset=utf-8")
    except Exception as exc:  # noqa: BLE001
        traceback.print_exc()
        body = (
            '<!doctype html><html lang="vi"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>Chưa đọc được dữ liệu</title>'
            f'<style>{CSS}</style></head><body><main class="page">'
            '<header class="head"><h1>🟡 Chưa đọc được dữ liệu nội dung Meta</h1>'
            f'<p>{_esc(str(exc))}</p></header>'
            '<section class="card"><a class="btn" href="/meta-video">↻ Thử lại</a>'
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

    p = argparse.ArgumentParser(description="3 trang phân tích nội dung Meta")
    p.add_argument("--port", type=int, default=8091)
    a = p.parse_args()
    srv = ThreadingHTTPServer(("0.0.0.0", a.port), Handler)
    print(f"🟢 Mở http://127.0.0.1:{a.port}/meta-video")
    srv.serve_forever()
