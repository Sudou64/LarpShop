/*
 * My Menu as a standalone page (always01_01.html), rebuilt for the offline copy: the
 * original wasn't in the dump. The older pages (Add Funds, history, settings) open it
 * from their menu bar. It renders the same template/mymenu.html the shop's main pages
 * use, with the account's Mii, balance and wish list from the mock server.
 */
$(function () {
    "use strict";
    var menu_bar = new MenuBar(3);
    var SETTINGS = { interpolate: /\{\{=(.+?)\}\}/g, evaluate: /\{\{(.+?)\}\}/g, escape: /\{\{-(.+?)\}\}/g };

    function loadTemplates() {
        var x = new XMLHttpRequest();
        x.open("GET", "template/mymenu.html", false);
        x.send(null);
        var out = {};
        $("<div>").html(x.responseText).find("script").each(function () {
            out[this.id] = _.template($(this).html(), null, SETTINGS);
        });
        return out;
    }

    var region = (typeof country === "string" && country) ? country : "US";
    var session = PCMock.session().session_config;
    var wished = (PCMock.handle("GET", "ninja/ws/my/wishlist", {}).wishlist.wished_title) || [];
    var wish = wished.slice(0, 5).map(function (t) {
        return { id: t.id, icon: PCMock.img(t.icon_url), url: "./#title?title=" + t.id };
    });

    var tmpl = loadTemplates();
    var $menu = $("#mymenu").html(tmpl.main({
        data: {
            mii: session.mii || {},
            wish: wish.length ? wish : null,
            is_address_available: false,
            is_lang_selectable: true,
            is_owned_coupon_available: false,
            is_club_available: false
        }
    }));
    // Nintendo's templates start with whitespace, which this jQuery won't parse with $(html).
    function nodes(html) { return $("<div>").html(html).children(); }
    $menu.find(".recommend").empty().append(nodes(tmpl.recommend({ data: { votable: [] } })));
    var $help = $("<div id=\"pc_help\">").append(nodes(tmpl.help({ is_inquiry_available: false }))).hide().appendTo("#mymenu");

    // "Show All" opens the settings list; Help swaps the menu for the help page.
    $menu.find("#evt_show_all").on("click", function (e) {
        e.preventDefault();
        $(this).hide();
        $menu.find(".setting > ul").show();
    });
    $menu.find("#js-help").on("click", function (e) {
        e.preventDefault();
        $("#main-menu, #header-menu").hide();
        $help.show();
    });

    var balance = PCMock.handle("GET", "ninja/ws/my/balance/current", {}).balance;
    $menu.find(".amount").text($.sessionStorage().getItem("balance") || balance.amount);

    localize(resourceKey, false);
    lazyload("#mymenu img");
});

window.onpageshow = function () {
    getBalance();
};
