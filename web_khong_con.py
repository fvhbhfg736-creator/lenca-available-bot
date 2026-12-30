"""Trang web: nhân viên đang lên ca (Available) và không có con.

ĐƯỜNG DẪN:
    /len-ca-khong-con?tg=23h   -> danh sách cập nhật trong 23 giờ (mặc định)
    /len-ca-khong-con?tg=36h   -> danh sách cập nhật trong 36 giờ
    /len-ca-khong-con?tg=all   -> tất cả
    /api/len-ca-khong-con      -> JSON

NGUỒN DỮ LIỆU:
    - Trạng thái lên ca : du_lieu_len_ca.tong_hop() (tab update_attendance),
      cùng nguồn với trang chủ lenca-available-bot.
    - Số con            : tab SERVICE LIST, cột L "Bao nhiêu đứa con"
      (bản ghi mới nhất theo từng mã, lấy qua bao_cao_nhan_vien_806).
"""

from __future__ import annotations

import html
import json
import re
import traceback
from datetime import datetime
from urllib.parse import parse_qs

DANH_MUC = ("/len-ca-khong-con", "/khong-con", "/available-khong-con")
TG_HOP_LE = ("23h", "36h", "all")
TG_MAC_DINH = "23h"

KHONG_CON = "không có con"

MAU_KHONG = (r"^(no|none|nonee|non|not havw)\b",)
MAU_CON = (
    r"\bno baby\b", r"\bno child", r"\bno kid\b", r"\bno have\b",
    r"\bdont have\b", r"\bdon['’]t have\b", r"\bhaven['’]?t\b",
    r"\bi have no\b", r"không có", r"không", r"chưa",
)

