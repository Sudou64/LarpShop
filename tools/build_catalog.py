"""Build the offline eShop catalog from a saveShop scrape.

    py -3 tools\\build_catalog.py [--src F:\\WiiU\\eshop-data\\wiiu] [--region US] [--lang en]

Reads Nintendo's samurai XML (samurai/<REGION>/<LANG>/...) and writes JSON that the
in-browser mock server (site/js/pc-mock-data.js) serves to the shop:

    site/data/<REGION>/<LANG>/
        index.json            one compact entry per title (lists, search, wish list)
        title/<id>.json       full title page data, same shape as the real JSON API
        aocs/<id>.json        downloadable content lists
        genres.json publishers.json platforms.json news.json rankings.json
        searchcategory.json languages.json telops.json
        store.json            home page sections, collections and chart contents

Nintendo emptied the home page and charts before the shutdown, so store.json builds
them from the data: collections by system, genre and publisher; charts ordered by
user-rating votes (a stand-in for sales) and star scores.

Image URLs are left pointing at Nintendo's CDN; mapping them to local files is a
separate step.
"""
import argparse
import json
import os
import re
import sys
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
SITE = os.path.join(os.path.dirname(HERE), "site")
KANZASHI = r"F:\WiiU\eshop-data\wiiu\kanzashi"  # saveShop's image download

# Elements that are lists even when the parent isn't simply "<child>s".
LIST_PAIRS = {("news", "news_entry"), ("screenshot", "image_url"), ("screenshot", "thumbnail_url"),
              ("search_categories", "search_category_group"), ("search_category_group", "search_category")}
# Text elements the scripts read as {value: ...} objects.
FORCE_OBJECT = {"image_url", "thumbnail_url"}
INT_RE = re.compile(r"^-?(0|[1-9][0-9]{0,15})$")
FLOAT_RE = re.compile(r"^-?[0-9]+\.[0-9]+$")


# Element text is converted to a number only for these fields (some titles are named "1001").
NUMERIC_TAGS = {"id", "score", "votes", "star1", "star2", "star3", "star4", "star5", "age", "data_size"}


def scalar(text, numeric=True):
    if text == "true":
        return True
    if text == "false":
        return False
    if numeric and INT_RE.match(text):
        return int(text)
    if numeric and FLOAT_RE.match(text):
        return float(text)
    return text


def to_json(el):
    """Nintendo's XML -> the JSON form the shop's scripts expect."""
    children = list(el)
    attrs = {k: scalar(v) for k, v in el.attrib.items()}
    text = (el.text or "").strip()
    if not children:
        if el.tag in FORCE_OBJECT or attrs:
            out = dict(attrs)
            if text or el.tag in FORCE_OBJECT:
                out["value"] = text if el.tag in FORCE_OBJECT else scalar(text, el.tag in NUMERIC_TAGS)
            return out
        return scalar(text, el.tag in NUMERIC_TAGS) if text else {}
    out = dict(attrs)
    for c in children:
        val = to_json(c)
        is_list = el.tag == c.tag + "s" or (el.tag, c.tag) in LIST_PAIRS or el.tag == c.tag + "es"
        if is_list:
            out.setdefault(c.tag, []).append(val)
        elif c.tag in out:  # unexpected repeat: promote to a list
            if not isinstance(out[c.tag], list):
                out[c.tag] = [out[c.tag]]
            out[c.tag].append(val)
        else:
            out[c.tag] = val
    return out


def read_xml(path):
    root = ET.parse(path).getroot()  # <eshop>
    return {c.tag: to_json(c) for c in root}


def write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))


