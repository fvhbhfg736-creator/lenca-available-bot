"""Tổng hợp danh sách nhân viên, địa điểm, trạng thái và lịch sử lên ca.

NGUỒN:
    - Sheet master `Thông tin Nhân viên`:
        + tab `Nhân viên`          : mã, địa điểm chính thức, username
        + tab `update_attendance`  : lịch sử lên ca (mã, trạng thái, địa điểm,
                                     ngày, giờ)
    - Sheet nguồn `SERVICE LIST`   : mã nào đã có hồ sơ dịch vụ để mở báo cáo.

CÁCH DÙNG:
    from du_lieu_len_ca import tong_hop
    ds, thong_ke = tong_hop()
"""

import json
import os
import time
import threading
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

from bao_cao_nhan_vien_806 import (
    _sheets_service, lay_gia_tri, SID as SOURCE_SID,
)

MASTER_SID = "103uW3heFVkI04ZztceLELQHSRqXJZhX85mkPg6oiIyA"
TAB_NV = "Nhân viên"
TAB_CA = "update_attendance"
SCOPES = ["https://www.googleapis.com/auth/spreadsheets.readonly"]
CACHE_SECONDS = int(os.getenv("WEB_LEN_CA_CACHE_SECONDS", "180"))
TZ_MANILA = timezone(timedelta(hours=8))
QUA_HAN_GIO = 24
BASE_DIR = Path(__file__).resolve().parent
ANH_TG_FILE = BASE_DIR / "anh_telegram_theo_ma.json"
_ANH_TG_CACHE: dict = {"at": 0.0, "data": {}}

_CACHE: dict = {"at": 0.0, "data": None}
_CACHE_LOCK = threading.Lock()

# khóa -> (emoji, nhãn, class CSS)
TRANG_THAI = {
    "available": ("🟢", "Available", "available"),
    "not available": ("🔴", "Not Available", "not-available"),
    "rest 1 hour": ("🟡", "Rest 1 hour", "rest-1"),
    "rest 3 hour": ("🟠", "Rest 3 hour", "rest-3"),
    "off duty": ("⚫", "Off duty", "off-duty"),
    "menstruation": ("🟣", "Menstruation", "menstruation"),
}
KHONG_CO = ("⚪", "Chưa lên ca", "none")


def chuan_ma(value) -> str:
    return str(value or "").strip().removesuffix(".0")


def _svc():
    return _sheets_service(SCOPES)


def _doc(tab: str, rng: str):
    return lay_gia_tri(MASTER_SID, f"'{tab}'!{rng}", SCOPES)


def _doc_ma_nguon() -> set[str]:
    rows = lay_gia_tri(SOURCE_SID, "'SERVICE LIST'!A4:A2000", SCOPES)
    return {chuan_ma(r[0]) for r in rows if r and r[0]}


def doc_nhan_vien() -> dict:
    data = {}
    for r in _doc(TAB_NV, "A2:N"):
        r = r + [""] * 8
        code = chuan_ma(r[0])
        if not code:
            continue
        data[code] = {
            "code": code,
            "location": str(r[1]).strip(),
            "username": str(r[2]).strip(),
            "anh": str(r[5]).strip(),
            "anh_2": str(r[7]).strip(),
        }
    return data


def _doc_thoi_gian(date: str, time_: str):
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M",
                "%m/%d/%Y %H:%M:%S", "%m/%d/%Y %H:%M"):
        try:
            return datetime.strptime(f"{date} {time_}", fmt)
        except ValueError:
            continue
    return None


def doc_len_ca() -> dict:
    hist = defaultdict(list)
    for r in _doc(TAB_CA, "A2:F"):
        r = r + [""] * 6
        code = chuan_ma(r[0])
        if not code:
            continue
        date, time_ = str(r[4]).strip(), str(r[5]).strip()
        dt = _doc_thoi_gian(date, time_)
        hist[code].append({
            "status": str(r[1]).strip(),
            "location": str(r[2]).strip(),
            "username": str(r[3]).strip(),
            "date": date,
            "time": time_,
            "dt": dt,
            "ngay": dt.date().isoformat() if dt else date,
        })
    for code in hist:
        hist[code].sort(key=lambda x: x["dt"] or datetime.min, reverse=True)
    return hist


def trang_thai(value: str):
    key = str(value or "").strip().lower()
    return TRANG_THAI.get(key, KHONG_CO)


def _dia_diem_ca(entry) -> str:
    loc = (entry or {}).get("location", "").strip()
    if loc.lower() in ("", "available", "not available"):
        return ""
    return loc


