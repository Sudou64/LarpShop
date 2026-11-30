"""Stream withdrawn eShop videos from the Internet Archive instead of hosting them.

Nintendo's video CDN (kanzashi-movie-wup.cdn.nintendo.net/m/<hash>.mp4|.moflex) is gone,
but the Wayback Machine kept most files. The console asks this server for
    /ninja/wayback/<hash>.<ext>
and the PC fetches the bytes from web.archive.org and passes them through. Nothing is
stored on disk; only a small in-memory cache of recent chunks is kept.

One Wayback connection is slower than the videos' bitrate (~1.7 vs ~2.8 Mbit/s measured),
so each file is fetched as 1 MB chunks, several at a time, and written out in order.
Chunks are aligned to 1 MB so the player's repeated reads (header, seeks) hit the cache.

The capture list comes from tools/wayback_index.py, saved in
data/wayback-videos/*.json (CDX rows: url, timestamp, mime, status, length).
"""
import collections
import glob
import http.client
import json
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urljoin, urlsplit

HERE = os.path.dirname(os.path.abspath(__file__))
INDEX_DIR = os.path.join(HERE, "data", "wayback-videos")
if not os.path.isdir(INDEX_DIR):  # development checkout: the index next to the other scrapes
    INDEX_DIR = os.path.join(os.path.dirname(HERE), "eshop-data", "wayback", "videos.pages")
CDN = "https://kanzashi-movie-wup.cdn.nintendo.net/m/"
UA = "Mozilla/5.0 (offline Wii U eShop video passthrough)"

CHUNK = 1 << 20          # 1 MB, aligned
PARALLEL = 4             # chunks in flight, and kept-alive archive connections in total
CACHE_BYTES = 96 << 20   # recent chunks kept in memory
NAME_RE = re.compile(r"^[0-9a-f]{64}\.(mp4|moflex)$")

_index = None
_index_stamp = None
_index_lock = threading.Lock()
_sizes = {}
_cache = collections.OrderedDict()
_cache_size = 0
_cache_lock = threading.Lock()
# Shared by every stream, so the PC never holds more than PARALLEL connections to the archive.
_pool = ThreadPoolExecutor(max_workers=PARALLEL, thread_name_prefix="wayback")


def log(msg):
    print(f"[wayback] {msg}", flush=True)


def index():
    """{"<hash>.<ext>": "<timestamp of the newest capture with status 200>"}
    Reloaded when pages are added or changed (tools/wayback_index.py can run alongside)."""
    global _index, _index_stamp
    paths = sorted(glob.glob(os.path.join(INDEX_DIR, "*.json")))
    stamp = tuple((p, os.path.getmtime(p)) for p in paths)
    with _index_lock:
        if _index is None or stamp != _index_stamp:
            _index_stamp = stamp
            best = {}
            for path in paths:
                with open(path, encoding="utf-8") as f:
                    rows = json.load(f)
                for r in rows:
                    if len(r) < 4 or not str(r[0]).startswith(CDN) or r[3] != "200":
                        continue
                    name = r[0][len(CDN):]
                    if r[1] > best.get(name, ""):
                        best[name] = r[1]
            _index = best
            log(f"{len(best)} archived videos in the index ({INDEX_DIR})")
        return _index


def archive_url(name):
    ts = index().get(name)
    return f"https://web.archive.org/web/{ts}id_/{CDN}{name}" if ts else None


def parse_range(header, size):
    """(start, end, partial) for a Range header, or None if it can't be satisfied."""
    if not header or not header.startswith("bytes="):
        return 0, size - 1, False
    a, _, b = header[6:].split(",")[0].strip().partition("-")
    try:
        if a:
            start, end = int(a), (int(b) if b else size - 1)
        else:  # "bytes=-N": the last N bytes
            start, end = max(0, size - int(b)), size - 1
    except ValueError:
        return 0, size - 1, False
    end = min(end, size - 1)
    if start > end or start >= size:
        return None
    return start, end, True


class ArchiveError(Exception):
    pass


_tls = threading.local()
_resolved = {}  # first archive URL -> URL after Wayback's redirect to the nearest capture


def _conn(host):
    """One kept-alive HTTPS connection per worker thread. Opening a new TLS connection for
    every chunk made archive.org refuse connections after ~25 in 30 s."""
    c = getattr(_tls, "conn", None)
    if c is None or _tls.host != host:
        if c is not None:
            c.close()
        c = http.client.HTTPSConnection(host, timeout=60)
        _tls.conn, _tls.host = c, host
    return c


def _drop_conn():
    c = getattr(_tls, "conn", None)
    if c is not None:
        c.close()
    _tls.conn = None


