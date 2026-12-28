// "Losing the cops in 50" takes the 50 seconds it shows.
//
// The engine has two pursuits with a class each: felony_getaway, where the player is the suspect (its tick ends at 0x804D7A), and
// felony_chase, where he is the cop (0x7FF1xx). Both have an escape timer: length, what is left (1 to 0), the share a tick takes, two
// flags. The share is worked out once, when the pursuit starts (0x803AB9, 0x7FED58: 1 / (escape time x 40 ticks)), but the number on the
// HUD is the escape time of the settings the pursuit has now (sent with "escapingStarted", 0x804BD5, 0x7FF433), and the felony level
// changes those (Getaway.SetSettings). A pursuit that started where 20 s are enough was over after 20 s at level 4 too, with 21 on the
// clock (the user's clips, 2026-12-27 and 28; the first fix was in felony_chase alone, the wrong one of the two). So the share is worked
// out again where a countdown starts: where the tick asks whether the timer is still full. It asks at every tick of a countdown, so a
// level that rises while he hides counts too: with a longer time than the one that runs the timer is full again, and the game sends
// "escapingStarted" anew with that time (a takeover from level 0 to 6 was over 20 s after the countdown's start, 2026-12-28). A shorter
// time leaves a running countdown alone.
//
// The red circle round a unit on the minimap is what it sees: twice the settings' radius across, but as it was when the unit joined
// (0x8053FC). New settings (the felony level, hiding, the helicopter) now resize the circles that are there.
#include <stdint.h>
#include <string.h>

#include "patch.h"

