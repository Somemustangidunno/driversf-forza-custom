// Thinner traffic at higher felony levels: the pursuing units crash into traffic more than into anything else.
//
// Ambient cars live in slots along each lane, and every slot has a seed of its own (0x774570: lane track x slot), so that the same
// car comes back at the same place. Five places fill a slot as it comes into range (0x77FBEB, 0x780020, 0x7801D3, 0x780521,
// 0x78198C): 0x77ADA0 makes the car of the seed, 0x77AA50 puts it on a carrier in its lane. A carrier can be refused (500 at most:
// it returns null) and all five go on without one. So a share of the slots is left empty: no car is made for them, and no carrier.
// The cars that are there stay and drive on; fewer come after them. Nothing disappears or appears before the player's eyes.
//
// The share comes from the Felony Rework (FelonyRework_trafficByLevel) through ProfileSettings.GetVehicleUnlocked(8000000 + 0x5100 +
// percent) (mod_garage's magic query), again and again while a pursuit runs. Without word from it the traffic is the game's own.
//
// A traffic jam (percent 200, again and again while it lasts) is the other way round: more cars, slower. A road that comes into range
// (0x770860) gets a copy of its lanes' patterns on the stack (0x77BD90: five of 0x660 bytes from +8), and each lane is a loop of the
// pattern's places (0x77CF80), driven round at the pattern's speed. So the places are moved together and the speed is cut in that copy:
// only roads that come into range during the jam have it, out of sight, and they keep it until they are out of range again.
#define WIN32_LEAN_AND_MEAN
#include <windows.h>

#include <stdint.h>

#include "patch.h"
#include "shared.h"

