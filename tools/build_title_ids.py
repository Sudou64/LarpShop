"""Map Wii U and 3DS title IDs to the catalog's eShop IDs, for jumps from other apps.

    py -3 tools\\build_title_ids.py [--db F:\\WiiU\\eshop-data\\wiiubrew\\title_database.txt]
                                    [--ctr-dir F:\\WiiU\\eshop-data\\3dsdb]
                                    [--download] [--region US] [--lang en]

Other apps (Warawara Plaza / Miiverse, the HOME Menu, games) open the eShop with
`scene=detail&dst_title_id=<16-hex title ID>`. The shop's own start-page code asks
ninja's `title/public_status` for the eShop ID (ns_uid) of that title. Ninja needs the
console's client certificate, and the saveShop scrape has no title IDs, so this builds
the mapping offline from public title lists:

  * Wii U: WiiUBrew's title database (title ID -> product code).
  * 3DS:   hax0kartik/3dsdb, one list per region (title ID, product code, and the
           eShop ID of that region's store).

Each title ID is matched to the catalog by
  1. the eShop ID itself (3DS lists of this store's region), else
  2. same platform and game code (WUP-x-AMKE -> catalog WUP-x-AMKE), else
  3. same game, another region (AT5J -> AT5E / AT5P ...), so a Japanese or European
     community still opens the US page when the US store had the game.

Writes site/data/<REGION>/<LANG>/title_ids.json:
    {"by_title_id": {"0005000010132200": 20010000001234, ...},
     "by_ns_uid":   {"20010000001234": "0005000010145D00", ...}}

--download refreshes both sources. Run after tools/build_catalog.py.
"""
import argparse
import glob
import json
import os
import re
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
SITE = os.path.join(os.path.dirname(HERE), "site")
DEFAULT_DB = r"F:\WiiU\eshop-data\wiiubrew\title_database.txt"
DEFAULT_CTR = r"F:\WiiU\eshop-data\3dsdb"
DB_URL = "https://wiiubrew.org/w/index.php?title=Title_database&action=raw"
CTR_URL = "https://raw.githubusercontent.com/hax0kartik/3dsdb/master/jsons/list_%s.json"
CTR_REGIONS = ("US", "GB", "JP", "KR", "TW")
UA = {"User-Agent": "Mozilla/5.0 (title-db-fetch)"}

# Only full games/apps open a title page. Updates and DLC are folded into their game
# by the shop's own convertToNormalTitleId before the lookup, and it rejects DSiWare
# (00048004) and system titles.
WUP_SECTIONS = ("00050000",)
CTR_HIGH = "00040000"
TID_RE = re.compile(r"^\|\s*([0-9A-Fa-f]{8})-([0-9A-Fa-f]{8})\s*$")
CODE_RE = re.compile(r"\b(WUP|CTR|KTR)-([A-Z])-([A-Z0-9]{3})([A-Z0-9])\b")
FAMILY = {"WUP": "WUP", "CTR": "3DS", "KTR": "3DS"}  # New 3DS titles keep the game code
# Preferred region letters when falling back to another region's code (this store first).
REGION_ORDER = {"US": "EAJPDFSIUKWRVXYZ"}


