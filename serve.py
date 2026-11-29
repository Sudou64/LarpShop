"""Serve the offline Wii U eShop layout on http://localhost:8080/.

Usage:  py -3 serve.py [port]

The site is fully static (all store data is faked in the browser by
site/js/pc-mock-data.js), so any static web server works. This one only adds
no-cache headers so edits show up on reload.
"""
import functools
import http.server
import os
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "site")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdn_cache  # noqa: E402
import mii_cache  # noqa: E402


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

    def do_GET(self):
        if cdn_cache.serve(self, self.path.split("?", 1)[0]):  # game art: /kanzashi/<wup|ctr>/<hash>.jpg
            return
        if mii_cache.serve(self, self.path.split("?", 1)[0]):  # profile picture: /mii/<account id>.png
            return
        super().do_GET()


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8080
    handler = functools.partial(Handler, directory=ROOT)
    with http.server.ThreadingHTTPServer(("0.0.0.0", port), handler) as httpd:
        print(f"Serving {ROOT}")
        print(f"Open http://localhost:{port}/  (Ctrl+C to stop)")
        httpd.serve_forever()


if __name__ == "__main__":
    main()
