// A police unit's EMP on the player, as in NFS Rivals: what is seen and heard of it. Who fires, the lock-on's rules, the damage and
// the shove are the Felony Rework's (roadblocks.lua, FelonyRework_emp*); its script tells this module what happens through
// ProfileSettings.GetVehicleUnlocked(8000000 + 0x5000 + signal) (mod_garage's magic query), every tick while a unit locks on.
//
// The look follows Unit Vehicles (MIT, Roboboy): "[ <> ]" on the car, closing in and blinking faster, dim while the unit is off
// its aim. The sounds are <game>\dsfcars\sounds\emp\lock.wav, fire.wav and miss.wav, each optional (tools/emp_sounds.py makes the
// ones the install puts there where the player has none).
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <mmsystem.h>

#include <math.h>
#include <stdint.h>
#include <stdio.h>

#include "overlay.h"
#include "patch.h"
#include "shared.h"

namespace {

enum Signal { kOff = 0, kAimed = 1, kAstray = 2, kFired = 3, kMissed = 4 };

constexpr DWORD kLockMs = 5000;     // roadblocks.lua FelonyRework_empLock
constexpr DWORD kStaleMs = 400;     // no word from the script: the pursuit is over or the game is paused
constexpr DWORD kFlickerMs = 1000, kFlickerStepMs = 70;

bool g_on = false;
volatile LONG g_signal = kOff;
volatile DWORD g_start = 0, g_heard = 0, g_fired = 0;

using PlaySoundFn = BOOL(WINAPI*)(LPCSTR, HMODULE, DWORD);

void play(const char* name)  // null: silence
{
    static PlaySoundFn fn = nullptr;
    static bool tried = false;
    if (!tried) {
        tried = true;
        if (const HMODULE mm = LoadLibraryA("winmm.dll")) fn = reinterpret_cast<PlaySoundFn>(GetProcAddress(mm, "PlaySoundA"));
    }
    if (!fn) return;
    if (!name) { fn(nullptr, nullptr, 0); return; }
    char path[MAX_PATH];
    _snprintf_s(path, sizeof path, _TRUNCATE, "%s\\..\\dsfcars\\sounds\\emp\\%s.wav", dsf_plugin_dir(), name);
    fn(path, nullptr, SND_FILENAME | SND_ASYNC | SND_NODEFAULT);
}

bool locking(DWORD now)
{
    const LONG s = g_signal;
    return (s == kAimed || s == kAstray) && now - g_heard < kStaleMs;
}

}  // namespace

int emp_signal(uint32_t signal)
{
    if (!g_on || signal > kMissed) return 0;
    const DWORD now = GetTickCount();
    const bool was = locking(now);
    switch (signal) {
    case kAimed:
    case kAstray:
        if (!was) { g_start = now; play("lock"); }
        break;
    case kFired: g_fired = now ? now : 1; play("fire"); break;
    case kMissed: play("miss"); break;
    default: if (was) play(nullptr); break;
    }
    g_heard = now;
    InterlockedExchange(&g_signal, static_cast<LONG>(signal));
    return 1;
}

// The headlights stutter for a second after a hit and are then as they were.
bool emp_flicker(bool on, bool* wanted)
{
    static DWORD seen = 0;
    static bool before = false;
    const DWORD fired = g_fired, now = GetTickCount();
    if (!fired) return false;
    if (seen != fired) { seen = fired; before = on; }
    if (now - fired >= kFlickerMs) {
        g_fired = 0;
        *wanted = before;
    } else {
        *wanted = ((now - fired) / kFlickerStepMs * 2654435761u >> 16 & 1) != 0;  // irregular, the same for a whole step
    }
    return *wanted != on;
}

int emp_overlay(OverlayVertex* out, float width, float height)
{
    const DWORD now = GetTickCount();
    if (!g_on || !locking(now)) return 0;
    const float s = height / 720.0f, t = (now - g_start) / 1000.0f;
    // The player's car: the chase camera keeps it below the middle of the screen.
    const float cx = width / 2, cy = height * 0.68f;
    const int stage = t < 1 ? 0 : t < 2 ? 1 : t < 3 ? 2 : 3;
    const float open = (96.0f - 22.0f * stage) * s, half = 26.0f * s, line = 4.0f * s, foot = 12.0f * s;
    uint32_t colour = 0x64FFFFFF;
    if (g_signal == kAimed) {
        static const float kPace[4] = {6, 7, 8, 10};
        colour = sinf(t * kPace[stage] * 2) > 0 ? 0xFFFFFFFF : 0xFFFF1010;
    }
    int n = 0;
    const auto box = [&](float x0, float y0, float x1, float y1) {
        const float p[4][2] = {{x0, y0}, {x1, y0}, {x1, y1}, {x0, y1}};
        n += overlay_shape(out + n, p, 4, colour);
    };
    for (int side = -1; side <= 1; side += 2) {
        const float x = cx + side * open, inner = x - side * foot, edge = x + side * line;
        box(fminf(x, edge), cy - half, fmaxf(x, edge), cy + half);
        box(fminf(x, inner), cy - half, fmaxf(x, inner), cy - half + line);
        box(fminf(x, inner), cy + half - line, fmaxf(x, inner), cy + half);
        // the chevron's two strokes: tip outside
        const float tip = cx + side * 20.0f * s, back = cx + side * 6.0f * s, arm = 12.0f * s;
        for (int up = -1; up <= 1; up += 2) {
            const float a[2] = {tip, cy}, b[2] = {back, cy + up * arm};
            const float dx = b[0] - a[0], dy = b[1] - a[1], l = hypotf(dx, dy), nx = -dy / l * line / 2, ny = dx / l * line / 2;
            const float p[4][2] = {{a[0] - nx, a[1] - ny}, {b[0] - nx, b[1] - ny}, {b[0] + nx, b[1] + ny}, {a[0] + nx, a[1] + ny}};
            n += overlay_shape(out + n, p, 4, colour);
        }
    }
    return n;
}

void mod_emp_init()
{
    g_on = true;
    dsf_log("emp: active");
}

#ifdef DSF_OFFLINE_TEST
int mod_emp_selftest()
{
    int errors = 0;
    const auto check = [&](bool ok) { errors += !ok; };
    static OverlayVertex v[kEmpShapes * kOverlayShapeVertices];
    const bool on = g_on;
    g_on = false;
    check(emp_signal(kAimed) == 0);
    g_on = true;
    check(emp_overlay(v, 1920, 1080) == 0);
    check(emp_signal(5) == 0 && emp_signal(kAimed) == 1);
    const int n = emp_overlay(v, 1920, 1080);
    check(n > 0 && n <= kEmpShapes * kOverlayShapeVertices && n % 3 == 0);
    float left = 9999, right = 0;
    for (int i = 0; i < n; ++i) { left = fminf(left, v[i].x); right = fmaxf(right, v[i].x); }
    check(fabsf((left + right) / 2 - 960) < 0.5f && right - left > 250 && right - left < 340);
    check(emp_signal(kAstray) == 1 && emp_overlay(v, 1920, 1080) == n && v[0].colour >> 24 == 0x64);
    bool wanted = false;
    check(!emp_flicker(true, &wanted));
    check(emp_signal(kFired) == 1 && emp_overlay(v, 1920, 1080) == 0);
    emp_flicker(true, &wanted);
    g_fired = GetTickCount() - kFlickerMs - 1;  // over: as they were
    emp_flicker(true, &wanted);
    check(emp_flicker(false, &wanted) == false && g_fired == 0);
    g_signal = kOff;
    g_on = on;
    return errors;
}
#endif
