"""Game icons, banners and screenshots from Nintendo's image CDN, for desktop browsers.

The catalog keeps Nintendo's real image URLs (kanzashi-wup / kanzashi-ctr.cdn.nintendo.net).
The Wii U loads them directly, but desktop browsers reject the CDN's certificate (it is
signed by Nintendo's own root CA). So, outside the console, the pages ask this server for
    <site>/kanzashi/<wup|ctr>/<hash>.<ext>
and the PC downloads the file once from Nintendo, verified against Nintendo's public root
certificates (certs/nintendo-ca.pem), and keeps a copy in cache/kanzashi/. Nothing is
bundled with the project.
"""
import os
import re
import ssl
import threading
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "cache", "kanzashi")
CA_FILE = os.path.join(HERE, "certs", "nintendo-ca.pem")
SOURCE = "https://kanzashi-{dev}.cdn.nintendo.net/i/{name}"
PATH_RE = re.compile(r"^/(?:ninja/)?kanzashi/(wup|ctr)/([0-9a-f]{64}\.(?:jpg|png))$")
TYPES = {"jpg": "image/jpeg", "png": "image/png"}
MISS_TTL = 600  # seconds to remember a failed download before trying again

_misses = {}
_lock = threading.Lock()
_ctx = None


def context():
    global _ctx
    if _ctx is None:
        if not os.path.exists(CA_FILE):
            raise FileNotFoundError(CA_FILE)
        _ctx = ssl.create_default_context(cafile=CA_FILE)
        # Python 3.13+ rejects Nintendo's 2005 root (its Basic Constraints aren't marked
        # critical) under VERIFY_X509_STRICT. Drop only that rule; the chain, dates and
        # hostname are still verified against Nintendo's root.
        if hasattr(ssl, "VERIFY_X509_STRICT"):
            _ctx.verify_flags &= ~ssl.VERIFY_X509_STRICT
    return _ctx


def get(dev, name):
    """Image bytes, or None."""
    path = os.path.join(CACHE, dev, name)
    if os.path.exists(path):
        with open(path, "rb") as f:
            return f.read()
    key = dev + "/" + name
    with _lock:
        if time.time() - _misses.get(key, 0) < MISS_TTL:
            return None
    try:
        req = urllib.request.Request(SOURCE.format(dev=dev, name=name), headers={"User-Agent": "Larpshop"})
        with urllib.request.urlopen(req, timeout=15, context=context()) as r:
            data = r.read(8_000_000)
            if r.status != 200 or not data:
                raise ValueError("empty")
    except (urllib.error.URLError, ValueError, TimeoutError, OSError, ssl.SSLError):
        with _lock:
            _misses[key] = time.time()
        return None
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".part"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, path)
    return data


def serve(handler, path):
    """Answer a CDN image request on an http.server handler. Returns True if handled."""
    m = PATH_RE.match(path)
    if not m:
        return False
    dev, name = m.groups()
    data = get(dev, name)
    if data is None:
        handler.send_error(404)
        return True
    handler.send_response(200)
    handler.send_header("Content-Type", TYPES[name.rsplit(".", 1)[1]])
    handler.send_header("Content-Length", str(len(data)))
    handler.send_header("Cache-Control", "max-age=31536000, immutable")
    handler.end_headers()
    handler.wfile.write(data)
    return True