namespace {

constexpr float kTicks = 40.0f;  // a second, as the engine has it (0x00DD697C)

struct Timer { float length, left, share; };

bool full(Timer* timer, float seconds)
{
    if (timer->left / timer->length != 1.0f) {
        if (seconds * kTicks * timer->share < 1.01f) return false;
        timer->left = timer->length;
    }
    if (seconds > 0) timer->share = 1.0f / (seconds * kTicks);
    return true;
}

float at(const void* object, int offset) { return *reinterpret_cast<const float*>(static_cast<const uint8_t*>(object) + offset); }

// felony_chase: the call that asks
constexpr uint32_t kChaseCall = 0x007FF3F5;  // -> 0x007FD7F0, ecx = the timer
constexpr uint8_t kChaseBytes[5] = {0xE8, 0xF6, 0xE3, 0xFF, 0xFF};
constexpr int kChaseTimer = 0x4A4, kChaseTime = 0x204;

bool __fastcall hook_chase(Timer* timer) { return full(timer, at(timer, kChaseTime - kChaseTimer)); }

// felony_getaway: it asks inline, esi = the getaway. movss xmm1, [esi+480h] (what is left), then a division by the length and a
// comparison with xmm0 = 1; xmm2 is 0. No other register is live here: the way on is a call or the function's end.
constexpr uint32_t kGetawayLoad = 0x00804B85;
constexpr uint8_t kGetawayBytes[8] = {0xF3, 0x0F, 0x10, 0x8E, 0x80, 0x04, 0x00, 0x00};
constexpr int kGetawayTimer = 0x47C, kGetawayTime = 0x164;
const float kOne = 1.0f;

void __cdecl getaway_tick(uint8_t* getaway) { full(reinterpret_cast<Timer*>(getaway + kGetawayTimer), at(getaway, kGetawayTime)); }

__declspec(naked) void hook_getaway()
{
    __asm {
        push esi
        call getaway_tick
        add esp, 4
        movss xmm0, kOne
        xorps xmm2, xmm2
        movss xmm1, dword ptr [esi + 0x480]
        ret
    }
}

bool patch_getaway()
{
    uint8_t code[8] = {0xE8, 0, 0, 0, 0, 0x90, 0x90, 0x90};
    const int32_t to = static_cast<int32_t>(reinterpret_cast<uintptr_t>(&hook_getaway) - (kGetawayLoad + 5));
    memcpy(code + 1, &to, 4);
    return patch_bytes(kGetawayLoad, code, 8, kGetawayBytes);
}

// Getaway.SetSettings: 0x802910 copies them into the getaway, then calls 0x805120 on it.
constexpr uint32_t kSettingsCall = 0x00802924;
constexpr uint8_t kSettingsBytes[5] = {0xE8, 0xF7, 0x27, 0x00, 0x00};
constexpr int kRadius = 0x150, kUnits = 0x1DC, kUnitCount = 0x40C, kUnitSize = 0x38, kUnitCircle = 0x28, kMostUnits = 10;
constexpr uint32_t kEngine = 0x00FE7228, kMarkers = 0x764, kMarkerTable = 0x2A338, kMarkerBuckets = 401;
constexpr uint32_t kSetMarkerSize = 0x00814510;  // (markers, id, size): writes through null for an id that is gone

struct Marker { Marker* next; void* previous; uint32_t id; };

bool marker_exists(const uint8_t* markers, uint32_t id)
{
    const Marker* m = *reinterpret_cast<Marker* const*>(markers + kMarkerTable + id % kMarkerBuckets * 4);
    while (m && m->id != id) m = m->next;
    return m != nullptr;
}

int resize_circles(const uint8_t* getaway)
{
    const uint8_t* engine = *reinterpret_cast<const uint8_t* const*>(kEngine);
    uint8_t* markers = engine ? *reinterpret_cast<uint8_t* const*>(engine + kMarkers) : nullptr;
    const int units = *reinterpret_cast<const int*>(getaway + kUnitCount);
    const float radius = at(getaway, kRadius);
    if (!markers || units < 0 || units > kMostUnits || !(radius > 0)) return 0;
    int resized = 0;
    for (int i = 0; i < units; ++i) {
        const uint32_t id = *reinterpret_cast<const uint32_t*>(getaway + kUnits + i * kUnitSize + kUnitCircle);
        if (id == 0xFFFFFFFF || !marker_exists(markers, id)) continue;
        reinterpret_cast<void(__thiscall*)(uint8_t*, uint32_t, float)>(kSetMarkerSize)(markers, id, radius * 2);
        ++resized;
    }
    return resized;
}

void __fastcall hook_settings(uint8_t* getaway)
{
    reinterpret_cast<void(__thiscall*)(uint8_t*)>(0x00805120)(getaway);
    resize_circles(getaway);
}

}  // namespace

void mod_escape_init()
{
    const bool circles = patch_call(kSettingsCall, reinterpret_cast<void*>(&hook_settings), kSettingsBytes);
    dsf_log("escape: the circles on the minimap %s", circles ? "follow the units' sight" : "stay as they are");
    const bool suspect = patch_getaway();
    const bool cop = patch_call(kChaseCall, reinterpret_cast<void*>(&hook_chase), kChaseBytes);
    dsf_log("escape: the countdown takes the time it shows: as the suspect %s, as the cop %s", suspect ? "yes" : "NO", cop ? "yes" : "NO");
}

