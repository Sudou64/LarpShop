"""Home page tiles for the publisher sections, made from each publisher's game icons.

    ..\\.venv\\Scripts\\python.exe tools\\make_publisher_tiles.py

The eShop never had publisher logos, so each tile shows three of the publisher's most
rated games' icons in the style of Nintendo's own "Video on Demand" banner (icons in white
rounded frames on a grey gradient, with a reflection). Icons come from the saveShop image
download (F:\\WiiU\\eshop-data\\wiiu\\kanzashi); missing ones are fetched from Nintendo's
image server with verified TLS. Writes site/data/<R>/<L>/banners/publisher_<id>.png;
run tools\\build_catalog.py afterwards so the home page uses them.
"""
import io
import json
import os
import sys

from PIL import Image, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(os.path.dirname(HERE), "site", "data", "US", "en")
ICONS = r"F:\WiiU\eshop-data\wiiu\kanzashi"
sys.path.insert(0, r"F:\WiiU\tools")

SS = 3  # supersampling for smooth edges


def icon_image(url):
    fn = url.rsplit("/", 1)[-1]
    path = os.path.join(ICONS, fn)
    if not os.path.exists(path):
        try:
            from nintendo_fetch import fetch
            status, _, body = fetch(url)
        except Exception:
            return None
        if status != 200 or not body:
            return None
        os.makedirs(ICONS, exist_ok=True)
        open(path, "wb").write(body)
    try:
        return Image.open(path).convert("RGB")
    except OSError:
        return None


def rounded_mask(size, radius):
    m = Image.new("L", size, 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, size[0] - 1, size[1] - 1), radius=radius, fill=255)
    return m


def vertical_gradient(size, top, bottom):
    w, h = size
    g = Image.new("RGB", (1, h))
    for y in range(h):
        t = y / max(1, h - 1)
        g.putpixel((0, y), tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3)))
    return g.resize((w, h))


def framed(icon, frame):
    """An icon inside a white rounded frame, like the Video on Demand banner."""
    f = vertical_gradient((frame, frame), (255, 255, 255), (214, 214, 214))
    out = Image.new("RGBA", (frame, frame), (0, 0, 0, 0))
    out.paste(f, (0, 0), rounded_mask((frame, frame), frame // 7))
    d = ImageDraw.Draw(out)
    d.rounded_rectangle((0, 0, frame - 1, frame - 1), radius=frame // 7, outline=(170, 170, 170, 255), width=max(1, SS))
    inner = int(frame * 0.8)
    ic = icon.resize((inner, inner), Image.LANCZOS)
    off = (frame - inner) // 2
    out.paste(ic, (off, off), rounded_mask((inner, inner), inner // 10))
    return out


def make_tile(icons, w, h):
    W, H = w * SS, h * SS
    img = vertical_gradient((W, H), (221, 221, 221), (50, 50, 50)).convert("RGBA")
    frame = int(H * 0.60)
    gap = int(frame * 0.14)
    top = int(H * 0.09)
    n = len(icons)
    x = (W - (n * frame + (n - 1) * gap)) // 2
    for ic in icons:
        f = framed(ic, frame)
        # soft shadow
        sh = Image.new("RGBA", (frame, frame), (0, 0, 0, 0))
        sh.paste((0, 0, 0, 90), (0, 0), rounded_mask((frame, frame), frame // 7))
        sh = sh.filter(ImageFilter.GaussianBlur(SS * 2))
        img.alpha_composite(sh, (x + SS, top + SS * 2))
        img.alpha_composite(f, (x, top))
        # reflection: flipped, fading out
        ref = f.transpose(Image.FLIP_TOP_BOTTOM)
        fade = Image.new("L", (frame, frame), 0)
        fd = ImageDraw.Draw(fade)
        for y in range(frame):
            fd.line((0, y, frame, y), fill=max(0, int(70 * (1 - y / (frame * 0.45)))))
        ref.putalpha(Image.composite(ref.getchannel("A"), Image.new("L", ref.size, 0), fade).point(lambda v: v * 70 // 255))
        img.alpha_composite(ref, (x, top + frame + SS))
        x += frame + gap
    return img.convert("RGB").resize((w, h), Image.LANCZOS)


def main():
    store = json.load(open(os.path.join(DATA, "store.json"), encoding="utf-8"))
    index = {t["id"]: t for t in json.load(open(os.path.join(DATA, "index.json"), encoding="utf-8"))["titles"]}
    sizes = {h["id"]: (h.get("w") or 312, h.get("h") or 156) for h in store["home"] if h.get("type") == "directory"}
    out_dir = os.path.join(DATA, "banners")
    os.makedirs(out_dir, exist_ok=True)
    made = 0
    for c in store["collections"]:
        pid = c.get("publisher_id")
        if not pid or c["id"] not in sizes:
            continue
        titles = [index[i] for i in c["titles"] if i in index and index[i].get("icon_url")]
        # Wii U games first, then Virtual Console, then 3DS; within each, most rated first
        def rank(t):
            p = t["platform"]
            group = 0 if p.get("device") == "WUP" and p.get("category") == 11 else 1 if p.get("device") == "WUP" else 2
            return (group, -((t.get("star_rating_info") or {}).get("votes") or 0))
        titles.sort(key=rank)
        icons = []
        for t in titles:
            im = icon_image(t["icon_url"])
            if im:
                icons.append(im)
            if len(icons) == 3:
                break
        if not icons:
            print(f"  {c['name']}: no icons")
            continue
        w, h = sizes[c["id"]]
        make_tile(icons, w, h).save(os.path.join(out_dir, f"publisher_{pid}.png"), optimize=True)
        made += 1
        print(f"  {c['name']}: tile from {len(icons)} icons")
    print(f"{made} publisher tiles in {out_dir}")


if __name__ == "__main__":
    main()