TEXT = {
    "vi": {
        "title": "Đang lên ca + không có con — Báo cáo nhân viên",
        "h1": "👶 Nhân viên đang lên ca và không có con",
        "desc": "Lấy từ trạng thái 🟢 Available (tab update_attendance) và cột "
                "“Bao nhiêu đứa con” trong tab SERVICE LIST (bản ghi mới nhất). "
                "Chọn mốc thời gian cập nhật: trong 23 giờ hoặc trong 36 giờ.",
        "stat_avail": "Đang lên ca (Available)",
        "stat_kc": "Đang lên ca + không có con",
        "stat_23": "Cập nhật trong 23 giờ",
        "stat_36": "Cập nhật trong 36 giờ",
        "tg_all": "♾️ Tất cả",
        "tg_23h": "⏱️ Trong 23 giờ",
        "tg_36h": "⏱️ Trong 36 giờ",
        "mo_ta_all": "tất cả thời gian",
        "mo_ta_23h": "trong 23 giờ qua",
        "mo_ta_36h": "trong 36 giờ qua",
        "col_stt": "STT", "col_code": "Mã nhân viên",
        "col_loc": "Địa điểm", "col_time": "Cập nhật lúc",
        "col_con": "Số con (nguyên văn)", "col_view": "Báo cáo",
        "view": "📄 Xem báo cáo →",
        "empty": "Không có nhân viên đang lên ca không có con trong mốc thời gian này.",
        "note": "Hiển thị <b id=\"kc-count\">{n}</b> / {tong} nhân viên đang lên ca "
                "không có con ({mo_ta}).",
        "search_ph": "🔎 Tìm mã, địa điểm...",
        "luc_lay": "Lấy lúc {luc}",
        "stale": "⚠️ Quá 24 giờ chưa cập nhật",
        "btn_csv": "⬇️ Xuất CSV",
        "foot": "🔒 Liên kết riêng tư — vui lòng không chia sẻ công khai.",
    },
    "en": {
        "title": "Available + no kids — Staff report",
        "h1": "👶 Available staff with no children",
        "desc": "From 🟢 Available status (update_attendance tab) and the "
                "“How many children” column in SERVICE LIST (latest record). "
                "Choose recency: last 23 hours or last 36 hours.",
        "stat_avail": "Available",
        "stat_kc": "Available + no children",
        "stat_23": "Updated in last 23 hours",
        "stat_36": "Updated in last 36 hours",
        "tg_all": "♾️ All time",
        "tg_23h": "⏱️ Last 23 hours",
        "tg_36h": "⏱️ Last 36 hours",
        "mo_ta_all": "all time",
        "mo_ta_23h": "last 23 hours",
        "mo_ta_36h": "last 36 hours",
        "col_stt": "No.", "col_code": "Staff code",
        "col_loc": "Location", "col_time": "Updated at",
        "col_con": "Children (original)", "col_view": "Report",
        "view": "📄 View report →",
        "empty": "No available staff without children in this period.",
        "note": "Showing <b id=\"kc-count\">{n}</b> / {tong} available staff "
                "with no children ({mo_ta}).",
        "search_ph": "🔎 Search code, location...",
        "luc_lay": "Loaded at {luc}",
        "stale": "⚠️ No update for over 24 hours",
        "btn_csv": "⬇️ Export CSV",
        "foot": "🔒 Private link — please do not share publicly.",
    },
    "zh": {
        "title": "在岗且无孩子 — 员工报告",
        "h1": "👶 在岗且无孩子的员工",
        "desc": "来自 🟢 Available 状态（update_attendance 表）和 SERVICE LIST "
                "表的“Bao nhiêu đứa con”列（最新记录）。选择更新时间范围：23 小时或 36 小时。",
        "stat_avail": "在岗 (Available)",
        "stat_kc": "在岗且无孩子",
        "stat_23": "23 小时内更新",
        "stat_36": "36 小时内更新",
        "tg_all": "♾️ 全部时间",
        "tg_23h": "⏱️ 23 小时内",
        "tg_36h": "⏱️ 36 小时内",
        "mo_ta_all": "全部时间",
        "mo_ta_23h": "过去 23 小时",
        "mo_ta_36h": "过去 36 小时",
        "col_stt": "序号", "col_code": "员工编号",
        "col_loc": "地点", "col_time": "更新时间",
        "col_con": "孩子数量（原文）", "col_view": "报告",
        "view": "📄 查看报告 →",
        "empty": "此时间段内没有在岗且无孩子的员工。",
        "note": "显示 <b id=\"kc-count\">{n}</b> / {tong} 名在岗且无孩子的员工（{mo_ta}）。",
        "search_ph": "🔎 搜索编号、地点...",
        "luc_lay": "读取时间 {luc}",
        "stale": "⚠️ 超过24小时未更新",
        "btn_csv": "⬇️ 导出 CSV",
        "foot": "🔒 私人链接 — 请勿公开分享。",
    },
    "ko": {
        "title": "근무 가능 · 아이 없음 — 직원 보고서",
        "h1": "👶 근무 가능하고 아이가 없는 직원",
        "desc": "🟢 Available 상태(update_attendance 시트)와 SERVICE LIST 시트의 "
                "“Bao nhiêu đứa con” 열(최신 기록)에서 가져옵니다. "
                "업데이트 시간 범위를 선택하세요: 최근 23시간 또는 36시간.",
        "stat_avail": "근무 가능 (Available)",
        "stat_kc": "근무 가능 · 아이 없음",
        "stat_23": "23시간 내 업데이트",
        "stat_36": "36시간 내 업데이트",
        "tg_all": "♾️ 전체 기간",
        "tg_23h": "⏱️ 최근 23시간",
        "tg_36h": "⏱️ 최근 36시간",
        "mo_ta_all": "전체 기간",
        "mo_ta_23h": "최근 23시간",
        "mo_ta_36h": "최근 36시간",
        "col_stt": "번호", "col_code": "직원 번호",
        "col_loc": "지역", "col_time": "업데이트 시간",
        "col_con": "자녀 수 (원문)", "col_view": "보고서",
        "view": "📄 보고서 보기 →",
        "empty": "이 기간에 근무 가능하고 아이가 없는 직원이 없습니다.",
        "note": "표시 <b id=\"kc-count\">{n}</b> / {tong}명 근무 가능 · 아이 없음 ({mo_ta}).",
        "search_ph": "🔎 번호, 지역 검색...",
        "luc_lay": "읽은 시각 {luc}",
        "stale": "⚠️ 24시간 이상 업데이트 없음",
        "btn_csv": "⬇️ CSV 내보내기",
        "foot": "🔒 비공개 링크 — 공개적으로 공유하지 마세요.",
    },
}

