"""Build site/data/US/en/prices.json: eShop prices we can be sure about.

    ..\\.venv\\Scripts\\python.exe -I tools\\build_prices.py

Run after build_catalog.py, and again whenever F:\\WiiU\\eshop-data\\prices gets new data
(tools/noa_wayback_prices.py in the parent project).

A price is used only if ALL of these hold; everything else stays "—":

US store titles (source: nintendo.com pages archived by the Wayback Machine)
  1. The archived page's own eShop ID (nsuid) equals the catalog title's ID. No name matching.
  2. The capture is from before the shutdown (2023-03-27).
  3. The title was download-only (retail_sales false), so the page's price can only be the
     eShop price, not a boxed MSRP.
  4. The price is a positive amount in cents.
Japan-only titles get no price: Nintendo Japan's software search still lists yen prices,
but most (239 of 324 download titles) are tax-included at the 8% rate used before October
2019, so they are not the store's final prices and their date is unknown. They stay in the
research table (eshop-data/prices/price_table.csv in the parent project) only.

Each entry keeps its source and date, so every shown price can be traced back.
"""
import csv
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PARENT = os.path.dirname(HERE)
PRICES = os.path.join(PARENT, "eshop-data", "prices")
SAMURAI = os.path.join(PARENT, "eshop-data", "wiiu", "samurai")
DATA = os.path.join(HERE, "site", "data", "US", "en")

CUTOFF = "20230327"


def samurai_ids(path):
    f = os.path.join(SAMURAI, path)
    if not os.path.exists(f):
        return set()
    return set(re.findall(r'<title [^>]*id="(\d+)"', open(f, encoding="utf-8").read()))


def usd(v):
    v = f"{v:.2f}"
    return {"amount": "$" + v, "currency": "USD", "raw_value": v}


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    index = {str(t["id"]): t for t in json.load(open(os.path.join(DATA, "index.json"), encoding="utf-8"))["titles"]}
    us_ids = samurai_ids("US/en/contents")
    out, skipped = {}, {}

    def skip(reason):
        skipped[reason] = skipped.get(reason, 0) + 1

    # ---- US: nintendo.com via Wayback
    noa = os.path.join(PRICES, "noa_wayback_prices.csv")
    if os.path.exists(noa):
        for r in csv.DictReader(open(noa, encoding="utf-8")):
            t = index.get(r["nsuid"])
            if t is None or r["nsuid"] not in us_ids:
                skip("US: not a US catalog title"); continue
            if not r["capture_ts"] or r["capture_ts"][:8] >= CUTOFF:
                skip("US: no pre-shutdown capture"); continue
            if t.get("retail_sales"):
                skip("US: also sold boxed (page price may be the box MSRP)"); continue
            try:
                v = round(float(r["msrp_usd"]), 2)
            except ValueError:
                skip("US: page had no price"); continue
            if v <= 0:
                skip("US: zero/free price"); continue
            out[r["nsuid"]] = dict(usd(v), source="nintendo.com (Wayback Machine)",
                                   date=r["capture_ts"][:8], url=r["capture_url"])
    else:
        print("no noa_wayback_prices.csv yet: US prices skipped")


    path = os.path.join(DATA, "prices.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"by_id": dict(sorted(out.items()))}, f, ensure_ascii=False, separators=(",", ":"))
    print(f"prices.json: {len(out)} US prices")
    for k, v in sorted(skipped.items()):
        print(f"  skipped {v:5d}  {k}")


if __name__ == "__main__":
    main()
