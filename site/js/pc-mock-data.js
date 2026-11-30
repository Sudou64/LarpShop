/*
 * Mock samurai/ninja API for browsing the eShop UI offline.
 *
 * Catalog data (titles, genres, publishers, platforms, news, charts, collections)
 * comes from site/data/<REGION>/<LANG>/, built from a saveShop scrape by
 * tools/build_catalog.py. Account data (balance, wish list, history, ...) is faked
 * here because Nintendo's account servers can't be scraped.
 *
 * Loaded before js/pc-shim.js, which routes the page's requests to PCMock.handle().
 */
(function () {
  "use strict";

  var NativeXHR = window.XMLHttpRequest;  // captured before pc-shim.js replaces it
  var REGION = "US", LANG = "en";

  // site/data/... relative to this script, so pages in subfolders (manual/) work too.
  var DATA_BASE = (function () {
    var s = document.getElementsByTagName("script");
    var src = s[s.length - 1].getAttribute("src") || "js/pc-mock-data.js";
    return src.replace(/js\/pc-mock-data\.js.*$/, "") + "data/" + REGION + "/" + LANG + "/";
  })();

  // Image URLs point at Nintendo's CDN. The Wii U loads them directly; desktop browsers
  // reject the CDN's certificate, so there they go through the local server, which
  // fetches each file once from Nintendo (cdn_cache.py): <site>/kanzashi/<wup|ctr>/<file>.
  var ON_CONSOLE = typeof window.wiiuBrowser !== "undefined";
  var CDN_RE = /https?:\/\/kanzashi-(wup|ctr)\.cdn\.nintendo\.net\/i\//g;
  var CDN_LOCAL = DATA_BASE.replace(/data\/[^/]+\/[^/]+\/$/, "") + "kanzashi/";
  function cdnText(text) {
    return ON_CONSOLE ? text : text.replace(CDN_RE, function (_, dev) { return CDN_LOCAL + dev + "/"; });
  }
  function img(url) { return url ? cdnText(url) : url; }
  // A section/tile picture: "banners/..." is a file in site/data, anything else a CDN URL.
  function dataPic(p) { return /^banners\//.test(p) ? DATA_BASE + p : img(p); }

  var cache = {};
  function load(name) {
    if (cache.hasOwnProperty(name)) return cache[name];
    var data = null;
    try {
      var x = new NativeXHR();
      x.open("GET", DATA_BASE + name, false);  // sync: the shop's own calls are sync too
      x.send(null);
      if (x.status === 200 || (x.status === 0 && x.responseText)) data = JSON.parse(cdnText(x.responseText));
    } catch (e) { data = null; }
    cache[name] = data;
    return data;
  }

  // ---------- generated art for sections that never had real images ----------
  function esc(s) {
    return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  }
  function art(text, w, h, color, sub) {
    var fs = Math.max(10, Math.min(h / 4, (w / Math.max(6, text.length)) * 1.5));
    var svg =
      '<svg xmlns="http://www.w3.org/2000/svg" width="' + w + '" height="' + h + '" viewBox="0 0 ' + w + " " + h + '">' +
      '<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">' +
      '<stop offset="0" stop-color="' + color + '"/><stop offset="1" stop-color="#000" stop-opacity=".35"/></linearGradient>' +
      '<linearGradient id="s" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity=".35"/><stop offset=".5" stop-color="#fff" stop-opacity="0"/></linearGradient></defs>' +
      '<rect width="100%" height="100%" fill="' + color + '"/><rect width="100%" height="100%" fill="url(#g)"/>' +
      '<circle cx="' + w * 0.85 + '" cy="' + h * 0.2 + '" r="' + h * 0.6 + '" fill="#fff" opacity=".08"/>' +
      '<rect width="100%" height="100%" fill="url(#s)"/>' +
      '<text x="50%" y="' + (sub ? "45%" : "50%") + '" font-family="Arial,Helvetica,sans-serif" font-weight="bold" font-size="' + fs +
      '" fill="#fff" text-anchor="middle" dominant-baseline="middle">' + esc(text) + "</text>" +
      (sub ? '<text x="50%" y="70%" font-family="Arial,Helvetica,sans-serif" font-size="' + fs * 0.45 + '" fill="#fff" opacity=".85" text-anchor="middle" dominant-baseline="middle">' + esc(sub) + "</text>" : "") +
      "</svg>";
    return "data:image/svg+xml;charset=utf-8," + encodeURIComponent(svg);
  }

  // ---------- catalog index ----------
  var INDEX = null, byId = {};
  function index() {
    if (INDEX) return INDEX;
    var d = load("index.json");
    INDEX = (d && d.titles) || [];
    for (var i = 0; i < INDEX.length; i++) byId[INDEX[i].id] = INDEX[i];
    return INDEX;
  }
  function find(id) { index(); return byId[Number(id)] || null; }
  // Wii U title ID <-> eShop ID, from tools/build_title_ids.py.
  function titleIds() { return load("title_ids.json") || { by_title_id: {}, by_ns_uid: {} }; }

  var STORE = null;
  function store() { return STORE || (STORE = load("store.json") || { home: [], collections: [], charts: {} }); }
  function collection(id) {
    var c = store().collections;
    for (var i = 0; i < c.length; i++) if (String(c[i].id) === String(id)) return c[i];
    return null;
  }

  function summary(t) {
    var s = {
      id: t.id, name: t.name, product_code: t.product_code, icon_url: img(t.icon_url), banner_url: img(t.banner_url),
      platform: t.platform, publisher: t.publisher, display_genre: t.display_genre,
      release_date_on_eshop: t.release_date_on_eshop, release_date_on_retail: t.release_date_on_retail,
      eshop_sales: t.eshop_sales, retail_sales: t.retail_sales, demo_available: t.demo_available,
      aoc_available: t.aoc_available, in_app_purchase: t.in_app_purchase, "new": t["new"]
    };
    if (t.star_rating_info) s.star_rating_info = t.star_rating_info;
    if (t.rating_info) s.rating_info = t.rating_info;
    return s;
  }
  function contents(list, offset, limit) {
    offset = parseInt(offset || 0, 10) || 0;
    limit = parseInt(limit || 25, 10) || 25;
    var slice = list.slice(offset, offset + limit);
    return {
      length: slice.length, offset: offset, total: list.length,
      content: slice.map(function (t, k) { return { index: offset + k + 1, title: summary(t) }; })
    };
  }

  function dateOf(t) { return t.release_date_on_eshop || t.release_date_on_retail || ""; }
  function sortTitles(list, sort) {
    var l = list.slice();
    if (sort === "new") l.sort(function (a, b) { return dateOf(a) < dateOf(b) ? 1 : dateOf(a) > dateOf(b) ? -1 : 0; });
    else if (sort === "name") l.sort(function (a, b) { return String(a.name).toLowerCase() < String(b.name).toLowerCase() ? -1 : 1; });
    else if (sort === "score") l.sort(function (a, b) {
      return ((b.star_rating_info || {}).score || 0) - ((a.star_rating_info || {}).score || 0);
    });
    return l;
  }
  function titlesFor(ids) {
    var out = [];
    for (var i = 0; i < ids.length; i++) { var t = find(ids[i]); if (t) out.push(t); }
    return out;
  }

  function search(p) {
    var list = index().slice();
    var fw = String(p.freeword || "").toLowerCase();
    if (fw) list = list.filter(function (t) {
      return String(t.name).toLowerCase().indexOf(fw) !== -1 ||
        String(t.name_ja || "").toLowerCase().indexOf(fw) !== -1 ||  // tools/build_english_names.py
        String((t.publisher || {}).name || "").toLowerCase().indexOf(fw) !== -1;
    });
    function ids(k) { return p[k] ? String(p[k]).split(",").filter(Boolean).map(Number) : null; }
    var g = ids("genre[]"), pub = ids("publisher[]"), plat = ids("platform[]");
    if (g) list = list.filter(function (t) { return t.genre_ids.some(function (x) { return g.indexOf(x) !== -1; }); });
    if (pub) list = list.filter(function (t) { return pub.indexOf((t.publisher || {}).id) !== -1; });
    if (plat) list = list.filter(function (t) { return plat.indexOf((t.platform || {}).id) !== -1; });
    return sortTitles(list, p.sort || "new");
  }

  // ---------- home page ----------
  function homeDirectories() {
    var out = [];
    store().home.forEach(function (h, i) {
      var idx = i + 1;
      if (h.type === "single") {
        // Local tile (tools/make_home_tiles.py), else the game's wide banner, else generated art.
        out.push({ id: 8000 + i, index: idx, type: "single", name: h.name,
          banner_url: h.banner ? dataPic(h.banner) : h.banner_url ? img(h.banner_url) : art(h.name, h.w, h.h, "#0096c8"),
          banner_width: h.w, banner_height: h.h,
          contents: { content: [{ title: { id: h.title } }] } });
      } else if (h.type === "partition") {
        // Real header banner when the home page was borrowed from a store that has one.
        out.push({ id: 8000 + i, index: idx, type: "partition",
          banner_url: h.banner ? dataPic(h.banner) : art(h.text, 1056, 78, h.color),
          banner_width: h.banner ? h.w : 1056, banner_height: h.banner ? h.h : 78 });
      } else {
        var c = collection(h.id);
        if (!c) return;
        out.push({ id: c.id, index: idx, type: "normal", name: h.name !== undefined ? h.name : c.name,
          banner_url: h.banner ? dataPic(h.banner) : art(c.name, h.w, h.h, c.color, c.titles.length + " titles"),
          banner_width: h.w, banner_height: h.h });
      }
    });
    return out;
  }

  // ---------- videos (data/<region>/<lang>/movies/, built by tools/build_movies.py) ----------
  // The home page's real "Videos" button (an empty collection named "Videos" from
  // tools/build_catalog.py, id 9800 + its place in the layout) lists the videos with no game
  // (Nintendo Directs, how-to videos, ...), streamed from the Wayback Machine.
  function isVideosSection(c) { return !!c && c.name === "Videos" && !(c.titles && c.titles.length); }
  function movieList() { return load("movies/list.json") || []; }
  function gamelessMovies() { return movieList().filter(function (m) { return !m.g; }); }
  function sortMovies(list, sort) {
    if (sort === "name") return list.slice().sort(function (a, b) { return String(a.name).localeCompare(String(b.name)); });
    return list;  // "new" and the default: the list is already newest first
  }
  function movieContents(list, offset, limit) {
    offset = parseInt(offset || 0, 10) || 0;
    limit = parseInt(limit || 25, 10) || 25;
    var slice = list.slice(offset, offset + limit);
    return {
      length: slice.length, offset: offset, total: list.length,
      content: slice.map(function (m, k) { return { index: offset + k + 1, movie: m }; })
    };
  }

  // ---------- prices ----------
  // Nintendo's price server can't be scraped, so prices come from archived sources.
  // prices.json (tools/build_prices.py) holds only prices that are certain: exact eShop ID
  // match, captured before the shutdown, and download-only (so not a boxed MSRP).
  // Every other eShop title shows "—".
  // SHOW_PURCHASE_SCREENS = true: eShop titles keep their "Proceed to Purchase Screen"
  //   button and price, leading to the purchase mock-up (buy01_01.html), which
  //   explains that the store has closed.
  // false: eShop titles show "Software currently unavailable", like the real store today.
  // Retail-only titles always show "check at retailers".
  var SHOW_PURCHASE_SCREENS = true;
  function knownPrice(id) { return ((load("prices.json") || {}).by_id || {})[String(id)] || null; }
  function priceFor(t) {
    if (t.eshop_sales && SHOW_PURCHASE_SCREENS) {
      var k = knownPrice(t.id);
      var reg = k ? { id: t.id, amount: k.amount, currency: k.currency, raw_value: k.raw_value }
                  : { id: t.id, amount: "—", currency: "USD", raw_value: "1" };
      return { title_id: t.id, eshop_sales_status: "onsale", price: { regular_price: reg } };
    }
    return { title_id: t.id, eshop_sales_status: t.eshop_sales ? "sales_termination" : "onsale", price: {} };
  }

  // ---------- wish list (kept in this browser's localStorage) ----------
  var WISH_KEY = "pc_mock_wishlist";
  function wishIds() { try { return JSON.parse(localStorage.getItem(WISH_KEY) || "[]"); } catch (e) { return []; } }
  function saveWish(ids) { try { localStorage.setItem(WISH_KEY, JSON.stringify(ids)); } catch (e) { /* ignore */ } }
  function wishResponse() {
    return { wishlist: { wished_title: titlesFor(wishIds()).map(summary) } };
  }

  // Mii pictures are served by our own server at <site>/mii/<account id>.png, which
  // fetches and caches them from Pretendo (see run_wiiu.py / serve.py).
  var SITE_BASE = DATA_BASE.replace(/data\/[^/]+\/[^/]+\/$/, "");
  function session() {
    var pid = null;
    try { pid = sessionStorage.getItem("pc_pid"); } catch (e) { /* ignore */ }
    var cfg = {
      pid: pid ? Number(pid) : 1000000001, account_id: "PCViewer", id: 1, country: REGION, saved_lang: LANG,
      shop_account_initialized: true, age: 30,
      owned_titles_modified: 0, shared_titles_last_modified: 0, owned_wii_titles_last_modified: 0, wishlist_last_modified: 0,
      parental_controls: { parental_control: [] }
    };
    if (pid) cfg.mii = { icon_url: SITE_BASE + "mii/" + pid + ".png" };
    return { session_config: cfg };
  }
  var COUNTRY = {
    country_detail: {
      iso_code: REGION, name: "United States", default_language_code: LANG, language_selectable: true,
      max_cash: { amount: "$250.00", currency: "USD", raw_value: "250.00" },
      loyalty_system_available: false, legal_payment_message_required: false, legal_business_message_required: false,
      tax_excluded_country: true, prepaid_card_available: true, credit_card_available: true, nfc_available: true,
      coupon_available: false, my_coupon_available: false
    }
  };
  function file(name, fallback) { return function () { return load(name) || fallback; }; }

  // ---------- router ----------
  var routes = [
    // account (ninja): faked
    [/^ninja\/debug\/api\/service_token$/, function () { return "pc-mock-service-token"; }],
    [/^ninja\/(debug\/|ws\/)?my\/session\/!open$/, function () { return session(); }],
    [/^ninja\/ws\/country\/\w+$/, function () { return COUNTRY; }],
    [/^ninja\/ws\/my\/balance\/current\/?$/, function () { return { balance: { amount: "$0.00", currency: "USD", raw_value: "0.00" } }; }],
    [/^ninja\/ws\/my\/owned_titles$/, function () { return { owned_titles: { owned_title: [] } }; }],
    [/^ninja\/ws\/my\/shared_title_ids$/, function () { return { owned_titles: { owned_title: [] } }; }],
    [/^ninja\/ws\/my\/wishlist$/, function () { return wishResponse(); }],
    [/^ninja\/ws\/my\/wishlist\/!put$/, function (m, p) {
      var ids = wishIds(), id = Number(p.id);
      if (find(id) && ids.indexOf(id) === -1) { ids.unshift(id); saveWish(ids); }
      return wishResponse();
    }],
    [/^ninja\/ws\/my\/wishlist\/(\d+)\/!delete$/, function (m) {
      saveWish(wishIds().filter(function (x) { return x !== Number(m[1]); }));
      return wishResponse();
    }],
    [/^ninja\/ws\/my\/owned_coupons$/, function () { return { owned_coupons: { owned_coupon: [] } }; }],
    [/^ninja\/ws\/my\/title_owner$/, function () { return { title_owner: { is_owned: false } }; }],
    [/^ninja\/ws\/my\/(instant_)?votable_titles$/, function () { return { votable_titles: { votable_title: [] } }; }],
    [/^ninja\/ws\/my\/(shared_titles|shared_aoc_titles|owned_aoc_titles|owned_contents|owned_aocs|shared_aocs|owned_tickets)$/, function (m) { var o = {}; o[m[1]] = { total: 0 }; return o; }],
    // Purchases and redemptions: the store has closed, so these always fail with an
    // explanation, shown in the eShop's own error dialog.
    [/^ninja\/ws\/\w+\/(title|demo)\/\d+\/(aocs\/|ticket\/(\d+\/)?)?(prepurchase_info|!purchase|!redeem)$/, function () {
      // 3100 is one of the codes the shop shows with the server's own message.
      return { __status: 400, error: { code: "3100", message: "Nintendo eShop for Wii U stopped selling software on March 27, 2023. Purchases can no longer be made." } };
    }],
    [/^ninja\/ws\/my\/loyalty_account$/, function () { return { loyalty_account: {} }; }],
    [/^ninja\/ws\/my\/auto_billing\/plans$/, function () { return { auto_billing_plans: {} }; }],
    [/^ninja\/ws\/\w+\/tax_locations$/, function () { return { tax_locations: {} }; }],
    [/^ninja\/ws\/my\/nfc_transactions\/incomplete_transaction$/, function () {
      return { __status: 404, error: { code: "3150", message: "There is no incomplete transaction." } };
    }],
    [/^ninja\/ws\/my\/transaction\/[^/]+\/receipt$/, function () {
      return { __status: 404, error: { code: "3150", message: "This receipt isn't available." } };
    }],
    [/^ninja\/ws\/my\/transactions$/, function () { return { transactions: { total: 0 } }; }],
    [/^ninja\/ws\/my\/votes$/, function () { return { votes: { total: 0 } }; }],
    [/^ninja\/ws\/my\/language$/, function () { return { language: { iso_code: LANG, name: "English" } }; }],
    [/^ninja\/ws\/my\/credit_card\/?$/, function () { return { credit_card: {} }; }],
    [/^ninja\/ws\/my\/tax_location\/?$/, function () { return { tax_location: { id: 1, name: "Not set" } }; }],
    [/^ninja\/ws\/my\/title\/\d+\/owned_status$/, function () { return { owned_status: { is_owned: false } }; }],
    [/^ninja\/ws\/my\/balance\/prereplenish_info$/, function () {
      return { prereplenish_info: { replenish_amount: { amount: "$0.00", currency: "USD", raw_value: "0.00" }, post_balance: { amount: "$0.00", currency: "USD", raw_value: "0.00" } } };
    }],
    [/^ninja\/ws\/country\/\w+\/replenish_amounts$/, function () { return { replenish_amounts: {} }; }],
    [/^ninja\/ws\/redeemable_card\/!check$/, function () { return { error: { code: "3010", message: "Nintendo eShop has closed, so download codes can't be redeemed." } }; }],
    [/^ninja\/ws\/my\/.*!put$/, function () { return {}; }],
    [/^ninja\/ws\/titles\/id_pair$/, function () { return { title_id_pairs: { title_id_pair: [] } }; }],
    [/^ninja\/ws\/\w+\/titles\/online_prices$/, function (m, p) {
      var ids = String(p["title[]"] || "").split(",").filter(Boolean).map(Number);
      return { online_prices: { online_price: ids.map(function (id) {
        var t = find(id);
        return t ? priceFor(t) : { title_id: id, eshop_sales_status: "sales_termination", price: {} };
      }) } };
    }],
    [/^ninja\/ws\/\w+\/title\/(\d+)\/ec_info$/, function (m) {
      var doc = load("title/" + m[1] + ".json");
      var size = doc && doc.title && doc.title.data_size;
      var r = { title_id: titleIds().by_ns_uid[m[1]] || "0005000010" + String(m[1]).slice(-6), title_version: 0, disable_download: true };
      if (size) r.content_size = size;
      return { title_ec_info: r };
    }],
    // App jumps (Warawara Plaza, HOME Menu, games): scene=detail&dst_title_id=... makes the
    // shop's StartPageDispatcher ask for the eShop ID of a Wii U title ID. The mapping is
    // built by tools/build_title_ids.py; titles the store never had stay PRIVATE, which
    // shows the shop's own "no data" message and opens the top page, as on the real eShop.
    // Installed-version info for a title's DLC (data03_01.html); none exists offline.
    [/^ninja\/ws\/\w+\/title\/\d+\/datatitlesVersion$/, function () { return { title_ec_infos: {} }; }],
    [/^ninja\/ws\/\w+\/title\/public_status$/, function (m, p) {
      var ids = titleIds(), nsUid = null, tid = null;
      if (p.title_id) {
        tid = String(p.title_id).toUpperCase();
        nsUid = ids.by_title_id[tid] || null;
      } else if (p.ns_uid) {
        nsUid = Number(p.ns_uid);
        tid = ids.by_ns_uid[String(nsUid)] || null;
      }
      if (!nsUid || !find(nsUid)) return { title_public_status: { public_status: "PRIVATE" } };
      return { title_public_status: { public_status: "PUBLIC", ns_uid: nsUid, title_id: tid, type: "TITLE" } };
    }],

    // catalog (samurai): real data
    [/^samurai\/ws\/\w+\/directories$/, function () { return { directories: { catalog_id: 1, directory: homeDirectories() } }; }],
    [/^samurai\/ws\/\w+\/directory\/(~?\w+)$/, function (m, p) {
      var c = collection(m[1].replace("~", "")) || store().collections[0];
      if (isVideosSection(c)) {
        // component "movie": shelf01_01 lists videos (thumbnail, length, rating) instead of games
        return { directory: { id: c.id, name: c.name, component: "movie",
          contents: movieContents(sortMovies(gamelessMovies(), p.sort), p.offset, p.limit) } };
      }
      var list = titlesFor(c.titles);
      if (p.sort && p.sort !== "non") list = sortTitles(list, p.sort);
      // No description: with one, shelf01_01 turns the category name into a tappable
      // pop-up button; the real shop showed it as a plain heading (e.g. "Nintendo DS").
      return { directory: { id: c.id, name: c.name, component: "title",
        contents: contents(list, p.offset, p.limit) } };
    }],
    [/^samurai\/ws\/\w+\/title\/(\d+)\/aocs$/, function (m) { return load("aocs/" + m[1] + ".json") || { title: { aocs: { length: 0, offset: 0, total: 0 } } }; }],
    [/^samurai\/ws\/\w+\/title\/(\d+)\/tickets$/, function (m) { return load("tickets/" + m[1] + ".json") || { title: { tickets: { length: 0, offset: 0, total: 0 } } }; }],
    [/^samurai\/ws\/\w+\/title\/(\d+)\/auto_billing$/, function () { return { auto_billing: {} }; }],
    [/^samurai\/ws\/\w+\/(aocs|tickets)\/prices$/, function () { return { online_prices: {} }; }],
    // DLC page (data03_01.html): Nintendo's server still answers with an empty category
    // list (every DLC list was emptied before the shutdown), so the page shows the shop's
    // own "Nothing is available" message instead of error 110-0404.
    [/^samurai\/ws\/\w+\/aoc_categories$/, function () { return { aoc_categories: {} }; }],
    [/^samurai\/ws\/\w+\/aocs(\/size)?$/, function () { return { aocs: { length: 0, offset: 0, total: 0 } }; }],
    // Videos were withdrawn; this is what Nintendo's server answers today.
    // A movie with a file in data/<region>/<lang>/movies/<id>.json is served from it (test videos).
    [/^samurai\/ws\/\w+\/movie\/(\d+)$/, function (m) {
      return load("movies/" + m[1] + ".json") || { __status: 404, error: { code: "3028", message: "This video is currently unavailable." } };
    }],
    [/^samurai\/ws\/\w+\/eshop_message\/about$/, file("eshop_message_about.json", { text: { body: "" } })],
    [/^samurai\/ws\/\w+\/eshop_message\/\w+$/, function () { return { __status: 404 }; }],
    [/^samurai\/ws\/\w+\/publishers\/contacts$/, file("publishers_contacts.json", { contacts: {} })],
    [/^samurai\/ws\/\w+\/title\/(\d+)$/, function (m) {
      var doc = load("title/" + m[1] + ".json");
      // Videos listed for this title in movies/index.json show under its "Videos" row.
      var vids = doc && doc.title && (load("movies/index.json") || {})[m[1]];
      if (vids && vids.length) {
        // No video thumbnails were saved: use one of the game's screenshots (same 16:9 shape).
        var shots = (doc.title.screenshots && doc.title.screenshots.screenshot) || [];
        doc.title.movies = { movie: vids.map(function (v, i) {
          var s = shots.length ? shots[i % shots.length] : null;
          var thumb = s && s.image_url && s.image_url[0] ? s.image_url[0].value : doc.title.banner_url;
          return { id: v.id, name: v.name, "new": false, banner_url: v.banner_url || img(thumb) };
        }) };
      }
      return doc || { error: { code: "3021", message: "This software is currently unavailable." } };
    }],
    [/^samurai\/ws\/\w+\/news$/, file("news.json", { news: {} })],
    [/^samurai\/ws\/\w+\/telops$/, file("telops.json", { telops: {} })],
    [/^samurai\/ws\/\w+\/rankings$/, file("rankings.json", { rankings: {} })],
    [/^samurai\/ws\/\w+\/ranking\/(\d+)$/, function (m, p) {
      var defs = ((load("rankings.json") || {}).rankings || {}).ranking || [];
      var def = null;
      for (var i = 0; i < defs.length; i++) if (String(defs[i].id) === m[1]) def = defs[i];
      var chart = store().charts[m[1]] || {};
      var ids = chart[p.filter ? String(p.filter) : ""] || chart[""] || [];
      return { ranking: { id: Number(m[1]), name: def ? def.name : "", type: def ? def.type : "title",
        contents: contents(titlesFor(ids), 0, 50) } };
    }],
    [/^samurai\/ws\/\w+\/genres$/, file("genres.json", { genres: {} })],
    [/^samurai\/ws\/\w+\/publishers$/, file("publishers.json", { publishers: {} })],
    [/^samurai\/ws\/\w+\/platforms$/, file("platforms.json", { platforms: {} })],
    [/^samurai\/ws\/\w+\/searchcategory$/, file("searchcategory.json", { search_categories: {} })],
    [/^samurai\/ws\/\w+\/languages$/, file("languages.json", { languages: {} })],
    [/^samurai\/ws\/\w+\/dictionary$/, function () { return { dictionary: {} }; }],
    [/^samurai\/ws\/\w+\/coupon\/\w+\/titles$/, function (m, p) { return { contents: contents([], p.offset, p.limit) }; }],
    // Search in "Videos" mode: every video, game or not, filtered by the search words.
    [/^samurai\/ws\/\w+\/movies$/, function (m, p) {
      var fw = String(p.freeword || "").toLowerCase(), list = movieList();
      if (fw) list = list.filter(function (v) { return String(v.name).toLowerCase().indexOf(fw) !== -1; });
      return { contents: movieContents(sortMovies(list, p.sort), p.offset, p.limit) };
    }],
    [/^samurai\/ws\/\w+\/(titles|contents|search\w*)$/, function (m, p) { return { contents: contents(search(p), p.offset, p.limit) }; }]
  ];

  window.PCMock = {
    art: art,
    img: img,
    find: find,
    session: session,
    priceFor: function (id) { var t = find(id); return t ? priceFor(t) : null; },
    handle: function (method, path, params) {
      for (var i = 0; i < routes.length; i++) {
        var m = path.match(routes[i][0]);
        if (m) return routes[i][1](m, params, method);
      }
      return null;
    }
  };
})();
