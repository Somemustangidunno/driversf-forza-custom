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

bool g_on = false;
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

int share()
{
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
    return errors;
}
#endif