def download(url, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
        open(path, "wb").write(r.read())
    print("downloaded", path)


def codes_of(text):
    """[(family, base, region letter), ...] for every product code in text."""
    return [(FAMILY[p], base, letter) for p, _, base, letter in CODE_RE.findall(text)]


def wup_titles(text):
    """Yield (title_id, codes, None) per Wii U game row of WiiUBrew's wikitext."""
    section = None
    for block in re.split(r"\n\|-\s*\n", text):
        head = re.search(r"^== ([0-9A-Fa-f]{8}):", block, re.M)
        if head:
            section = head.group(1).upper()
        lines = block.strip().splitlines()
        m = TID_RE.match(lines[0].strip()) if lines else None
        if not m:
            continue
        hi, lo = m.group(1).upper(), m.group(2).upper()
        if hi in WUP_SECTIONS and section in WUP_SECTIONS:
            codes = codes_of(block)
            if codes:
                yield hi + lo, codes, None


def ctr_titles(ctr_dir, store_region):
    """Yield (title_id, codes, ns_uid or None) from 3dsdb's per-region lists. Each list's
    UID is that region's eShop ID; it counts when the catalog has that page (this store's
    titles, plus other stores' exclusives added by build_catalog.py --extra)."""
    for path in sorted(glob.glob(os.path.join(ctr_dir, "list_*.json"))):
        region = os.path.basename(path)[5:-5].upper()
        for t in json.load(open(path, encoding="utf-8")):
            tid = (t.get("TitleID") or "").upper()
            if not tid.startswith(CTR_HIGH):
                continue
            uid = t.get("UID") or ""
            yield tid, codes_of(t.get("Product Code") or ""), int(uid) if uid.isdigit() else None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", default=DEFAULT_DB)
    ap.add_argument("--ctr-dir", default=DEFAULT_CTR)
    ap.add_argument("--download", action="store_true", help="refresh the sources from the web")
    ap.add_argument("--region", default="US")
    ap.add_argument("--lang", default="en")
    args = ap.parse_args()

    if args.download or not os.path.exists(args.db):
        download(DB_URL, args.db)
    for r in CTR_REGIONS:
        path = os.path.join(args.ctr_dir, "list_%s.json" % r)
        if args.download or not os.path.exists(path):
            download(CTR_URL % r, path)

    out_dir = os.path.join(SITE, "data", args.region, args.lang)
    titles = json.load(open(os.path.join(out_dir, "index.json"), encoding="utf-8"))["titles"]
    in_catalog = {t["id"] for t in titles}

    # Catalog: (family, base, region letter) -> ns_uid. Retail (P) and download (N)
    # listings of one game share the game code; prefer the download one.
    exact, by_base, platform = {}, {}, {}
    for t in sorted(titles, key=lambda t: (t.get("product_code") or "     ")[4] != "N"):
        codes = codes_of(t.get("product_code") or "")
        if not codes:
            continue
        fam, base, letter = codes[0]
        platform[t["id"]] = fam
        exact.setdefault((fam, base, letter), t["id"])
        by_base.setdefault((fam, base), {}).setdefault(letter, t["id"])

    order = REGION_ORDER.get(args.region, "")
    rank_of = lambda c: order.index(c) if c in order else len(order)
    by_tid, by_nsuid = {}, {}
    stats = {"uid": 0, "code": 0, "region": 0}

    def add(tid, codes, uid):
        ns_uid, how = None, None
        if uid in in_catalog:
            ns_uid, how = uid, "uid"
        for key in codes:
            if ns_uid is None and key in exact:
                ns_uid, how = exact[key], "code"
        for fam, base, _ in codes:
            found = by_base.get((fam, base))
            if ns_uid is None and found:
                ns_uid, how = found[min(found, key=rank_of)], "region"
        if ns_uid is None:
            return
        if tid in by_tid:  # 3dsdb lists repeat region-free titles; first (best) wins
            return
        by_tid[tid] = ns_uid
        stats[how] += 1
        # Reverse: the title from this store's region wins.
        rank = -1 if how == "uid" else min((rank_of(c[2]) for c in codes), default=len(order))
        prev = by_nsuid.get(str(ns_uid))
        if prev is None or rank < prev[1]:
            by_nsuid[str(ns_uid)] = (tid, rank)

    for tid, codes, uid in wup_titles(open(args.db, encoding="utf-8").read()):
        add(tid, codes, uid)
    # Titles whose eShop ID is in the catalog first, so exact IDs win.
    ctr = sorted(ctr_titles(args.ctr_dir, args.region), key=lambda r: r[2] not in in_catalog)
    for tid, codes, uid in ctr:
        add(tid, codes, uid)

    data = {"by_title_id": by_tid, "by_ns_uid": {k: v[0] for k, v in by_nsuid.items()}}
    path = os.path.join(out_dir, "title_ids.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, separators=(",", ":"), sort_keys=True)
    for fam in ("WUP", "3DS"):
        total = sum(1 for p in platform.values() if p == fam)
        hit = sum(1 for k in by_nsuid if platform.get(int(k)) == fam)
        print("%s: %d of %d catalog titles reachable" % (fam, hit, total))
    print("%d title IDs (%d by eShop ID, %d by product code, %d from another region) -> %s"
          % (len(by_tid), stats["uid"], stats["code"], stats["region"], path))


if __name__ == "__main__":
    sys.exit(main())
