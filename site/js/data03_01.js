/*
 * Downloadable content page (data03_01.html?title=<id>), rebuilt for the offline copy:
 * the original wasn't in the dump. Shows the game, its DLC banner and description from
 * the catalog, and the eShop's own "Nothing is available for purchase" message, because
 * Nintendo emptied every DLC item list before the scrape.
 */
$(function () {
    "use strict";
    var menu_bar = new MenuBar(1);

    var url = $.url();
    var id = String(url.param("title") || url.param("redeem_title_id") || "").replace(/\D/g, "");
    var region = (typeof country === "string" && country) ? country : "US";
    var titleDoc = id ? PCMock.handle("GET", "samurai/ws/" + region + "/title/" + id, {}) : null;
    var aocDoc = id ? PCMock.handle("GET", "samurai/ws/" + region + "/title/" + id + "/aocs", {}) : null;
    var t = (titleDoc && titleDoc.title) || {};
    var a = (aocDoc && aocDoc.title) || {};

    $("#pc_name").text(t.name || a.name || "");
    $("#pc_platform").text((t.platform && t.platform.name) || "");
    $("#pc_publisher").text((t.publisher && t.publisher.name) || "");
    if (t.icon_url) {
        $("#pc_icon").attr("data-original", PCMock.img(t.icon_url));
    }
    if (a.aocs_banner_url) {
        $("#pc_banner").attr("data-original", PCMock.img(a.aocs_banner_url)).show();
    }
    if (a.aocs_description) {
        $("#pc_desc").html(a.aocs_description).show();  // Nintendo's text, contains <br>
    }

    localize(resourceKey, false);  // translate the labels inserted above
    lazyload("img.lazy");
});

window.onpageshow = function () {
    getBalance();
};
