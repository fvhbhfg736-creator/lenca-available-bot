"""
================================================================
  XUẤT BÁO CÁO LÊN GOOGLE SHEET (THAY CHO FILE EXCEL LOCAL)
================================================================

CÁCH DÙNG TRONG SCRIPT KHÁC:
    from sheet_reports import publish_workbook, publish_data, latest_data

    publish_workbook(wb, "Bao_Cao_X", key="Bao_Cao_X")
    publish_data("Bao_Cao_X", {"Tổng hợp": rows})
    rows = latest_data("Bao_Cao_X", "Tổng hợp")

CÁCH DÙNG TỪ DÒNG LỆNH:
    python sheet_reports.py list
    python sheet_reports.py publish --file Bao_Cao_X.xlsx
    python sheet_reports.py migrate

GHI CHÚ QUAN TRỌNG:
    - KHÔNG ghi file .xlsx xuống máy.
    - Mỗi loại báo cáo = 1 Google Sheet, các lần chạy sau cập nhật cùng file.
    - File nằm trong thư mục Drive "Bao_Cao_Quan_Ly" đã chia sẻ cho 16 Gmail.
    - Service Account được cấp quyền Writer để đọc/ghi/định dạng bằng Sheets API.
"""

import argparse
import io
import json
import re
import time
from datetime import date, datetime
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials as UserCred
from google.oauth2.service_account import Credentials as SACred
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaIoBaseUpload
from openpyxl.utils import get_column_letter

BASE = Path(__file__).resolve().parent
REGISTRY = BASE / "sheet_reports_registry.json"
SA_FILE = BASE / "fb_sheet_sa.json"
CONFIG = BASE / "drive_reports_config.json"
FOLDER_NAME = "Bao_Cao_Quan_Ly"
TOKEN_DIRS = ["google_tokens_gmail", "google_tokens"]
OWNER_HINT = "ady992540@gmail.com"

SCOPES_DRIVE = ["https://www.googleapis.com/auth/drive"]
SCOPES_ALL = ["https://www.googleapis.com/auth/drive",
              "https://www.googleapis.com/auth/spreadsheets"]
XLSX_MIME = ("application/vnd.openxmlformats-officedocument."
             "spreadsheetml.sheet")
SHEET_MIME = "application/vnd.google-apps.spreadsheet"

BLUE = {"red": 0.1216, "green": 0.3059, "blue": 0.4745}      # 1F4E79
WHITE = {"red": 1.0, "green": 1.0, "blue": 1.0}
GREEN = {"red": 0.776, "green": 0.937, "blue": 0.808}        # C6EFCE
YELLOW = {"red": 1.0, "green": 0.9216, "blue": 0.6118}       # FFEB9C
RED = {"red": 1.0, "green": 0.7804, "blue": 0.8078}          # FFC7CE
GREY = {"red": 0.898, "green": 0.898, "blue": 0.898}         # E5E5E5

STATUS_COLORS = {
    # Xanh: thành công / còn sống / có
    "Còn sống": GREEN, "✅ Hoạt động": GREEN, "Hoạt động": GREEN,
    "Có": GREEN, "✅": GREEN, "Thành công": GREEN, "Đúng": GREEN,
    "Đã đăng nhập": GREEN, "Có session": GREEN, "Có session hiệu lực": GREEN,
    "✅ OK": GREEN, "OK": GREEN, "Khớp ✅": GREEN, "Đã có session": GREEN,
    # Đỏ: lỗi / chết / không
    "Đã chết / không tồn tại": RED, "Đã chết": RED, "Không thấy": RED,
    "Lỗi": RED, "❌": RED, "Thất bại": RED, "Sai": RED,
    "Chưa đăng nhập": RED, "Bị thu hồi": RED, "Không khớp ❌": RED,
    # Vàng: chưa rõ / cần kiểm tra
    "Không kiểm tra được": YELLOW, "Chưa thấy": YELLOW, "Chưa rõ": YELLOW,
    "Chưa kiểm tra": YELLOW, "⚠️": YELLOW, "Không": YELLOW,
}

_CACHE = {}
_FOLDER_SHARED = False


# ----------------------------- Tiện ích -----------------------------
def _accounts():
    try:
        from google_accounts import ACCOUNTS
        return list(ACCOUNTS)
    except Exception:
        return []


def _sa_email():
    try:
        return json.loads(SA_FILE.read_text(encoding="utf-8"))["client_email"]
    except Exception:
        return ""


