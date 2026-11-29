"""Give Japan-only catalog titles their English name, where one exists.

    ..\\.venv\\Scripts\\python.exe -I tools\\build_english_names.py

build_catalog.py imports english_names() from here and applies the names itself, so
running this file on its own is only needed to re-apply names without a rebuild.
Titles that build_catalog.py gave a full English page ("page_store") are left alone.

build_catalog.py adds titles that only the Japanese store still listed. Some of them are
not Japan-only games: they were sold in the US or Europe too but had been taken off those
stores' lists before the scrape (e.g. Bayonetta 2, WUP-x-AQUJ / AQUE / AQUP). Those come
in with their Japanese name only, so searching for the English name finds nothing.

For each title with "store": "JP" in site/data/US/en/index.json, the same game (same
platform and 3-letter game code, as in build_catalog.py) is looked up, in this order, in:
  1. the English-language store lists from Nintendo's titles.xml (GB, AU, US, CA, IE, NZ),
     saved by github.com/nitrate92/Nintendo-3DS-Wii-U-eShop-Images
     (F:\\WiiU\\eshop-data\\nitrate92-download\\titles_xml)
  2. WiiUBrew's title database (US/EU product codes; Wii U only)
  3. 3dsdb's US and GB lists (3DS only; updates and demos skipped)
When found, "name" becomes the English name and the Japanese name is kept as "name_ja",
in index.json (search also matches name_ja) and in the title page. Descriptions and other
page text stay Japanese: no English copy of those pages survives.
Safe to run again: the Japanese name is always taken from name_ja when present.
"""
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(HERE), "site", "data", "US", "en")
DATA = r"F:\WiiU\eshop-data"
XML_DIR = os.path.join(DATA, "nitrate92-download", "titles_xml")
XML_REGIONS = ["GB", "AU", "US", "CA", "IE", "NZ"]


def game_key(code):
    m = re.fullmatch(r"(WUP|CTR|KTR)-[A-Z]-([A-Z0-9]{3})[A-Z0-9]", code or "")
    return ("WUP" if m.group(1) == "WUP" else "3DS", m.group(2)) if m else None


def clean(name):
    return re.sub(r"\s+", " ", name).strip()


def english_names():
    names = {}  # game key -> (source, name)

    def add(code, name, source):
        key = game_key(code)
        if key and name and key not in names:
            names[key] = (source, clean(name))

    for reg in XML_REGIONS:
        p = os.path.join(XML_DIR, f"titles{reg}.xml")
        if not os.path.exists(p):
            continue
        text = open(p, encoding="utf-8").read()
        for code, name in re.findall(r"<product_code>([^<]*)</product_code><name>([^<]*)</name>", text):
            add(code, name.replace("&amp;", "&"), f"eShop titles.xml ({reg})")

    p = os.path.join(DATA, "wiiubrew", "title_database.txt")
    if os.path.exists(p):
        text = open(p, encoding="utf-8").read()
        for name, code in re.findall(r"\n\| ([^\n|]+)\n\| (WUP-[A-Z]-[A-Z0-9]{3}[EP])\n", text):
            add(code, name, "WiiUBrew title database")

    for reg in ["US", "GB"]:
        p = os.path.join(DATA, "3dsdb", f"list_{reg}.json")
        if not os.path.exists(p):
            continue
        for r in json.load(open(p, encoding="utf-8")):
            code, name = r.get("Product Code") or "", r.get("Name") or ""
            if code[4:5] in ("U", "M") or re.search(r"Update Ver|Demo", name):
                continue
            add(code, name, f"3dsdb ({reg})")
    return names


def main():
    names = english_names()
    ip = os.path.join(OUT, "index.json")
    index = json.load(open(ip, encoding="utf-8"))
    changed = 0
    for t in index["titles"]:
        if t.get("store") != "JP" or t.get("page_store"):
            continue  # page_store: build_catalog.py already used the English page
        ja = t.get("name_ja") or t["name"]
        found = names.get(game_key(t.get("product_code")))
        t.pop("name_ja", None)
        t["name"] = ja
        if found:
            t["name"], t["name_ja"] = found[1], ja
            changed += 1
        tp = os.path.join(OUT, "title", f"{t['id']}.json")
        if os.path.exists(tp):
            doc = json.load(open(tp, encoding="utf-8"))
            doc["title"]["name"] = t["name"]
            doc["title"].pop("name_ja", None)
            if found:
                doc["title"]["name_ja"] = ja
            with open(tp, "w", encoding="utf-8", newline="\n") as f:
                json.dump(doc, f, ensure_ascii=False, separators=(",", ":"))
    with open(ip, "w", encoding="utf-8", newline="\n") as f:
        json.dump(index, f, ensure_ascii=False, separators=(",", ":"))
    jp = sum(1 for t in index["titles"] if t.get("store") == "JP")
    print(f"{changed} of {jp} Japan-only titles now have an English name")


if __name__ == "__main__":
    main()
