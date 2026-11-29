"""Create the star-rating images missing from the dump.

    ..\\.venv\\Scripts\\python.exe tools\\make_star_images.py

Only 3.0-5.0 (shelf list) and 4.5-5.0 (title page) star images survived. Real ratings
range from 1 to 5, so this builds the others by cutting full and half stars out of
the existing 05 and 04h images. Empty stars come from the 3-star list image where
available, otherwise they are greyed-out full stars. Existing files are never touched.
"""
import os
from PIL import Image, ImageEnhance

IMG = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "site", "image")
FAMILIES = [
    os.path.join(IMG, "shelf01_01", "img_relating_"),
    os.path.join(IMG, "data01_01", "img_data01_01_evaluation_small_"),
    os.path.join(IMG, "data01_01", "img_data01_01_evaluation_large_"),
]
NAMES = ["00", "01", "01h", "02", "02h", "03", "03h", "04", "04h", "05"]


def slots(im):
    """x-ranges of the five stars, split halfway between them."""
    a = im.getchannel("A")
    w, h = im.size
    cols = [any(a.getpixel((x, y)) > 40 for y in range(h)) for x in range(w)]
    runs, start = [], None
    for x, on in enumerate(cols + [False]):
        if on and start is None:
            start = x
        elif not on and start is not None:
            runs.append((start, x))
            start = None
    runs = [r for r in runs if r[1] - r[0] > 2]
    if len(runs) != 5:
        raise SystemExit(f"expected 5 stars, found {len(runs)} runs")
    edges = [0] + [(runs[i][1] + runs[i + 1][0]) // 2 for i in range(4)] + [w]
    return [(edges[i], edges[i + 1]) for i in range(5)]


def grey(tile):
    rgb = ImageEnhance.Color(tile).enhance(0.0)
    rgb = ImageEnhance.Brightness(rgb).enhance(1.6)
    return rgb


def main():
    made = 0
    for fam in FAMILIES:
        full = Image.open(fam + "05.png").convert("RGBA")
        half = Image.open(fam + "04h.png").convert("RGBA")
        sl = slots(full)
        full_t = [full.crop((a, 0, b, full.size[1])) for a, b in sl]
        half_t = half.crop((sl[4][0], 0, sl[4][1], half.size[1]))
        three = fam + "03.png"
        if os.path.exists(three):
            e = Image.open(three).convert("RGBA")
            empty_t = e.crop((sl[4][0], 0, sl[4][1], e.size[1]))
        else:
            empty_t = grey(full_t[4])
        for name in NAMES:
            path = fam + name + ".png"
            if os.path.exists(path):
                continue
            stars = int(name[:2]) + (0.5 if name.endswith("h") else 0)
            out = Image.new("RGBA", full.size, (0, 0, 0, 0))
            for k, (a, b) in enumerate(sl):
                if stars >= k + 1:
                    tile = full_t[k]
                elif stars >= k + 0.5:
                    tile = half_t
                else:
                    tile = empty_t
                out.paste(tile, (a, 0), tile)
            out.save(path)
            made += 1
            print("made", os.path.relpath(path, IMG))
    print(f"{made} images created")


if __name__ == "__main__":
    main()
