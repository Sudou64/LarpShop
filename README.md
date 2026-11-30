# Larpshop : The eShop experience revival

| | |
| --- | --- |
| ![The eShop home page, "In the Spotlight This Week"](docs/screenshots/home.jpg) | ![Mario Kart 8's game page](docs/screenshots/game-page.jpg) |
| ![The "Browse by Category" section](docs/screenshots/categories.jpg) | ![The charts, Recent Best Sellers](docs/screenshots/charts.jpg) |

Nintendo eShop for Wii U closed on March 27, 2023. Larpshop brings back the experience of browsing the original eShop app thanks to the archives found in the internet

- **The real interface.** Nintendo's own eShop web app with most it's pages and templates
- **The real catalog.** 1,800+ US titles (Wii U, Virtual Console, Nintendo 3DS, DSiWare) with their
  descriptions, screenshots, ratings, charts and DLC lists, plus 1,100+ titles that were sold only in Japan.
- **Prices**, Prices are incomplete and mostly taken from archived nintendo website pages 

Nothing can be bought or downloaded. LarpShop does **NOT** host game files !

### The server is light 

Game icons, banners and screenshots are **not** in this repository, they're loaded from Nintendo's CDN (`kanzashi-*.cdn.nintendo.net`) when you browse:

- On the **Wii U**, the eShop app loads them directly.
- In a **desktop browser**, which doesn't trust Nintendo's certificate, the local server downloads each
  picture once from the CDN (verified against Nintendo's public root certificates in `certs/`) and keeps it
  in `cache/kanzashi/`.

The only pictures included are the ones that exist on no server anymore (such as rebuilt images or categories banners)
(`site/data/US/en/banners/final/`)

## Requirements

- A Wii U running [Aroma](https://aroma.foryour.cafe/).
- A PC on the same network as the Wii U, with **Python 3.8 or newer**. The server only uses Python's
  standard library: nothing to `pip install`.
- An internet connection on the PC, for the game pictures, trailers and Mii pictures.

## Install

1. Get the project on the PC:

   ```sh
   git clone https://github.com/Sudou64/LarpShop.git
   cd LarpShop
   ``` 

2. Copy `plugin/larpshop.wps` to the Wii U's SD card, in `SD:/wiiu/environments/aroma/plugins/`.

On Windows, use `py -3` wherever this README says `python`.

## Host it locally

1. Find your PC's local IP address (`ipconfig` on Windows, `ip addr` on Linux, System Settings → Network
   on macOS), for example `192.168.1.20`.
2. Start the server on the PC:

   ```sh
   python run_wiiu.py --port 8080
   ```

   It prints the IP and port to enter on the console. Without `--port` it uses port 80, the plugin's
   default, which needs administrator rights on Linux and macOS. If your firewall asks, allow Python on
   private networks.
3. On the Wii U, open the Aroma plugin menu (**L + Down + SELECT**), choose **Larpshop**, and set
   **Server IP** and **Server port** to match.
4. Open Nintendo eShop.

### Preview in a web browser (optional)

To look at the shop without a console:

```sh
python serve.py            # or: python serve.py 8000
```

Open <http://localhost:8080/>. The interface was made for the Wii U GamePad and TV at **1280×720**, so a
browser window around that size looks most like the real thing. Opening `site/index.html` straight from
disk does not work, because the pages load their data with XHR.

### Trailers

Nintendo removed every eShop video from its CDN, but the Internet Archive's Wayback Machine kept most of
them. Larpshop doesn't host any videos (the full set is about 1.9 TB). Instead, `run_wiiu.py` streams each
one from the Wayback Machine while it plays, and nothing is stored on disk (see `wayback_video.py`).

- **Game pages:** "Related Videos" is back: 1,248 videos on 662 games.
- **Home → Videos:** 1,024 videos that belong to no game, such as Nintendo Directs, E3 trailers, Nintendo
  Minute and the eShop's how-to videos.
- **Search → Videos:** all 2,272 videos.

The links between videos and games come from the shop's movie records as the Wayback Machine captured them
in February 2022 (`tools/build_movies.py` builds `site/data/US/en/movies/`). The list of archived files is
`data/wayback-videos/`. A video that hasn't been played before takes a few seconds to start. Videos only
play through `run_wiiu.py`; `serve.py` doesn't stream them.


## Build the plugin

Install [devkitPro](https://devkitpro.org/wiki/Getting_Started) with `wut`, then
[WiiUPluginSystem](https://github.com/wiiu-env/WiiUPluginSystem),
[libfunctionpatcher](https://github.com/wiiu-env/libfunctionpatcher) and
[libkernel](https://github.com/wiiu-env/libkernel) from the wiiu-env sources, and run `make` in `plugin/`.

How it works: when the eShop app loads its startup file, the plugin finds the shop's start URL and the
matching entry of the browser's allow-list in memory and replaces them with
`http://<IP>:<port>/ninja/wood_index.html?` and your IP, the same technique Inkay uses for Pretendo. It
recognizes both Nintendo's and Inkay's versions of those strings. The plugin is licensed under GPLv3.


## Project layout

| Path | What |
| --- | --- |
| `site/` | The eShop web app and its data. Fully static: `site/js/pc-shim.js` and `site/js/pc-mock-data.js` answer the shop's server requests in the page, from `site/data/US/en/`. |
| `serve.py` | Optional preview server for desktop browsers. |
| `run_wiiu.py` | The server the Wii U plugin connects to (pages under `/ninja/`, trailer streaming, request log). |
| `cdn_cache.py`, `mii_cache.py`, `wayback_video.py` | Nintendo CDN pictures for browsers, Mii pictures, trailers. |
| `plugin/` | The Aroma plugin (source and a prebuilt `larpshop.wps`). |
| `tools/` | The scripts that built the catalog from the raw scrapes. They expect those scrapes on disk (not included) and are here for reference. |

## Credits

- **Sudou64**: Larpshop and the Larpshop plugin.
  [WiiUeShop-Backup](https://archive.org/details/WiiUeShop-Backup) item, for the final front-page captures.
- [saveShop](https://github.com/mikage-emu/saveShop) (mikage-emu), which scraped the catalog before the
  shutdown.
- [Pretendo Network](https://pretendo.network/) and [Inkay](https://github.com/PretendoNetwork/Inkay), for the
  redirect technique and the Mii pictures.
- The [Internet Archive's Wayback Machine](https://web.archive.org/), for the trailers and archived prices.
- [WiiUBrew](https://wiiubrew.org/) and hax0kartik's 3dsdb, for the title ID lists.
- [Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN), used to upscale the archived front-page captures.

## Disclaimer

Larpshop is a fan preservation project. It is not affiliated with or endorsed by Nintendo. Nintendo eShop,
Wii U, Nintendo 3DS and all game names and artwork are trademarks and property of their respective owners.
The repository contains no games and no console keys.
