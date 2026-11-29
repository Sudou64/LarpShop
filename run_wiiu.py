"""Serve the shop to the real Wii U eShop app, opened through the Larpshop plugin.

The plugin makes the eShop app open
    http://<this PC's IP>:<port>/ninja/wood_index.html?<params>
and this serves site\\ under /ninja/ (plus Mii pictures, Nintendo CDN pictures for
browsers and trailers streamed from the Wayback Machine).

    python run_wiiu.py                 # port 80, the plugin's default
    python run_wiiu.py --port 8080     # any port; set the same one in the plugin

In the Aroma plugin menu (L + Down + SELECT) -> Larpshop, set Server IP and Server port
to match, then open Nintendo eShop. Requests and the page's error reports go to
logs\\requests.log.
"""
import argparse
import functools
import http.server
import json
import os
import socket
import sys
import threading
import time
from urllib.parse import urlsplit

HERE = os.path.dirname(os.path.abspath(__file__))
SITE = os.path.join(HERE, "site")
LOG_DIR = os.path.join(HERE, "logs")
sys.path.insert(0, HERE)
import cdn_cache  # noqa: E402
import mii_cache  # noqa: E402
import wayback_video  # noqa: E402

PREFIX = "/ninja/"
ENTRY = PREFIX + "wood_index.html"
_log_lock = threading.Lock()


def log(entry):
    os.makedirs(LOG_DIR, exist_ok=True)
    line = json.dumps(entry, ensure_ascii=False)
    with _log_lock, open(os.path.join(LOG_DIR, "requests.log"), "a", encoding="utf-8") as f:
        f.write(line + "\n")
    print(line[:220], flush=True)


class Handler(http.server.SimpleHTTPRequestHandler):
    extensions_map = {
        **http.server.SimpleHTTPRequestHandler.extensions_map,
        ".js": "application/javascript",
        ".xml": "application/xml",
        ".html": "text/html; charset=utf-8",
    }

    def end_headers(self):
        # Catalog data is large (index.json ~1.4 MB): let browsers keep it, but check for
        # a newer version each time (unchanged files cost a small 304 Not Modified).
        if "/kanzashi/" in self.path:
            pass  # cdn_cache sets its own (immutable) caching
        elif "/data/" in self.path:
            self.send_header("Cache-Control", "no-cache")
        else:
            self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def translate_path(self, path):
        p = urlsplit(path).path
        if p in (ENTRY, "/ninja", PREFIX):
            # "./#shelf?..." from the search page lands on /ninja/. Serve the shop
            # directly: a redirect makes the Wii U browser drop the #fragment.
            p = "/index.html"
        elif p.startswith(PREFIX):
            p = "/" + p[len(PREFIX):]
        return super().translate_path(p)

    def do_GET(self):
        p = urlsplit(self.path).path
        if p == "/":
            self.send_response(302)
            self.send_header("Location", ENTRY)
            self.end_headers()
            return
        if cdn_cache.serve(self, p):  # game art for desktop browsers: /ninja/kanzashi/...
            return
        if mii_cache.serve(self, p):  # profile picture: /ninja/mii/<account id>.png
            return
        if self.serve_video(p):
            return
        super().do_GET()

    def do_HEAD(self):
        if self.serve_video(urlsplit(self.path).path):
            return
        super().do_HEAD()

    def serve_video(self, p):
        # Withdrawn eShop videos, streamed from the Wayback Machine: /ninja/wayback/<hash>.<ext>
        if p.startswith(PREFIX + "wayback/"):
            if not wayback_video.serve(self, p.rsplit("/", 1)[1]):
                self.send_error(404)
            return True
        if p.lower().endswith((".mp4", ".moflex")):
            return self.serve_ranged(self.translate_path(self.path))
        return False

    def serve_ranged(self, fs_path):
        """Serve a local video file with HTTP Range support (the console's player seeks with it)."""
        if not os.path.isfile(fs_path):
            return False
        size = os.path.getsize(fs_path)
        rng = wayback_video.parse_range(self.headers.get("Range"), size)
        if rng is None:
            self.send_response(416)
            self.send_header("Content-Range", f"bytes */{size}")
            self.end_headers()
            return True
        start, end, partial = rng
        status = 206 if partial else 200
        self.send_response(status)
        self.send_header("Content-Type", "video/mp4" if fs_path.lower().endswith(".mp4") else "application/octet-stream")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(end - start + 1))
        if status == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        if self.command == "HEAD":
            return True
        with open(fs_path, "rb") as f:
            f.seek(start)
            left = end - start + 1
            try:
                while left > 0:
                    chunk = f.read(min(65536, left))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    left -= len(chunk)
            except (ConnectionResetError, BrokenPipeError, ConnectionAbortedError):
                pass  # the player closed the connection (seek or stop)
        return True

    def do_POST(self):
        if urlsplit(self.path).path == "/debug/report":
            n = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(min(n, 20000)).decode("utf-8", "replace")
            log({"time": time.strftime("%Y-%m-%d %H:%M:%S"), "ip": self.client_address[0],
                 "report": body, "ua": self.headers.get("User-Agent", "")})
            self.send_response(204)
            self.end_headers()
            return
        self.send_error(404)

    def log_message(self, fmt, *args):
        log({"time": time.strftime("%Y-%m-%d %H:%M:%S"), "ip": self.client_address[0],
             "host": self.headers.get("Host", "") if hasattr(self, "headers") and self.headers else "",
             "req": self.requestline if hasattr(self, "requestline") else "",
             "status": args[1] if len(args) > 1 else "",
             "ua": self.headers.get("User-Agent", "") if hasattr(self, "headers") and self.headers else ""})


def lan_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ip", default=None, help="this PC's LAN IP, only for the printed hint (default: auto)")
    ap.add_argument("--port", "--http-port", dest="port", type=int, default=80,
                    help="port to serve on; set the same one in the plugin (default: 80)")
    ap.add_argument("--no-dns", action="store_true", help=argparse.SUPPRESS)  # old option, now the only mode
    args = ap.parse_args()
    ip = args.ip or lan_ip()

    handler = functools.partial(Handler, directory=SITE)
    try:
        httpd = http.server.ThreadingHTTPServer(("0.0.0.0", args.port), handler)
    except OSError as e:
        hint = " Ports below 1024 need administrator rights; try --port 8080." if args.port < 1024 else ""
        sys.exit(f"could not open port {args.port}: {e}\nIs another server using it?{hint}")
    print(f"Shop  : http://{ip}:{args.port}{ENTRY}")
    print(f"Wii U : Aroma plugin menu (L + Down + SELECT) -> Larpshop -> Server IP {ip}, Server port {args.port}")
    print(f"Logs  : {os.path.join(LOG_DIR, 'requests.log')}   (Ctrl+C to stop)")
    httpd.serve_forever()


if __name__ == "__main__":
    main()
