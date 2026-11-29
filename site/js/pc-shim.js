/*
 * PC shim for the Wii U eShop (geisha) web UI dump.
 *
 * The real UI talks to Nintendo's samurai (catalog) and ninja (account) servers.
 * Those are gone, so this file intercepts every XMLHttpRequest aimed at them and
 * answers from the in-memory mock data in js/pc-mock-data.js. No server-side code
 * is needed: any static web host works.
 *
 * It must load before js/minified/boot.js.
 */
(function () {
  "use strict";

  var MOCK_PREFIX = "/__mock/";
  var SAMURAI = MOCK_PREFIX + "samurai/";
  var NINJA = MOCK_PREFIX + "ninja/";

  function safe(fn) { try { return fn(); } catch (e) { return null; } }

  // Keep recent errors around for debugging (window.__pcErrors).
  window.__pcErrors = [];
  window.addEventListener("error", function (e) {
    window.__pcErrors.push(String(e.message) + " @ " + e.filename + ":" + e.lineno + ":" + e.colno);
  });

  // --- Running inside the Wii U eShop app ("wood" browser) ---
  // The scripts would switch to their console code path there, which writes to the
  // eShop's save data, uses the NNID service token and starts native ticket/IVS
  // syncs. Keep them on the browser ("PC") path instead; the native calls the
  // page actually needs to display are made below.
  window.PC_SHIM_FORCE_PC = true;
  var ON_CONSOLE = typeof window.wiiuBrowser !== "undefined";
  window.PC_SHIM_ON_CONSOLE = ON_CONSOLE;

  // --- Deep links opened in a fresh session ---
  // The shop logs in only from the empty hash (route "" -> login), which stores the
  // account's age, PID and language in session storage. A fresh tab opened (or
  // reloaded) on e.g. index.html#title?title=... goes straight to the title page with
  // no age stored, so every rated title fails its age check ("You cannot view
  // information about this software."). Boot normally first, then open the link.
  safe(function () {
    var hash = location.hash;
    var isIndex = /(^|\/)(index\.html)?$/.test(location.pathname);
    if (!isIndex || !hash || hash === "#" || hash === "#top" || sessionStorage.getItem("age") !== null) return;
    history.replaceState(null, "", location.pathname + location.search);
    window.addEventListener("hashchange", function reopen() {
      if (location.hash !== "#top") return;
      window.removeEventListener("hashchange", reopen);
      setTimeout(function () { location.hash = hash; }, 0);
    });
  });

  function nativeCall(fn) { try { return fn(); } catch (e) { return "error:" + e; } }

  function storageWorks(name) {
    try {
      var s = window[name];
      s.setItem("__pc_test", "1");
      s.removeItem("__pc_test");
      return true;
    } catch (e) { return false; }
  }
  // Storage backed by the eShop's session storage. Never call write() on it, so
  // nothing reaches the console's saved eShop data.
  function prefixedStorage(backing, prefix) {
    return {
      getItem: function (k) { var v = backing.getItem(prefix + k); return v === undefined ? null : v; },
      setItem: function (k, v) { backing.setItem(prefix + k, String(v)); },
      removeItem: function (k) { backing.removeItem(prefix + k); },
      clear: function () {},
      key: function () { return null; },
      length: 0
    };
  }
  function memoryStorage() {
    var d = {};
    return {
      getItem: function (k) { return d.hasOwnProperty(k) ? d[k] : null; },
      setItem: function (k, v) { d[k] = String(v); },
      removeItem: function (k) { delete d[k]; },
      clear: function () { d = {}; },
      key: function (i) { return Object.keys(d)[i] || null; },
      get length() { return Object.keys(d).length; }
    };
  }
  ["sessionStorage", "localStorage"].forEach(function (name) {
    if (storageWorks(name)) return;
    var repl = window.wiiuSessionStorage
      ? prefixedStorage(window.wiiuSessionStorage, name === "localStorage" ? "pcls_" : "pcss_")
      : memoryStorage();
    try { Object.defineProperty(window, name, { value: repl, configurable: true }); }
    catch (e) { try { window[name] = repl; } catch (e2) { /* give up */ } }
    window.__pcStorageNote = (window.__pcStorageNote || "") + name + " polyfilled; ";
  });

  // The signed-in account's ID, used to show its Mii (see pc-mock-data.js). On the
  // console it comes from the eShop browser; elsewhere "?pid=<id>" can set it for testing.
  try {
    var pid = null;
    if (ON_CONSOLE && window.wiiuNNA) pid = window.wiiuNNA.principalId;
    var qm = /[?&]pid=(\d{1,12})/.exec(location.search);
    if (qm) pid = qm[1];
    if (pid && /^\d{1,12}$/.test(String(pid))) sessionStorage.setItem("pc_pid", String(pid));
  } catch (e) { /* no account ID available */ }

  if (ON_CONSOLE) {
    // Native dialogs instead of window.alert/confirm.
    if (window.wiiuDialog) {
      window.alert = function (msg) { nativeCall(function () { wiiuDialog.alert(String(msg), "OK"); }); };
      window.confirm = function (msg) {
        var r = nativeCall(function () { return wiiuDialog.confirm(String(msg), "Cancel", "OK"); });
        return r === true;
      };
    }

    var reportSent = {};
    var reportConsole = function (reason) {
      var body = reason + "\npath=" + location.pathname + location.search + location.hash +
        "\nstorage=" + (window.__pcStorageNote || "native") +
        "\nerrors=" + JSON.stringify(window.__pcErrors) +
        "\nunmocked=" + JSON.stringify(window.__pcUnmocked || []);
      if (reportSent[body]) return;
      reportSent[body] = true;
      try {
        var x = new RealXHR();
        x.open("POST", "/debug/report", true);
        x.setRequestHeader("Content-Type", "text/plain");
        x.send(body);
      } catch (e) { /* ignore */ }
    };
    window.addEventListener("error", function () {
      setTimeout(function () { reportConsole("js-error"); }, 500);
    });
    window.__pcReportNow = reportConsole;

    // Leave the eShop like Nintendo's Wood.Client#shutdown: back to the app that opened
    // it (Warawara Plaza, a game) after an app jump, otherwise close to the HOME Menu.
    var exitShop = function (toHomeMenu) {
      var failed = function (r) { return typeof r === "string" ? r.indexOf("error:") === 0 : !!(r && r.error); };
      var fromApp = nativeCall(function () { return sessionStorage.getItem("pc_from_app"); }) === "1";
      if (fromApp && !failed(nativeCall(function () { return wiiuBrowser.returnToCaller(); }))) return;
      if (toHomeMenu && window.wiiuBrowser && wiiuBrowser.jumpToHomeButtonMenu &&
          !failed(nativeCall(function () { return wiiuBrowser.jumpToHomeButtonMenu(); }))) return;
      nativeCall(function () { wiiuBrowser.closeApplication(); });
    };

    var ready = function () {
      // The eShop keeps its startup spinner up until endStartUp(true) is called.
      var r = [
        "endStartUp=" + nativeCall(function () { return wiiuBrowser.endStartUp(true); }),
        "curtain=" + nativeCall(function () { return wiiuCurtain.open(); }),
        "hideLoading=" + nativeCall(function () { return wiiuDialog.hideLoading(); }),
        "loadingIcon=" + nativeCall(function () { return wiiuBrowser.showLoadingIcon(false); })
      ].join(" ");
      setTimeout(function () { reportConsole("loaded " + r); }, 3000);
    };
    if (document.readyState === "complete") ready(); else window.addEventListener("load", ready, false);

    document.addEventListener("DOMContentLoaded", function () {
      if (!window.Wood || !Wood.Client) return;
      // Sounds and music only play on the console code path; route them to the GamePad.
      Wood.Client.prototype.playSound = function (name, device) {
        nativeCall(function () { wiiuSound.playSoundByName(name, device || 1); });
      };
      // Nintendo's shutdown() throws "this function is WiiU only" on the PC path, so the
      // Close page (data01_03.html, shown by B after an app jump) did nothing.
      Wood.Client.prototype.shutdown = function (opt) { exitShop(opt && opt.back_to_home_menu); };
      // Back from the first page closes nothing on the PC path; use the console's history.
      Wood.Client.prototype.historyBack = function () {
        var can = nativeCall(function () { return wiiuBrowser.canHistoryBack(); });
        if (can === true) history.back(); else this.redirectToTop();
        throw new Error("wooc.client#historyBack stopper");
      };
    }, false);

    // "Close" on the menu bar (top page) and A on it: exit the eShop.
    document.addEventListener("click", function (ev) {
      var el = ev.target;
      while (el && el.id !== "top_link_06") el = el.parentNode;
      if (el) exitShop(false);
    }, true);
  }

  // --- Fixes for the browser ("PC") code path, on every device ---
  document.addEventListener("DOMContentLoaded", function () {
    if (!window.Wood || !Wood.Client) return;
    // Off-console the scripts report every download as 64 KB. Use the real size from
    // the catalog (ec_info content_size); the console's free space is unknown.
    Wood.Client.prototype.getTitleInstallInfo = function (ecinfo) {
      var size = ecinfo && ecinfo.getContentSize ? ecinfo.getContentSize() : 0;
      return { downloadMedia: "USB", installSize: String(size || 0), storageSize: String(size || 0) };
    };
    // First-launch setup (initial_sequence.html) isn't in the dump: always skip it.
    Wood.Client.prototype.isFirstBoot = function () { return false; };
    var css = document.createElement("style");
    css.appendChild(document.createTextNode("#sel_storage{display:none !important}"));
    (document.head || document.documentElement).appendChild(css);
  }, false);

  // Front page: some tiles must start a new line. The home tiles are floats, and on the
  // console the Splatoon + Mario Party stack beside Minecraft doesn't end level with it,
  // so Wind Waker slipped to the right, Yoshi dropped, and the New Releases / Demos /
  // Special Offers / Videos buttons slid in beside Yoshi. Clearing these two fixes both.
  // The page renders asynchronously and re-renders on navigation, so keep checking.
  var ROW_STARTS = ["thelegendofzeldathewindwakerhd", "newreleases"];
  setInterval(function () {
    for (var i = 0; i < ROW_STARTS.length; i++) {
      var li = document.querySelector('img[src*="banners/final/' + ROW_STARTS[i] + '."]');
      for (; li && li.tagName !== "LI"; li = li.parentNode) {}
      if (li && li.style.clear !== "both") li.style.clear = "both";
    }
  }, 300);

  // Screenshot viewer: its Close/next/previous controls hide after 1 second and come
  // back on a GamePad touch ("touchstart"). A mouse never sends that, so treat mouse
  // movement and clicks in the viewer as a touch.
  // While the mouse keeps moving, restart the viewer's hide timer so the controls
  // only disappear after a second of no movement.
  document.addEventListener("DOMContentLoaded", function () {
    var V = window.Wood && Wood.View && Wood.View.Title && Wood.View.Title.Screen;
    if (!V || !V.prototype.hideButtonTimer) return;
    var orig = V.prototype.hideButtonTimer;
    V.prototype.hideButtonTimer = function () {
      window.__pcScreenView = this;
      return orig.apply(this, arguments);
    };
  }, false);
  var lastWake = 0;
  function wakeScreenshotControls(ev) {
    if (!window.jQuery) return;
    var $ = window.jQuery;
    var $active = $("#show_screen_detail > div.active:visible");
    if (!$active.length) return;
    if (ev.type === "mousemove" && Date.now() - lastWake < 200) return;
    lastWake = Date.now();
    if ($("#wrapper #sel_menu_bar").children().length) {
      if (window.__pcScreenView) window.__pcScreenView.hideButtonTimer();  // still shown: keep alive
    } else {
      $active.trigger("touchstart");  // hidden: bring them back, like a GamePad touch
    }
  }
  document.addEventListener("mousemove", wakeScreenshotControls, false);
  document.addEventListener("mousedown", wakeScreenshotControls, true);

  // --- Region / language defaults (the app falls back to JP/ja otherwise) ---
  var cfg = window.PC_SHIM_CONFIG || {};
  var country = cfg.country || "US";
  var lang = cfg.lang || "en";
  safe(function () {
    // URL override: index.html?country=GB&lang=en
    var q = new URLSearchParams(location.search);
    if (q.get("country")) { country = q.get("country").toUpperCase(); sessionStorage.setItem("country", country); }
    if (q.get("lang")) { lang = q.get("lang"); localStorage.setItem("lang", lang); }
  });
  safe(function () {
    if (!sessionStorage.getItem("country")) sessionStorage.setItem("country", country);
    if (!localStorage.getItem("lang")) localStorage.setItem("lang", lang);
    // Skip the first-launch setup screens (initial_sequence.html isn't in the dump).
    localStorage.setItem("first_boot", "true");
    // Let the scripts use Nintendo's real server addresses: the fake XMLHttpRequest
    // below catches those, and the shop's error handling expects full https:// URLs.
    localStorage.removeItem("samurai_base");
    localStorage.removeItem("ninja_base");
    // Off-console the old pages treat parental controls as locked and send you
    // to a PIN page (legal01_01.html) that isn't in the dump. Mark the PIN as entered.
    sessionStorage.setItem("pin_code_checked_for_eshop", "true");
    sessionStorage.setItem("pin_code_checked_money", "true");
  });
  // App jumps (Warawara Plaza's "Nintendo eShop" button, the HOME Menu, games) open
  // index.html?scene=detail&dst_title_id=... . Only the login step reads those
  // parameters (StartPageDispatcher), and it is skipped when a shop session is
  // still stored, which sends every jump to the top page. Nintendo's app starts each
  // launch without one, so drop it when a jump arrives (no #route yet).
  safe(function () {
    var isIndex = /\/((wood_)?index\.html)?$/.test(location.pathname);
    var m = /[?&]scene=([^&#]*)/.exec(location.search);
    if (isIndex && m && m[1] !== "top" && !location.hash) sessionStorage.removeItem("ninja_session");
    // Remember whether another app opened the shop, so Close returns to it.
    // The HOME Menu launches with launcher_type=launcher.
    if (isIndex && /[?&]src_title_id=/.test(location.search)) {
      var lt = /[?&]launcher_type=([^&#]*)/.exec(location.search);
      if ((m && m[1] !== "top") || (lt && lt[1] !== "launcher")) sessionStorage.setItem("pc_from_app", "1");
      else sessionStorage.removeItem("pc_from_app");
    }
  });

  // The PC login path reads its region from these query params and falls back
  // to Japan/Japanese without them, so add them to index.html's URL.
  safe(function () {
    var isIndex = /\/((wood_)?index\.html)?$/.test(location.pathname);
    if (!isIndex || /[?&]__lang=/.test(location.search)) return;
    var extra = "__lang=" + lang + "&__country=" + country +
      "&__user_id=pc&__password=pc&__serial_number=0&__device_id=0&__nnas_env=pc&__nnas_ver=v1";
    var search = location.search ? location.search + "&" + extra : "?" + extra;
    var target = location.pathname + search + location.hash;
    if (history.replaceState) history.replaceState(history.state, "", target);
    else location.replace(target);  // older browsers: reload once with the params
  });

  // --- Fake XMLHttpRequest for mock URLs ---
  var RealXHR = window.XMLHttpRequest;

  // On a real Wii U the code may use Nintendo's own server addresses instead of
  // our mock prefix, so map those onto the mock too.
  var REAL_HOSTS = /^https?:\/\/(samurai|ninja)\.(?:wup|ctr)\.shop\.nintendo\.net\/(?:samurai|ninja)\//;
  function toMockPath(url) {
    if (typeof url !== "string") return null;
    var i = url.indexOf(MOCK_PREFIX);
    if (i !== -1) return url.slice(i + MOCK_PREFIX.length);
    var m = url.match(REAL_HOSTS);
    if (m) return m[1] + "/" + url.slice(m[0].length);
    return null;
  }
  function isMock(url) {
    return toMockPath(url) !== null;
  }

  function FakeXHR() {
    this._real = null;
    this._headers = {};
    this.readyState = 0;
    this.status = 0;
    this.statusText = "";
    this.responseText = "";
    this.response = "";
    this.responseXML = null;
    this.withCredentials = false;
    this.timeout = 0;
    this.onreadystatechange = null;
    this.onload = null;
    this.onerror = null;
    this.upload = {};
  }

  var passthroughProps = ["readyState", "status", "statusText", "responseText", "response", "responseXML"];

  FakeXHR.prototype.open = function (method, url, async) {
    this._method = (method || "GET").toUpperCase();
    this._url = url;
    this._async = async !== false;
    if (!isMock(url)) {
      var real = this._real = new RealXHR();
      var self = this;
      real.onreadystatechange = function () {
        passthroughProps.forEach(function (p) { safe(function () { self[p] = real[p]; }); });
        if (self.onreadystatechange) self.onreadystatechange.apply(self, arguments);
        if (real.readyState === 4) {
          if (self.onload) self.onload.apply(self, arguments);
        }
      };
      real.onerror = function () { if (self.onerror) self.onerror.apply(self, arguments); };
      real.open.apply(real, arguments);
      return;
    }
    this.readyState = 1;
  };

  FakeXHR.prototype.setRequestHeader = function (k, v) {
    if (this._real) return this._real.setRequestHeader(k, v);
    this._headers[k.toLowerCase()] = v;
  };
  FakeXHR.prototype.overrideMimeType = function (m) { if (this._real) this._real.overrideMimeType(m); };
  FakeXHR.prototype.getAllResponseHeaders = function () {
    if (this._real) return this._real.getAllResponseHeaders();
    return "content-type: " + (this._contentType || "application/json") + "\r\n";
  };
  FakeXHR.prototype.getResponseHeader = function (k) {
    if (this._real) return this._real.getResponseHeader(k);
    return k.toLowerCase() === "content-type" ? (this._contentType || "application/json") : null;
  };

  // JSON -> the server's XML shape. These keys were XML attributes.
  var XML_ATTRS = { id: 1, total: 1, length: 1, offset: 1, index: 1, url: 1, type: 1 };
  function xmlEsc(v) {
    return String(v).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  }
  function toXmlNode(name, val) {
    if (val === null || val === undefined) return "<" + name + "/>";
    if (Array.isArray(val)) return val.map(function (v) { return toXmlNode(name, v); }).join("");
    if (typeof val !== "object") return "<" + name + ">" + xmlEsc(val) + "</" + name + ">";
    var attrs = "", body = "";
    Object.keys(val).forEach(function (k) {
      var v = val[k];
      if (XML_ATTRS[k] && (typeof v !== "object" || v === null)) attrs += " " + k + '="' + xmlEsc(v) + '"';
      else body += toXmlNode(k, v);
    });
    return "<" + name + attrs + ">" + body + "</" + name + ">";
  }
  function toXml(obj) {
    var keys = Object.keys(obj || {});
    var root = keys.length === 1 ? toXmlNode(keys[0], obj[keys[0]]) : toXmlNode("eshop", obj);
    return '<?xml version="1.0" encoding="UTF-8"?>' + root;
  }
  FakeXHR.prototype.abort = function () { if (this._real) this._real.abort(); };
  FakeXHR.prototype.addEventListener = function (type, fn) {
    if (this._real && type !== "readystatechange" && type !== "load" && type !== "error") {
      return this._real.addEventListener(type, fn);
    }
    var prev = this["on" + type];
    this["on" + type] = function () { if (prev) prev.apply(this, arguments); fn.apply(this, arguments); };
  };

  FakeXHR.prototype.send = function (body) {
    if (this._real) {
      this._real.withCredentials = this.withCredentials;
      return this._real.send(body);
    }
    var self = this;
    var full = this._url;
    var path = toMockPath(full);
    var qIdx = path.indexOf("?");
    var query = qIdx >= 0 ? path.slice(qIdx + 1) : "";
    if (qIdx >= 0) path = path.slice(0, qIdx);
    var params = {};
    query.split("&").forEach(function (kv) {
      if (!kv) return;
      var p = kv.split("=");
      params[decodeURIComponent(p[0])] = decodeURIComponent((p[1] || "").replace(/\+/g, " "));
    });
    if (typeof body === "string") {
      body.split("&").forEach(function (kv) {
        if (!kv) return;
        var p = kv.split("=");
        params[decodeURIComponent(p[0])] = decodeURIComponent((p[1] || "").replace(/\+/g, " "));
      });
    }

    var result = window.PCMock ? window.PCMock.handle(this._method, path, params) : null;
    var status = 200, payload;
    if (result === null || result === undefined) {
      status = 404;
      payload = { error: { code: "0404", message: "not mocked: " + path } };
      console.warn("[pc-shim] unmocked request", this._method, path, params);
      (window.__pcUnmocked = window.__pcUnmocked || []).push(this._method + " " + full);
      if (window.__pcReportNow) window.__pcReportNow("unmocked " + this._method + " " + full);
    } else {
      payload = result;
      // A mock can answer with an HTTP error, like the real server: { __status: 404, error: {...} }
      if (payload && typeof payload === "object" && payload.__status) {
        status = payload.__status;
        payload = JSON.parse(JSON.stringify(payload));
        delete payload.__status;
      }
    }
    // Newer pages ask for JSON with _type=json; older pages expect the XML form.
    var accept = this._headers.accept || "";
    var wantsXml = /xml/.test(accept) && !/json/.test(accept) && params._type !== "json";
    var wantsJson = !wantsXml || typeof payload === "string";
    this._contentType = wantsJson ? "application/json" : "application/xml";

    function finish() {
      self.readyState = 4;
      self.status = status;
      self.statusText = status === 200 ? "OK" : "Not Found";
      self.responseText = self.response = wantsJson ? JSON.stringify(payload) : toXml(payload);
      if (self.onreadystatechange) self.onreadystatechange();
      if (self.onload) self.onload();
    }
    if (this._async) setTimeout(finish, 20); else finish();
  };

  window.XMLHttpRequest = FakeXHR;
  window.PC_SHIM = { country: country, lang: lang, SAMURAI: SAMURAI, NINJA: NINJA };
})();
