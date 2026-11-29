"""Copy the shareable parts of this project into the public Larpshop repository folder.

    py -3 tools\\export_repo.py [--dest ..\\larpshop]

Only the paths listed below are replaced in the destination; files that live only in the
repository (README.md, .gitignore, LICENSE, .git) are left alone, so
re-run it after every change here.

What is left out, to keep the repository light:
- Game icons, banners and screenshots: the catalog keeps Nintendo's CDN URLs. Home-page
  banners that were downloaded from that CDN (site/data/<R>/<L>/banners/<sha256>.jpg) are
  dropped and their references rewritten to the CDN URL. Only pictures that exist on no
  CDN (banners/final/, reconstructed from archive.org captures, and the generated
  publisher_*.png tiles) are kept.
- Backups of replaced pages (_original/, _rebuilt/), logs, caches, build output.
"""
import argparse
import os
import re
import shutil

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CDN = "https://kanzashi-wup.cdn.nintendo.net/i/"
HASH_BANNER = re.compile(r'"banners/([0-9a-f]{64}\.(?:jpg|png))"')

FILES = ["serve.py", "run_wiiu.py", "mii_cache.py", "cdn_cache.py", "wayback_video.py",
         "certs/nintendo-ca.pem",
         "plugin/Makefile", "plugin/larpshop.wps"]
TREES = {"site": "site", "plugin/src": "plugin/src", "tools": "tools",
         os.path.join("..", "eshop-data", "wayback", "videos.pages"): "data/wayback-videos"}
SKIP_DIRS = {"_original", "_rebuilt", "__pycache__"}
SKIP_FILES = {"site/README.md"}  # the original dump's readme


def ignore(src_root):
    def f(d, names):
        rel = os.path.relpath(d, HERE).replace("\\", "/")
        out = {n for n in names if n in SKIP_DIRS or f"{rel}/{n}" in SKIP_FILES}
        if rel.endswith("/banners"):  # CDN copies: fetched from Nintendo instead
            out |= {n for n in names if re.fullmatch(r"[0-9a-f]{64}\.(jpg|png)", n)}
        return out
    return f


def rewrite_banners(site_dir):
    n = 0
    for root, _, files in os.walk(os.path.join(site_dir, "data")):
        for name in files:
            if not name.endswith(".json"):
                continue
            path = os.path.join(root, name)
            with open(path, encoding="utf-8") as f:
                text = f.read()
            new, k = HASH_BANNER.subn(lambda m: f'"{CDN}{m.group(1)}"', text)
            if k:
                with open(path, "w", encoding="utf-8", newline="") as f:
                    f.write(new)
                n += k
    return n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dest", default=os.path.join(os.path.dirname(HERE), "larpshop"))
    dest = os.path.abspath(ap.parse_args().dest)
    os.makedirs(dest, exist_ok=True)

    for src, dst in TREES.items():
        target = os.path.join(dest, dst)
        if os.path.isdir(target):
            shutil.rmtree(target)
        shutil.copytree(os.path.join(HERE, src), target, ignore=ignore(src))
    for rel in FILES:
        target = os.path.join(dest, rel)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        shutil.copy2(os.path.join(HERE, rel), target)

    n = rewrite_banners(os.path.join(dest, "site"))
    print(f"exported to {dest}; {n} banner references now point at Nintendo's CDN")


if __name__ == "__main__":
    main()
