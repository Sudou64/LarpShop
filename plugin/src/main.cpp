/*
 * Larpshop (eShop redirect): open the Wii U eShop app on your own server (IP:port) instead of
 * Nintendo's or Pretendo's, without changing the console's DNS.
 *
 * How: when the eShop app loads one of its startup files, find its start URL and the
 * matching entry in its browser allow-list in memory and overwrite both, the same way
 * Pretendo's Inkay plugin points the eShop at Pretendo. Works with or without Inkay
 * installed (both the Nintendo and the Pretendo versions are searched for).
 *
 * Settings (Aroma plugin menu, L + Down + SELECT): enable, server IP, server port.
 */
#include <wups.h>
#include <wups/config/WUPSConfigCategory.h>
#include <wups/config/WUPSConfigItemBoolean.h>
#include <wups/config/WUPSConfigItemIPAddress.h>
#include <wups/config/WUPSConfigItemIntegerRange.h>
#include <wups/config/WUPSConfigItemStub.h>
#include <wups/config_api.h>

#include <coreinit/cache.h>
#include <coreinit/filesystem.h>
#include <coreinit/memorymap.h>
#include <function_patcher/function_patching.h>
#include <kernel/kernel.h>

#include <cstdio>
#include <cstring>
#include <vector>

WUPS_PLUGIN_NAME("Larpshop");
WUPS_PLUGIN_DESCRIPTION("Opens the eShop app on your own server (IP:port). No DNS change needed.");
WUPS_PLUGIN_VERSION("v0.1");
WUPS_PLUGIN_AUTHOR("Sudou64");
WUPS_PLUGIN_LICENSE("GPLv3");

WUPS_USE_WUT_DEVOPTAB();
WUPS_USE_STORAGE("larpshop");

#define CFG_ENABLED "enabled"
#define CFG_IP      "serverIp"
#define CFG_PORT    "serverPort"

constexpr bool DEFAULT_ENABLED  = true;
constexpr uint32_t DEFAULT_IP   = 0xC0A801AD; // 192.168.1.173
constexpr int32_t DEFAULT_PORT  = 80;

static bool sEnabled     = DEFAULT_ENABLED;
static uint32_t sIp      = DEFAULT_IP;
static int32_t sPort     = DEFAULT_PORT;

// ---- what to look for in the eShop app's memory ----------------------------------

// Start URL as shipped by Nintendo, and as rewritten by Inkay (Pretendo).
// The replacement must fit in the same space (59 bytes including the terminator).
constexpr char URL_NINTENDO[] = "https://ninja.wup.shop.nintendo.net/ninja/wood_index.html?";
constexpr char URL_PRETENDO[] = "http://samurai.wup.shop.pretendo.cc/ninja/wood_index.html?";

// One entry of the eShop browser's allow-list. Pages on an allowed host get the
// console's JavaScript functions (wiiuBrowser, wiiuSound, ...), which the shop needs.
struct AllowlistEntry {
    char scheme[16];
    char domain[128];
    char path[128];
    unsigned char flags[5];
};

constexpr AllowlistEntry ALLOW_NINTENDO = {
        .scheme = "https", .domain = "samurai.wup.shop.nintendo.net", .path = "", .flags = {1, 1, 1, 1, 0}};
constexpr AllowlistEntry ALLOW_PRETENDO = {
        .scheme = "http", .domain = "samurai.wup.shop.pretendo.cc", .path = "", .flags = {1, 1, 1, 1, 0}};

// Buffers written into the eShop's memory (must live in our own memory for KernelCopyData).
static char sNewUrl[sizeof(URL_NINTENDO)];
static AllowlistEntry sNewAllow;

static void BuildReplacements() {
    char host[16];
    snprintf(host, sizeof(host), "%u.%u.%u.%u", (sIp >> 24) & 0xFF, (sIp >> 16) & 0xFF, (sIp >> 8) & 0xFF, sIp & 0xFF);

    memset(sNewUrl, 0, sizeof(sNewUrl));
    if (sPort == 80) {
        snprintf(sNewUrl, sizeof(sNewUrl), "http://%s/ninja/wood_index.html?", host);
    } else {
        snprintf(sNewUrl, sizeof(sNewUrl), "http://%s:%d/ninja/wood_index.html?", host, (int) sPort);
    }

    memset(&sNewAllow, 0, sizeof(sNewAllow));
    strcpy(sNewAllow.scheme, "http");
    strcpy(sNewAllow.domain, host);
    memcpy(sNewAllow.flags, ALLOW_NINTENDO.flags, sizeof(sNewAllow.flags));
}

// Find `orig` in [start, start + size) and overwrite it with `repl` (same length).
static bool ReplaceInMemory(uint32_t start, uint32_t size, const void *orig, size_t origSize, const void *repl, size_t replSize) {
    for (uint32_t addr = start; addr < start + size - origSize; addr++) {
        if (memcmp((const void *) addr, orig, origSize) == 0) {
            KernelCopyData(OSEffectiveToPhysical(addr), OSEffectiveToPhysical((uint32_t) repl), replSize);
            DCFlushRange((void *) addr, replSize);
            return true;
        }
    }
    return false;
}

