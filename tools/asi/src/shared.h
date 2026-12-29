// State one module publishes for another. Each function has a definition in
// exactly one module and a safe answer when that module is off.
#pragma once

#include <stdint.h>

// Number of slots indexed by installed ID, including slot zero. The vanilla archive owns
// 150 IDs, Felony Rework reserves two, and the virtual garage has 2048 pictures.
// Keep this in step with car_manager.py. See research/roster-2k.md.
enum { kModelCount = 1 + 150 + 2 + 2048 };
static_assert(kModelCount <= 0x1000, "VSCT lookup masks base model IDs to 12 bits");

// mod_garage: the number of car cards the vehicles screen's car list fills at
// most for the group it shows (vanilla 20; 19 while a group of 20 or more cars
// is shown through a window, which keeps card 20's Header_Sprite_20 free).
int garage_card_limit();

// mod_hud: the maker list text for model `id`'s badge: "ID:n", n the localised
// one-character string of its 16-bit ManufacturerGlyph (gui_assets.py puts it
// in global.fchunk), or nullptr (no glyph, no such string, or [hud] off).
const char* hud_maker_logo_text(int id);

// mod_archive: [archive] packages is on, its sites are hooked, at least one car
// package was kept and none was lost to a failed injection or SSLP copy.
bool archive_packages_active();

// mod_archive: the car package listed for model `id` is loaded (kept at start
// and, once the vehicle SSLP is loaded, given its records there).
bool archive_package_loaded(int id);

// mod_gearbox: the GameVehicle the player drives right now (null: none); mod_headlights calls it every
// simulation tick.
void gearbox_player_car(uint8_t* gv);
// The gear to show (-1 neutral, 0 reverse, 1 to 8) and the engine's speed as a share of its redline; false: show nothing.
bool gearbox_display(int* gear, float* revs, bool* handbrake, char* mode, bool* last);  // last: the car has no higher gear; mode: 'D', 'M' or 0, a car with only one

// mod_emp: a signal of the Felony Rework's EMP script (0 off, 1 locking on, 2 locking on but off its aim, 3 hit, 4 missed); 1: taken.
int emp_signal(uint32_t signal);
// mod_density: the percentage of the ambient traffic a pursuit leaves.
int density_signal(uint32_t percent);
// mod_staged_chase: 0 + model the suspect's, 0x1000 + model the police cars' (1: asked for), 0x2000 waiting?, 0x2001 out?, 0x2002 never mind.
int staged_chase_signal(uint32_t signal);
// mod_emp: with the car's headlights on or off now, whether to switch them, and to what (a hit makes them flicker).
bool emp_flicker(bool on, bool* wanted);

// mod_render: live counters for the global resource hash arena (0x01732BF0,
// 45,000 stock nodes + lazy 4,096-node overflow slabs, issue #678).
struct ResourceArenaStats {
    bool active;
    uint32_t stock_cap;
    uint32_t overflow_issued;
    uint32_t overflow_slabs;
    uint32_t slab_nodes;
    uint32_t overflow_failed;
    uint32_t live;
    uint32_t live_peak;
    uint32_t free_count;
    uint32_t free_peak;
    uint32_t recycled_pops;
    uint32_t frees;
};
ResourceArenaStats render_resource_arena_stats();
