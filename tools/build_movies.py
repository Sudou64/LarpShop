"""Build the shop's video data from archived eShop movie records.

    ..\\..\\.venv\\Scripts\\python.exe build_movies.py

Input: ..\\..\\eshop-data\\wayback\\movies_US\\<movie id>.xml, saved by
tools\\fetch_wayback_movies.py (the US shop's movie records as captured in Feb 2022).
Each record names one video, its HQ/LQ files on Nintendo's (gone) video CDN, its rating
and the game it belongs to.

Output, replacing site\\data\\US\\en\\movies\\:
  <movie id>.json  what samurai's ws/US/movie/<id> answered, as JSON, with each file's
                   movie_url pointing at the server's Wayback passthrough (wayback/<hash>)
  index.json       {title id: [{id, name, banner_url}]}: the "Related Videos" row that
                   js/pc-mock-data.js adds to each game page
  list.json        every video, newest first, as the short form the shop's video lists
                   render (search in "Videos" mode, and the home page's Videos section,
                   which shows the videos with no game: Nintendo Directs, eShop how-to
                   videos, announcements, ...). "g": 1 marks a video that has a game.

Only videos whose files the Wayback Machine has (per wayback_video.index()) are included,
and a video that names a game is only included when that game is in the US catalog.
"""
import glob
import json
import os
import shutil
import sys
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)  # geisha-local
sys.path.insert(0, ROOT)
import wayback_video  # noqa: E402

RECORDS = os.path.join(os.path.dirname(ROOT), "eshop-data", "wayback", "movies_US")
SITE_DATA = os.path.join(ROOT, "site", "data", "US", "en")
OUT = os.path.join(SITE_DATA, "movies")

LISTS = {"files": "file", "icons": "icon", "descriptors": "descriptor"}  # always arrays
INTS = {"id", "age", "width", "height", "play_time_sec"}
BOOLS = {"new", "display"}


def scalar(key, value):
    if key in BOOLS:
        return value == "true"
    if key in INTS and value.isdigit():
        return int(value)
    return value


def to_json(el):
    """samurai XML -> the JSON shape samurai served with _type=json (attributes as keys)."""
    out = {k: scalar(k, v) for k, v in el.attrib.items()}
    children = list(el)
    if el.tag in LISTS and not children:  # <files/>: an empty list, not a string
        return dict(out, **{LISTS[el.tag]: []})
    if not children:
        text = (el.text or "").strip()
        return scalar(el.tag, text) if not out else out
    for c in children:
        if el.tag in LISTS and c.tag == LISTS[el.tag]:
            out.setdefault(c.tag, []).append(to_json(c))
        else:
            out[c.tag] = to_json(c)
    if el.tag in LISTS:
        out.setdefault(LISTS[el.tag], [])
    return out


def main():
    archived = wayback_video.index()
    catalog = {os.path.basename(p)[:-5] for p in glob.glob(os.path.join(SITE_DATA, "title", "*.json"))}

    movies, by_title = {}, {}
    skipped = {"game not in catalog": 0, "no archived file": 0}
    for path in sorted(glob.glob(os.path.join(RECORDS, "*.xml"))):
        el = ET.parse(path).getroot().find("movie")
        m = to_json(el)
        tid = str(m.get("title", {}).get("id", ""))
        if tid and tid not in catalog:
            skipped["game not in catalog"] += 1
            continue
        files = []
        for f in m.get("files", {}).get("file", []):
            url = f.get("movie_url", "")
            name = url.rsplit("/", 1)[-1]
            if url.startswith(wayback_video.CDN) and name in archived:
                files.append(dict(f, movie_url="wayback/" + name))
        if not files:
            skipped["no archived file"] += 1
            continue
        m["files"] = {"file": files}
        movies[m["id"]] = {"movie": m}
        if tid:
            m["title"]["id"] = int(tid)
            by_title.setdefault(tid, []).append(
                {"id": m["id"], "name": m.get("name", ""), "banner_url": m.get("banner_url", "")})

    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    os.makedirs(OUT)
    for mid, doc in movies.items():
        with open(os.path.join(OUT, f"{mid}.json"), "w", encoding="utf-8") as f:
            json.dump(doc, f, ensure_ascii=False, separators=(",", ":"))
    for vids in by_title.values():
        vids.sort(key=lambda v: v["id"])
    with open(os.path.join(OUT, "index.json"), "w", encoding="utf-8") as f:
        json.dump(by_title, f, ensure_ascii=False, separators=(",", ":"))

    # Movie ids grow over time (2004... then 5004...), so newest first = highest id first.
    with open(os.path.join(OUT, "list.json"), "w", encoding="utf-8") as f:
        json.dump([short(doc["movie"]) for _, doc in sorted(movies.items(), reverse=True)],
                  f, ensure_ascii=False, separators=(",", ":"))

    linked = sum(len(v) for v in by_title.values())
    wiiu = sum(1 for t in by_title if t.startswith("2001"))
    print(f"{len(movies)} videos -> {OUT}")
    print(f"  {linked} on {len(by_title)} game pages ({wiiu} Wii U, {len(by_title) - wiiu} 3DS)")
    print(f"  {len(movies) - linked} with no game (home page Videos section)")
    print("skipped: " + ", ".join(f"{v} {k}" for k, v in skipped.items()))


def short(m):
    """What shelf01_01/shelf02_01 read from a list entry: name, icon, new, the files' play
    time and the rating label. Kept small, because the console loads the whole list."""
    out = {"id": m["id"], "name": m.get("name", ""), "icon_url": m.get("icon_url", ""),
           "new": m.get("new", False),
           "files": {"file": [{"quality": f.get("quality"), "play_time_sec": f.get("play_time_sec", 0)}
                              for f in m["files"]["file"]]}}
    r = m.get("rating_info") or {}
    if r.get("rating_system", {}).get("name") and r.get("rating", {}).get("name"):
        out["rating_info"] = {"rating_system": {"name": r["rating_system"]["name"]},
                              "rating": {"name": r["rating"]["name"]}}
    if m.get("title"):
        out["g"] = 1
    return out


if __name__ == "__main__":
    main()
