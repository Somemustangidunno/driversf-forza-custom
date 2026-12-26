// dsf_panelstate: reads which body panels and wheels of a car are gone, for Lua (Driver SF 1.04, Driver.exe base 0x400000).
//
// The game's Lua has no getter for the state of a car's panels (research/panel-state.md). The engine keeps it in an object of three
// 64-bit masks, one bit per panel: mask 0 is set while the panel is there (cleared when it is removed), mask 1 is set in mode 2, mask 2 in
// mode 3 (open / hanging); the reader 0x8E5FC0 turns them into 4 = gone, 2, 3, 0 = intact.
//
// Three Lua functions of GameVehicleResource that no script uses are taken over (their entries in the function table, which the game reads
// when it starts its Lua), and renamed:
//   setNoVisDamageOnRear -> getPanelState(gameVehicle)     the masks of [vehicle+0x558] (the state Lua's own commands change)
//   setCanCaptureCars    -> getPanelStateSim(gameVehicle)  the masks of the vehicle simulation object, [[[vehicle+0x53C]+8]+0x1300]
//   setBurntOut          -> getWheelState(gameVehicle)     the vehicle's state and the wheels' detached flags
// getPanelState / getPanelStateSim return, in this order: 1 (or a single 0: no such object), then for each of the three masks four numbers,
// the mask in 16-bit chunks, lowest first (a Lua number here is a 32-bit float: 16 bits are exact). getWheelState returns the vehicle's
// LOD state ([vehicle+0x544], 3 = fully simulated), the four detached flags of the vehicle ([vehicle+0x5DD+i]) and the four of the simulation
// object ([sim+0x1324+i]), or a single 0.
// Every pointer is checked before it is read; the stock bytes of each entry are checked before it is changed (another exe is left alone).
typedef unsigned char U8; typedef unsigned short U16; typedef unsigned int U32; typedef void* H;
extern "C" {
__declspec(dllimport) int __stdcall VirtualProtect(void*, U32, U32, U32*);
__declspec(dllimport) int __stdcall IsBadReadPtr(const void*, U32);
__declspec(dllimport) H __stdcall CreateFileA(const char*, U32, U32, void*, U32, U32, H);
__declspec(dllimport) int __stdcall WriteFile(H, const void*, U32, U32*, void*);
__declspec(dllimport) int __stdcall CloseHandle(H);
__declspec(dllimport) U32 __stdcall GetModuleFileNameA(H, char*, U32);
}

typedef void** (__cdecl* CheckUD)(void* L, int idx, void* typeDesc);  // 0x5F6870: the userdata at idx, whose type is typeDesc
typedef void (__cdecl* PushNum)(void* L, float v);                    // 0x5E9620: lua_pushnumber
static const CheckUD checkud = (CheckUD)0x5F6870;
static const PushNum pushnum = (PushNum)0x5E9620;
static void* const GAME_VEHICLE = (void*)0xDFD7D4;                    // the type of a gameVehicle userdata

extern "C" int _fltused = 0;  // floating point without the CRT

static bool ok(const void* p, U32 n) { return p && !IsBadReadPtr(p, n); }

static U8* vehicle(void* L) {
    void** holder = checkud(L, 1, GAME_VEHICLE);
    if (!ok(holder, 4)) return 0;
    U8* v = (U8*)*holder;
    return ok(v, 0x600) ? v : 0;
}
static U8* sim_of(const U8* v) {
    U8* handle = *(U8**)(v + 0x53C);
    if (!ok(handle, 12)) return 0;
    U8* sim = *(U8**)(handle + 8);
    return ok(sim, 0x1330) ? sim : 0;
}
static int push_masks(void* L, const U8* obj) {
    if (!ok(obj, 0x18)) { pushnum(L, 0); return 1; }
    pushnum(L, 1);
    for (int m = 0; m < 3; m++)
        for (int c = 0; c < 4; c++) pushnum(L, (float)*(const U16*)(obj + 8 * m + 2 * c));
    return 13;
}

extern "C" int __cdecl h_panel_state(void* L) {
    U8* v = vehicle(L);
    if (!v) { pushnum(L, 0); return 1; }
    return push_masks(L, *(U8**)(v + 0x558));
}
extern "C" int __cdecl h_panel_state_sim(void* L) {
    U8* v = vehicle(L);
    U8* sim = v ? sim_of(v) : 0;
    if (!sim) { pushnum(L, 0); return 1; }
    return push_masks(L, *(U8**)(sim + 0x1300));
}
extern "C" int __cdecl h_wheel_state(void* L) {
    U8* v = vehicle(L);
    if (!v) { pushnum(L, 0); return 1; }
    U8* sim = sim_of(v);
    pushnum(L, (float)*(U32*)(v + 0x544));
    for (int i = 0; i < 4; i++) pushnum(L, (float)v[0x5DD + i]);
    for (int i = 0; i < 4; i++) pushnum(L, sim ? (float)sim[0x1324 + i] : 0.0f);
    return 9;
}

