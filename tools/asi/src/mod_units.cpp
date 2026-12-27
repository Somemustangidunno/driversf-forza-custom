// Speed and distance in mph or km/h whatever the game's language is ([units] speed in dsfcars.ini).
//
// The game has no such setting: English shows mph, every other language km/h. Each place below asks the language manager
// ([Engine + 0x1C], vtable + 0x44: 0 is English) and tests the answer; the call is replaced by the answer. The speed itself is
// the one the HUD shows in mph (GetDisplayedSpeed 0x008D6A70) times 3.6, so 201 mph is 323 km/h.
#include <stdint.h>
#include <string.h>

#include "patch.h"

namespace {

// Of the call (FF D0/FF D2); test eax, eax follows it.
constexpr uint32_t kSites[] = {
    0x006C5ACA,                                      // the speed on the HUD
    0x006CF678, 0x006D6813, 0x006DB5F5,              // iSpeedometer_Km: which of the labels MPH and KM/H is drawn
    0x006DD2E6, 0x006DD606, 0x006DD6CB, 0x006DD78B,  // distances and speeds in the statistics
};
constexpr uint32_t kDisplayInMph = 0x00678A03;  // Lua ProfileSettings.DisplayInMPH: and eax, 1 (mission texts)

bool set_units(bool metric)
{
    Edit edits[sizeof kSites / sizeof *kSites + 1] = {};
    int n = 0;
    for (const uint32_t va : kSites) {
        const uint8_t call = *reinterpret_cast<const uint8_t*>(va + 1);
        if (call != 0xD0 && call != 0xD2) return false;
        // eax holds a pointer here, so or al, 1 leaves it non-zero; xor eax, eax is English's 0
        edits[n++] = metric ? Edit{va, 2, {0xFF, call}, {0x0C, 0x01}}
                            : Edit{va, 2, {0xFF, call}, {0x31, 0xC0}};
    }
    edits[n++] = metric ? Edit{kDisplayInMph, 3, {0x83, 0xE0, 0x01}, {0x31, 0xC0, 0x90}}   // xor eax, eax; nop
                        : Edit{kDisplayInMph, 3, {0x83, 0xE0, 0x01}, {0x0C, 0x01, 0x90}};  // or al, 1; nop
    return edits_match("units", edits, n) && apply_edits("units", edits, n);
}

}  // namespace

void mod_units_init()
{
    char speed[16] = {};
    cfg_str("units", "speed", "game", speed, sizeof speed);
    const bool kmh = !_stricmp(speed, "kmh") || !_stricmp(speed, "km/h"), mph = !_stricmp(speed, "mph");
    if (!kmh && !mph) return;  // "game": by the language
    dsf_log("units: %s%s", kmh ? "km/h" : "mph", set_units(kmh) ? "" : " not applied");
}

#ifdef DSF_OFFLINE_TEST
int mod_units_selftest()
{
    if (!set_units(true)) return 1;
    int errors = 0;
    for (const uint32_t va : kSites) errors += *reinterpret_cast<const uint8_t*>(va) != 0x0C;
    return errors;
}
#endif