namespace {

constexpr uint32_t kMakeCar = 0x0077ADA0, kMakeCarrier = 0x0077AA50;
constexpr uint32_t kCarCalls[5] = {0x0077FBEB, 0x00780020, 0x007801D3, 0x00780521, 0x0078198C};
constexpr uint32_t kCarrierCalls[5] = {0x0077FC26, 0x0078005B, 0x0078020E, 0x00780575, 0x007819CA};
constexpr DWORD kStaleMs = 10000;

constexpr uint32_t kFillPatterns = 0x0077BD90, kBuildLane = 0x0077CF80, kFillCall = 0x00770894, kLaneCall = 0x00773E30;
constexpr int kPatternSize = 0x660, kPatterns = 5;
constexpr uint32_t kJam = 200;                 // the "percent" that says so
constexpr float kJamSpeed = 0.3f;              // of the lane's own
constexpr float kJamGap = 11.0f, kJamGapMore = 7.0f, kLongGap = 7.0f;  // m from car to car: 11 to 18, 7 more for the long kinds
constexpr uint32_t kLaneCarriers = 100;        // 0x77D00B: a lane has no more places
constexpr int kCarLimit = 260;                 // no new jammed road from here on: the game has room for 500 cars and is known good with 300
constexpr int kCarrierLimit = 10500;           // of 12000 places in the pool, which nothing checks (research/draw-distance.md)
constexpr uint32_t kCarriersAt = 0x503648, kCarsAt = 0x56CDDC;  // in the traffic manager; each has its count at +8

bool g_on = false, g_jam_on = false;
volatile DWORD g_jam_heard = 0;
bool g_jam_said = false, g_jam_road = false;
int g_jam_roads = 0;
volatile LONG g_percent = 100;
volatile DWORD g_heard = 0;

uint32_t mixed(uint32_t seed)  // the seeds are products: their low digits are far from even
{
    seed = (seed ^ (seed >> 16)) * 0x45D9F3B;
    seed = (seed ^ (seed >> 16)) * 0x45D9F3B;
    return seed ^ (seed >> 16);
}

// A slot that is empty at one share is empty at every smaller one.
bool stays_empty(uint32_t seed, int percent) { return mixed(seed) % 1000 >= static_cast<uint32_t>(percent) * 10; }

bool jam()
{
    if (!g_jam_said) return false;
    if (GetTickCount() - g_jam_heard < kStaleMs) return true;
    g_jam_said = false;
    dsf_log("density: the traffic jam is over, %d roads had it", g_jam_roads);
    return false;
}

int share()
{
    if (jam()) return 100;
    const LONG percent = g_percent;
    return percent < 100 && GetTickCount() - g_heard < kStaleMs ? static_cast<int>(percent) : 100;
}

using MakeCar = void**(__thiscall*)(void*, void**, uint32_t, uint32_t, uint32_t);

void** __fastcall hook_car(void* traffic, void*, void** car, uint32_t seed, uint32_t range, uint32_t flag)
{
    const int percent = share();
    if (percent < 100 && stays_empty(seed, percent)) {
        *car = nullptr;
        return car;
    }
    return reinterpret_cast<MakeCar>(kMakeCar)(traffic, car, seed, range, flag);
}

float& real(uint8_t* at, int offset) { return *reinterpret_cast<float*>(at + offset); }

// The places of a lane's pattern moved together. The pattern: count of places at +8, their ring from +0x650 (next at +4, place in m at
// +8, kind at +0xC; the ring's own node at +0x64C), length +0x654, speed +0x658, 0 at +0x65C for a lane without traffic. The loop must
// stay longer than the lane, which the game insists on with a breakpoint (0x77D03A): with 100 places at most the gaps grow for that.
bool move_together(uint8_t* pattern, float lane)
{
    const uint32_t count = *reinterpret_cast<uint32_t*>(pattern + 8);
    const float length = real(pattern, 0x654);
    if (count == 0 || count > kLaneCarriers || !(length > 0.0f) || !(real(pattern, 0x65C) > 0.0f) || !(lane > 0.0f)) return false;
    uint8_t* const end = pattern + 0x64C;
    float place[kLaneCarriers], at = 0.0f, last = -1.0f;
    uint32_t n = 0;
    for (uint8_t* node = *reinterpret_cast<uint8_t**>(pattern + 0x650); node != end; node = *reinterpret_cast<uint8_t**>(node + 4)) {
        if (n == count || real(node, 8) < last) return false;  // not the ring this knows
        last = real(node, 8);
        const float gap = kJamGap + kJamGapMore * (mixed(n * 7919 + count) % 1000) / 1000.0f + (*reinterpret_cast<int*>(node + 0xC) ? kLongGap : 0.0f);
        place[n++] = at + gap / 2;
        at += gap;
    }
    if (n != count) return false;
    const float loop = at * (kLaneCarriers / count), needed = lane * 1.05f + 20.0f;
    const float wider = loop < needed ? needed / loop : 1.0f;
    if (at * wider >= length) return false;  // as dense already
    n = 0;
    for (uint8_t* node = *reinterpret_cast<uint8_t**>(pattern + 0x650); node != end; node = *reinterpret_cast<uint8_t**>(node + 4)) real(node, 8) = place[n++] * wider;
    real(pattern, 0x654) = at * wider;
    return true;
}

int __cdecl fill_patterns(uint8_t* patterns, uint8_t* manager, uint32_t road, uint32_t direction)
{
    const int filled = reinterpret_cast<bool(__thiscall*)(void*, uint32_t, uint32_t)>(kFillPatterns)(patterns, road, direction);
    g_jam_road = filled && jam() && *reinterpret_cast<int*>(manager + kCarsAt + 8) < kCarLimit &&
                 *reinterpret_cast<int*>(manager + kCarriersAt + 8) < kCarrierLimit;
    if (g_jam_road) {
        ++g_jam_roads;
        for (int i = 0; i < kPatterns; ++i) real(patterns + 8 + i * kPatternSize, 0x658) *= kJamSpeed;
    }
    return filled;
}

__declspec(naked) void hook_fill()  // (road, direction), this = the patterns, esi = the traffic manager (0x77087B)
{
    __asm {
        push dword ptr [esp + 8]
        push dword ptr [esp + 8]
        push esi
        push ecx
        call fill_patterns
        add esp, 16
        ret 8
    }
}

void __fastcall hook_lane(uint8_t* lane, void*, uint8_t* pattern, void* pool)
{
    if (g_jam_road) move_together(pattern, real(lane, 0x748));
    reinterpret_cast<void(__thiscall*)(void*, uint8_t*, void*)>(kBuildLane)(lane, pattern, pool);
}

const uint32_t g_make_carrier = kMakeCarrier;

__declspec(naked) void hook_carrier()  // (seed, car, ten more): no car, no carrier
{
    __asm {
        cmp dword ptr [esp + 8], 0
        je none
        jmp dword ptr [g_make_carrier]
    none:
        xor eax, eax
        ret 0x30
    }
}

void call_bytes(uint32_t from, uint32_t to, uint8_t (&code)[5])
{
    const uint32_t rel = to - (from + 5);
    code[0] = 0xE8;
    for (int i = 0; i < 4; ++i) code[i + 1] = static_cast<uint8_t>(rel >> (8 * i));
}

}  // namespace

int density_signal(uint32_t percent)
{
    if (percent == kJam && g_jam_on) {
        g_jam_heard = GetTickCount();
        if (!g_jam_said) dsf_log("density: a traffic jam");
        if (!g_jam_said) g_jam_roads = 0;
        g_jam_said = true;
        return 1;
    }
    if (!g_on || percent > 100) return 0;
    g_heard = GetTickCount();
    const LONG before = InterlockedExchange(&g_percent, static_cast<LONG>(percent));
    if (before != static_cast<LONG>(percent)) dsf_log("density: %u%% of the traffic", percent);
    return 1;
}