// getPanelRecord(gameVehicle): one panel record of the vehicle's simulation object per call, the next one each time (the count of the panels is
// [sim+0xAE0], their indices [sim+0xAD4], the records 80 bytes each from [sim+0xAAC]; the Lua panel ID is the word at +0x0A, the bit of the masks the
// word at +0x2A). Returns the number of the record, the count, then the first 18 dwords of the record as the 32-bit floats of their bits (a whole number
// is a tiny denormal: bits = value / 1.4012985e-45; a position is itself). To find out what a panel is (a position tells front, rear, side).
static U32 record_cursor;
extern "C" int __cdecl h_panel_record(void* L) {
    U8* v = vehicle(L);
    U8* sim = v ? sim_of(v) : 0;
    if (!sim) { pushnum(L, -1); return 1; }
    U32 count = *(U32*)(sim + 0xAE0);
    U32* list = *(U32**)(sim + 0xAD4);
    U8* table = *(U8**)(sim + 0xAAC);
    if (!count || count > 200 || !ok(list, count * 4) || !ok(table, 80)) { pushnum(L, -1); return 1; }
    if (record_cursor >= count) record_cursor = 0;
    U32 k = record_cursor++;
    U8* rec = table + list[k] * 80;
    if (!ok(rec, 80)) { pushnum(L, -1); return 1; }
    pushnum(L, (float)k);
    pushnum(L, (float)count);
    for (int i = 0; i < 18; i++) pushnum(L, ((float*)rec)[i]);
    return 20;
}

static char logbuf[160];
static void log(const char* s, U32 a) {
    int n = 0; for (; s[n] && n < 120; n++) logbuf[n] = s[n];
    const char* hx = "0123456789abcdef"; logbuf[n++] = ' ';
    for (int i = 7; i >= 0; i--) logbuf[n++] = hx[(a >> (i * 4)) & 15];
    logbuf[n++] = '\r'; logbuf[n++] = '\n';
    static char path[300]; U32 L = GetModuleFileNameA(0, path, 260); while (L && path[L - 1] != 92 && path[L - 1] != 47) L--;
    const char* tail = "plugins/dsf_panelstate.log"; for (int i = 0; ; i++) { path[L + i] = tail[i]; if (!tail[i]) break; }
    H f = CreateFileA(path, 4, 1, 0, 4, 0x80, 0);  // APPEND_DATA, share read, OPEN_ALWAYS
    if (f != (H)-1) { U32 w; WriteFile(f, logbuf, n, &w, 0); CloseHandle(f); }
}
static bool same_str(const char* at, const char* want) { for (int i = 0; ; i++) { if (at[i] != want[i]) return false; if (!want[i]) return true; } }

struct Entry { U32 name, fn, spec, doc; };  // one entry of GameVehicleResource's function table (16 bytes)
static bool take_over(U32 at, const char* oldName, U32 oldFn, const char* newName, const char* newDoc, U32 newFn) {
    Entry* e = (Entry*)at;
    if (!ok(e, 16) || !ok((void*)e->name, 24) || !same_str((const char*)e->name, oldName) || e->fn != oldFn) { log("not the stock entry:", at); return false; }
    U32 old; VirtualProtect(e, 16, 4, &old);  // PAGE_READWRITE
    e->name = (U32)newName; e->fn = newFn; e->doc = (U32)newDoc;
    VirtualProtect(e, 16, old, &old);
    log("took over:", at);
    return true;
}

extern "C" int __stdcall DllMain(H, U32 reason, void*) {
    if (reason != 1) return 1;
    int n = 0;
    n += take_over(0xDFDD58, "setNoVisDamageOnRear", 0x652F80, "getPanelState",
                   "Returns 1 and the state masks of the vehicle's panels (3 masks, 4 x 16 bits each, lowest first), or 0", (U32)h_panel_state);
    n += take_over(0xDFDD68, "setCanCaptureCars", 0x652FE0, "getPanelStateSim",
                   "Returns 1 and the state masks of the panels of the vehicle's simulation object (as getPanelState), or 0", (U32)h_panel_state_sim);
    n += take_over(0xDFDDA8, "setBurntOut", 0x653260, "getWheelState",
                   "Returns the vehicle's LOD state and its detached-wheel flags (4 of the vehicle, 4 of its simulation object), or 0", (U32)h_wheel_state);
    n += take_over(0xDFDD98, "getGunTarget", 0x653200, "getPanelRecord",
                   "Returns the number and count of the next panel record of the vehicle's simulation object and its first 18 dwords, as floats of their bits", (U32)h_panel_record);
    log("functions installed:", (U32)n);
    return 1;
}