def _safe(email):
    return email.replace("@", "_at_").replace(".", "_")


def _token_path(email):
    for d in TOKEN_DIRS:
        p = BASE / d / f"token_{_safe(email)}.json"
        if p.exists():
            return p
    return None


def _user_creds(email):
    path = _token_path(email)
    if not path:
        return None
    try:
        # KHÔNG truyền SCOPES_DRIVE vào đây: google-auth sẽ thay thế scopes
        # của file bằng đúng danh sách truyền vào, làm mất quyền Gmail khi
        # token được làm mới và ghi đè lại.
        info = json.loads(path.read_text(encoding="utf-8"))
        creds = UserCred.from_authorized_user_info(info)
        if creds.expired and creds.refresh_token:
            creds.refresh(Request())
            path.write_text(creds.to_json(), encoding="utf-8")
        return creds if (creds and creds.valid) else None
    except Exception:
        return None


def _sa_creds():
    return SACred.from_service_account_file(str(SA_FILE), scopes=SCOPES_ALL)


def _sa_sheets():
    return build("sheets", "v4", credentials=_sa_creds(), cache_discovery=False)


def _sa_drive():
    return build("drive", "v3", credentials=_sa_creds(), cache_discovery=False)


def _owner_candidates():
    acc = _accounts()
    return list(dict.fromkeys([OWNER_HINT] + acc))


def _first_drive():
    """Trả về (drive_service, email) của tài khoản OAuth đầu tiên còn hạn."""
    if "drive" in _CACHE:
        return _CACHE["drive"]
    for email in _owner_candidates():
        creds = _user_creds(email)
        if not creds:
            continue
        try:
            drv = build("drive", "v3", credentials=creds, cache_discovery=False)
            drv.about().get(fields="user").execute()
            _CACHE["drive"] = (drv, email)
            return drv, email
        except Exception:
            continue
    raise SystemExit("❌ Không có token Drive hợp lệ. Chạy: "
                     "python drive_manager.py login")


def _load_registry():
    if REGISTRY.exists():
        try:
            return json.loads(REGISTRY.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"reports": {}, "files": {}}


def _save_registry(reg):
    REGISTRY.write_text(json.dumps(reg, ensure_ascii=False, indent=2),
                        encoding="utf-8")


