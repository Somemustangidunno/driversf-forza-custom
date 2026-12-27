// "Losing the cops in 50" takes the 50 seconds it shows.
//
// A getaway G (its tick is 0x7FF1xx) has its escape timer at G + 0x4A4: length, what is left (1 to 0), the share a tick takes, two
// flags. The share is worked out once, when the pursuit starts (0x7FED58: 1 / (escape time x 40 ticks)), but the number on the HUD
// is the escape time of the settings the pursuit has now (G + 0x204, sent with "escapingStarted", 0x7FF433), and the felony level
// changes those (Getaway.SetSettings, 0x7FD810). A pursuit that started where 20 s are enough was over after 20 s at level 5 too,
// with 31 on the clock (the user's clip, 2026-12-27). So the share is worked out again where a countdown starts: at the call that
// asks whether the timer is still full. It asks at every tick of a countdown, so a level that rises while he hides counts too: with a
// longer time than the one that runs the timer is full again, and the game sends "escapingStarted" anew with that time (a takeover from
// level 0 to 6 was over 20 s after the countdown's start, 2026-12-28). A shorter time leaves a running countdown alone.
#include <stdint.h>

#include "patch.h"

namespace {

constexpr uint32_t kFullCall = 0x007FF3F5;  // -> 0x007FD7F0, ecx = the timer
constexpr uint8_t kFullBytes[5] = {0xE8, 0xF6, 0xE3, 0xFF, 0xFF};
constexpr int kTimer = 0x4A4, kEscapeTime = 0x204;  // in the getaway
constexpr float kTicks = 40.0f;  // a second, as the engine has it (0x00DD697C)

struct Timer { float length, left, share; };

bool __fastcall hook_full(Timer* timer)
{
    const float seconds = *reinterpret_cast<const float*>(reinterpret_cast<const uint8_t*>(timer) - kTimer + kEscapeTime);
    if (timer->left / timer->length != 1.0f) {
        if (seconds * kTicks * timer->share < 1.01f) return false;
        timer->left = timer->length;
    }
    if (seconds > 0) timer->share = 1.0f / (seconds * kTicks);
    return true;
}

}  // namespace

void mod_escape_init()
{
    const bool on = patch_call(kFullCall, reinterpret_cast<void*>(&hook_full), kFullBytes);
    dsf_log("escape: the countdown %s", on ? "takes the time it shows" : "is the game's own");
}

#ifdef DSF_OFFLINE_TEST
int mod_escape_selftest()
{
    alignas(16) static uint8_t getaway[0x500];
    Timer& timer = *reinterpret_cast<Timer*>(getaway + kTimer);
    timer = {1, 1, 1 / (20 * kTicks)};  // it started where 20 s are enough
    *reinterpret_cast<float*>(getaway + kEscapeTime) = 50;
    int errors = *reinterpret_cast<const uint8_t*>(kFullCall) != 0xE8 || bytes_equal(kFullCall, kFullBytes, 5);
    using Full = bool(__thiscall*)(Timer*);  // through the patched call's target, as the engine reaches it
    const auto full = reinterpret_cast<Full>(kFullCall + 5 + *reinterpret_cast<const int32_t*>(kFullCall + 1));
    using Tick = void(__thiscall*)(Timer*);
    int ticks = 0;
    if (!full(&timer)) ++errors;
    for (; timer.left > 0 && ticks < 4000; ++ticks) {
        reinterpret_cast<Tick>(0x007FFB10)(&timer);  // the engine's own
        if (full(&timer)) ++errors;
    }
    errors += ticks < 1998 || ticks > 2002;  // 50 s of 40 ticks
    // The level rises 14 s into a countdown of 20: 60 s from there. Then one with a shorter time: nothing changes.
    float& seconds = *reinterpret_cast<float*>(getaway + kEscapeTime);
    timer.left = 1, seconds = 20;
    int starts = 0;
    for (ticks = 0; timer.left > 0 && ticks < 4000; ++ticks) {
        if (ticks == 14 * 40) seconds = 60;
        if (ticks == 30 * 40) seconds = 25;
        starts += full(&timer);
        reinterpret_cast<Tick>(0x007FFB10)(&timer);
    }
    return errors + (starts != 2) + (ticks < 74 * 40 - 3 || ticks > 74 * 40 + 3);
}
#endif