def _get(url, start, end, tries=6):
    """Bytes start..end (inclusive) from the archive, retrying rate limits and timeouts.
    Returns (data, total_size)."""
    delay = 2
    orig = url
    url = _resolved.get(orig, url)
    for attempt in range(tries):
        u = urlsplit(url)
        try:
            for _hop in range(5):  # follow Wayback's redirects to the capture it actually has
                c = _conn(u.netloc)
                c.request("GET", u.path + ("?" + u.query if u.query else ""),
                          headers={"User-Agent": UA, "Range": f"bytes={start}-{end}"})
                r = c.getresponse()
                if r.status in (301, 302, 303, 307, 308):
                    r.read()
                    url = urljoin(url, r.getheader("Location"))
                    _resolved[orig] = url
                    u = urlsplit(url)
                    continue
                break
            if r.status in (429, 500, 502, 503, 504):
                r.read()
                raise ArchiveError(f"HTTP {r.status}")
            if r.status not in (200, 206):
                r.read()
                raise RuntimeError(f"archive answered HTTP {r.status}")
            total = None
            cr = r.getheader("Content-Range", "")
            if "/" in cr:
                total = int(cr.rsplit("/", 1)[1])
            if r.status == 206:
                return r.read(), total
            # 200: the archive ignored the range; read what we need and drop the connection.
            data = r.read(end + 1)
            _drop_conn()
            return data[start:end + 1], total or int(r.getheader("Content-Length") or 0) or None
        except (ArchiveError, http.client.HTTPException, OSError) as e:
            _drop_conn()
            if attempt == tries - 1:
                raise
            log(f"{e} for bytes {start}-{end}, retrying in {delay}s")
        time.sleep(delay)
        delay = min(delay * 2, 30)
    raise RuntimeError("unreachable")


def size_of(name):
    if name not in _sizes:
        _, total = _pool.submit(_get, archive_url(name), 0, 0).result()
        if not total:
            raise RuntimeError("archive did not report the file size")
        _sizes[name] = total
    return _sizes[name]


def _chunk(name, k):
    key = (name, k)
    global _cache_size
    with _cache_lock:
        if key in _cache:
            _cache.move_to_end(key)
            return _cache[key]
    size = _sizes[name]
    a, b = k * CHUNK, min(size, (k + 1) * CHUNK) - 1
    t = time.time()
    data, _ = _get(archive_url(name), a, b)
    if len(data) != b - a + 1:
        raise RuntimeError(f"chunk {k}: got {len(data)} bytes, expected {b - a + 1}")
    log(f"{name[:12]}… chunk {k} ({len(data) >> 10} KB) in {time.time() - t:.1f}s")
    with _cache_lock:
        if key not in _cache:
            _cache[key] = data
            _cache_size += len(data)
            while _cache_size > CACHE_BYTES and _cache:
                _, old = _cache.popitem(last=False)
                _cache_size -= len(old)
    return data


def serve(handler, name):
    """Answer GET/HEAD /ninja/wayback/<name>. Returns False if the name isn't ours."""
    if not NAME_RE.match(name):
        return False
    if not archive_url(name):
        handler.send_error(404, "Not in the Wayback index")
        return True
    try:
        size = size_of(name)
    except Exception as e:  # archive unreachable or file not served
        log(f"{name[:12]}… size lookup failed: {e}")
        handler.send_error(502, "Wayback Machine unavailable")
        return True

    rng = parse_range(handler.headers.get("Range"), size)
    if rng is None:
        handler.send_response(416)
        handler.send_header("Content-Range", f"bytes */{size}")
        handler.end_headers()
        return True
    start, end, partial = rng
    handler.send_response(206 if partial else 200)
    handler.send_header("Content-Type", "video/mp4" if name.endswith(".mp4") else "application/octet-stream")
    handler.send_header("Accept-Ranges", "bytes")
    handler.send_header("Content-Length", str(end - start + 1))
    if partial:
        handler.send_header("Content-Range", f"bytes {start}-{end}/{size}")
    handler.end_headers()
    if handler.command == "HEAD":
        return True

    first, last = start // CHUNK, end // CHUNK
    pending = collections.deque()
    nxt = first
    t0, sent = time.time(), 0
    try:
        while nxt <= last or pending:
            while nxt <= last and len(pending) < PARALLEL:
                pending.append((nxt, _pool.submit(_chunk, name, nxt)))
                nxt += 1
            k, fut = pending.popleft()
            data = fut.result()
            lo = start - k * CHUNK if k == first else 0
            hi = end - k * CHUNK + 1 if k == last else len(data)
            handler.wfile.write(data[lo:hi])
            sent += hi - lo
    except (ConnectionResetError, BrokenPipeError, ConnectionAbortedError):
        log(f"{name[:12]}… player closed the connection after {sent >> 10} KB (seek or stop)")
    except Exception as e:
        log(f"{name[:12]}… stream failed after {sent >> 10} KB: {e}")
    finally:
        for _, fut in pending:
            fut.cancel()
    dt = time.time() - t0
    if sent:
        log(f"{name[:12]}… sent bytes {start}-{start + sent - 1} in {dt:.1f}s "
            f"({sent * 8 / max(dt, 0.001) / 1e6:.1f} Mbit/s)")
    return True
