"""Mii pictures for the shop's profile icon.

The page asks for <site>/mii/<account id>.png. On the console the account ID comes from
the eShop browser (wiiuNNA.principalId). We fetch the picture once from Pretendo's image
server and keep a copy in cache/mii/. Accounts without a Pretendo Mii (for example a
Nintendo Network ID) get 404, and the shop keeps its default silhouette.
"""
import os
import re
import threading
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "cache", "mii")
SOURCE = "https://pretendo-cdn.b-cdn.net/mii/{pid}/normal_face.png"
PATH_RE = re.compile(r"^/(?:ninja/)?mii/(\d{1,12})\.png$")
MISS_TTL = 3600  # seconds to remember "no picture" before asking again

_misses = {}
_lock = threading.Lock()


def match(path):
    """Account ID if `path` is a Mii picture request, else None."""
    m = PATH_RE.match(path)
    return m.group(1) if m else None


def get(pid):
    """PNG bytes for this account's Mii, or None."""
    path = os.path.join(CACHE, pid + ".png")
    if os.path.exists(path):
        with open(path, "rb") as f:
            return f.read()
    with _lock:
        if time.time() - _misses.get(pid, 0) < MISS_TTL:
            return None
    try:
        req = urllib.request.Request(SOURCE.format(pid=pid), headers={"User-Agent": "Larpshop"})
        with urllib.request.urlopen(req, timeout=10) as r:
            data = r.read(2_000_000)
            if r.status != 200 or not data.startswith(b"\x89PNG"):
                raise ValueError("not a PNG")
    except (urllib.error.URLError, ValueError, TimeoutError, OSError):
        with _lock:
            _misses[pid] = time.time()
        return None
    os.makedirs(CACHE, exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
    return data


def serve(handler, path):
    """Answer a Mii request on an http.server handler. Returns True if handled."""
    pid = match(path)
    if pid is None:
        return False
    data = get(pid)
    if data is None:
        handler.send_error(404)
        return True
    handler.send_response(200)
    handler.send_header("Content-Type", "image/png")
    handler.send_header("Content-Length", str(len(data)))
    handler.end_headers()
    handler.wfile.write(data)
    return True
