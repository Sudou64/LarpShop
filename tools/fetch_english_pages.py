"""Fetch English title pages for games the catalog only has from the Japanese store.

    ..\\.venv\\Scripts\\python.exe -I tools\\fetch_english_pages.py

build_catalog.py adds titles that only the Japanese store still listed. Many of them were
sold in English too and had only left the US/European lists (e.g. Bayonetta 2). Nintendo's
catalog server still returns those English pages by eShop ID ("public=false"), so this
finds each game's English-store eShop ID and saves the page, for build_catalog.py to use
instead of the Japanese one.

eShop ID sources, by store (same platform + 3-letter game code as build_catalog.py):
  US  nintendo.com pages archived by the Wayback Machine (eshop-data/wayback/noa_results.jsonl;
      IDs with no product code are fetched and identified by the page's own code),
      3dsdb list_US, titles.xml US
  CA  titles.xml CA
  GB  3dsdb list_GB, titles.xml GB
  AU  titles.xml AU
(titles.xml: github.com/nitrate92/Nintendo-3DS-Wii-U-eShop-Images, in
eshop-data/nitrate92-download/titles_xml.) A page counts only if its own product code is
the same game. Store preference when several exist: US, CA, GB, AU.

Writes, in saveShop's layout so build_catalog.py can read it:
    F:\\WiiU\\eshop-data\\wiiu\\samurai_english\\<STORE>\\en\\title\\<eShop ID>         (XML)
    F:\\WiiU\\eshop-data\\wiiu\\samurai_english\\<STORE>\\en\\title\\aocs\\<eShop ID>    (XML, if any)
    F:\\WiiU\\eshop-data\\wiiu\\samurai_english\\english_pages.json   {"WUP:AQU": ["US", "20010000008287"], ...}
Pages already saved are not fetched again.
"""
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, r"F:\WiiU\tools")
from nintendo_fetch import fetch  # noqa: E402

DATA = r"F:\WiiU\eshop-data"
OUT = os.path.join(DATA, "wiiu", "samurai_english")
INDEX = os.path.join(os.path.dirname(HERE), "site", "data", "US", "en", "index.json")
SAMURAI = "https://samurai.wup.shop.nintendo.net/samurai/ws/{store}/{path}?lang=en&shop_id=2"
STORES = ["US", "CA", "GB", "AU"]


def game_key(code):
    m = re.fullmatch(r"(WUP|CTR|KTR)-?[A-Z]-?([A-Z0-9]{3})[A-Z0-9]", code or "")
    return ("WUP" if m.group(1) == "WUP" else "3DS") + ":" + m.group(2) if m else None


def candidates(catalog_ids):
    """[(store, eShop ID, game key or None)] in preference order."""
    out = []
    for line in open(os.path.join(DATA, "wayback", "noa_results.jsonl"), encoding="utf-8"):
        r = json.loads(line)
        if r.get("nsuid") and r["nsuid"] not in catalog_ids:
            out.append(("US", r["nsuid"], game_key(r.get("product_code"))))
    for reg, store in [("US", "US"), ("GB", "GB")]:
        for r in json.load(open(os.path.join(DATA, "3dsdb", f"list_{reg}.json"), encoding="utf-8")):
            key = game_key(r.get("Product Code"))  # None for DSiWare (TWL-), not in this catalog
            if r.get("UID") and key and (r.get("Product Code") or "")[4:5] not in ("U", "M"):
                out.append((store, r["UID"], key))
    for store in STORES:
        p = os.path.join(DATA, "nitrate92-download", "titles_xml", f"titles{store}.xml")
        for i, code in re.findall(r'id="(\d+)"><product_code>([^<]*)', open(p, encoding="utf-8").read()):
            if game_key(code):
                out.append((store, i, game_key(code)))
    return sorted(set(out), key=lambda c: STORES.index(c[0]))


def main():
    index = json.load(open(INDEX, encoding="utf-8"))["titles"]
    catalog_ids = {str(t["id"]) for t in index}
    wanted = {game_key(t["product_code"]) for t in index if t.get("store") == "JP"} - {None}
    found = {}
    fetched = 0
    for store, ns_uid, key in candidates(catalog_ids):
        if key is not None and (key not in wanted or key in found):
            continue  # code known: skip games we don't need or already have
        path = os.path.join(OUT, store, "en", "title", ns_uid)
        if not os.path.exists(path):
            status, _, body = fetch(SAMURAI.format(store=store, path=f"title/{ns_uid}"))
            fetched += 1
            time.sleep(0.4)
            if status != 200 or b"<title " not in body:
                continue
            os.makedirs(os.path.dirname(path), exist_ok=True)
            open(path, "wb").write(body)
            status, _, aocs = fetch(SAMURAI.format(store=store, path=f"title/{ns_uid}/aocs"))
            time.sleep(0.4)
            if status == 200 and b"<aoc" in aocs:
                os.makedirs(os.path.join(os.path.dirname(path), "aocs"), exist_ok=True)
                open(os.path.join(os.path.dirname(path), "aocs", ns_uid), "wb").write(aocs)
        m = re.search(rb"<product_code>([^<]*)</product_code>", open(path, "rb").read())
        page_key = game_key(m.group(1).decode()) if m else None
        if page_key in wanted and page_key not in found:
            found[page_key] = [store, ns_uid]
    with open(os.path.join(OUT, "english_pages.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(dict(sorted(found.items())), f, indent=1)
    by_store = {s: sum(1 for v in found.values() if v[0] == s) for s in STORES}
    print(f"{fetched} pages fetched; English pages for {len(found)} of {len(wanted)} JP-only games: {by_store}")


if __name__ == "__main__":
    main()
