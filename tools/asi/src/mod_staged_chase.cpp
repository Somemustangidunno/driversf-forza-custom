// The mod menu's "Chase: Copy of Current Car", staged by the game's own traffic events.
//
// The game now and then stages a police chase of another driver (event type 4, built by 0x7EE73D): one suspect and three police cars, which it
// spawns, drives, owns and clears away, and which the player joins by shifting into one. Cars of a script's own in the same roles brought the
// engine down (int3 0x40E434, then reads of a freed car at 0x8E4BD0, 2026-12-28). So the event is the game's, and only its questions are
// answered here, once per request:
//   0x7F1F60 looks at a place near the player: a dice throw (0x7F1F6E) against the probability, the event's type (0x7F1F93), has that type
//            waited long enough (0x7F1FB6)
//   0x7F18C0 begins the chase: the suspect's model (0x7F1A53, -1: none), the police cars' (0x7F1ACF)
// The byte 0x14398A0 is 1 while such a chase is out (0x7F1B88 sets it, 0x7F0760 clears it); there is one at a time.
//
// The Felony Rework (FelonyRework_stageChase) asks through ProfileSettings.GetVehicleUnlocked(8000000 + signal) (mod_garage's magic query):
// 0x6000 + the suspect's model, then 0x7000 + the police car's (true: asked for), 0x8000 still waiting?, 0x8001 is it out?, 0x8002 never mind.
#include <stdint.h>

#include "patch.h"
#include "shared.h"

namespace {

constexpr int kChase = 4;  // the event's type
constexpr uint32_t kDice = 0x007F1F6E, kType = 0x007F1F93, kWaited = 0x007F1FB6, kSuspect = 0x007F1A53, kPolice = 0x007F1ACF;
constexpr uint8_t kDiceBytes[5] = {0xE8, 0xAD, 0x43, 0x07, 0x00}, kTypeBytes[5] = {0xE8, 0x08, 0xFE, 0xFF, 0xFF},
                  kWaitedBytes[5] = {0xE8, 0x15, 0xB1, 0xFF, 0xFF}, kSuspectBytes[5] = {0xE8, 0xA8, 0xFB, 0xFF, 0xFF},
                  kPoliceBytes[5] = {0xE8, 0x6C, 0xEE, 0xFF, 0xFF};
volatile uint8_t& g_out = *reinterpret_cast<volatile uint8_t*>(0x014398A0);

bool g_on = false, g_wanted = false, g_begun = false;
int g_suspect = -1, g_police = -1;

bool asked() { return g_wanted && !g_out; }

float __fastcall dice(void* random)
{
    const float thrown = reinterpret_cast<float(__thiscall*)(void*)>(0x00866320)(random);
    return asked() ? -1.0f : thrown;
}

int __fastcall event_type(void* spawner)
{
    const int type = reinterpret_cast<int(__thiscall*)(void*)>(0x007F1DA0)(spawner);
    return asked() ? kChase : type;
}

int __fastcall waited(void* events, void*, int type)
{
    if (asked() && type == kChase) return 1;
    return reinterpret_cast<int(__thiscall*)(void*, int)>(0x007ED0D0)(events, type) & 0xFF;
}

int __fastcall suspect_model(void* event)
{
    if (!asked()) return reinterpret_cast<int(__thiscall*)(void*)>(0x007F1600)(event);
    g_begun = false;
    return g_suspect;
}

int __fastcall police_model(void* event)
{
    if (!asked()) return reinterpret_cast<int(__thiscall*)(void*)>(0x007F0940)(event);
    g_begun = true;  // the suspect stands; the chase is out once the police cars do too
    return g_police;
}

}  // namespace

int staged_chase_signal(uint32_t signal)
{
    if (!g_on) return 0;
    if (signal < 0x1000) {
        g_wanted = false;
        g_suspect = static_cast<int>(signal);
        return 1;
    }
    if (signal < 0x2000) {
        if (g_out || g_suspect < 0) return 0;
        g_police = static_cast<int>(signal - 0x1000);
        g_begun = false;
        g_wanted = true;
        return 1;
    }
    if (signal == 0x2000) return asked();
    if (signal == 0x2001) {
        if (!g_wanted || !g_begun || !g_out) return 0;
        g_wanted = false;
        dsf_log("staged chase: out, suspect %d, police %d", g_suspect, g_police);
        return 1;
    }
    if (signal == 0x2002) g_wanted = false;
    return signal == 0x2002;
}

void mod_staged_chase_init()
{
    struct Site { uint32_t va; void* hook; const uint8_t* bytes; } sites[] = {
        {kDice, reinterpret_cast<void*>(&dice), kDiceBytes},          {kType, reinterpret_cast<void*>(&event_type), kTypeBytes},
        {kWaited, reinterpret_cast<void*>(&waited), kWaitedBytes},    {kSuspect, reinterpret_cast<void*>(&suspect_model), kSuspectBytes},
        {kPolice, reinterpret_cast<void*>(&police_model), kPoliceBytes},
    };
    bool ours = true;
    for (const Site& s : sites) ours = ours && bytes_equal(s.va, s.bytes, 5);
    for (const Site& s : sites) ours = ours && patch_call(s.va, s.hook, s.bytes);
    g_on = ours;
    dsf_log("staged chase: %s", g_on ? "the game's own event, on request" : "off, the event's code is not the one known");
}

#ifdef DSF_OFFLINE_TEST
int mod_staged_chase_selftest()
{
    int errors = !g_on;
    alignas(16) static uint8_t events[0x700];  // the manager: type t has waited [+0x524 + 8t] of [+0x520 + 8t] seconds
    for (int t = 0; t < 8; ++t) *reinterpret_cast<float*>(events + 0x520 + 8 * t) = 60.0f;
    const auto target = [](uint32_t va) { return va + 5 + *reinterpret_cast<const int32_t*>(va + 1); };  // as the engine reaches it
    const auto wait = reinterpret_cast<bool(__thiscall*)(void*, int)>(target(kWaited));
    const auto suspect = reinterpret_cast<int(__thiscall*)(void*)>(target(kSuspect));
    const auto police = reinterpret_cast<int(__thiscall*)(void*)>(target(kPolice));
    g_out = 0;
    errors += wait(events, kChase);  // nobody asked: the engine's own answer
    errors += staged_chase_signal(0x2000) != 0;
    errors += staged_chase_signal(28) != 1 || staged_chase_signal(0x1000 + 614) != 1 || staged_chase_signal(0x2000) != 1;
    errors += !wait(events, kChase) || wait(events, 2);
    errors += suspect(events) != 28 || staged_chase_signal(0x2001) != 0 || police(events) != 614 || staged_chase_signal(0x2001) != 0;
    g_out = 1;  // 0x7F1B88
    errors += wait(events, kChase) || staged_chase_signal(0x2001) != 1 || staged_chase_signal(0x2001) != 0;
    errors += staged_chase_signal(28) != 1 || staged_chase_signal(0x1000 + 614) != 0;  // one is out: not another
    g_out = 0;
    errors += staged_chase_signal(0x1000 + 614) != 1 || staged_chase_signal(0x2002) != 1 || staged_chase_signal(0x2000) != 0;
    return errors;
}
#endif
