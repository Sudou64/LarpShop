"""Fetch catalog pieces saveShop doesn't scrape, straight from Nintendo's catalog server.

    py -3 tools\\fetch_extra_catalog.py [--region US] [--lang en]

Needs F:\\WiiU\\tools\\nintendo_fetch.py and the Nintendo root CAs it uses (exported from
the console's public certificate store). Writes JSON next to build_catalog.py's output:

    site/data/<REGION>/<LANG>/tickets/<title id>.json   pass lists ("tickets")
    site/data/<REGION>/<LANG>/demo/<demo id>.json       demo information
    site/data/<REGION>/<LANG>/eshop_message_about.json  "About Nintendo eShop" text
"""
import argparse
import json
import os
import sys
import time
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, r"F:\WiiU\tools")
from build_catalog import to_json  # noqa: E402
from nintendo_fetch import fetch  # noqa: E402

SAMURAI = "https://samurai.wup.shop.nintendo.net/samurai/ws/{region}/"


def to_doc(xml_bytes):
    root = ET.fromstring(xml_bytes)
    return {c.tag: to_json(c) for c in root}


def save(path, doc):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(doc, f, ensure_ascii=False, separators=(",", ":"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--region", default="US")
    ap.add_argument("--lang", default="en")
    ap.add_argument("--home-region", default="GB", help="store whose home page (banners) to borrow")
    ap.add_argument("--home-lang", default="en")
    args = ap.parse_args()
    base = SAMURAI.format(region=args.region)
    q = f"lang={args.lang}&shop_id=2"
    out = os.path.join(os.path.dirname(HERE), "site", "data", args.region, args.lang)

    titles = []
    for fn in os.listdir(os.path.join(out, "title")):
        titles.append(json.load(open(os.path.join(out, "title", fn), encoding="utf-8"))["title"])

    def get(path, dest):
        status, _, body = fetch(base + path + ("&" if "?" in path else "?") + q)
        time.sleep(0.5)
        if status == 200 and body.strip():
            doc = to_doc(body)
            if "error" not in doc:
                save(dest, doc)
                return True
        print(f"  {status} {path}")
        return False

    n = 0
    for t in titles:
        if t.get("ticket_available"):
            n += get(f"title/{t['id']}/tickets?offset=0&limit=50", os.path.join(out, "tickets", f"{t['id']}.json"))
    print(f"pass lists: {n}")

    n = 0
    for t in titles:
        for d in (t.get("demo_titles") or {}).get("demo_title", []) or []:
            n += get(f"demo/{d['id']}", os.path.join(out, "demo", f"{d['id']}.json"))
    print(f"demos: {n}")

    get("eshop_message/about", os.path.join(out, "eshop_message_about.json"))
    fetch_home(args.home_region, args.home_lang, out)
    fetch_section("AG", "en", 578746, "video_on_demand", out)
    print("done")


def fetch_section(region, lang, directory_id, key, out):
    """A home page section that survives only in other stores (e.g. "Video on Demand",
    still listed in the Caribbean stores): save it, its banner, and its titles' pages so
    build_catalog.py can add it even when the titles left the US catalog."""
    base = SAMURAI.format(region=region)
    status, _, body = fetch(base + f"directory/{directory_id}?lang={lang}&shop_id=2&limit=50")
    if status != 200:
        print(f"  section {key}: {status}")
        return
    d = to_doc(body).get("directory") or {}
    ids = [c["title"]["id"] for c in (d.get("contents") or {}).get("content", []) if c.get("title")]
    banner = ""
    url = d.get("banner_url") or ""
    if url:
        fn = url.rsplit("/", 1)[-1]
        path = os.path.join(out, "banners", fn)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if not os.path.exists(path):
            s, _, img = fetch(url)
            if s == 200 and img:
                open(path, "wb").write(img)
        banner = "banners/" + fn if os.path.exists(path) else ""
    for tid in ids:
        dest = os.path.join(out, "extra_titles", f"{tid}.json")
        status, _, tb = fetch(base + f"title/{tid}?lang={lang}&shop_id=2")
        time.sleep(0.4)
        if status == 200:
            doc = to_doc(tb)
            if "title" in doc:
                save(dest, doc)
    save(os.path.join(out, "sections", f"{key}.json"), {
        "key": key, "region": region, "name": d.get("name", ""), "description": d.get("description", ""),
        "banner": banner, "w": d.get("banner_width"), "h": d.get("banner_height"), "titles": ids})
    print(f"section {key} from {region}: {len(ids)} titles, banner {'yes' if banner else 'no'}")


def fetch_home(region, lang, out):
    """The US home page is empty on the server, but the European/Australian stores still
    have theirs. Save that section list and download its banners for build_catalog.py."""
    status, _, body = fetch(SAMURAI.format(region=region) + f"directories?lang={lang}&pattern=A")
    if status != 200:
        print(f"  home page: {status}")
        return
    doc = to_doc(body)
    dirs = (doc.get("directories") or {}).get("directory") or []
    bdir = os.path.join(out, "banners")
    os.makedirs(bdir, exist_ok=True)
    sections = []
    for d in dirs:
        url = d.get("banner_url") or ""
        local = ""
        if url:
            fn = url.rsplit("/", 1)[-1]
            path = os.path.join(bdir, fn)
            if not os.path.exists(path):
                s, _, img = fetch(url)
                time.sleep(0.3)
                if s == 200 and img:
                    open(path, "wb").write(img)
            if os.path.exists(path):
                local = "banners/" + fn
        name = (d.get("name") or "")
        sections.append({"id": d.get("id"), "type": d.get("type"), "name": name if isinstance(name, str) else "",
                         "alias": d.get("alias", ""), "banner": local,
                         "w": d.get("banner_width"), "h": d.get("banner_height")})
    save(os.path.join(out, "home_source.json"), {"region": region, "sections": sections})
    print(f"home page from {region}: {len(sections)} sections, {sum(1 for s in sections if s['banner'])} banners")


if __name__ == "__main__":
    main()