def tong_hop(force: bool = False):
    now = time.time()
    data = _CACHE["data"]
    if not force and data and now - _CACHE["at"] < CACHE_SECONDS:
        return data

    with _CACHE_LOCK:
        now = time.time()
        data = _CACHE["data"]
        if not force and data and now - _CACHE["at"] < CACHE_SECONDS:
            return data

        try:
            nv = doc_nhan_vien()
            hist = doc_len_ca()
            co_ho_so = _doc_ma_nguon()
        except Exception:
            if data:
                return data
            raise

        codes = set(nv) | set(hist) | co_ho_so
        now_mnl = datetime.now(TZ_MANILA)

        ds = []
        for code in codes:
            if code not in nv and code not in hist:
                if not code.isdigit() or int(code) <= 1 or len(code) == 1:
                    continue
                if code.startswith("0") and len(code) > 3:
                    continue
            h = hist.get(code, [])
            latest = h[0] if h else None
            emoji, label, key = trang_thai(latest["status"] if latest else "")
            nv_info = nv.get(code, {})
            official = nv_info.get("location", "")
            location = official or _dia_diem_ca(latest) or "—"
            last_dt = latest["dt"] if latest else None
            stale = False
            if last_dt is not None:
                age = now_mnl - last_dt.replace(tzinfo=TZ_MANILA)
                stale = age > timedelta(hours=QUA_HAN_GIO)
            ds.append({
                "code": code,
                "location": location,
                "status": label,
                "status_key": key,
                "emoji": emoji,
                "last_date": latest["date"] if latest else "",
                "last_time": latest["time"] if latest else "",
                "last_dt": last_dt,
                "stale": stale,
                "history": h,
                "co_ho_so": code in co_ho_so,
                "anh": nv_info.get("anh", ""),
                "anh_2": nv_info.get("anh_2", ""),
            })

        ds.sort(key=lambda x: (not x["code"].isdigit(),
                               int(x["code"]) if x["code"].isdigit()
                               else x["code"]))

        stats = {"tong": len(ds)}
        for key in ("available", "not-available", "rest-1", "rest-3",
                    "off-duty", "menstruation", "none"):
            stats[key] = sum(1 for x in ds if x["status_key"] == key)
        stats["rest"] = stats["rest-1"] + stats["rest-3"]
        stats["stale"] = sum(1 for x in ds if x.get("stale"))

        _CACHE.update({"at": now, "data": (ds, stats)})
        return ds, stats


def anh_theo_ma(code: str):
    ds, _ = tong_hop()
    for nv in ds:
        if nv["code"] == code:
            return nv.get("anh", ""), nv.get("anh_2", "")
    return "", ""


def anh_tg_theo_ma(code: str) -> list[tuple[str, int]]:
    """Danh sách (tên kênh, ID ảnh) của mã (mới nhất trước)."""
    now = time.time()
    if not _ANH_TG_CACHE["data"] or now - _ANH_TG_CACHE["at"] > 300:
        try:
            _ANH_TG_CACHE["data"] = json.loads(
                ANH_TG_FILE.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            _ANH_TG_CACHE["data"] = {}
        _ANH_TG_CACHE["at"] = now
    data = _ANH_TG_CACHE["data"]
    raw = data.get(str(code))
    if raw is None:
        raw = data.get(str(code).zfill(3))
    if not raw:
        return []
    if isinstance(raw, dict):
        kenh = str(raw.get("k", ""))
        return [(kenh, int(i)) for i in raw.get("ids", [])]
    return [("xiuche_gaigoi_manila_06", int(i)) for i in raw]


def ds_ngay(ds) -> list[str]:
    return sorted({h["ngay"] for nv in ds for h in nv.get("history", [])
                   if h.get("ngay")}, reverse=True)


def available_theo_ngay(ds, ngay: str):
    """Trả [(nhân viên, lần cập nhật cuối trong ngày)] đang Available."""
    ket_qua = []
    for nv in ds:
        entry = next((h for h in nv.get("history", [])
                      if h.get("ngay") == ngay), None)
        if (entry
                and entry.get("status", "").strip().lower() == "available"):
            ket_qua.append((nv, entry))
    ket_qua.sort(key=lambda x: (not x[0]["code"].isdigit(),
                                int(x[0]["code"])
                                if x[0]["code"].isdigit()
                                else x[0]["code"]))
    return ket_qua


def available_theo_khoang(ds, tu: str, den: str):
    """Trả [(nhân viên, lần cập nhật cuối trong khoảng [tu, den])] đang Available."""
    ket_qua = []
    for nv in ds:
        entry = next((h for h in nv.get("history", [])
                      if tu <= (h.get("ngay") or "") <= den), None)
        if (entry
                and entry.get("status", "").strip().lower() == "available"):
            ket_qua.append((nv, entry))
    ket_qua.sort(key=lambda x: (not x[0]["code"].isdigit(),
                                int(x[0]["code"])
                                if x[0]["code"].isdigit()
                                else x[0]["code"]))
    return ket_qua