#ifdef DSF_OFFLINE_TEST
namespace {

// The question as the getaway asks it (0x804B85..0x804B9C), through the hook.
bool g_started = false;
__declspec(naked) void getaway_asks(uint8_t*)
{
    __asm {
        push esi
        mov esi, [esp + 8]
        xorps xmm2, xmm2
        movss xmm0, kOne
        call hook_getaway
        divss xmm1, dword ptr [esi + 0x47c]
        ucomiss xmm1, xmm0
        lahf
        test ah, 0x44
        setnp g_started
        pop esi
        ret
    }
}

template <typename Asks>
int run(uint8_t* object, int timer_at, int time_at, Asks asks)
{
    using Tick = void(__thiscall*)(Timer*);
    const Tick tick = reinterpret_cast<Tick>(0x007FFB10);  // the engine's own; the getaway has the same code inline (0x804C04)
    Timer& timer = *reinterpret_cast<Timer*>(object + timer_at);
    float& seconds = *reinterpret_cast<float*>(object + time_at);
    timer = {1, 1, 1 / (20 * kTicks)};  // it started where 20 s are enough
    seconds = 40;
    int errors = 0, ticks = 0;
    if (!asks(&timer)) ++errors;
    for (; timer.left > 0 && ticks < 4000; ++ticks) {
        tick(&timer);
        if (asks(&timer)) ++errors;
    }
    errors += ticks < 1598 || ticks > 1602;  // 40 s of 40 ticks
    // The level rises 14 s into a countdown of 20: 60 s from there. Then one with a shorter time: nothing changes.
    timer.left = 1, seconds = 20;
    int starts = 0;
    for (ticks = 0; timer.left > 0 && ticks < 4000; ++ticks) {
        if (ticks == 14 * 40) seconds = 60;
        if (ticks == 30 * 40) seconds = 25;
        starts += asks(&timer);
        tick(&timer);
    }
    return errors + (starts != 2) + (ticks < 74 * 40 - 3 || ticks > 74 * 40 + 3);
}

}  // namespace

int mod_escape_selftest()
{
    alignas(16) static uint8_t object[0x500];
    using Full = bool(__thiscall*)(Timer*);  // through the patched calls' targets, as the engine reaches them
    const auto target = [](uint32_t call) { return call + 5 + *reinterpret_cast<const int32_t*>(call + 1); };
    int errors = *reinterpret_cast<const uint8_t*>(kChaseCall) != 0xE8 || bytes_equal(kChaseCall, kChaseBytes, 5);
    errors += *reinterpret_cast<const uint8_t*>(kGetawayLoad) != 0xE8 || target(kGetawayLoad) != reinterpret_cast<uintptr_t>(&hook_getaway);
    const auto chase = reinterpret_cast<Full>(target(kChaseCall));
    errors += run(object, kChaseTimer, kChaseTime, [&](Timer* t) { return chase(t); });
    memset(object, 0, sizeof object);
    errors += run(object, kGetawayTimer, kGetawayTime, [&](Timer*) { getaway_asks(object); return g_started; });

    // Two units with a circle (their ids share a bucket), one whose circle is gone and one that never had one.
    errors += *reinterpret_cast<const uint8_t*>(kSettingsCall) != 0xE8 || target(kSettingsCall) != reinterpret_cast<uintptr_t>(&hook_settings);
    static uint8_t engine[0x800], markers[kMarkerTable + kMarkerBuckets * 4];
    alignas(8) static uint8_t nodes[2][0x1C0];
    uint8_t*& live = *reinterpret_cast<uint8_t**>(kEngine);
    uint8_t* const saved = live;
    live = engine;
    *reinterpret_cast<uint8_t**>(engine + kMarkers) = markers;
    const uint32_t ids[4] = {7, 7 + kMarkerBuckets, 9, 0xFFFFFFFF};
    for (int i = 0; i < 2; ++i) *reinterpret_cast<Marker*>(nodes[i]) = {i ? nullptr : reinterpret_cast<Marker*>(nodes[1]), nullptr, ids[i]};
    *reinterpret_cast<uint8_t**>(markers + kMarkerTable + 7 * 4) = nodes[0];
    memset(object, 0, sizeof object);
    *reinterpret_cast<int*>(object + kUnitCount) = 4;
    for (int i = 0; i < 4; ++i) *reinterpret_cast<uint32_t*>(object + kUnits + i * kUnitSize + kUnitCircle) = ids[i];
    const float radii[2] = {100.0f, 130.0f};
    for (const float radius : radii) {
        *reinterpret_cast<float*>(object + kRadius) = radius;
        errors += resize_circles(object) != 2;
        for (const auto& node : nodes) errors += at(node, 0x130) != radius * 2 || at(node, 0x134) != radius * 2;
    }
    live = saved;
    return errors;
}
#endif