def _load_config():
    if CONFIG.exists():
        try:
            return json.loads(CONFIG.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def _save_config(cfg):
    CONFIG.write_text(json.dumps(cfg, ensure_ascii=False, indent=2),
                      encoding="utf-8")


def _infer_key(filename):
    """Bao_Cao_X_20261211_153000.xlsx -> Bao_Cao_X"""
    stem = Path(filename).stem
    return re.sub(r"_\d{8}_\d{6}$", "", stem)


def _now():
    return datetime.now().strftime("%d/%m/%Y %H:%M:%S")


# ----------------------------- Thư mục / chia sẻ -----------------------------
def _folder(drv):
    cfg = _load_config()
    fid = cfg.get("folder_id")
    if fid:
        try:
            return drv.files().get(
                fileId=fid, fields="id,name,webViewLink").execute()
        except Exception:
            pass

    q = (f"mimeType='application/vnd.google-apps.folder' "
         f"and name='{FOLDER_NAME}' and trashed=false")
    files = drv.files().list(
        q=q, fields="files(id,name,webViewLink)", pageSize=10,
        spaces="drive").execute().get("files", [])
    if files:
        f = files[0]
    else:
        f = drv.files().create(
            body={"name": FOLDER_NAME,
                  "mimeType": "application/vnd.google-apps.folder"},
            fields="id,name,webViewLink").execute()
    cfg = {
        "folder_id": f["id"],
        "folder_name": FOLDER_NAME,
        "owner": _first_drive()[1],
        "folder_url": f.get("webViewLink")
        or f"https://drive.google.com/drive/folders/{f['id']}",
        "shared": False,
    }
    _save_config(cfg)
    return f


def _grant(drv, file_id, email, role):
    try:
        drv.permissions().create(
            fileId=file_id,
            body={"type": "user", "role": role, "emailAddress": email},
            sendNotificationEmail=False, fields="id").execute()
        return True
    except HttpError as e:
        if getattr(e.resp, "status", None) in (400, 409):
            return True
        return False
    except Exception:
        return False


def _ensure_folder_shared(drv, folder_id):
    """Chia sẻ thư mục 1 lần: SA = writer, toàn bộ Gmail = writer (EDIT)."""
    global _FOLDER_SHARED
    if _FOLDER_SHARED:
        return
    sa = _sa_email()
    if sa:
        _grant(drv, folder_id, sa, "writer")
    for email in _accounts():
        _grant(drv, folder_id, email, "writer")
    _FOLDER_SHARED = True


def share_file(file_id, role="writer", owner_email=None):
    """Chia sẻ 1 file cho SA + toàn bộ Gmail (dùng khi file nằm ngoài thư mục)."""
    drv = None
    if owner_email:
        creds = _user_creds(owner_email)
        if creds:
            drv = build("drive", "v3", credentials=creds, cache_discovery=False)
    if drv is None:
        drv, _ = _first_drive()
    sa = _sa_email()
    if sa:
        _grant(drv, file_id, sa, "writer")
    for email in _accounts():
        _grant(drv, file_id, email, role)
    time.sleep(0.1)


def _ensure_sa_access(file_id, owner_email=None):
    """Bảo đảm Service Account có quyền Writer để ghi bằng Sheets API."""
    if owner_email == _sa_email():
        return
    drv = None
    if owner_email:
        creds = _user_creds(owner_email)
        if creds:
            drv = build("drive", "v3", credentials=creds, cache_discovery=False)
    if drv is None:
        drv, _ = _first_drive()
    sa = _sa_email()
    if sa:
        _grant(drv, file_id, sa, "writer")


# ----------------------------- Chuyển workbook -> dữ liệu -----------------------------
def _clean(value):
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.strftime("%d/%m/%Y %H:%M:%S")
    if isinstance(value, date):
        return value.strftime("%d/%m/%Y")
    return value


def workbook_tabs(wb):
    tabs = {}
    for ws in wb.worksheets:
        rows = [[_clean(v) for v in row] for row in ws.iter_rows(values_only=True)]
        while rows and all(v == "" for v in rows[-1]):
            rows.pop()
        tabs[ws.title] = rows
    return tabs or {"Sheet1": []}


def _workbook_bytes(wb):
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf


# ----------------------------- Ghi / định dạng Google Sheet -----------------------------
def _header_index(rows):
    for i, row in enumerate(rows):
        if row and str(row[0]).strip() in ("STT", "#", "No.", "Hạng mục",
                                           "Chỉ số", "Run"):
            return i
    return 0


def _format_requests(sid, tabs, sheet_ids):
    reqs = []
    for title, rows in tabs.items():
        sid_ = sheet_ids.get(title)
        if sid_ is None:
            continue
        rows = rows or [[""]]
        h = _header_index(rows)
        n_cols = max((len(r) for r in rows), default=1) or 1
        n_rows = len(rows)

        reqs.append({"updateSheetProperties": {
            "properties": {
                "sheetId": sid_,
                "gridProperties": {"frozenRowCount": h + 1}},
            "fields": "gridProperties.frozenRowCount"}})

        reqs.append({"repeatCell": {
            "range": {"sheetId": sid_, "startRowIndex": h, "endRowIndex": h + 1,
                      "startColumnIndex": 0, "endColumnIndex": n_cols},
            "cell": {"userEnteredFormat": {
                "backgroundColor": BLUE,
                "textFormat": {"bold": True, "foregroundColor": WHITE},
                "horizontalAlignment": "CENTER",
                "verticalAlignment": "MIDDLE",
                "wrapStrategy": "WRAP"}},
            "fields": ("userEnteredFormat(backgroundColor,textFormat,"
                       "horizontalAlignment,verticalAlignment,wrapStrategy)")}})

        if h >= 1:
            reqs.append({"repeatCell": {
                "range": {"sheetId": sid_, "startRowIndex": 0, "endRowIndex": 1,
                          "startColumnIndex": 0, "endColumnIndex": n_cols},
                "cell": {"userEnteredFormat": {
                    "textFormat": {"bold": True, "fontSize": 14,
                                   "foregroundColor": BLUE}}},
                "fields": "userEnteredFormat.textFormat"}})

        for c in range(n_cols):
            ml = max((len(str(r[c])) if c < len(r) else 0 for r in rows),
                     default=0)
            reqs.append({"updateDimensionProperties": {
                "range": {"sheetId": sid_, "dimension": "COLUMNS",
                          "startIndex": c, "endIndex": c + 1},
                "properties": {"pixelSize": min(max(ml * 7 + 24, 90), 420)},
                "fields": "pixelSize"}})

        # Tô màu trạng thái bằng conditional formatting (nhẹ, bền).
        if n_rows > h + 1:
            for value, color in STATUS_COLORS.items():
                reqs.append({"addConditionalFormatRule": {
                    "rule": {
                        "ranges": [{"sheetId": sid_,
                                    "startRowIndex": h + 1,
                                    "endRowIndex": n_rows,
                                    "startColumnIndex": 0,
                                    "endColumnIndex": n_cols}],
                        "booleanRule": {
                            "condition": {
                                "type": "TEXT_EQ",
                                "values": [{"userEnteredValue": value}]},
                            "format": {"backgroundColor": color}}},
                    "index": 0}})

        # Biến ô bắt đầu bằng http(s) thành hyperlink.
        for ri, row in enumerate(rows[h + 1:], h + 1):
            for ci, val in enumerate(row):
                text = str(val)
                if not text.lower().startswith(("http://", "https://")):
                    continue
                reqs.append({"repeatCell": {
                    "range": {"sheetId": sid_, "startRowIndex": ri,
                              "endRowIndex": ri + 1, "startColumnIndex": ci,
                              "endColumnIndex": ci + 1},
                    "cell": {"userEnteredFormat": {"textFormat": {
                        "link": {"uri": text},
                        "underline": True,
                        "foregroundColor": {"red": 0.0, "green": 0.4,
                                            "blue": 0.8}}}},
                    "fields": "userEnteredFormat.textFormat"}})
    return reqs


def _write_tabs(sheets, sid, tabs):
    """Ghi đè toàn bộ tab của 1 Google Sheet bằng dữ liệu mới."""
    meta = sheets.spreadsheets().get(
        spreadsheetId=sid, fields="sheets.properties").execute()
    existing = [(s["properties"]["title"], s["properties"]["sheetId"])
                for s in meta["sheets"]]
    desired = list(tabs.keys())
    existing_titles = {t for t, _ in existing}
    desired_set = set(desired)

    requests = []
    by_title = {t: i for t, i in existing}
    keeper_id = by_title.get(desired[0])
    if keeper_id is None:
        keeper_id = existing[0][1]
    keeper_title = next(t for t, i in existing if i == keeper_id)
    final_titles = set(existing_titles)

    # 1) Xóa các tab không còn dùng (không bao giờ xóa tab giữ lại).
    for title, sheet_id in existing:
        if sheet_id != keeper_id and title not in desired_set:
            requests.append({"deleteSheet": {"sheetId": sheet_id}})
            final_titles.discard(title)

    # 2) Đổi tên tab giữ lại nếu chưa đúng tên mong muốn.
    if keeper_title != desired[0]:
        requests.append({"updateSheetProperties": {
            "properties": {"sheetId": keeper_id, "title": desired[0]},
            "fields": "title"}})
        final_titles.discard(keeper_title)
        final_titles.add(desired[0])

    # 3) Thêm các tab còn thiếu (tính cả tab vừa được đổi tên).
    for title in desired:
        if title not in final_titles:
            requests.append({"addSheet": {"properties": {"title": title}}})
            final_titles.add(title)
    if requests:
        sheets.spreadsheets().batchUpdate(
            spreadsheetId=sid, body={"requests": requests}).execute()

    for title, rows in tabs.items():
        sheets.spreadsheets().values().clear(
            spreadsheetId=sid, range=f"'{title}'").execute()
        sheets.spreadsheets().values().update(
            spreadsheetId=sid, range=f"'{title}'!A1",
            valueInputOption="RAW",
            body={"values": rows or [[""]]}).execute()

    meta = sheets.spreadsheets().get(
        spreadsheetId=sid, fields="sheets.properties").execute()
    sheet_ids = {s["properties"]["title"]: s["properties"]["sheetId"]
                 for s in meta["sheets"]}
    reqs = _format_requests(sid, tabs, sheet_ids)
    for i in range(0, len(reqs), 200):
        sheets.spreadsheets().batchUpdate(
            spreadsheetId=sid,
            body={"requests": reqs[i:i + 200]}).execute()


# ----------------------------- Tạo mới -----------------------------
def _create_from_workbook(wb, name, folder=None, share_role="writer"):
    drv, owner_email = _first_drive()
    folder = folder or _folder(drv)
    _ensure_folder_shared(drv, folder["id"])

    media = MediaIoBaseUpload(_workbook_bytes(wb), mimetype=XLSX_MIME,
                              resumable=True)
    try:
        f = drv.files().create(
            body={"name": name, "mimeType": SHEET_MIME,
                  "parents": [folder["id"]]},
            media_body=media,
            fields="id,name,webViewLink").execute()
    except HttpError as e:
        msg = str(e)
        print(f"⚠️ Upload Drive bằng {owner_email} lỗi: {msg[:120]}")
        return _create_blank(name, workbook_tabs(wb), share_role)

    _ensure_sa_access(f["id"], owner_email)
    return {"id": f["id"], "url": f.get("webViewLink"), "name": name,
            "owner": owner_email}


def _retry(fn, attempts=8, delay=2.0):
    """Thử lại khi quyền vừa chia sẻ chưa kịp lan truyền."""
    last = None
    for i in range(attempts):
        try:
            return fn()
        except HttpError as e:
            last = e
            if getattr(e.resp, "status", None) not in (403, 404, 429, 500, 503):
                raise
            time.sleep(delay)
    raise last


def _create_blank(name, tabs, share_role="writer"):
    """Tạo Google Sheet trống bằng OAuth rồi ghi dữ liệu bằng SA."""
    drv, owner_email = _first_drive()
    folder = _folder(drv)
    _ensure_folder_shared(drv, folder["id"])
    f = drv.files().create(
        body={"name": name, "mimeType": SHEET_MIME,
              "parents": [folder["id"]]},
        fields="id,name,webViewLink").execute()
    sid = f["id"]
    _ensure_sa_access(sid, owner_email)
    _retry(lambda: _write_tabs(_sa_sheets(), sid, tabs))
    return {"id": sid, "url": f.get("webViewLink"), "name": name,
            "owner": owner_email}


# ----------------------------- API chính -----------------------------
def publish_workbook(wb, name, key=None, update=True, share_role="writer"):
    """Xuất workbook lên Google Sheet. Trả về dict {id, url, name, owner}."""
    key = key or name
    reg = _load_registry()
    entry = reg.get("reports", {}).get(key)

    if update and entry and entry.get("id"):
        try:
            _ensure_sa_access(entry["id"], entry.get("owner"))
            _write_tabs(_sa_sheets(), entry["id"], workbook_tabs(wb))
            entry.update({"updated": _now(), "name": name})
            reg["reports"][key] = entry
            _save_registry(reg)
            print(f"🟢 Đã cập nhật Google Sheet: {entry.get('url')}")
            return entry
        except Exception as e:
            print(f"⚠️ Không cập nhật được Sheet cũ: {str(e)[:120]}")
            print("↪️ Tạo Google Sheet mới thay thế...")

    entry = _create_from_workbook(wb, name, share_role=share_role)
    entry["updated"] = _now()
    reg.setdefault("reports", {})[key] = entry
    _save_registry(reg)
    print(f"🟢 Đã tạo Google Sheet: {entry.get('url')}")
    return entry


def publish_data(name, tabs, key=None, update=True, share_role="writer"):
    """Xuất dữ liệu dạng {tên_tab: rows} lên Google Sheet."""
    key = key or name
    reg = _load_registry()
    entry = reg.get("reports", {}).get(key)
    if update and entry and entry.get("id"):
        try:
            _ensure_sa_access(entry["id"], entry.get("owner"))
            _write_tabs(_sa_sheets(), entry["id"], tabs)
            entry.update({"updated": _now(), "name": name})
            reg["reports"][key] = entry
            _save_registry(reg)
            print(f"🟢 Đã cập nhật Google Sheet: {entry.get('url')}")
            return entry
        except Exception as e:
            print(f"⚠️ Không cập nhật được Sheet cũ: {str(e)[:120]}")

    entry = _create_blank(name, tabs, share_role)
    entry["updated"] = _now()
    reg.setdefault("reports", {})[key] = entry
    _save_registry(reg)
    print(f"🟢 Đã tạo Google Sheet: {entry.get('url')}")
    return entry


def latest_report(key):
    return _load_registry().get("reports", {}).get(key)


def latest_data(key, tab=None):
    """Đọc dữ liệu báo cáo mới nhất. Trả về list rows."""
    entry = latest_report(key)
    if not entry:
        return []
    rng = "A1:ZZ200000" if not tab else f"'{tab}'!A1:ZZ200000"
    try:
        return _sa_sheets().spreadsheets().values().get(
            spreadsheetId=entry["id"], range=rng).execute().get("values", [])
    except Exception as e:
        print(f"⚠️ Không đọc được Sheet '{key}': {str(e)[:120]}")
        return []


def _create_from_path(path, name, share_role="writer"):
    """Upload nguyên file .xlsx (giữ định dạng gốc) và chuyển thành Google Sheet."""
    drv, owner_email = _first_drive()
    folder = _folder(drv)
    _ensure_folder_shared(drv, folder["id"])
    with open(path, "rb") as fh:
        media = MediaIoBaseUpload(fh, mimetype=XLSX_MIME, resumable=True)
        f = drv.files().create(
            body={"name": name, "mimeType": SHEET_MIME,
                  "parents": [folder["id"]]},
            media_body=media,
            fields="id,name,webViewLink").execute()
    _ensure_sa_access(f["id"], owner_email)
    return {"id": f["id"], "url": f.get("webViewLink"), "name": name,
            "owner": owner_email}


def migrate_file(path, key=None):
    """Upload 1 file .xlsx hiện có thành Google Sheet (không ghi đè lịch sử)."""
    path = Path(path)
    entry = _create_from_path(path, path.stem)

    entry["migrated_at"] = _now()
    entry["source"] = path.name
    entry["source_mtime"] = path.stat().st_mtime
    reg = _load_registry()
    reg.setdefault("files", {})[path.name] = entry

    k = key or _infer_key(path.name)
    old = reg.get("reports", {}).get(k)
    # Giữ bản mới nhất theo thời gian sửa file.
    if not old or path.stat().st_mtime >= old.get("source_mtime", 0):
        reg.setdefault("reports", {})[k] = entry
    _save_registry(reg)
    return entry


# ----------------------------- CLI -----------------------------
def cmd_list(_args):
    reg = _load_registry()
    print(f"\n📊 Báo cáo đang theo dõi ({len(reg.get('reports', {}))}):")
    for key, e in sorted(reg.get("reports", {}).items()):
        print(f"   🟢 {key:<38} {e.get('url')}")
    files = reg.get("files", {})
    if files:
        print(f"\n🗂️  File đã migrate ({len(files)}):")
        for name, e in sorted(files.items()):
            print(f"   🟤 {name:<52} {e.get('url')}")
    print()


def cmd_publish(args):
    from openpyxl import load_workbook
    path = Path(args.file)
    wb = load_workbook(path)
    entry = publish_workbook(wb, path.stem, key=_infer_key(path.name))
    print(f"🔗 {entry.get('url')}")


def cmd_migrate(args):
    files = sorted(BASE.glob("*.xlsx"))
    files = [f for f in files if not f.name.startswith("~$")]
    print(f"📤 Tìm thấy {len(files)} file .xlsx cần chuyển lên Google Sheet.")
    ok, failed = [], []
    for i, path in enumerate(files, 1):
        print(f"\n[{i}/{len(files)}] {path.name}")
        try:
            entry = migrate_file(path)
            ok.append((path, entry))
            print(f"   🟢 {entry.get('url')}")
        except Exception as e:
            failed.append((path, str(e)))
            print(f"   🔴 Lỗi: {type(e).__name__}: {str(e)[:160]}")
    print(f"\n🟢 Thành công: {len(ok)} | 🔴 Lỗi: {len(failed)}")
    for path, err in failed:
        print(f"   🔴 {path.name}: {err[:120]}")
    return ok, failed


def main():
    ap = argparse.ArgumentParser(description="Xuất báo cáo lên Google Sheet")
    sub = ap.add_subparsers(dest="cmd")
    sub.add_parser("list", help="Liệt kê báo cáo đã xuất")
    p = sub.add_parser("publish", help="Xuất 1 file .xlsx lên Google Sheet")
    p.add_argument("--file", required=True)
    sub.add_parser("migrate", help="Chuyển toàn bộ .xlsx hiện có lên Google Sheet")
    args = ap.parse_args()

    if args.cmd == "list":
        cmd_list(args)
    elif args.cmd == "publish":
        cmd_publish(args)
    elif args.cmd == "migrate":
        cmd_migrate(args)
    else:
        ap.print_help()


if __name__ == "__main__":
    main()
