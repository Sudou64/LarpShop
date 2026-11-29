"""Create the screenshot viewer's previous/next buttons (missing from the dump).

    ..\\.venv\\Scripts\\python.exe tools\\make_screenshot_arrows.py

The stylesheet places them at the screen edges as 108x217 tabs
(#screen_switch .box_pager). Existing files are never overwritten.
"""
import os
from PIL import Image, ImageDraw

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "site", "image", "data01_01")
W, H, SS = 108, 217, 4  # supersample for smooth edges


def tab(direction):
    w, h = W * SS, H * SS
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    r = 40 * SS
    # Tab attached to the screen edge: rounded on the inner side only.
    if direction == "back":
        d.rounded_rectangle((-r, 0, w - 4 * SS, h), radius=r, fill=(255, 255, 255, 235), outline=(200, 200, 200, 255), width=3 * SS)
    else:
        d.rounded_rectangle((4 * SS, 0, w + r, h), radius=r, fill=(255, 255, 255, 235), outline=(200, 200, 200, 255), width=3 * SS)
    cx, cy, s = w // 2, h // 2, 26 * SS
    if direction == "back":
        pts = [(cx + s // 2, cy - s), (cx - s // 2, cy), (cx + s // 2, cy + s)]
    else:
        pts = [(cx - s // 2, cy - s), (cx + s // 2, cy), (cx - s // 2, cy + s)]
    d.line(pts, fill=(255, 150, 0, 255), width=12 * SS, joint="curve")
    for x, y in (pts[0], pts[2]):
        d.ellipse((x - 6 * SS, y - 6 * SS, x + 6 * SS, y + 6 * SS), fill=(255, 150, 0, 255))
    return im.resize((W, H), Image.LANCZOS)


for name in ("back", "next"):
    path = os.path.join(OUT, f"btn_data01_01_{name}.png")
    if os.path.exists(path):
        print("exists", path)
        continue
    tab(name).save(path)
    print("made", path)
