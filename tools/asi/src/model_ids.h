// Model IDs past 999 (research/id-limit.md).
//
// A car is three archive entries: its base ID N (kind 0) and the IDs of its interior (kind 1) and clean exterior
// (kind 2). Driver.exe derives those as N + 1000 and N + 2000 (FUN_005A7FC0), so a base ID of 1000 or more was
// another car's interior or exterior. mod_archive replaces that function with kind_id: base IDs 1..999 keep
// N + 1000 * k (the vanilla archive and every car installed before), base IDs 3000..9999 take N + 10000 * k
// (13000..29999: past the 1001..2999 the low IDs' kinds use, and within the game's 16-bit ID fields). Base IDs
// 1000..2999 are those low IDs' kinds and are never a car.
#pragma once

#include <stdint.h>

constexpr int kMaxModelId = 9999;      // the highest base model ID
constexpr int kModelIdSpan = 10000;     // tables indexed by base ID: 0..9999
constexpr int kHighModelIds = 3000;     // the first base ID past the low ones

inline bool model_id_ok(int id) { return (id >= 1 && id <= 999) || (id >= kHighModelIds && id <= kMaxModelId); }

// The ID of kind k (0, 1 or 2) of base model id.
inline int kind_id(int id, int k) { return id + (id < 1000 ? 1000 : 10000) * k; }
