"""Giải link Telegram thành URL ảnh và tải ảnh qua máy chủ Render.

VÌ SAO CẦN PROXY:
    Ảnh Telegram nằm trên `cdn*.telesco.pe`. Một số mạng có thể chặn CDN
    hoặc không tải được ảnh. Máy chủ Render tải ảnh rồi trả về cho trình
    duyệt, nên trang web luôn xem được ảnh.

CACHE:
    - Link Telegram -> URL ảnh: 6 giờ nếu thành công, 15 phút nếu lỗi.
    - Nội dung ảnh: 6 giờ, giới hạn 300 ảnh trong bộ nhớ.
"""

from __future__ import annotations

import re
import threading
import time

import requests

import du_lieu_len_ca

UA = {"User-Agent": "Mozilla/5.0"}
TTL_OK = 6 * 3600
TTL_FAIL = 15 * 60
MAX_IMAGES = 60
MAX_CACHE_BYTES = 8 * 1024 * 1024
MAX_IMAGE_BYTES = 2 * 1024 * 1024

_LINK_CACHE: dict[str, tuple[str, float]] = {}
_IMG_CACHE: dict[str, tuple[bytes, str, float]] = {}
_LOCK = threading.Lock()
_SEM = threading.Semaphore(4)
_IMG_BYTES = 0


def giai_link(link: str) -> str:
    if not link or "t.me/" not in link:
        return ""
    now = time.monotonic()
    with _LOCK:
        cu = _LINK_CACHE.get(link)
    if cu and now - cu[1] < (TTL_OK if cu[0] else TTL_FAIL):
        return cu[0]

    url = ""
    try:
        with _SEM:
            resp = requests.get(link, params={"embed": "1"}, timeout=15,
                                headers=UA)
        if resp.status_code == 200:
            html = resp.text
            urls = re.findall(
                r"background-image:url\([\"']?"
                r"(https://cdn\d+\.telesco\.pe/file/[^\"'\)]+)"
                r"[\"']?\)",
                html)
            if urls:
                url = urls[0]
            else:
                for pat in (
                    r'property="og:image"[^>]*content="([^"]+)"',
                    r'content="([^"]+)"[^>]*property="og:image"',
                ):
                    m = re.search(pat, html)
                    if m:
                        url = m.group(1)
                        break
    except requests.RequestException:
        pass

    with _LOCK:
        _LINK_CACHE[link] = (url, now)
        if len(_LINK_CACHE) > 300:
            for k, (_, t0) in list(_LINK_CACHE.items()):
                if now - t0 > TTL_OK:
                    _LINK_CACHE.pop(k, None)
    return url


def _tai_tu_url(url: str):
    """Tải ảnh từ URL CDN, có cache theo URL."""
    global _IMG_BYTES
    now = time.monotonic()
    with _LOCK:
        cu = _IMG_CACHE.get(url)
    if cu and now - cu[2] < TTL_OK:
        return cu[0], cu[1]
    try:
        with _SEM:
            resp = requests.get(url, timeout=25, headers=UA)
        ctype = (resp.headers.get("content-type") or "").split(";")[0].strip()
        if (resp.status_code != 200 or not ctype.startswith("image/")
                or len(resp.content) > MAX_IMAGE_BYTES):
            return None, None
        data = resp.content
    except requests.RequestException:
        return None, None
    with _LOCK:
        if (len(_IMG_CACHE) >= MAX_IMAGES
                or _IMG_BYTES + len(data) > MAX_CACHE_BYTES):
            for key in list(_IMG_CACHE):
                old = _IMG_CACHE.pop(key, None)
                if old:
                    _IMG_BYTES -= len(old[0])
                if (len(_IMG_CACHE) < MAX_IMAGES
                        and _IMG_BYTES + len(data) <= MAX_CACHE_BYTES):
                    break
        if _IMG_BYTES + len(data) <= MAX_CACHE_BYTES:
            _IMG_CACHE[url] = (data, ctype, now)
            _IMG_BYTES += len(data)
    return data, ctype


def lay_anh(code: str, n: int = 1):
    """Trả (bytes ảnh, content-type) hoặc (None, None).

    n=1: ưu tiên ảnh chính, nếu lỗi thì thử ảnh 2 (cũ).
    n=2: chỉ thử ảnh 2 (cũ).
    """
    anh, anh_2 = du_lieu_len_ca.anh_theo_ma(code)
    if n == 1:
        links = [x for x in (anh, anh_2) if x]
    else:
        links = [anh_2] if anh_2 else []
    for link in links:
        url = giai_link(link)
        if not url:
            continue
        data, ctype = _tai_tu_url(url)
        if data is not None:
            return data, ctype
    return None, None


def lay_anh_link(link: str):
    """Tải ảnh từ một link bài Telegram bất kỳ (cho thư viện ảnh)."""
    if not link or "t.me/" not in link:
        return None, None
    url = giai_link(link)
    if not url:
        return None, None
    return _tai_tu_url(url)