JS_TABLE = """
<script>
(function(){
  var q = document.getElementById('kc-q');
  var rows = document.querySelectorAll('#kc-table tbody tr');
  var count = document.getElementById('kc-count');
  if(!q || !count) return;
  q.addEventListener('input', function(){
    var kw = (q.value || '').trim().toLowerCase();
    var n = 0;
    for(var i = 0; i < rows.length; i++){
      var hay = (rows[i].getAttribute('data-search') || '');
      var ok = !kw || hay.indexOf(kw) >= 0;
      rows[i].style.display = ok ? '' : 'none';
      if(ok) n++;
    }
    count.textContent = n;
  });
})();
</script>
"""

CSS_THEM = """
<style>
.kc-table-wrap{overflow-x:auto;border:1px solid var(--line);border-radius:12px}
.kc-table{width:100%;border-collapse:collapse;font-size:14px}
.kc-table th{background:#faf2f2;color:#7a060c;text-align:left;padding:9px 12px;
  border-bottom:1px solid var(--line);white-space:nowrap}
.kc-table td{padding:9px 12px;border-bottom:1px solid #f0f0f0;vertical-align:top}
.kc-table tr:last-child td{border-bottom:0}
.kc-table td.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.kc-warn{color:#a80810;font-weight:600;white-space:nowrap}
.kc-time{white-space:nowrap}
.kc-btn{display:inline-block;border:1px solid var(--line);background:#fff;
  color:var(--primary);border-radius:999px;padding:6px 12px;font-size:13px;
  font-weight:600;margin-right:6px}
.kc-btn.active{background:var(--primary);color:#fff;border-color:var(--primary)}
.kc-note{color:var(--muted);font-size:13px;margin:8px 0 0}
</style>
"""


def _esc(val) -> str:
    return html.escape("" if val is None else str(val), quote=True)


def _texts(lang: str) -> dict:
    return TEXT.get(lang, TEXT["vi"])


def phan_loai_con(gia_tri: str):
    """Phân loại câu trả lời số con: trả (nhóm, số con, nguyên văn)."""
    v = str(gia_tri or "").strip()
    if not v:
        return "chưa rõ", None, v
    tho = v.lower()
    m = re.search(r"\d+", tho)
    if m:
        so = int(m.group(0))
        return (KHONG_CON, 0, v) if so == 0 else ("có con", so, v)
    for mau in MAU_KHONG:
        if re.match(mau, tho):
            return KHONG_CON, 0, v
    if any(re.search(mau, tho) for mau in MAU_CON):
        return KHONG_CON, 0, v
    if tho in ("one", "one baby"):
        return "có con", 1, v
    if tho == "twine":
        return "có con", 2, v
    return "chưa rõ", None, v


def _lay_hoso(bang: dict, code: str):
    khoa = [code]
    if code.isdigit():
        khoa += [code.zfill(3), str(int(code))]
    for k in khoa:
        if k in bang:
            return bang[k]
    return None


def lay_du_lieu() -> dict:
    """Đọc trạng thái Available + số con; trả dữ liệu cho trang và API."""
    import du_lieu_len_ca
    from bao_cao_nhan_vien_806 import _lay_bang_theo_ma

    ds, _ = du_lieu_len_ca.tong_hop()
    now = datetime.now(du_lieu_len_ca.TZ_MANILA).replace(tzinfo=None)
    bang = _lay_bang_theo_ma()
    avail = [nv for nv in ds if nv.get("status_key") == "available"]
    khong_con = []
    for nv in avail:
        item = _lay_hoso(bang, nv["code"])
        if not item:
            continue
        row = item[1]
        nguyen_van = str(row[11] if len(row) > 11 else "").strip()
        nhom, _so, _ = phan_loai_con(nguyen_van)
        if nhom != KHONG_CON:
            continue
        last = nv.get("last_dt")
        tuoi = None
        if last is not None:
            tuoi = (now - last).total_seconds() / 3600.0
        khong_con.append({
            "code": nv["code"],
            "location": nv.get("location") or "—",
            "luc": last.strftime("%d/%m/%Y %H:%M") if last else "—",
            "tuoi_gio": tuoi,
            "nguyen_van": nguyen_van,
            "stale": bool(nv.get("stale")),
        })
    khong_con.sort(key=lambda x: (
        not x["code"].isdigit(),
        int(x["code"]) if x["code"].isdigit() else x["code"]))
    return {
        "luc_lay": now.strftime("%d/%m/%Y %H:%M"),
        "tong_available": len(avail),
        "khong_con": khong_con,
        "n23": sum(1 for x in khong_con
                   if x["tuoi_gio"] is not None and x["tuoi_gio"] <= 23),
        "n36": sum(1 for x in khong_con
                   if x["tuoi_gio"] is not None and x["tuoi_gio"] <= 36),
    }