static void PatchEshopMemory() {
    BuildReplacements();
    constexpr uint32_t START = 0x10000000, SIZE = 0x10000000; // the eShop app's data, as Inkay searches it

    if (!ReplaceInMemory(START, SIZE, URL_NINTENDO, sizeof(URL_NINTENDO), sNewUrl, sizeof(sNewUrl))) {
        ReplaceInMemory(START, SIZE, URL_PRETENDO, sizeof(URL_PRETENDO), sNewUrl, sizeof(sNewUrl));
    }
    if (!ReplaceInMemory(START, SIZE, &ALLOW_NINTENDO, sizeof(ALLOW_NINTENDO), &sNewAllow, sizeof(sNewAllow))) {
        ReplaceInMemory(START, SIZE, &ALLOW_PRETENDO, sizeof(ALLOW_PRETENDO), &sNewAllow, sizeof(sNewAllow));
    }
}

// ---- hook: runs inside the eShop app ----------------------------------------------

DECL_FUNCTION(FSStatus, FSOpenFile_eShop, FSClient *client, FSCmdBlock *block, const char *path, const char *mode,
              FSFileHandle *handle, FSErrorFlag errorMask) {
    // The eShop loads this file once at startup; its URL and allow-list are in memory by then.
    if (sEnabled && path && strcmp(path, "vol/content/initial.oma") == 0) {
        PatchEshopMemory();
    }
    return real_FSOpenFile_eShop(client, block, path, mode, handle, errorMask);
}

static std::vector<PatchedFunctionHandle> sPatches;

static void AddPatches() {
    function_replacement_data_t repl = REPLACE_FUNCTION_FOR_PROCESS(FSOpenFile_eShop, LIBRARY_COREINIT, FSOpenFile, FP_TARGET_PROCESS_ESHOP);
    PatchedFunctionHandle h = 0;
    if (FunctionPatcher_AddFunctionPatch(&repl, &h, nullptr) == FUNCTION_PATCHER_RESULT_SUCCESS) {
        sPatches.push_back(h);
    }
}

static void RemovePatches() {
    for (auto h : sPatches) FunctionPatcher_RemoveFunctionPatch(h);
    sPatches.clear();
}

// ---- settings menu ------------------------------------------------------------------

static void BoolChanged(ConfigItemBoolean *item, bool value) {
    sEnabled = value;
    WUPSStorageAPI::Store(item->identifier, value);
}

static void IpChanged(ConfigItemIPAddress *item, uint32_t value) {
    sIp = value;
    WUPSStorageAPI::Store(item->identifier, value);
}

static void PortChanged(ConfigItemIntegerRange *item, int32_t value) {
    sPort = value;
    WUPSStorageAPI::Store(item->identifier, value);
}

static WUPSConfigAPICallbackStatus ConfigMenuOpened(WUPSConfigCategoryHandle rootHandle) {
    WUPSConfigCategory root(rootHandle);
    try {
        root.add(WUPSConfigItemBoolean::Create(CFG_ENABLED, "Open the eShop on my server", DEFAULT_ENABLED, sEnabled, BoolChanged));
        root.add(WUPSConfigItemIPAddress::Create(CFG_IP, "Server IP", DEFAULT_IP, sIp, IpChanged));
        root.add(WUPSConfigItemIntegerRange::Create(CFG_PORT, "Server port", DEFAULT_PORT, sPort, 1, 65535, PortChanged));
        root.add(WUPSConfigItemStub::Create("Page: http://<IP>:<port>/ninja/wood_index.html"));
        root.add(WUPSConfigItemStub::Create("Changes apply the next time the eShop starts."));
    } catch (std::exception &) {
        return WUPSCONFIG_API_CALLBACK_RESULT_ERROR;
    }
    return WUPSCONFIG_API_CALLBACK_RESULT_SUCCESS;
}

static void ConfigMenuClosed() {
    WUPSStorageAPI::SaveStorage();
}

// ---- plugin lifecycle -----------------------------------------------------------------

INITIALIZE_PLUGIN() {
    WUPSConfigAPIOptionsV1 options = {.name = "Larpshop"};
    WUPSConfigAPI_Init(options, ConfigMenuOpened, ConfigMenuClosed);

    WUPSStorageAPI::GetOrStoreDefault(CFG_ENABLED, sEnabled, DEFAULT_ENABLED);
    WUPSStorageAPI::GetOrStoreDefault(CFG_IP, sIp, DEFAULT_IP);
    WUPSStorageAPI::GetOrStoreDefault(CFG_PORT, sPort, DEFAULT_PORT);
    WUPSStorageAPI::SaveStorage();

    if (FunctionPatcher_InitLibrary() == FUNCTION_PATCHER_RESULT_SUCCESS) {
        AddPatches();
    }
}

DEINITIALIZE_PLUGIN() {
    RemovePatches();
    FunctionPatcher_DeInitLibrary();
}