def lst(x):
    if x is None or x == {}:
        return []
    return x if isinstance(x, list) else [x]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--src", default=r"F:\WiiU\eshop-data\wiiu")
    ap.add_argument("--region", default="US")
    ap.add_argument("--lang", default="en")
    ap.add_argument("--extra", default="JP/ja",
                    help="other stores (REGION/lang,...) whose exclusive titles are added; '' for none")
    args = ap.parse_args()

    src = os.path.join(args.src, "samurai", args.region, args.lang)
    out = os.path.join(SITE, "data", args.region, args.lang)
    if not os.path.isdir(src):
        sys.exit(f"no scrape found at {src}")

    # ---- simple endpoints, converted as-is -------------------------------------------
    for name in ["genres", "publishers", "platforms", "news", "rankings", "searchcategory", "languages", "telops"]:
        p = os.path.join(src, name)
        if os.path.exists(p):
            write_json(os.path.join(out, name + ".json"), read_xml(p))

    # ---- full title pages -------------------------------------------------------------
    details = {}
    tdir = os.path.join(src, "title")
    for fn in sorted(os.listdir(tdir)):
        p = os.path.join(tdir, fn)
        if not os.path.isfile(p):
            continue
        doc = read_xml(p)
        if "title" not in doc:  # error page (title withdrawn)
            continue
        t = doc["title"]
        details[str(t["id"])] = t
        write_json(os.path.join(out, "title", fn + ".json"), doc)
    adir = os.path.join(tdir, "aocs")
    if os.path.isdir(adir):
        for fn in os.listdir(adir):
            write_json(os.path.join(out, "aocs", fn + ".json"), read_xml(os.path.join(adir, fn)))

    # ---- compact index from the contents list + details ---------------------------------
    contents = read_xml(os.path.join(src, "contents"))["contents"]
    listed = [c.get("title") for c in lst(contents.get("content")) if c.get("title")]

    # Titles saved by fetch_extra_catalog.py for sections that survive only in other
    # stores (e.g. Video on Demand apps that left the US list): add their pages too.
    edir = os.path.join(out, "extra_titles")
    if os.path.isdir(edir):
        listed_ids = {str(t["id"]) for t in listed}
        for fn in sorted(os.listdir(edir)):
            doc = json.load(open(os.path.join(edir, fn), encoding="utf-8"))
            t = doc.get("title")
            if not t or str(t["id"]) in listed_ids:
                continue
            details.setdefault(str(t["id"]), t)
            write_json(os.path.join(out, "title", f"{t['id']}.json"), doc)
            listed.append(t)

    def make_entry(t, d):
        d = d or {}
        star = t.get("star_rating_info") or {}
        rating = t.get("rating_info") or {}
        entry = {
            "id": t["id"],
            "name": t.get("name", ""),
            "product_code": t.get("product_code", ""),
            "icon_url": t.get("icon_url", ""),
            "banner_url": d.get("banner_url", ""),
            "platform": t.get("platform", {}),
            "publisher": t.get("publisher", {}),
            "display_genre": t.get("display_genre", ""),
            "genre_ids": [g["id"] for g in lst((d.get("genres") or {}).get("genre"))],
            "release_date_on_eshop": t.get("release_date_on_eshop", ""),
            "release_date_on_retail": t.get("release_date_on_retail", ""),
            "eshop_sales": t.get("eshop_sales", False),
            "retail_sales": t.get("retail_sales", False),
            "demo_available": t.get("demo_available", False),
            "aoc_available": t.get("aoc_available", False),
            "in_app_purchase": t.get("in_app_purchase", False),
            "new": t.get("new", False),
        }
        if star:
            entry["star_rating_info"] = {"score": star.get("score"), "votes": star.get("votes")}
        if rating:
            entry["rating_info"] = {
                "rating_system": {"id": rating.get("rating_system", {}).get("id"),
                                  "name": rating.get("rating_system", {}).get("name")},
                "rating": {"id": rating.get("rating", {}).get("id"), "name": rating.get("rating", {}).get("name"),
                           "age": rating.get("rating", {}).get("age")},
            }
        return entry

    index = [make_entry(t, details.get(str(t["id"]))) for t in listed]

    # ---- titles only other stores sold (archival) ----------------------------------------
    # A title from another store's scrape is added when this store never had the game
    # (same platform family and product-code game, e.g. WUP-x-AT5J vs WUP-x-AT5E). Its
    # page keeps that store's text. These titles are searchable and get their own home
    # section, but stay out of this store's genre, publisher and chart lists.
    def game_key(code):
        m = re.fullmatch(r"(WUP|CTR|KTR)-[A-Z]-([A-Z0-9]{3})[A-Z0-9]", code or "")
        return ("WUP" if m.group(1) == "WUP" else "3DS", m.group(2)) if m else None

    # English first: many of these games were also sold in English and had only left the
    # US/European lists before the scrape (e.g. Bayonetta 2). tools/fetch_english_pages.py
    # saves their English pages from Nintendo's server (samurai_english/); those replace
    # the other store's page. The other store's eShop ID still opens the English page
    # (old links). Games with no English page keep their own page, but get an English
    # name when one is known (tools/build_english_names.py), the original kept as name_ja.
    en_dir = os.path.join(args.src, "samurai_english")
    en_map = os.path.join(en_dir, "english_pages.json")
    english_pages = {tuple(k.split(":")): v for k, v in json.load(open(en_map, encoding="utf-8")).items()} \
        if os.path.exists(en_map) else {}
    sys.path.insert(0, HERE)
    from build_english_names import english_names  # noqa: E402
    english_name = english_names()

    have_games = {game_key(t["product_code"]) for t in index} - {None}
    have_ids = {t["id"] for t in index}
    extra_index = {}  # region -> [entries]
    for spec in [s for s in args.extra.split(",") if s]:
        x_region, x_lang = spec.split("/")
        xsrc = os.path.join(args.src, "samurai", x_region, x_lang)
        if not os.path.isdir(os.path.join(xsrc, "title")) or not os.path.exists(os.path.join(xsrc, "contents")):
            print(f"skipping {spec}: no complete scrape at {xsrc}")
            continue
        xlisted = [c.get("title") for c in lst(read_xml(os.path.join(xsrc, "contents"))["contents"].get("content"))
                   if c.get("title")]
        entries = []
        for t in xlisted:
            key = game_key(t.get("product_code"))
            if t["id"] in have_ids or (key and key in have_games):
                continue
            p = os.path.join(xsrc, "title", str(t["id"]))
            doc = read_xml(p) if os.path.isfile(p) else {}
            if "title" not in doc:
                continue
            x_id, page_store = t["id"], None
            if key in english_pages and x_lang != "en":
                e_store, e_id = english_pages[key]
                ep = os.path.join(en_dir, e_store, "en", "title", e_id)
                edoc = read_xml(ep) if os.path.isfile(ep) else {}
                if "title" in edoc:
                    write_json(os.path.join(out, "title", f"{x_id}.json"), edoc)  # old links
                    doc, t, page_store = edoc, edoc["title"], e_store
                    xsrc_aoc = os.path.join(en_dir, e_store, "en", "title", "aocs", e_id)
            if page_store is None:
                xsrc_aoc = os.path.join(xsrc, "title", "aocs", str(t["id"]))
                found = english_name.get(key) if x_lang != "en" else None
                if found:
                    doc["title"]["name_ja"] = t.get("name", "")
                    doc["title"]["name"] = t["name"] = found[1]
            write_json(os.path.join(out, "title", f"{t['id']}.json"), doc)
            if os.path.isfile(xsrc_aoc):
                write_json(os.path.join(out, "aocs", f"{t['id']}.json"), read_xml(xsrc_aoc))
            details[str(t["id"])] = doc["title"]
            entry = make_entry(t, doc["title"])
            entry["store"] = x_region
            if page_store:
                entry["page_store"] = page_store
            elif doc["title"].get("name_ja"):
                entry["name_ja"] = doc["title"]["name_ja"]
            entries.append(entry)
            have_ids.update({t["id"], x_id})
            if key:
                have_games.add(key)
        extra_index[x_region] = entries
        print(f"{spec}: {len(entries)} titles this store never had")

    write_json(os.path.join(out, "index.json"),
               {"titles": index + [e for es in extra_index.values() for e in es]})

    # ---- home page, collections and charts ------------------------------------------------
    def date(t):
        return t.get("release_date_on_eshop") or t.get("release_date_on_retail") or ""

    def votes(t):
        return (t.get("star_rating_info") or {}).get("votes") or 0

    def score(t):
        return (t.get("star_rating_info") or {}).get("score") or 0

    def ids(titles, key=date, reverse=True):
        return [t["id"] for t in sorted(titles, key=key, reverse=reverse)]

    plat = lambda t: t["platform"].get("id")
    dev = lambda t: t["platform"].get("device")
    cat = lambda t: t["platform"].get("category")
    pname = lambda t: t["platform"].get("name", "")

    is_wii = lambda t: pname(t).startswith("Wii ") and not pname(t).startswith("Wii U")
    wiiu = [t for t in index if dev(t) == "WUP" and cat(t) == 11 and not is_wii(t)]
    wii = [t for t in index if dev(t) == "WUP" and is_wii(t)]
    vc = [t for t in index if dev(t) == "WUP" and cat(t) == 12]
    ds3 = [t for t in index if dev(t) == "CTR"]

    collections = []

    def add(cid, name, titles, desc, color, key=date, reverse=True):
        if titles:
            collections.append({"id": cid, "name": name, "description": desc, "color": color,
                                "titles": ids(titles, key, reverse)})

    add(9001, "Wii U Games", wiiu, "Every Wii U game that was listed in Nintendo eShop.", "#0096c8")
    add(9002, "Wii U Download-Only Games", [t for t in wiiu if plat(t) == 124],
        "Games that were only sold as downloads.", "#00a0a0")
    add(9003, "Top-Rated Wii U Games", [t for t in wiiu if votes(t) >= 50],
        "Wii U games with the best user ratings (50+ votes).", "#f0a000", key=score)
    add(9004, "Wii Games", wii, "Wii games released for download on Wii U.", "#7f7f7f")
    for i, sysname in enumerate(["NES", "Super NES", "Nintendo 64", "Game Boy Advance", "Nintendo DS", "TurboGrafx16"]):
        add(9100 + i, sysname, [t for t in vc if pname(t) == sysname],
            f"{sysname} games on Wii U Virtual Console.", ["#c83232", "#7850b4", "#1e8c3c", "#4a3ca0", "#5a5a5a", "#e66e00"][i],
            key=lambda t: t["name"].lower(), reverse=False)
    add(9201, "Nintendo 3DS Download Games", [t for t in ds3 if "Download Only" in pname(t)],
        "Nintendo 3DS software listed in the Wii U eShop.", "#d2143c")
    add(9202, "Nintendo 3DS Retail Games", [t for t in ds3 if "Retail" in pname(t)],
        "Nintendo 3DS games also sold in stores.", "#a01e3c")
    add(9203, "New Nintendo 3DS", [t for t in ds3 if pname(t).startswith("New 3DS")],
        "Software for New Nintendo 3DS.", "#3c3c3c")

    genres = lst(read_xml(os.path.join(src, "genres"))["genres"].get("genre"))
    palette = ["#f05a28", "#2a9fd6", "#7ac143", "#9b59b6", "#e6b400", "#e74c3c", "#16a085", "#34495e", "#e67e22", "#1abc9c"]
    genre_cols = []
    for i, g in enumerate(genres):
        members = [t for t in index if g["id"] in t["genre_ids"]]
        if members:
            genre_cols.append(9300 + i)
            add(9300 + i, g["name"], members, f"{g['name']} software.", palette[i % len(palette)])

    pub_count = {}
    for t in index:
        p = t["publisher"]
        if p.get("id"):
            pub_count.setdefault(p["id"], [p.get("name", ""), 0])[1] += 1
    top_pubs = sorted(pub_count.items(), key=lambda kv: -kv[1][1])[:8]
    pub_cols = []
    for i, (pid, (pname_, n)) in enumerate(top_pubs):
        pub_cols.append(9400 + i)
        add(9400 + i, pname_, [t for t in index if t["publisher"].get("id") == pid],
            f"Software published by {pname_} ({n} titles).", palette[(i + 4) % len(palette)])
        collections[-1]["publisher_id"] = pid  # used by make_publisher_tiles.py

    # Home page layout. Banners/tiles use generated art (see pc-mock-data.js).
    featured = [t for t in sorted(wiiu, key=votes, reverse=True) if t.get("banner_url")][:3]
    home = []
    for t in featured:
        home.append({"type": "single", "title": t["id"], "name": t["name"], "banner_url": t["banner_url"],
                     "w": 1016, "h": 143})
    home.append({"type": "partition", "text": "Wii U", "color": "#0096c8"})
    home += [{"type": "directory", "id": c, "w": 488, "h": 206} for c in (9001, 9003, 9002, 9004)]
    home.append({"type": "partition", "text": "Virtual Console", "color": "#c83232"})
    home += [{"type": "directory", "id": 9100 + i, "w": 312, "h": 156} for i in range(6)]
    home.append({"type": "partition", "text": "Nintendo 3DS", "color": "#d2143c"})
    home += [{"type": "directory", "id": c, "w": 312, "h": 156} for c in (9201, 9202, 9203)]
    # Other stores' exclusives, one section per store.
    store_names = {"JP": "Japan", "EU": "Europe", "GB": "Europe", "KR": "Korea", "TW": "Taiwan"}
    for r_i, (x_region, entries) in enumerate(extra_index.items()):
        label = store_names.get(x_region, x_region)
        base = 9700 + r_i * 10
        x_wii = lambda t: plat(t) == 171
        groups = [
            (base, f"{label}: Wii U Games", [t for t in entries if dev(t) == "WUP" and cat(t) == 11 and not x_wii(t)],
             f"Wii U games sold only in the {label} eShop.", "#0096c8"),
            (base + 1, f"{label}: Wii Games", [t for t in entries if x_wii(t)],
             f"Wii games sold only in the {label} eShop.", "#7f7f7f"),
            (base + 2, f"{label}: Virtual Console", [t for t in entries if dev(t) == "WUP" and cat(t) == 12],
             f"Virtual Console games sold only in the {label} eShop.", "#c83232"),
            (base + 3, f"{label}: Nintendo 3DS", [t for t in entries if dev(t) == "CTR"],
             f"Nintendo 3DS software sold only in the {label} eShop.", "#d2143c"),
        ]
        made = []
        for cid, name, titles_, desc, color in groups:
            add(cid, name, titles_, desc, color)
            if titles_:
                made.append(cid)
        if made:
            home.append({"type": "partition", "text": f"Only in {label}", "color": "#bc002d"})
            home += [{"type": "directory", "id": c, "w": 488 if len(made) % 2 == 0 else 312,
                      "h": 206 if len(made) % 2 == 0 else 156} for c in made]

    # The genre and publisher collections are still built (the final-store genre tiles open
    # them), but their generated "Genres" / "Publishers" home sections were removed.
    # Real home page sections borrowed from a store that still has them (see
    # fetch_extra_catalog.py): real banners, linked to the matching collections here.
    src_home = os.path.join(out, "home_source.json")
    if os.path.exists(src_home):
        sections = json.load(open(src_home, encoding="utf-8"))["sections"]
        by_name = {c["name"]: c["id"] for c in collections}
        system_map = {"NES": 9100, "Super Nintendo": 9101, "Super NES": 9101, "Nintendo 64": 9102,
                      "Game Boy Advance": 9103, "Nintendo DS": 9104, "TurboGrafx-16": 9105,
                      "Wii": 9004, "Browse all Wii U Games": 9001}
        franchises = {"WUP-SuperMario": ("Super Mario", "mario"), "WUP-LEGEND-ZELDA": ("The Legend of Zelda", "zelda"),
                      "Pok": ("Pokémon", "pok"), "Metroid": ("Metroid", "metroid")}
        real = []
        for i, s in enumerate(sections):
            # A blank caption was "&nbsp;" in the real store: keep the caption line so the
            # tiles stay aligned (a zero-width space survives the template's trimming).
            name = s["name"].replace("&nbsp;", "").strip() or "​"
            if s["type"] == "partition":
                real.append({"type": "partition", "text": name, "color": "#6d6d6d", "banner": s["banner"],
                             "w": s["w"], "h": s["h"]})
                continue
            cid = system_map.get(name)
            if cid is None:
                key = next((k for k in franchises if k == s["alias"] or name.strip().startswith(k)), None)
                if key:
                    fname, word = franchises[key]
                    cid = 9500 + i
                    add(cid, fname, [t for t in index if dev(t) == "WUP" and word in t["name"].lower()],
                        f"{fname} games on Wii U.", "#c83232", key=lambda t: t["name"].lower(), reverse=False)
            if cid and any(c["id"] == cid for c in collections):
                real.append({"type": "directory", "id": cid, "name": name, "banner": s["banner"],
                             "w": s["w"], "h": s["h"]})
        extras = [h for h in home if h["type"] != "single"]
        extras = [h for h in extras if not (h["type"] == "directory" and any(r.get("id") == h["id"] for r in real))]
        singles = [h for h in home if h["type"] == "single"]
        home = real + [{"type": "partition", "text": "Most Rated", "color": "#0096c8"}] + singles + \
            [h for h in extras if not (h["type"] == "partition" and h["text"] in ("Wii U", "Virtual Console"))]

    # Sections saved by fetch_extra_catalog.py from other stores (real banner + titles),
    # placed after "Browse all Wii U Games" (or at the end of the real sections).
    sdir = os.path.join(out, "sections")
    if os.path.isdir(sdir):
        known = {t["id"] for t in index}
        for i, fn in enumerate(sorted(os.listdir(sdir))):
            sec = json.load(open(os.path.join(sdir, fn), encoding="utf-8"))
            sec_ids = [i_ for i_ in sec["titles"] if i_ in known]
            if not sec_ids:
                continue
            cid = 9600 + i
            collections.append({"id": cid, "name": sec["name"], "description": sec.get("description", ""),
                                "color": "#323232", "titles": sec_ids})
            entry = {"type": "directory", "id": cid, "name": sec["name"], "banner": sec.get("banner", ""),
                     "w": int(sec.get("w") or 1016), "h": int(sec.get("h") or 166)}
            after = next((k for k, h in enumerate(home) if h.get("type") == "directory" and h.get("id") == 9001), None)
            home.insert(after + 1 if after is not None else len(home), entry)

    home = [h for h in home if h["type"] != "directory" or any(c["id"] == h["id"] for c in collections)]

    # ---- final-store front block (March 2023, real banners) --------------------------------
    # tools/final_home_layout.json lists the home banners captured from the real US store in
    # its last days (archive.org item WiiUeShop-Backup); tools/import_final_banners.py scales
    # them into banners/final/. Items whose picture is missing are left out, so run:
    # build_catalog -> import_final_banners -> build_catalog (only once per new layout).
    layout_path = os.path.join(HERE, "final_home_layout.json")
    final = []
    if os.path.exists(layout_path):
        def online(t):
            feats = lst(((details.get(str(t["id"])) or {}).get("features") or {}).get("feature"))
            return any(f.get("id") == 12 for f in feats)

        retail_pubs = {t["publisher"].get("id") for t in wiiu if t["retail_sales"]}
        wiiu_ids = {t["id"] for t in wiiu}
        selects = {20010000004025, 20010000000045, 20010000003324, 20010000001646}
        new_rules = {
            "new_releases": ("New Releases", "The newest software in the store.",
                             lambda t: dev(t) in ("WUP", "CTR"), date, 60),
            "demos": ("Demos & Free to Start", "Demos and free trial versions.",
                      lambda t: re.search(r"\b(demo|trial|testfire)\b", t["name"], re.I), date, None),
            "nindies": ("Nindies", "Download-only games from independent developers.",
                        lambda t: t["id"] in wiiu_ids and plat(t) == 124 and t["publisher"].get("id") not in retail_pubs, votes, None),
            "selects": ("Nintendo Selects", "Great games at a great price.",
                        lambda t: t["id"] in selects, date, None),
            "online": ("Games You Can Play Online", "Wii U games with online play.",
                       lambda t: t["id"] in wiiu_ids and online(t), votes, None),
            "play_create": ("Play and Create", "Music, art and other creative software.",
                            lambda t: dev(t) == "WUP" and set(t["genre_ids"]) & {85, 82, 15}, votes, None),
            # Real buttons, but nothing behind them anymore: shown as empty sections.
            "offers": ("Special Offers", "Nintendo eShop for Wii U stopped selling software on "
                       "March 27, 2023, so there are no special offers.", lambda t: False, date, None),
            "videos": ("Videos", "Nintendo has withdrawn all Nintendo eShop videos for Wii U.",
                       lambda t: False, date, None),
        }
        empty_ok = {"offers", "videos"}
        index_by_id = {t["id"]: t for t in index}
        for k, item in enumerate(json.load(open(layout_path, encoding="utf-8"))["items"]):
            if "pic" in item:
                stem = re.sub(r"[^a-z0-9]+", "_", os.path.splitext(item["pic"])[0].lower()).strip("_")
                pic = f"banners/final/{stem}.{'png' if 'partition' in item else 'jpg'}"
            else:
                pic = item["banner"]
            if not os.path.exists(os.path.join(out, pic)):
                continue
            w, h = item["w"], item["h"]
            if "partition" in item:
                final.append({"type": "partition", "text": item["partition"], "color": "#6d6d6d",
                              "banner": pic, "w": w, "h": h})
            elif "title" in item:
                t = index_by_id.get(item["title"])
                if t:
                    final.append({"type": "single", "title": t["id"], "name": item.get("name", t["name"]),
                                  "banner": pic, "w": w, "h": h})
            else:
                cid = item.get("collection")
                if "new" in item:
                    name, desc, rule, key, limit = new_rules[item["new"]]
                    cid = 9800 + k
                    members = [t for t in index if rule(t)]
                    add(cid, name, members, desc, "#6d6d6d", key=key)
                    if not members and item["new"] in empty_ok:  # add() skips empty collections
                        collections.append({"id": cid, "name": name, "description": desc,
                                            "color": "#6d6d6d", "titles": []})
                    if collections and collections[-1]["id"] == cid and limit:
                        collections[-1]["titles"] = collections[-1]["titles"][:limit]
                if any(c["id"] == cid for c in collections):
                    # The picture carries its own label; an invisible caption keeps rows aligned.
                    final.append({"type": "directory", "id": cid, "name": item.get("name", "\u200b"),
                                  "banner": pic, "w": w, "h": h})
    if final:
        placed = {h["id"] for h in final if h["type"] == "directory"}
        # The final block replaces the borrowed UK block and the generated "Most Rated" banners.
        home = [h for h in home if h["type"] != "single"
                and not (h["type"] == "partition" and h.get("text") in ("Most Rated", "Browse by Category"))
                and not (h["type"] == "directory" and h["id"] in placed)]
        # Of the generated sections only Video on Demand (a real section) stays; the
        # other generated banners (Top-Rated, Download-Only, Nintendo 3DS, Only in Japan)
        # are left off the page. Their collections are still built.
        home = final + [h for h in home if h["type"] == "directory" and h["id"] == 9600]

    # Charts: the server still lists the ten charts but returns no entries.
    def filt(fid):
        return {
            1: lambda t: dev(t) == "WUP" and cat(t) == 11 and t["retail_sales"],
            2: lambda t: dev(t) == "WUP" and cat(t) == 11 and t["eshop_sales"],
            3: lambda t: dev(t) == "WUP" and cat(t) == 12,
            4: lambda t: dev(t) == "CTR" and t["retail_sales"],
            5: lambda t: dev(t) == "CTR" and t["eshop_sales"],
            6: lambda t: False,
            7: lambda t: cat(t) == 12,
        }.get(fid, lambda t: True)

    recent = lambda t: date(t) >= "2016-01-01"
    chart_rules = {
        1: (lambda t: dev(t) == "WUP" and recent(t), votes),
        2: (lambda t: dev(t) == "WUP", votes),
        3: (lambda t: dev(t) == "WUP" and recent(t) and votes(t) >= 10, score),
        4: (lambda t: dev(t) == "WUP" and votes(t) >= 30, score),
        6: (lambda t: dev(t) == "CTR" or cat(t) == 12, date),
        7: (lambda t: dev(t) == "CTR" or cat(t) == 12, lambda t: t["name"].lower()),
        8: (lambda t: (dev(t) == "CTR" or cat(t) == 12) and recent(t) and votes(t) >= 10, score),
        9: (lambda t: (dev(t) == "CTR" or cat(t) == 12) and votes(t) >= 30, score),
    }
    charts = {}
    rankings = lst(read_xml(os.path.join(src, "rankings"))["rankings"].get("ranking"))
    for r in rankings:
        rule = chart_rules.get(r["id"])
        if not rule:
            continue
        base = [t for t in index if rule[0](t)]
        rev = r["id"] != 7
        charts[str(r["id"])] = {"": ids(base, rule[1], rev)[:50]}
        for f in lst((r.get("filters") or {}).get("filter")):
            charts[str(r["id"])][str(f["id"])] = ids([t for t in base if filt(f["id"])(t)], rule[1], rev)[:50]

    write_json(os.path.join(out, "store.json"), {"home": home, "collections": collections, "charts": charts})

    size = sum(os.path.getsize(os.path.join(dp, f)) for dp, _, fs in os.walk(out) for f in fs)
    n_extra = sum(len(es) for es in extra_index.values())
    print(f"titles: {len(details)} pages, {len(index) + n_extra} in index ({n_extra} from other stores); "
          f"collections: {len(collections)}; "
          f"charts: {len(charts)}; output {size / 1e6:.1f} MB in {out}")
    print(f"index.json: {os.path.getsize(os.path.join(out, 'index.json')) / 1e6:.2f} MB")


if __name__ == "__main__":
    main()
