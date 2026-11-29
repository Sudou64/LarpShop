/*
 * Purchase screen (buy01_01.html?type=title&title=<id>), rebuilt as a view-only
 * mock-up for the offline copy: the original wasn't in the dump, and the store no
 * longer sells anything. Shows the game, size and balance with the eShop's own labels,
 * and a disabled Purchase button.
 */
$(function () {
    "use strict";
    var menu_bar = new MenuBar(6);

    var url = $.url();
    var type = url.param("type") || "title";
    var id = String(url.param("title") || "").replace(/\D/g, "");
    var region = (typeof country === "string" && country) ? country : "US";
    var doc = id ? PCMock.handle("GET", "samurai/ws/" + region + "/title/" + id, {}) : null;
    var t = (doc && doc.title) || {};

    $("#pc_name").text(t.name || "");
    $("#pc_platform").text((t.platform && t.platform.name) || "");
    $("#pc_publisher").text((t.publisher && t.publisher.name) || "");
    var r = t.rating_info;
    if (r && r.rating_system && r.rating) {
        $("#pc_rating").text(r.rating_system.name + ": " + r.rating.name);
    }
    if (t.icon_url) {
        $("#pc_icon").attr("data-original", PCMock.img(t.icon_url));
    }

    var price = PCMock.priceFor(id);
    var amount = price && price.price && price.price.regular_price ? price.price.regular_price.amount : "—";
    if (type === "demo") {
        amount = "$0.00";
        $("#pc_demo_note").show();
    }
    $("#pc_price").text(amount);

    if (t.data_size) {
        $("#pc_size").text((t.data_size / 1048576).toFixed(1) + " MB");
    } else {
        $("#pc_size_row").hide();
    }

    var balance = $.sessionStorage().getItem("balance") ||
        PCMock.handle("GET", "ninja/ws/my/balance/current", {}).balance.amount;
    $("#pc_balance").text(balance);
    $("#pc_after").text(balance);

    localize(resourceKey, false);
    lazyload("img.lazy");
});

window.onpageshow = function () {
    getBalance();
};