void mod_density_init()
{
    // The carriers first: a car call that is patched alone would hand an empty car on.
    bool ok = true;
    uint8_t expect[5];
    for (int i = 0; i < 5 && ok; ++i) {
        call_bytes(kCarrierCalls[i], kMakeCarrier, expect);
        ok = patch_call(kCarrierCalls[i], reinterpret_cast<void*>(&hook_carrier), expect);
    }
    for (int i = 0; i < 5 && ok; ++i) {
        call_bytes(kCarCalls[i], kMakeCar, expect);
        ok = patch_call(kCarCalls[i], reinterpret_cast<void*>(&hook_car), expect);
    }
    g_on = ok;
    // The jam apart from it: the lanes first, which do nothing by themselves.
    call_bytes(kLaneCall, kBuildLane, expect);
    g_jam_on = ok && patch_call(kLaneCall, reinterpret_cast<void*>(&hook_lane), expect);
    call_bytes(kFillCall, kFillPatterns, expect);
    g_jam_on = g_jam_on && patch_call(kFillCall, reinterpret_cast<void*>(&hook_fill), expect);
    if (!g_jam_on) dsf_log("density: no traffic jams, the code is not the one known");
    dsf_log("density: %s", ok ? "the traffic follows the felony level" : "NOT active, the traffic is the game's own");
}

#ifdef DSF_OFFLINE_TEST
int mod_density_selftest()
{
    int errors = !g_on;
    const auto target = [](uint32_t call) { return call + 5 + *reinterpret_cast<const uint32_t*>(call + 1); };
    for (int i = 0; i < 5; ++i) {
        errors += target(kCarCalls[i]) != reinterpret_cast<uintptr_t>(&hook_car);
        errors += target(kCarrierCalls[i]) != reinterpret_cast<uintptr_t>(&hook_carrier);
    }
    // The share of empty slots, over seeds as the engine makes them; empty at one share is empty at every smaller one.
    const int shares[6] = {90, 80, 65, 50, 35, 25};
    int empty[6] = {}, slots = 0;
    for (uint32_t lane = 0; lane < 400; ++lane)
        for (uint32_t slot = 0; slot < 40; ++slot, ++slots) {
            const uint32_t seed = (lane + 1) * (slot + 1) * 0x3067;
            bool before = false;
            for (int i = 0; i < 6; ++i) {
                const bool now = stays_empty(seed, shares[i]);
                errors += before && !now;
                empty[i] += now;
                before = now;
            }
        }
    for (int i = 0; i < 6; ++i) {
        const int off = empty[i] * 100 / slots - (100 - shares[i]);
        errors += off < -3 || off > 3;
    }
    // An empty slot: no car, and the carrier call comes back with nothing and its stack in order.
    void* car = &errors;
    errors += density_signal(0) != 1 || hook_car(nullptr, nullptr, &car, 12345, 0, 0) != &car || car != nullptr;
    using Carrier = void*(__thiscall*)(void*, uint32_t, void*, int, int, int, int, int, int, int, int, int, int);
    const Carrier carrier = reinterpret_cast<Carrier>(&hook_carrier);
    volatile int guard = 0x1234;
    for (int i = 0; i < 1000; ++i) errors += carrier(nullptr, 1, nullptr, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1) != nullptr;
    errors += guard != 0x1234;
    // No word from the script: the game's own traffic.
    errors += share() != 0;
    g_heard = GetTickCount() - kStaleMs - 1;
    errors += share() != 100 || density_signal(101) != 0;
    density_signal(100);
    // A jam: over every lane length and number of places the loop stays longer than the lane, in order, and denser than it was.
    errors += !g_jam_on || target(kLaneCall) != reinterpret_cast<uintptr_t>(&hook_lane) || target(kFillCall) != reinterpret_cast<uintptr_t>(&hook_fill);
    alignas(8) static uint8_t pattern[kPatternSize], nodes[kLaneCarriers][16];
    int denser = 0;
    for (uint32_t count = 1; count <= 40; ++count)
        for (float lane = 5.0f; lane < 3000.0f; lane += 45.0f) {
            *reinterpret_cast<uint32_t*>(pattern + 8) = count;
            real(pattern, 0x654) = 70.0f * count;
            real(pattern, 0x65C) = 1.0f;
            for (uint32_t i = 0; i < count; ++i) {
                *reinterpret_cast<uint8_t**>(nodes[i] + 4) = i + 1 < count ? nodes[i + 1] : pattern + 0x64C;
                real(nodes[i], 8) = 70.0f * i + 9.0f;
                *reinterpret_cast<int*>(nodes[i] + 0xC) = i % 5 == 4;
            }
            *reinterpret_cast<uint8_t**>(pattern + 0x650) = nodes[0];
            const bool moved = move_together(pattern, lane);
            denser += moved;
            const float length = real(pattern, 0x654);
            errors += moved && (length >= 70.0f * count || length * (kLaneCarriers / count) <= lane);
            float before = 0.0f;
            for (uint32_t i = 0; moved && i < count; ++i) {
                errors += real(nodes[i], 8) < before + (i ? kJamGap - 0.01f : 0.0f) || real(nodes[i], 8) > length;
                before = real(nodes[i], 8);
            }
        }
    errors += denser < 2000;
    real(pattern, 0x65C) = 0.0f;
    errors += move_together(pattern, 100.0f);
    errors += jam() || density_signal(kJam) != 1 || !jam() || share() != 100;
    g_jam_heard = GetTickCount() - kStaleMs - 1;
    errors += jam() || g_jam_said;
    return errors;
}
#endif
