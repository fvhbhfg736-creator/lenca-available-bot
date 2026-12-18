"""Lưu lượt cảm xúc và danh sách xem sau của khách xem báo cáo.

Dữ liệu lưu trên Google Sheet `Tương tác khách xem báo cáo` (2 tab:
`Lượt thích` và `Xem sau`) để mọi khách đều thấy cùng một trạng thái.

Quy tắc:
    - Mỗi khách (mã khách trên trình duyệt) chọn 1 cảm xúc cho 1 mã nhân viên.
      Bấm lại cảm xúc đó = bỏ; bấm cảm xúc khác = đổi.
    - Mỗi khách có danh sách `Xem sau` riêng (bật/tắt trên từng mã).
    - Sheet chỉ ghi nối thêm dòng (append), khi đọc lấy trạng thái mới nhất
      của từng cặp (mã nhân viên, mã khách).
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from bao_cao_nhan_vien_806 import _SHEET_API_LOCK, _sheets_service

BASE = Path(__file__).resolve().parent
CONFIG = BASE / "tuong_tac_config.json"
SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]
TAB_THICH = "Lượt thích"
TAB_SAU = "Xem sau"
TAB_TRANG = "Trang đã lưu"
CACHE_SECONDS = 12
TZ_MANILA = timezone(timedelta(hours=8))
RE_MA = re.compile(r"^[A-Za-z0-9_-]{1,20}$")
RE_KHACH = re.compile(r"^[A-Za-z0-9_-]{6,48}$")

# mã cảm xúc -> emoji
REACTIONS = {
    "like": "👍",
    "love": "❤️",
    "care": "🥰",
    "haha": "😆",
    "wow": "😮",
}

_LOCK = threading.RLock()
_CACHE = {
    "at": 0.0, "thich": {}, "save": {}, "trang": {},
    "dem_thich": 0, "dem_sau": 0, "dem_trang": 0,
}


def _sid() -> str:
    if CONFIG.exists():
        try:
            sid = json.loads(CONFIG.read_text(encoding="utf-8")).get("id")
            if sid:
                return str(sid).strip()
        except Exception:
            pass
    sid = os.getenv("TUONG_TAC_SHEET_ID", "").strip()
    if not sid:
        raise RuntimeError("Thiếu tuong_tac_config.json (id Google Sheet)")
    return sid


def _svc():
    return _sheets_service(SCOPES)


def _cell(row, i) -> str:
    return str(row[i]) if i < len(row) and row[i] is not None else ""


def _bay_gio() -> str:
    return datetime.now(TZ_MANILA).strftime("%d/%m/%Y %H:%M:%S")


def _doc_tab(svc, tab: str) -> list:
    with _SHEET_API_LOCK:
        return svc.spreadsheets().values().get(
            spreadsheetId=_sid(), range=f"'{tab}'!A2:F50000",
            valueRenderOption="UNFORMATTED_VALUE").execute().get(
                "values", [])


def _tai_lai(force: bool = False) -> None:
    """Đọc 2 tab vào bộ nhớ đệm nếu đã quá CACHE_SECONDS."""
    now = time.time()
    if not force and now - _CACHE["at"] < CACHE_SECONDS:
        return
    try:
        svc = _svc()
        rows_thich = _doc_tab(svc, TAB_THICH)
        rows_sau = _doc_tab(svc, TAB_SAU)
        try:
            rows_trang = _doc_tab(svc, TAB_TRANG)
        except Exception:  # noqa: BLE001
            rows_trang = []
    except Exception as exc:  # noqa: BLE001
        print(f"⚠️ Không đọc được Sheet tương tác: {str(exc)[:120]}")
        _CACHE["at"] = now
        return
    thich = {}
    for row in rows_thich:
        ma = _cell(row, 2).strip()
        khach = _cell(row, 3).strip()
        loai = _cell(row, 4).strip().lower()
        if not ma or not khach:
            continue
        if loai in REACTIONS:
            thich[(ma, khach)] = loai
        else:
            thich.pop((ma, khach), None)
    save = {}
    for row in rows_sau:
        ma = _cell(row, 2).strip()
        khach = _cell(row, 3).strip()
        hanh = _cell(row, 4).strip().lower()
        if not ma or not khach:
            continue
        if hanh == "luu":
            save[(ma, khach)] = _cell(row, 1) or _bay_gio()
        else:
            save.pop((ma, khach), None)
    trang = {}
    for row in rows_trang:
        khach = _cell(row, 2).strip()
        duong_dan = _cell(row, 3).strip()
        tieu_de = _cell(row, 4).strip()
        hanh = _cell(row, 5).strip().lower()
        if not khach or not duong_dan:
            continue
        if hanh == "luu":
            trang[(duong_dan, khach)] = (tieu_de, _cell(row, 1) or _bay_gio())
        else:
            trang.pop((duong_dan, khach), None)
    _CACHE.update({
        "at": now, "thich": thich, "save": save, "trang": trang,
        "dem_thich": len(rows_thich), "dem_sau": len(rows_sau),
        "dem_trang": len(rows_trang),
    })


def _ghi_dong(svc, tab: str, stt: int, ma: str, khach: str, gia_tri: str):
    with _SHEET_API_LOCK:
        svc.spreadsheets().values().append(
            spreadsheetId=_sid(), range=f"'{tab}'!A1",
            valueInputOption="RAW", insertDataOption="INSERT_ROWS",
            body={"values": [[str(stt), _bay_gio(), ma, khach, gia_tri]]}
        ).execute()


def _kiem_tra(ma: str, khach: str) -> None:
    if not RE_MA.match(str(ma or "")):
        raise ValueError("Mã nhân viên không hợp lệ")
    if not RE_KHACH.match(str(khach or "")):
        raise ValueError("Mã khách không hợp lệ")


def _tinh_trang_thai(ma: str, khach: str = "") -> dict:
    counts = {k: 0 for k in REACTIONS}
    cua_toi = ""
    tong = 0
    for (m, v), loai in _CACHE["thich"].items():
        if m != ma:
            continue
        if loai in counts:
            counts[loai] += 1
            tong += 1
        if khach and v == khach:
            cua_toi = loai
    luu_count = 0
    da_luu = False
    for (m, v) in _CACHE["save"]:
        if m != ma:
            continue
        luu_count += 1
        if khach and v == khach:
            da_luu = True
    return {
        "counts": counts, "tong": tong, "cua_toi": cua_toi,
        "luu_count": luu_count, "da_luu": da_luu,
    }


def lay_trang_thai(ma: str, khach: str = "") -> dict:
    ma = str(ma or "").strip()
    with _LOCK:
        _tai_lai()
        return _tinh_trang_thai(ma, khach)


def thich(ma: str, khach: str, loai: str = "") -> dict:
    """Bật/đổi/bỏ cảm xúc của khách cho 1 mã nhân viên."""
    ma = str(ma or "").strip()
    khach = str(khach or "").strip()
    loai = str(loai or "").strip().lower()
    _kiem_tra(ma, khach)
    if loai and loai not in REACTIONS:
        raise ValueError("Cảm xúc không hợp lệ")
    with _LOCK:
        _tai_lai()
        hien_tai = _CACHE["thich"].get((ma, khach), "")
        moi = "" if loai == hien_tai else loai
        try:
            svc = _svc()
            _ghi_dong(svc, TAB_THICH, _CACHE["dem_thich"] + 1,
                      ma, khach, moi)
            _CACHE["dem_thich"] += 1
        except Exception as exc:  # noqa: BLE001
            print(f"⚠️ Không ghi được lượt thích: {str(exc)[:120]}")
            raise
        if moi:
            _CACHE["thich"][(ma, khach)] = moi
        else:
            _CACHE["thich"].pop((ma, khach), None)
        return _tinh_trang_thai(ma, khach)


def luu_xem_sau(ma: str, khach: str, hanh_dong: str = "") -> dict:
    """Bật/tắt lưu xem sau; hanh_dong rỗng = đảo trạng thái."""
    ma = str(ma or "").strip()
    khach = str(khach or "").strip()
    hanh_dong = str(hanh_dong or "").strip().lower()
    _kiem_tra(ma, khach)
    if hanh_dong not in ("", "luu", "bo"):
        raise ValueError("Hành động không hợp lệ")
    with _LOCK:
        _tai_lai()
        dang_luu = (ma, khach) in _CACHE["save"]
        moi = (not dang_luu) if hanh_dong == "" else (hanh_dong == "luu")
        if moi != dang_luu:
            try:
                svc = _svc()
                _ghi_dong(svc, TAB_SAU, _CACHE["dem_sau"] + 1,
                          ma, khach, "luu" if moi else "bo")
                _CACHE["dem_sau"] += 1
            except Exception as exc:  # noqa: BLE001
                print(f"⚠️ Không ghi được xem sau: {str(exc)[:120]}")
                raise
            if moi:
                _CACHE["save"][(ma, khach)] = _bay_gio()
            else:
                _CACHE["save"].pop((ma, khach), None)
        return _tinh_trang_thai(ma, khach)


def ds_da_luu(khach: str) -> list[str]:
    khach = str(khach or "").strip()
    if not RE_KHACH.match(khach):
        return []
    with _LOCK:
        _tai_lai()
        muc = [(m, luc) for (m, v), luc in _CACHE["save"].items()
               if v == khach]
    muc.sort(key=lambda x: x[1], reverse=True)
    return [m for m, _ in muc]


def luu_trang(khach: str, duong_dan: str, tieu_de: str = "") -> dict:
    """Bật/tắt lưu trang hiện tại vào bộ sưu tập của khách."""
    khach = str(khach or "").strip()
    duong_dan = str(duong_dan or "").strip()[:300]
    tieu_de = str(tieu_de or "").strip()[:160]
    if not RE_KHACH.match(khach):
        raise ValueError("Mã khách không hợp lệ")
    if not duong_dan.startswith("/"):
        raise ValueError("Đường dẫn không hợp lệ")
    with _LOCK:
        _tai_lai()
        dang = (duong_dan, khach) in _CACHE["trang"]
        moi = not dang
        if moi != dang:
            try:
                svc = _svc()
                with _SHEET_API_LOCK:
                    svc.spreadsheets().values().append(
                        spreadsheetId=_sid(), range=f"'{TAB_TRANG}'!A1",
                        valueInputOption="RAW",
                        insertDataOption="INSERT_ROWS",
                        body={"values": [[str(_CACHE["dem_trang"] + 1),
                                          _bay_gio(), khach, duong_dan,
                                          tieu_de, "luu" if moi else "bo"]]}
                    ).execute()
                _CACHE["dem_trang"] += 1
            except Exception as exc:  # noqa: BLE001
                print(f"⚠️ Không ghi được trang đã lưu: {str(exc)[:120]}")
                raise
            if moi:
                _CACHE["trang"][(duong_dan, khach)] = (tieu_de, _bay_gio())
            else:
                _CACHE["trang"].pop((duong_dan, khach), None)
        so_trang = sum(1 for (_, v) in _CACHE["trang"] if v == khach)
        return {"trang_da_luu": moi, "so_trang": so_trang,
                "duong_dan": duong_dan}


def ds_trang(khach: str) -> list[dict]:
    khach = str(khach or "").strip()
    if not RE_KHACH.match(khach):
        return []
    with _LOCK:
        _tai_lai()
        muc = [{"duong_dan": p, "tieu_de": td, "luc": luc}
               for (p, v), (td, luc) in _CACHE["trang"].items()
               if v == khach]
    muc.sort(key=lambda x: x["luc"], reverse=True)
    return muc


def da_luu_trang(khach: str, duong_dan: str) -> bool:
    khach = str(khach or "").strip()
    if not RE_KHACH.match(khach):
        return False
    with _LOCK:
        _tai_lai()
        return (duong_dan, khach) in _CACHE["trang"]