def _loc_theo_tg(items, tg: str):
    if tg == "23h":
        return [x for x in items
                if x["tuoi_gio"] is not None and x["tuoi_gio"] <= 23]
    if tg == "36h":
        return [x for x in items
                if x["tuoi_gio"] is not None and x["tuoi_gio"] <= 36]
    return list(items)


def _trang(d: dict, tg: str, lang: str) -> str:
    import web_bao_cao as wbc

    t = _texts(lang)
    items = _loc_theo_tg(d["khong_con"], tg)
    tong_kc = len(d["khong_con"])
    rows = []
    for i, x in enumerate(items, start=1):
        canh_bao = (f' <span class="kc-warn">{_esc(t["stale"])}</span>'
                    if x.get("stale") else "")
        rows.append(
            f'<tr data-search="{_esc((x["code"] + " " + x["location"] + " " + x["nguyen_van"]).lower())}">'
            f'<td class="num">{i}</td>'
            f'<td><b>{_esc(x["code"])}</b></td>'
            f'<td>{_esc(x["location"])}</td>'
            f'<td class="kc-time">{_esc(x["luc"])}{canh_bao}</td>'
            f'<td>{_esc(x["nguyen_van"])}</td>'
            f'<td><a href="{_esc(wbc._url("/bao-cao/" + x["code"], lang))}">'
            f'{_esc(t["view"])}</a></td>'
            "</tr>")
    body_rows = "".join(rows) or (
        f'<tr><td colspan="6">{_esc(t["empty"])}</td></tr>')

    def nut(code: str) -> str:
        cls = "kc-btn active" if tg == code else "kc-btn"
        nhan = t["tg_" + code]
        if code == "23h":
            nhan = f'{nhan} ({d["n23"]})'
        elif code == "36h":
            nhan = f'{nhan} ({d["n36"]})'
        else:
            nhan = f'{nhan} ({tong_kc})'
        return (f'<a class="{cls}" href="'
                f'{_esc(wbc._url("/len-ca-khong-con", lang, tg=code))}">'
                f'{_esc(nhan)}</a>')

    tg_html = "".join(nut(c) for c in TG_HOP_LE)
    mo_ta = t["mo_ta_" + tg]
    note_html = t["note"].format(n=len(items), tong=tong_kc, mo_ta=_esc(mo_ta))
    top = wbc._thanh_tren(
        "khong_con", lang,
        lambda code: wbc._url("/len-ca-khong-con", code, tg=tg),
        wbc._url("/len-ca-khong-con", lang, tg=tg))
    return f"""<!doctype html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{_esc(t['title'])}</title>
<style>{wbc.CSS}</style>
{CSS_THEM}
</head>
<body>
<main class="page">
{top}
  <header class="head">
    <h1>{_esc(t['h1'])}</h1>
    <p>{_esc(t['desc'])}</p>
    <p>{_esc(t['luc_lay'].format(luc=d['luc_lay']))}</p>
  </header>
  <div class="stats">
    <span class="stat">{_esc(t['stat_avail'])} <b>{d['tong_available']}</b></span>
    <span class="stat">{_esc(t['stat_kc'])} <b>{tong_kc}</b></span>
    <span class="stat">{_esc(t['stat_23'])} <b>{d['n23']}</b></span>
    <span class="stat">{_esc(t['stat_36'])} <b>{d['n36']}</b></span>
  </div>
  <section class="card">
    <div class="filters no-print" style="margin-top:0">{tg_html}</div>
    <div class="dash-tools" style="margin-top:10px">
      <input id="kc-q" placeholder="{_esc(t['search_ph'])}">
      <a class="kc-btn" href="/len-ca-khong-con.csv?tg={_esc(tg)}&amp;lang={lang}">{_esc(t['btn_csv'])}</a>
    </div>
    <div class="kc-table-wrap">
      <table class="kc-table" id="kc-table">
        <thead><tr>
          <th>{_esc(t['col_stt'])}</th>
          <th>{_esc(t['col_code'])}</th>
          <th>{_esc(t['col_loc'])}</th>
          <th>{_esc(t['col_time'])}</th>
          <th>{_esc(t['col_con'])}</th>
          <th>{_esc(t['col_view'])}</th>
        </tr></thead>
        <tbody>{body_rows}</tbody>
      </table>
    </div>
    <p class="kc-note">{note_html}</p>
  </section>
  <p class="foot">{_esc(t['foot'])}</p>
</main>
{JS_TABLE}
</body>
</html>"""


