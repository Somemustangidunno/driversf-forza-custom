// A car that has an AI driver is not given a second one: the engine says no instead of stopping.
//
// 0x40E3F0 (ecx = the list of AI drivers, at most 20; arguments: car, traits, kind) gives a car a driver for the Orphanage, which takes the
// spawned and dropped cars nobody owns. It answers false when the list is full, and its two callers (0x481E76, 0x486ACF) go on without
// one. For a car that has a driver already it runs into an int3 left by the developers (0x40E434) and the game is gone: the mod menu's
// staged chase, twice on 2026-12-28 (a script had given the car its driver). Such a car now takes the way out of a full list.
#include <stdint.h>

#include "patch.h"

namespace {

constexpr uint32_t kHasDriver = 0x0040E42F;  // cmp dword ptr [eax], 0; je +1; int3
constexpr uint8_t kHasDriverBytes[6] = {0x83, 0x38, 0x00, 0x74, 0x01, 0xCC};
constexpr int kOwner = 0x5B8;  // in the car (0x689A03)
int g_refused = 0;

void __cdecl refused(const uint8_t* car, uint32_t caller)
{
    if (++g_refused > 20) return;
    dsf_log("ai drivers: car %p (owner %d) has a driver, no second one (asked from %08X)%s", car,
            car && patch_readable(car + kOwner, 4) ? *reinterpret_cast<const int*>(car + kOwner) : -1, caller,
            g_refused == 20 ? "; not logged any more" : "");
}

__declspec(naked) void has_driver()
{
    __asm {
        cmp dword ptr [eax], 0
        jne refuse
        push 0x0040E435
        ret
    refuse:
        mov eax, [esp + 0x10]  // who asked
        mov ecx, [esp + 0x14]  // for which car
        push eax
        push ecx
        call refused
        add esp, 8
        push 0x0040E4D3        // the way out of a full list: al = bl = 0
        ret
    }
}

}  // namespace

void mod_ai_drivers_init()
{
    const bool on = patch_jmp(kHasDriver, reinterpret_cast<void*>(&has_driver), 6, kHasDriverBytes);
    dsf_log("ai drivers: a car with a driver %s", on ? "gets no second one" : "is the game's own business");
}

#ifdef DSF_OFFLINE_TEST
int mod_ai_drivers_selftest()
{
    // the list with one driver, whose car (+0xF98) is `car`: the engine's own function is asked for a second one
    alignas(16) static uint8_t list[0x76000], driver[0x1000], car[0x1000];
    struct Node { Node* a; Node* next; uint8_t* driver; };
    static Node node;
    auto* head = reinterpret_cast<Node*>(list + 0x424);
    node = {head, head, driver};
    head->next = &node;
    *reinterpret_cast<uint8_t**>(driver + 0xF98) = car;
    *reinterpret_cast<int*>(list + 0x330) = 1;
    using Add = bool(__thiscall*)(void*, void*, void*, int);
    const auto add = reinterpret_cast<Add>(0x0040E3F0);
    int errors = bytes_equal(kHasDriver, kHasDriverBytes, 6);
    const int before = g_refused;
    alignas(16) static uint8_t game[0x1000];  // the engine's global, with nothing in it (0x40DF84 reads +0x754)
    void*& global = *reinterpret_cast<void**>(0x00FE7228);
    void* const was = global;
    global = game;
    if (add(list, car, nullptr, 1)) ++errors;  // (an int3 would end the test here)
    global = was;
    return errors + (g_refused != before + 1) + (*reinterpret_cast<int*>(list + 0x330) != 1);
}
#endif
