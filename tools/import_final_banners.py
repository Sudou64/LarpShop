"""Scale the archived final-store home banners to their real tile sizes.

    ..\\.venv\\Scripts\\python.exe tools\\import_final_banners.py [--src DIR] [--force]

Reads tools/final_home_layout.json. Each item with a "pic" is a screen capture from the
archive.org item WiiUeShop-Backup (about 1/1.53 of real size); it is scaled to the
item's w x h and written to site/data/US/en/banners/final/<name>.png (section bars keep
their transparent corners) or .jpg (tiles; the page rounds their corners). Run
tools/build_catalog.py afterwards.

Upscaling: with Real-ESRGAN (realesrgan-ncnn-vulkan, official Windows build with models in
F:\\WiiU\\tools\\realesrgan) each capture is first upscaled 4x on the GPU, then reduced to the
tile size, which gives much sharper art and logo text than plain resizing. Game and
category tiles use the realesrgan-x4plus-anime model (clean lines on illustrated key art);
section bars use realesrgan-x4plus (keeps their background patterns). 4x results are cached
next to the captures (upscaled/<model>/). Without the program, plain Lanczos resizing is used.
"""
import argparse
import json
import os
import re
import subprocess

from PIL import Image

ESRGAN = r"F:\WiiU\tools\realesrgan\realesrgan-ncnn-vulkan.exe"
MODEL_TILE = "realesrgan-x4plus-anime"
MODEL_BAR = "realesrgan-x4plus"


def upscaled(src, model, cache_root):
    """4x Real-ESRGAN version of src (cached), or None when unavailable."""
    if not os.path.exists(ESRGAN):
        return None
    dest = os.path.join(cache_root, model, os.path.splitext(os.path.basename(src))[0] + ".png")
    if not os.path.exists(dest):
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        r = subprocess.run([ESRGAN, "-i", src, "-o", dest, "-n", model, "-s", "4"],
                           cwd=os.path.dirname(ESRGAN), capture_output=True, text=True)
        if r.returncode != 0 or not os.path.exists(dest):
            print(f"  Real-ESRGAN failed on {os.path.basename(src)}; using plain resize")
            return None
    return dest

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(os.path.dirname(HERE), "site", "data", "US", "en")
SRC = r"F:\WiiU\eshop-data\ia-WiiUeShop-Backup\eshopfrontpagebannersarchive-MARCH26"
PAGE_BG = (238, 238, 238)  # the shop's page background (#eee)


def out_name(item):
    stem = re.sub(r"[^a-z0-9]+", "_", os.path.splitext(item["pic"])[0].lower()).strip("_")
    return f"banners/final/{stem}.{'png' if 'partition' in item else 'jpg'}"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--src", default=SRC)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--no-upscale", action="store_true", help="plain Lanczos resizing only")
    args = ap.parse_args()
    cache_root = os.path.join(args.src, "upscaled")
    layout = json.load(open(os.path.join(HERE, "final_home_layout.json"), encoding="utf-8"))
    made = 0
    for item in layout["items"]:
        if "pic" not in item:
            continue
        dest = os.path.join(DATA, out_name(item))
        if os.path.exists(dest) and not args.force:
            continue
        src = os.path.join(args.src, item["pic"])
        if not os.path.exists(src):
            print(f"  missing capture: {item['pic']}")
            continue
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        big = None if args.no_upscale else upscaled(src, MODEL_BAR if "partition" in item else MODEL_TILE, cache_root)
        im = Image.open(big or src).convert("RGBA").resize((item["w"], item["h"]), Image.LANCZOS)
        if dest.endswith(".png"):
            im.save(dest, optimize=True)
        else:
            bg = Image.new("RGBA", im.size, PAGE_BG + (255,))
            bg.alpha_composite(im)
            bg.convert("RGB").save(dest, quality=92, optimize=True)
        made += 1
        print(f"  {out_name(item)}  {item['w']}x{item['h']}{'  (upscaled)' if big else ''}")
    print(f"{made} banners written")


if __name__ == "__main__":
    main()