def _csv(d: dict, tg: str) -> str:
    items = _loc_theo_tg(d["khong_con"], tg)

    def oan(s):
        s = str(s if s is not None else "").replace('"', '""')
        return f'"{s}"' if ("," in s or '"' in s or "\n" in s) else s

    lines = ["STT,Mã nhân viên,Địa điểm,Cập nhật lúc,Số con (nguyên văn)"]
    for i, x in enumerate(items, start=1):
        lines.append(",".join([
            str(i), oan(x["code"]), oan(x["location"]),
            oan(x["luc"]), oan(x["nguyen_van"])]))
    return "\n".join(lines)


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
    la_api = path == "/api/len-ca-khong-con"
    la_csv = path in ("/len-ca-khong-con.csv", "/khong-con.csv")
    la_trang = path in DANH_MUC
    if not (la_trang or la_api or la_csv):
        return False

    q = parse_qs(parsed.query)
    lang = (q.get("lang", ["vi"])[0] or "vi").lower()
    if lang not in ("vi", "en", "zh", "ko"):
        lang = "vi"
    tg = (q.get("tg", [TG_MAC_DINH])[0] or TG_MAC_DINH).strip().lower()
    if tg not in TG_HOP_LE:
        tg = TG_MAC_DINH

    try:
        d = lay_du_lieu()
        if la_api:
            items = _loc_theo_tg(d["khong_con"], tg)
            payload = {
                "tg": tg,
                "luc_lay": d["luc_lay"],
                "tong_available": d["tong_available"],
                "khong_con_tat_ca": len(d["khong_con"]),
                "trong_23_gio": d["n23"],
                "trong_36_gio": d["n36"],
                "so_hien_thi": len(items),
                "danh_sach": items,
            }
            return _gui(handler, 200,
                        json.dumps(payload, ensure_ascii=False),
                        "application/json; charset=utf-8")
        if la_csv:
            return _gui(handler, 200, _csv(d, tg),
                        "text/csv; charset=utf-8")
        return _gui(handler, 200, _trang(d, tg, lang),
                    "text/html; charset=utf-8")
    except Exception as exc:  # noqa: BLE001
        traceback.print_exc()
        t = _texts(lang)
        body = (
            '<!doctype html><html lang="vi"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{_esc(t["title"])}</title>'
            f'<style>{CSS_THEM}</style></head><body><main class="page">'
            f'<header class="head"><h1>{_esc(t["h1"])}</h1>'
            f'<p>{_esc(str(exc))}</p></header>'
            '<section class="card"><a class="kc-btn" href="/">🏠 Trang chủ</a>'
            '<a class="kc-btn" href="/len-ca-khong-con">↻ Thử lại</a>'
            '</section></main></body></html>')
        return _gui(handler, 200, body, "text/html; charset=utf-8")
