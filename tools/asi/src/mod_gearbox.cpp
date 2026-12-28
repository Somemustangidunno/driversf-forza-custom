// Real gearboxes for a steering wheel: the lever and the clutch pedal in manual cars (true neutral, a
// reverse gear driven with the accelerator), the paddles in sequential and dual clutch cars, and the
// game's own automatic for the rest. Layouts and addresses: research/gearbox-plugin.md.
//
// The game has one automatic gearbox for every car. A car's physics object P runs at 25 Hz on a
// worker thread; its gearbox E is P + 0xE0. Four calls are replaced, and all pass through for
// every car but the one the player drives:
//   0x008738B0 -> 0x008AD830  hands the car its controls, every tick: the handbrake button is made a switch there
//   0x008C0EFC -> 0x008BC6E0  splits the pedals into a signed drive and a brake (reverse is "brake while stopped")
//   0x008BF2B4 -> 0x008C3CF0  one gearbox step
//   0x008C404B -> 0x008C2F00  the automatic's shift decision, inside that step
// E holds six forward gears. The converter gives a 7- or 8-speed car its first five and its top gear (a car on the
// game's own McLaren its first six); the others are listed in dsfcars-gearbox.txt, and the player's car gets them back
// through the sixth slot (g_top).
// Nothing changes until the lever or a paddle has been used once, so a pad or keyboard player never notices.
// A wheel that lacks something still drives every car (what is there is seen from its use, no setting needed):
//   no lever:             the paddles shift manual cars too, as they do an automated manual
//   no paddles:           the lever shifts the paddle cars; between the gears a dual clutch or automated manual shifts by itself
//   neither:              the game's automatic in every car
//   no clutch pedal:      the clutch works by itself; a pedal counts once it has been seen released and pressed
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <mmsystem.h>

#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "patch.h"
#include "shared.h"

namespace {

using Byte = uint8_t;

constexpr uint32_t kControlsCall = 0x008738B0, kControls = 0x008AD830;
constexpr uint32_t kPedalsCall = 0x008C0EFC, kPedals = 0x008BC6E0;
constexpr uint32_t kStepCall = 0x008BF2B4, kStep = 0x008C3CF0;
constexpr uint32_t kShiftCall = 0x008C404B, kShift = 0x008C2F00;

// GameVehicle -> physics (accessors 0x008DAFF0 and 0x008DB2C0), and the way back for a check.
constexpr int kGvComponent = 0x53C, kComponentBody = 8, kBodyPhysics = 0x1150, kPhysicsBody = 0x1274;
// GameVehicle -> model ID (0x0088C8F0).
constexpr int kGvModel = 0x5B4, kModelSpec = 0x4850, kSpecId = 0x14;

// Physics object P.
constexpr int kPThrottle = 0xC8, kPBrake = 0xCC, kPDriveOut = 0xD4, kPBrakeOut = 0xD8, kPGearbox = 0xE0;
constexpr int kInHandbrake = 0x11;  // byte of the controls struct (to P + 0xD0)
constexpr int kPScripted = 0xD6D, kPFrozen = 0xD6E;
// Step state S.
constexpr int kSDrive = 0xD8, kSBrake = 0xDC;
// Gearbox E. The ratios are speed per rpm: they rise with the gear.
constexpr int kIdle = 0x04, kRedline = 0x08, kGears = 0x0C, kRatio = 0x10, kDownshiftAt = 0x30, kUpshiftAt = 0x34, kFinal = 0x44,
              kWheel = 0x48, kClutchClose = 0x70, kShiftSteps = 0x74, kClutchOpening = 0x8D, kClutch = 0x90,
              kRpm = 0x94, kGear = 0x98, kShiftTimer = 0xB4, kSpeed = 0xB8, kShifting = 0xC4;
constexpr int kSlots = 6;    // forward gears E holds
constexpr int kMaxExtra = 2;  // gears a car can have beyond them
constexpr float kRadPerRpm = 0.10472f;
constexpr float kPedalRest = 0.1f;  // a pedal pressed less than this is not pressed to the game (0x00EC8230)

enum Type : uint8_t { kManual, kSeq, kDct, kAmt, kAuto, kTip };  // kTip: an automatic with paddles.  // kAuto: also CVT and single speed
enum : int { kNeutral = -1, kReverse = 0 };

template <class T>
T& at(void* p, int off) { return *reinterpret_cast<T*>(static_cast<Byte*>(p) + off); }

using ControlsFn = void(__thiscall*)(Byte*, Byte*);
using PedalsFn = void(__thiscall*)(Byte*, Byte*);
using StepFn = void(__thiscall*)(Byte*, float, float, uint32_t, uint32_t, uint32_t, float, float, uint32_t, float);
using ShiftFn = void(__thiscall*)(Byte*, float, float, uint32_t, float, float, float);

// ---- the car types ----------------------------------------------------------

struct Box {
    uint8_t type;
    uint8_t extra;           // gears beyond the six
    float ratio[kMaxExtra];  // theirs, in E's units: the gears between E's fifth and sixth, or the ones above its sixth
};
Box g_boxes[kModelCount];  // by installed model ID
const Box kUnlisted = {kManual, 0, {}};

struct Named { char media[60]; Box box; };

int parse_type(const char* s)
{
    static const struct { const char* name; Type type; } kNames[] = {
        {"manual", kManual}, {"seq", kSeq}, {"dct", kDct}, {"amt", kAmt}, {"auto", kAuto}, {"tip", kTip}, {"cvt", kAuto}, {"single", kAuto}};
    for (const auto& n : kNames)
        if (!_stricmp(s, n.name)) return n.type;
    return -1;
}

// "dsfcars\cars\forza.fh1.BMW_M3E30_91\car.sp" -> "BMW_M3E30_91" (police.fm4.FOR_... the same way).
bool media_of(const char* package, char* out, size_t size)
{
    const char* end = strrchr(package, '\\');
    if (!end) return false;
    const char* begin = end;
    while (begin > package && begin[-1] != '\\') --begin;
    for (int dots = 0; dots < 2; ++begin) {
        if (begin >= end) return false;
        if (*begin == '.') ++dots;
    }
    const size_t n = static_cast<size_t>(end - begin);
    if (n == 0 || n >= size) return false;
    memcpy(out, begin, n);
    out[n] = 0;
    return true;
}

// The gearbox listed for a media name; a police car's name continues past its car's ("FOR_X_10_police").
Box box_of(const Named* names, int count, const char* media)
{
    Box box = kUnlisted;
    size_t longest = 0;
    for (int i = 0; i < count; ++i) {
        const size_t n = strlen(names[i].media);
        if (n > longest && !_strnicmp(names[i].media, media, n) && (media[n] == 0 || media[n] == '_' || media[n] == '.')) {
            box = names[i].box;
            longest = n;
        }
    }
    return box;
}

// "MEDIA<tab>type[<tab>ratio[<tab>ratio]]"; false for a comment.
bool parse_line(const char* line, char* name, unsigned size, Box& box)
{
    char type[20];
    box = {};
    const int n = sscanf_s(line, "%s %s %f %f", name, size, type, static_cast<unsigned>(sizeof type), &box.ratio[0], &box.ratio[1]);
    const int t = n < 2 ? -1 : parse_type(type);
    if (t < 0) return false;
    box.type = static_cast<uint8_t>(t);
    while (box.extra < n - 2 && box.ratio[box.extra] > 0) ++box.extra;
    return true;
}

void load_types()
{
    char path[MAX_PATH], line[400], a[300];
    Box box;
    static Named names[1024];
    int count = 0, cars = 0;
    FILE* f = nullptr;
    _snprintf_s(path, sizeof path, _TRUNCATE, "%s\\dsfcars-gearbox.txt", dsf_plugin_dir());
    if (fopen_s(&f, path, "r") || !f) {
        dsf_log("gearbox: %s not found, every car is a manual", path);
        return;
    }
    while (fgets(line, sizeof line, f)) {
        if (!parse_line(line, a, sizeof a, box)) continue;
        if (a[0] == '#') {
            const int id = atoi(a + 1);
            if (id > 0 && id < kModelCount) g_boxes[id] = box;
        } else if (count < 1024) {
            strncpy_s(names[count].media, a, _TRUNCATE);
            names[count++].box = box;
        }
    }
    fclose(f);
    _snprintf_s(path, sizeof path, _TRUNCATE, "%s\\..\\dsfcars\\cars\\cars.txt", dsf_plugin_dir());
    f = nullptr;
    if (!fopen_s(&f, path, "r") && f) {
        while (fgets(line, sizeof line, f)) {
            const int id = atoi(line);
            line[strcspn(line, "\r\n")] = 0;
            if (id <= 0 || id >= kModelCount || !media_of(line, a, sizeof a)) continue;
            g_boxes[id] = box_of(names, count, a);
            ++cars;
        }
        fclose(f);
    }
    dsf_log("gearbox: %d names listed, %d installed cars", count, cars);
}

// ---- the driver's hand at a gear change ----------------------------------------
// FUN_005743E0 picks the driver's shift animations from the car's VSCT record (research/vsct.md: +0x18 up, +0x19 down, +0x1A automatic:
// none between the forward gears). A converted car's says (0, 0): the floor stick, whatever it has. Here it gets its real gearbox's:
// the paddles of the game's own Gallardo LP560 and Zonda, or an automatic's still hand. The cars with an animation of their own keep it.
constexpr uint32_t kRecordCall = 0x0057454A;  // call FUN_0086C5B0(model ID): the record
constexpr int kVsctUp = 0x18, kVsctDown = 0x19, kVsctAuto = 0x1A, kVsctSize = 0x1C;
constexpr Byte kPaddleUp = 5, kPaddleDown = 3;
using RecordFn = Byte*(__thiscall*)(void*, uint32_t);

// `out`: a copy to change; returns it, or the record itself where nothing is to change.
Byte* shift_record(Byte* record, int type, Byte* out)
{
    if (!record || type == kManual || record[kVsctUp] || record[kVsctDown]) return record;
    memcpy(out, record, kVsctSize);
    if (type == kAuto || type == kTip) {
        out[kVsctAuto] = 1;
    } else {
        out[kVsctUp] = kPaddleUp;
        out[kVsctDown] = kPaddleDown;
        out[kVsctAuto] = 0;
    }
    return out;
}

Byte* __fastcall hook_record(void* self, void*, uint32_t model)
{
    static thread_local Byte copy[kVsctSize];
    Byte* const record = reinterpret_cast<RecordFn>(0x0086C5B0)(self, model);
    return shift_record(record, model < kModelCount ? g_boxes[model].type : kManual, copy);
}

// ---- the wheel ---------------------------------------------------------------
// The game has no gear or clutch input, so a thread of ours reads the wheel through winmm, beside the
// game's DirectInput. Buttons are the G29's own: 5 and 6 the paddles, 13 to 18 the gears, 19 reverse. The lever and the
// handbrake may be devices of their own. dsfcars-wheel.ini (tools/wheel_setup.py) has all of it for another wheel.

struct Axis {
    int index;               // 0 to 5 (X Y Z R U V), -1 = there is none
    int up, down;            // its value released and pressed
};
struct Device { int vid, pid; };  // vid 0: the wheel itself
struct Config {
    int vid, pid;            // the wheel
    int up, down;            // 0-based buttons, -1 = there is none
    int first, reverse;
    Axis clutch;
    Axis gas, brake;         // only for a wheel the game does not read right by itself (hook_device_state)
    Device shifter, handbrake;
    Axis lever;              // the handbrake's axis
    int lever_button;        // or its button, -1 = none
};
// the G29: its clutch is Y (byte 8 of its report), 65535 released
Config g_cfg = {0x046D, 0xC24F, 4, 5, 12, 18, {1, 65535, 0}, {-1, 0, 0}, {-1, 0, 0}, {0, 0}, {0, 0}, {-1, 0, 0}, -1};

volatile LONG g_lever = kNeutral;   // the lever's gear
volatile LONG g_pedal = 0;          // clutch pedal, 0 up to 1000 down
volatile LONG g_clutch_seen = 0;    // bits: the clutch pedal was seen released, then pressed; both: there is one
volatile LONG g_requests = 0;       // paddle shifts not taken yet, + up
volatile LONG g_lever_used = 0, g_paddle_used = 0;
volatile LONG g_to_auto = 0;        // the right paddle was held: back to automatic
volatile LONG g_wheel = 0;          // a wheel is connected
volatile LONG g_gas = 0, g_brake = 0;  // the pedals, 0 up to 1000 down, when g_cfg has their axes
volatile LONG g_pulled = -1;        // a real handbrake: 0 released to 1000, -1 without one
volatile LONG g_pressed_at = 0;     // tick count when a button of the wheel was last down (not a paddle, not the lever)
volatile LONG g_off = 0;            // both paddles held for a second: the game's gearbox in every car

struct Buttons {
    uint32_t prev;
    DWORD up_since, both_since;
    bool seen, up_done, both_done;
};

bool is_down(uint32_t buttons, int button) { return button >= 0 && (buttons >> button & 1); }

int lever_gear(uint32_t buttons, const Config& c)
{
    if (is_down(buttons, c.reverse)) return kReverse;
    for (int g = 0; c.first >= 0 && g < kSlots; ++g)
        if (is_down(buttons, c.first + g)) return g + 1;
    return kNeutral;
}

int pedal_position(int raw, const Axis& a, float play = 0.05f)  // 0 up to 1000 down, with some play at both ends
{
    if (a.index < 0 || a.up == a.down) return 0;
    const float t = (static_cast<float>(raw) - a.up) / (a.down - a.up);
    const float v = (t - play) / (1 - 2 * play);
    return static_cast<int>(1000.0f * (v < 0 ? 0 : v > 1 ? 1 : v));
}

constexpr LONG kReleased = 1, kPressed = 2;

// A pedal set without a clutch, or an axis that only stands still, must not keep the gears out or the clutch open.
void clutch_input(int position)
{
    if (position < 100) InterlockedOr(&g_clutch_seen, kReleased);
    if (position >= 500 && (g_clutch_seen & kReleased)) InterlockedOr(&g_clutch_seen, kPressed);
    InterlockedExchange(&g_pedal, g_clutch_seen & kPressed ? position : 0);
}

void lever_input(uint32_t buttons)
{
    const int lever = lever_gear(buttons, g_cfg);
    InterlockedExchange(&g_lever, lever);
    if (lever != kNeutral) InterlockedExchange(&g_lever_used, 1);
}

void wheel_input(Buttons& s, uint32_t buttons, DWORD now)
{
    const bool up = is_down(buttons, g_cfg.up), down = is_down(buttons, g_cfg.down);
    const uint32_t pressed = s.seen ? buttons & ~s.prev : 0;  // a button held at the start is no press
    if (is_down(pressed, g_cfg.up)) { InterlockedIncrement(&g_requests); s.up_since = now; s.up_done = false; }
    if (is_down(pressed, g_cfg.down)) InterlockedDecrement(&g_requests);
    if (is_down(pressed, g_cfg.up) || is_down(pressed, g_cfg.down)) InterlockedExchange(&g_paddle_used, 1);
    if (up && down) {
        if (!s.both_since) { s.both_since = now ? now : 1; s.both_done = false; }
        if (!s.both_done && now - s.both_since >= 1000) {
            s.both_done = true;
            const LONG off = !g_off;
            InterlockedExchange(&g_off, off);
            InterlockedExchange(&g_requests, 0);
            dsf_log("gearbox: %s (both paddles)", off ? "off" : "on");
        }
    } else {
        s.both_since = 0;
        if (up && s.up_since && !s.up_done && now - s.up_since >= 800) {
            s.up_done = true;
            InterlockedExchange(&g_to_auto, 1);
        }
        if (!up) s.up_since = 0;
    }
    s.prev = buttons;
    s.seen = true;
}

struct Joystick {  // one device, found again when it was unplugged
    Device id;
    const char* what;
    int index = -1;
    DWORD next = 0;  // when to look for it again
};

struct Winmm {
    UINT(WINAPI* count)();
    MMRESULT(WINAPI* caps)(UINT_PTR, LPJOYCAPSA, UINT);
    MMRESULT(WINAPI* read)(UINT, LPJOYINFOEX);
};

bool poll(const Winmm& mm, Joystick& s, JOYINFOEX& j)
{
    const DWORD now = GetTickCount();
    if (s.index < 0) {
        if (s.next && static_cast<LONG>(now - s.next) < 0) return false;
        s.next = now + 5000;
        for (UINT i = 0; s.index < 0 && i < mm.count(); ++i) {
            JOYCAPSA c = {};
            if (mm.caps(i, &c, sizeof c) == 0 && c.wMid == s.id.vid && c.wPid == s.id.pid) s.index = static_cast<int>(i);
        }
        if (s.index < 0) return false;
        dsf_log("gearbox: %s %04X:%04X is joystick %d", s.what, s.id.vid, s.id.pid, s.index);
    }
    j = {};
    j.dwSize = sizeof j;
    j.dwFlags = JOY_RETURNALL;
    if (mm.read(static_cast<UINT>(s.index), &j) == 0) return true;
    s.index = -1;
    s.next = now + 1000;
    return false;
}

// Windows gives the middle of every axis until a device has sent its first report: half a clutch.
bool silent(const JOYINFOEX& j) { return j.dwXpos == 0x7FFF && j.dwYpos == 0x7FFF && j.dwZpos == 0x7FFF && j.dwRpos == 0x7FFF; }

int axis_position(const JOYINFOEX& j, const Axis& a, float play)
{
    const DWORD axes[6] = {j.dwXpos, j.dwYpos, j.dwZpos, j.dwRpos, j.dwUpos, j.dwVpos};
    return a.index < 0 ? 0 : pedal_position(static_cast<int>(axes[a.index]), a, play);
}

int handbrake_position(const JOYINFOEX& j, const Config& c)
{
    if (c.lever_button >= 0) return j.dwButtons >> c.lever_button & 1 ? 1000 : 0;
    return axis_position(j, c.lever, 0.05f);
}

// The wheel's buttons that are neither a paddle nor the lever: one of them may be the handbrake.
uint32_t other_buttons(uint32_t buttons, const Config& c)
{
    if (c.up >= 0) buttons &= ~(1u << c.up);
    if (c.down >= 0) buttons &= ~(1u << c.down);
    if (c.shifter.vid) return buttons;
    if (c.reverse >= 0) buttons &= ~(1u << c.reverse);
    for (int g = 0; c.first >= 0 && g < kSlots; ++g) buttons &= ~(1u << (c.first + g));
    return buttons;
}

DWORD WINAPI wheel_thread(void*)
{
    const HMODULE dll = LoadLibraryA("winmm.dll");
    if (!dll) return 0;
    const Winmm mm = {reinterpret_cast<UINT(WINAPI*)()>(GetProcAddress(dll, "joyGetNumDevs")),
                      reinterpret_cast<MMRESULT(WINAPI*)(UINT_PTR, LPJOYCAPSA, UINT)>(GetProcAddress(dll, "joyGetDevCapsA")),
                      reinterpret_cast<MMRESULT(WINAPI*)(UINT, LPJOYINFOEX)>(GetProcAddress(dll, "joyGetPosEx"))};
    if (!mm.count || !mm.caps || !mm.read) return 0;
    Joystick wheel = {{g_cfg.vid, g_cfg.pid}, "wheel"}, shifter = {g_cfg.shifter, "shifter"}, handbrake = {g_cfg.handbrake, "handbrake"};
    Buttons state = {};
    JOYINFOEX j = {}, other = {};
    const bool lever_brake = g_cfg.lever.index >= 0 || g_cfg.lever_button >= 0;
    for (;;) {
        if (!poll(mm, wheel, j)) {  // unplugged: the game's gearbox until the lever moves again
            state = {};
            InterlockedExchange(&g_wheel, 0);
            InterlockedExchange(&g_lever_used, 0);
            InterlockedExchange(&g_paddle_used, 0);
            InterlockedExchange(&g_lever, kNeutral);
            InterlockedExchange(&g_pedal, 0);
            InterlockedExchange(&g_clutch_seen, 0);
            InterlockedExchange(&g_gas, 0);
            InterlockedExchange(&g_brake, 0);
            InterlockedExchange(&g_pulled, -1);
            Sleep(200);
            continue;
        }
        InterlockedExchange(&g_wheel, 1);
        if (!silent(j)) {
            clutch_input(axis_position(j, g_cfg.clutch, 0.05f));
            InterlockedExchange(&g_gas, axis_position(j, g_cfg.gas, 0.01f));
            InterlockedExchange(&g_brake, axis_position(j, g_cfg.brake, 0.01f));
            if (lever_brake && !g_cfg.handbrake.vid) InterlockedExchange(&g_pulled, handbrake_position(j, g_cfg));
            wheel_input(state, j.dwButtons, GetTickCount());
            if (other_buttons(j.dwButtons, g_cfg)) InterlockedExchange(&g_pressed_at, static_cast<LONG>(GetTickCount()));
            if (!g_cfg.shifter.vid) lever_input(j.dwButtons);
        }
        if (g_cfg.shifter.vid) lever_input(poll(mm, shifter, other) ? other.dwButtons : 0);
        if (g_cfg.handbrake.vid) {
            const bool there = poll(mm, handbrake, other);
            if (!there || g_cfg.lever_button >= 0 || !silent(other)) InterlockedExchange(&g_pulled, there ? handbrake_position(other, g_cfg) : -1);
        }
        Sleep(5);
    }
}

// ---- the player's car ----------------------------------------------------------

Byte* volatile g_car = nullptr;   // physics object of the car the player drives, or null
volatile LONG g_car_type = kAuto;
Box g_box = {};                   // the player's car's; written while g_car is null
volatile LONG g_new_car = 0;      // the driving state below belongs to another car

// Physics thread only.
int g_in = kNeutral;              // manual: the gear that is engaged, 1 to gears()
constexpr int kNotHeld = -2;
int g_held = kNotHeld;            // where the lever was when this car was taken over: it counts again once it has moved
Byte* g_driven = nullptr;         // the car the state here is about, kept over a pause
int g_away = 0;                   // its steps since the player let go of it
int g_top = kSlots;               // the real gear while E is in its sixth
float g_top_ratio = 0;            // E's own sixth ratio during a step: the car's top gear
// Simulation thread only.
bool g_switch = true;             // [gearbox] handbrake_toggle: the button switches the handbrake, for a wheel without a lever for it
Byte* g_braked = nullptr;         // the car the switch is about
bool g_button = false;
bool g_by_wheel = false;          // this press is the wheel's: it switches; a controller's or the keyboard's holds, as in the game
LONG g_before = 0;                // the handbrake before this press
constexpr DWORD kWheelPress = 100;  // ms: a wheel button down this lately is the press the game reports
volatile LONG g_handbrake = 0;

volatile LONG g_shown = -2;       // what the HUD shows: the gear, -2 before the car's first step
volatile float g_revs = 0;
volatile LONG g_last = 0;         // it is the car's highest gear
int g_over = 0;                   // manual: gears above the lever's sixth, chosen with the paddles
bool g_by_paddle = false;         // dct, amt, tip: the driver has taken over
// An automatic's paddles (tip), as in a real one left in D: the gear is the driver's for a while after the last pull, then the box's
// again once he drives on steadily. It still shifts up at the limiter, and the pedal on the floor kicks down.
constexpr int kTipSteps = 200;    // 8 s at 25 Hz
constexpr float kTipLimiter = 0.97f, kTipFloor = 0.98f;
int g_tip_steps = 0;              // left until the box takes over again

bool lever_mode() { return !g_off && g_lever_used && g_car_type == kManual; }
bool paddles_shift_manual() { return g_car_type == kManual && g_paddle_used && !g_lever_used; }  // a wheel without a lever
bool lever_is_paddles() { return g_lever_used && g_cfg.up < 0 && g_cfg.down < 0 && g_car_type != kManual && g_car_type != kAuto; }
bool paddle_mode()
{
    if (g_off || !(g_paddle_used || lever_is_paddles())) return false;
    const LONG t = g_car_type;
    return t == kSeq || ((t == kDct || t == kAmt || t == kTip || paddles_shift_manual()) && g_by_paddle);
}

int gears(Byte* box) { return at<int>(box, kGears) == kSlots ? kSlots + g_box.extra : at<int>(box, kGears); }
int real_gear(Byte* box) { const int g = at<int>(box, kGear); return g == kSlots ? g_top : g; }

float ratio(Byte* box, int gear)  // a real gear's, during a step
{
    if (gear < kSlots) return at<float>(box, kRatio + 4 * gear);
    if (g_box.extra && g_box.ratio[0] > g_top_ratio) return gear == kSlots ? g_top_ratio : g_box.ratio[gear - kSlots - 1];
    return gear < kSlots + g_box.extra ? g_box.ratio[gear - kSlots] : g_top_ratio;
}

// Puts a real gear in: from the sixth up it is E's sixth with that gear's ratio.
void set_gear(Byte* box, int gear)
{
    at<int>(box, kGear) = gear < kSlots ? gear : kSlots;
    g_top = gear < kSlots ? kSlots : gear;
    if (at<int>(box, kGears) == kSlots) at<float>(box, kRatio + 4 * kSlots) = ratio(box, g_top);
}

// Speed of the wheels over the speed the gear gives at 1 rpm.
float rpm_in(Byte* box, int gear)
{
    const float per_rpm = ratio(box, gear) * at<float>(box, kFinal) * at<float>(box, kWheel) * kRadPerRpm;
    return per_rpm == 0 ? 0 : fabsf(at<float>(box, kSpeed) / per_rpm);
}

// The gear the lever asks for goes in once the clutch is down (at once without a clutch pedal: the clutch then closes by itself).
void move_lever(Byte* box)
{
    // A lever has six gates: a seventh and eighth gear are the paddles, with the lever in sixth.
    const LONG request = InterlockedExchange(&g_requests, 0);
    int lever = g_lever;
    if (lever == g_held) return;
    g_held = kNotHeld;
    if (lever == kSlots) {
        g_over += request > 0 ? 1 : request < 0 ? -1 : 0;
        if (g_over > gears(box) - kSlots) g_over = gears(box) - kSlots;
        if (g_over < 0) g_over = 0;
        lever += g_over;
        if (g_in >= kSlots) { g_in = lever; return; }
    } else {
        g_over = 0;
    }
    if (lever == g_in) return;
    g_in = kNeutral;  // a gear always comes out
    if (lever == kNeutral || lever > gears(box)) return;
    if (lever == kReverse && at<float>(box, kSpeed) > 3.0f) return;  // the lockout: not while rolling forward
    if (!(g_clutch_seen & kPressed)) at<float>(box, kClutch) = 0;
    else if (g_pedal < 500) return;
    g_in = lever;
}

void shift_to(Byte* box, int gear)  // as the automatic does it (0x008C31BC)
{
    set_gear(box, gear);
    at<int>(box, kShiftTimer) = at<int>(box, kShiftSteps);
    at<Byte>(box, kShifting) = 1;
    at<Byte>(box, kClutchOpening) = 1;
}

// A wheel without paddles in a paddle car: the lever's gear goes in as a pull would put it, as soon as it does not over-rev. A second
// between the gears gives a dual clutch, an automated manual or an automatic back to itself; a race car keeps its gear.
constexpr int kRestSteps = 25;  // 1 s at 25 Hz
int g_rest_steps = 0;

void take_lever_as_paddles(Byte* box)
{
    const int lever = g_lever, gear = real_gear(box);
    if (lever == g_held) return;
    g_held = kNotHeld;
    if (lever < 1) {  // reverse is on the brake pedal in these cars
        if (g_car_type != kSeq && ++g_rest_steps >= kRestSteps) g_by_paddle = false;
        return;
    }
    g_rest_steps = 0;
    g_by_paddle = true;
    g_tip_steps = kTipSteps;
    // The lever has six gates: its sixth is every gear from there up, the box's own choice at the limiter (hook_shift).
    if (gear < 1 || lever == gear || lever > gears(box) || (lever == kSlots && gear > kSlots) || at<Byte>(box, kShifting)) return;
    if (lever < gear && rpm_in(box, lever) > at<float>(box, kRedline) * at<float>(box, kUpshiftAt)) return;
    shift_to(box, lever);
}

void take_paddles(Byte* box)
{
    const LONG request = InterlockedExchange(&g_requests, 0);
    const LONG type = g_car_type;
    if (g_off || type == kAuto || (type == kManual && !paddles_shift_manual())) return;
    if (lever_is_paddles()) { take_lever_as_paddles(box); return; }
    if (request && type != kSeq) { g_by_paddle = true; g_tip_steps = kTipSteps; }
    if (InterlockedExchange(&g_to_auto, 0)) g_by_paddle = false;
    if (type == kTip && g_by_paddle && !request && --g_tip_steps <= 0) g_by_paddle = false;
    const int gear = real_gear(box);
    if (!request || gear < 1) return;
    const int want = gear + (request > 0 ? 1 : -1);
    if (want < 1 || want > gears(box)) return;
    if (request < 0 && rpm_in(box, want) > at<float>(box, kRedline) * at<float>(box, kUpshiftAt)) return;  // it would over-rev
    shift_to(box, want);
}

// ---- an automatic left in D --------------------------------------------------------
// The game shifts up at a share of the redline between E + 0x34 (no pedal) and + 0x3C (floored), and down when the lower gear would turn under
// + 0x30 to + 0x38: 0.95, 0.99, 0.85 and 0.85 in every car, a race car's way however light the foot. A road car's box in D shifts early for a
// light foot and late for a floored one, with its shifts down on a line well under the shifts up. No maker's chart was found: the ends of the
// line are chosen (the user, 2026-12-28) about what owners see of a dual clutch in D: up at 2000 rpm or so, down at 1100. Floored it is the
// game's own. Race boxes, manual cars and a driver on the paddles are not concerned.
constexpr float kLightUp = 0.33f, kFullUp = 0.93f;  // of the redline; between them by the pedal to the power of 1.5
constexpr float kDownLine = 0.75f;                  // of the shift up's line: where the lower gear goes back in
constexpr float kFloored = 0.95f;                   // of the pedal's travel
constexpr float kLug = 1.35f;                       // times idle: no higher gear that would turn slower
constexpr float kFootUp = 0.12f, kFootDown = 0.02f;  // a step (0.04 s): the box takes a pressed pedal quickly, a lifted one over 2 s
constexpr int kDwellUp = 15, kDwellDown = 4;        // steps after a shift before the next up, down
bool g_comfort = true;            // [gearbox] comfort
float g_foot = 0;                 // the pedal as the box takes it
int g_dwell = 0;                  // steps since the last shift

float up_line(float foot) { return kLightUp + (kFullUp - kLightUp) * foot * sqrtf(foot); }

// Called every step; whether this box shifts for comfort now.
bool in_comfort(Byte* car)
{
    const float pedal = at<float>(car, kPThrottle);
    g_foot = pedal > g_foot ? min(pedal, g_foot + kFootUp) : max(max(pedal, 0.0f), g_foot - kFootDown);
    ++g_dwell;
    const LONG type = g_car_type;
    return g_comfort && !g_off && g_wheel && (type == kAuto || type == kTip || type == kDct || type == kAmt) && !paddle_mode() && g_foot < kFloored;
}

void comfort_shift(Byte* car, Byte* box)
{
    const int gear = real_gear(box);
    if (gear < 1 || at<Byte>(box, kShifting)) return;
    const float redline = at<float>(box, kRedline), line = up_line(g_foot) * redline;
    if (gear < gears(box) && g_dwell > kDwellUp && at<float>(car, kPBrake) < kPedalRest && rpm_in(box, gear) > line &&
        rpm_in(box, gear + 1) > kLug * at<float>(box, kIdle)) {
        shift_to(box, gear + 1);
        g_dwell = 0;
    } else if (gear > 1 && g_dwell > kDwellDown && rpm_in(box, gear - 1) < kDownLine * line) {
        shift_to(box, gear - 1);
        g_dwell = 0;
    }
}

// ---- the three calls -------------------------------------------------------------

ControlsFn g_controls = reinterpret_cast<ControlsFn>(kControls);
PedalsFn g_pedals = reinterpret_cast<PedalsFn>(kPedals);
StepFn g_step = reinterpret_cast<StepFn>(kStep);
ShiftFn g_shift = reinterpret_cast<ShiftFn>(kShift);

void publish(Byte* box, int gear)
{
    const float redline = at<float>(box, kRedline);
    g_revs = redline > 0 ? at<float>(box, kRpm) / redline : 0;
    InterlockedExchange(&g_last, gear >= gears(box));
    InterlockedExchange(&g_shown, gear);
}

void __fastcall hook_controls(Byte* car, void*, Byte* controls)
{
    if (car == g_car && g_wheel && g_pulled >= 0) {  // a real handbrake: held, and the button holds it too
        const Byte pressed = at<Byte>(controls, kInHandbrake);
        const LONG on = pressed || g_pulled >= 500;
        InterlockedExchange(&g_handbrake, on);
        at<Byte>(controls, kInHandbrake) = static_cast<Byte>(on);
        g_controls(car, controls);
        at<Byte>(controls, kInHandbrake) = pressed;
        return;
    }
    if (car != g_car || !g_switch || !g_wheel) {
        g_controls(car, controls);
        return;
    }
    const Byte pressed = at<Byte>(controls, kInHandbrake);
    if (car != g_braked) {
        g_braked = car;
        g_button = pressed != 0;  // a button held at the start is no press
        g_by_wheel = true;
        InterlockedExchange(&g_handbrake, 0);
    } else if (pressed && !g_button) {
        g_before = g_handbrake;
        g_by_wheel = false;
    }
    if (pressed && !g_by_wheel) {
        g_by_wheel = GetTickCount() - static_cast<DWORD>(g_pressed_at) < kWheelPress;
        InterlockedExchange(&g_handbrake, g_by_wheel ? !g_before : 1);
    } else if (!pressed && g_button && !g_by_wheel) {
        InterlockedExchange(&g_handbrake, 0);
    }
    g_button = pressed != 0;
    at<Byte>(controls, kInHandbrake) = static_cast<Byte>(g_handbrake);
    g_controls(car, controls);
    at<Byte>(controls, kInHandbrake) = pressed;
}

void __fastcall hook_pedals(Byte* car, void*, Byte* state)
{
    g_pedals(car, state);
    if (car != g_car) {
        if (car == g_driven && ++g_away > 10) g_driven = nullptr;  // somebody else drives it now (a pause runs no steps)
        return;
    }
    if (InterlockedExchange(&g_new_car, 0)) {
        InterlockedExchange(&g_requests, 0);
        InterlockedExchange(&g_to_auto, 0);
        if (car != g_driven) {  // it stays in the gear it is in, wherever the lever is
            Byte* const box = car + kPGearbox;
            g_top = g_box.ratio[0] > at<float>(box, kRatio + 4 * kSlots) ? kSlots : kSlots + g_box.extra;  // the game's sixth
            g_in = real_gear(box);
            g_over = g_in > kSlots ? g_in - kSlots : 0;
            g_held = g_lever;
            g_by_paddle = false;
            g_driven = car;
        }
        g_away = 0;
    }
    if (at<Byte>(car, kPScripted) || at<Byte>(car, kPFrozen) || at<float>(car, kPBrake) < 0 || !lever_mode()) return;
    // The accelerator drives in the gear that is in, the brake only brakes.
    move_lever(car + kPGearbox);
    const float drive = at<float>(car, kPThrottle);
    // No pedal and under 1 m/s: the game holds the car still with its brake (0x008BC99E). Without that a parked car trembles.
    if (drive < kPedalRest && at<float>(car, kPBrake) < kPedalRest && at<float>(state, kSDrive) == 0 && at<float>(state, kSBrake) == 1) return;
    at<float>(state, kSDrive) = at<float>(car, kPDriveOut) = g_in == kReverse ? -drive : drive;
    at<float>(state, kSBrake) = at<float>(car, kPBrakeOut) = at<float>(car, kPBrake);
}

void __fastcall hook_step(Byte* box, void*, float speed, float drive, uint32_t a3, uint32_t clutch_in, uint32_t a5, float a6,
                          float a7, uint32_t a8, float a9)
{
    Byte* const car = g_car;
    if (!car || box != car + kPGearbox || at<Byte>(car, kPScripted) || at<Byte>(car, kPFrozen)) {
        g_step(box, speed, drive, a3, clutch_in, a5, a6, a7, a8, a9);
        return;
    }
    // The sixth slot holds the gear that is in, or the next one up; the game's own ratio is back after the step.
    float& slot = at<float>(box, kRatio + 4 * kSlots);
    g_top_ratio = slot;
    set_gear(box, real_gear(box));
    if (!lever_mode()) {
        take_paddles(box);
        g_step(box, speed, drive, a3, clutch_in, a5, a6, a7, a8, a9);
        slot = g_top_ratio;
        publish(box, real_gear(box));
        return;
    }
    // No shift of the game's own, and the clutch no further closed than the pedal lets it.
    at<Byte>(box, kShifting) = 0;
    at<int>(box, kShiftTimer) = 0;
    if (g_in != kNeutral) set_gear(box, g_in);
    const float limit = g_in == kNeutral ? 0.0f : 1.0f - g_pedal / 1000.0f;
    const float close = at<float>(box, kClutchClose);  // -0.1 a step
    float clutch = at<float>(box, kClutch) - close;
    if (clutch > limit) clutch = limit;
    at<float>(box, kClutch) = clutch;
    at<float>(box, kClutchClose) = 0;
    g_step(box, speed, drive, a3, limit <= 0.02f ? 1 : clutch_in, a5, a6, a7, a8, a9);
    slot = g_top_ratio;
    at<float>(box, kClutchClose) = close;
    if (at<float>(box, kClutch) > limit) at<float>(box, kClutch) = limit;
    publish(box, g_in);
}

void __fastcall hook_shift(Byte* box, void*, float a1, float a2, uint32_t a3, float a4, float a5, float a6)
{
    Byte* const car = g_car;
    if (!car || box != car + kPGearbox) {
        g_shift(box, a1, a2, a3, a4, a5, a6);
        return;
    }
    if (lever_mode()) return;
    const int gear = real_gear(box), timer = at<int>(box, kShiftTimer);
    const Byte shifting = at<Byte>(box, kShifting), opening = at<Byte>(box, kClutchOpening);
    float points[4];
    const bool comfort = in_comfort(car);
    if (comfort) {  // the game's own part is then only first gear and reverse
        static const float kNever[4] = {-1, 10, -1, 10};
        memcpy(points, box + kDownshiftAt, sizeof points);
        memcpy(box + kDownshiftAt, kNever, sizeof points);
    }
    if (gear < kSlots || g_box.extra == 0) {
        g_shift(box, a1, a2, a3, a4, a5, a6);
    } else {
        // From the sixth gear up the game sees the gears below, in and above as its fourth, fifth and sixth.
        float* const r = &at<float>(box, kRatio);
        const float fourth = r[4], fifth = r[5];
        const bool top = gear == gears(box);
        r[4] = ratio(box, gear - 1);  // before r[5], which it may read
        r[5] = ratio(box, gear);
        if (top) at<int>(box, kGears) = 5; else r[6] = ratio(box, gear + 1);
        at<int>(box, kGear) = 5;
        g_shift(box, a1, a2, a3, a4, a5, a6);
        const int seen = at<int>(box, kGear);
        r[4] = fourth;
        r[5] = fifth;
        at<int>(box, kGears) = kSlots;
        set_gear(box, seen < 4 ? seen : gear + seen - 5);
    }
    if (comfort) {
        memcpy(box + kDownshiftAt, points, sizeof points);
        if (real_gear(box) == gear) comfort_shift(car, box);
        return;
    }
    const int now = real_gear(box);
    if (now == gear || !paddle_mode()) return;
    if (g_car_type == kTip) {
        if (now > gear && at<float>(box, kRpm) >= kTipLimiter * at<float>(box, kRedline)) return;
        if (now < gear && at<float>(car, kPThrottle) >= kTipFloor) { g_by_paddle = false; return; }  // kickdown
    }
    if (gear == kReverse || now == kReverse) return;  // reverse stays on the brake pedal
    if (now < gear && g_car_type != kSeq && at<float>(box, kRpm) < 1.5f * at<float>(box, kIdle)) return;  // coming to a stop
    set_gear(box, gear);
    at<int>(box, kShiftTimer) = timer;
    at<Byte>(box, kShifting) = shifting;
    at<Byte>(box, kClutchOpening) = opening;
}

const Hook kHooks[4] = {
    {kControlsCall, reinterpret_cast<void*>(hook_controls), 5, {0xE8, 0x7B, 0x9F, 0x03, 0x00}, true},
    {kPedalsCall, reinterpret_cast<void*>(hook_pedals), 5, {0xE8, 0xDF, 0xB7, 0xFF, 0xFF}, true},
    {kStepCall, reinterpret_cast<void*>(hook_step), 5, {0xE8, 0x37, 0x4A, 0x00, 0x00}, true},
    {kShiftCall, reinterpret_cast<void*>(hook_shift), 5, {0xE8, 0xB0, 0xEE, 0xFF, 0xFF}, true},
};

// The game reads the wheel (IDirectInputDevice8::GetDeviceState, 0x008547D3) and takes the accelerator from Y and the brake from Rz,
// both 1000 released and -1000 pressed, as a Logitech has them: with a pedal on another axis half its travel, or all of it, does nothing.
// For a wheel whose pedals dsfcars-wheel.ini names they are put there.
constexpr uint32_t kDeviceState = 0x008547D3;
constexpr Byte kDeviceStateCode[8] = {0x68, 0x10, 0x01, 0x00, 0x00, 0x56, 0xFF, 0xD2};  // push 0x110; push esi; call edx
constexpr int kStateY = 4, kStateRz = 20;

void place_pedals(Byte* state)
{
    at<LONG>(state, kStateY) = 1000 - 2 * g_gas;
    at<LONG>(state, kStateRz) = 1000 - 2 * g_brake;
}

HRESULT __stdcall hook_device_state(void* device, Byte* state)
{
    using GetState = HRESULT(__stdcall*)(void*, DWORD, void*);
    const HRESULT result = reinterpret_cast<GetState>((*static_cast<void***>(device))[9])(device, 0x110, state);
    if (SUCCEEDED(result)) place_pedals(state);
    return result;
}

bool patch_device_state(uint32_t site)
{
    Byte code[8] = {0x56, 0xE8, 0, 0, 0, 0, 0x90, 0x90};  // push esi; call hook_device_state (it takes the state off the stack too)
    const uint32_t to = static_cast<uint32_t>(reinterpret_cast<uintptr_t>(hook_device_state)) - (site + 6);
    memcpy(code + 2, &to, 4);
    return patch_bytes(site, code, sizeof code, kDeviceStateCode);
}

// How the game takes the pedals of a pad (pad + 0x164): 0 not known yet, 1 both on Y (a wheel's "combined pedals"), 2 both on Rz, 3 one on each. It
// guesses once, from the first pedal it sees moved, and never again: with the accelerator pressed first and the brake's released 1000 beside it
// it takes 1 (0x00854908). In 1 the accelerator counts the other way round (pad + 0xB0: -1 accelerates, 1 brakes and reverses): released it reads -1,
// pressed 1, so the car drives off by itself and the accelerator reverses it (measured on the user's G29, 2026-12-28; it happened before this
// plugin knew wheels). So before each reading: our wheel has two pedals as soon as its Rz says anything, and any other one once the axis that
// should stand still moves.
constexpr uint32_t kPedalMode = 0x008548D5;
constexpr Byte kPedalModeCode[7] = {0x83, 0xBD, 0x64, 0x01, 0x00, 0x00, 0x00};  // cmp dword ptr [ebp + 0x164], 0
constexpr int kPadDevice = 4, kPadMode = 0x164;
enum { kModeUnknown, kModeOnY, kModeOnRz, kModeTwo };

bool our_wheel(void* device)
{
    static void* asked = nullptr;
    static bool ours = false;
    if (device == asked) return ours;
    asked = device;
    ours = false;
    using GetInfo = HRESULT(__stdcall*)(void*, void*);
    static const DWORD kSizes[] = {580, 1100};
    for (const DWORD size : kSizes) {  // DIDEVICEINSTANCEA, W: size, guidInstance, guidProduct (its first four bytes: vid, pid)
        alignas(8) Byte info[1100] = {};
        at<DWORD>(info, 0) = size;
        if (FAILED(reinterpret_cast<GetInfo>((*static_cast<void***>(device))[15])(device, info))) continue;
        ours = at<WORD>(info, 20) == g_cfg.vid && at<WORD>(info, 22) == g_cfg.pid;
        break;
    }
    return ours;
}

bool two_pedals(int mode, LONG y, LONG rz, bool ours)
{
    const auto still = [](LONG v) { return v == 0 || v == 1000 || v == -1000; };
    return ours ? rz != 0 : (mode == kModeOnY && !still(rz)) || (mode == kModeOnRz && !still(y));
}

void __cdecl pedal_mode(Byte* pad, LONG y, LONG rz)
{
    int& mode = at<int>(pad, kPadMode);
    if (mode == kModeTwo || !two_pedals(mode, y, rz, our_wheel(at<void*>(pad, kPadDevice)))) return;
    dsf_log("gearbox: the wheel has two pedals (the game's guess was %d)", mode);
    mode = kModeTwo;
}

__declspec(naked) void hook_pedal_mode()
{
    __asm {
        push dword ptr [esp + 0x24]  // Rz
        push dword ptr [esp + 0x18]  // Y (at + 0x14, one push further)
        push ebp
        call pedal_mode
        add esp, 12
        cmp dword ptr [ebp + 0x164], 0
        push 0x008548DC
        ret
    }
}

// "VID:PID" in hex; vid 0 when it is not there.
Device device_of(const char* text)
{
    unsigned vid = 0, pid = 0;
    if (sscanf_s(text, "%x:%x", &vid, &pid) != 2) return {0, 0};
    return {static_cast<int>(vid), static_cast<int>(pid)};
}

Config read_config(const char* path, Config c)
{
    const auto num = [&](const char* key, int def) { return static_cast<int>(GetPrivateProfileIntA("wheel", key, def, path)); };
    const auto button = [&](const char* key, int def, int last) { const int v = num(key, def + 1) - 1; return v >= -1 && v <= last ? v : def; };  // 0: none
    const auto device = [&](const char* key) { char text[32]; GetPrivateProfileStringA("wheel", key, "", text, sizeof text, path); return device_of(text); };
    const auto axis = [&](const char* key, Axis def) {
        char name[32];
        const auto part = [&](const char* end, int d) { _snprintf_s(name, sizeof name, _TRUNCATE, "%s_%s", key, end); return num(name, d); };
        Axis a = {part("axis", def.index + 1) - 1, part("up", def.up), part("down", def.down)};
        if (a.index > 5) a.index = -1;
        return a;
    };
    const Device wheel = device("device");
    if (wheel.vid) { c.vid = wheel.vid; c.pid = wheel.pid; }
    c.up = button("shift_up", c.up, 31);
    c.down = button("shift_down", c.down, 31);
    c.first = button("first_gear", c.first, 31 - kSlots);
    c.reverse = button("reverse", c.reverse, 31);
    c.clutch = axis("clutch", c.clutch);
    c.gas = axis("gas", c.gas);
    c.brake = axis("brake", c.brake);
    c.shifter = device("shifter");
    c.handbrake = device("handbrake");
    c.lever = axis("handbrake", c.lever);
    c.lever_button = button("handbrake_button", -1, 31);
    return c;
}

bool g_active = false;
volatile DWORD g_ticked = 0;       // when the simulation last ran: it stands still in the pause menu

}  // namespace

// Called by mod_headlights from the 120 Hz simulation tick: the car the player drives, or null.
void gearbox_player_car(uint8_t* gv)
{
    if (!g_active) return;
    g_ticked = GetTickCount();
    static HANDLE thread = nullptr;  // not from DllMain
    if (!thread) thread = CreateThread(nullptr, 0, wheel_thread, nullptr, 0, nullptr);
    Byte* car = nullptr;
    Box box = {kAuto, 0, {}};
    if (gv) {
        Byte* const component = at<Byte*>(gv, kGvComponent);
        Byte* const body = component ? at<Byte*>(component, kComponentBody) : nullptr;
        car = body ? at<Byte*>(body, kBodyPhysics) : nullptr;
        if (car && at<Byte*>(car, kPhysicsBody) != body) car = nullptr;
    }
    if (car == g_car) return;
    if (car) {
        Byte* const model = at<Byte*>(gv, kGvModel);
        Byte* const spec = model ? at<Byte*>(model, kModelSpec) : nullptr;
        const uint32_t id = spec ? at<uint32_t>(spec, kSpecId) & 0xFFF : 0;
        box = id < kModelCount ? g_boxes[id] : kUnlisted;
        static const char* const kNames[] = {"manual", "sequential", "dual clutch", "automated manual", "automatic", "automatic with paddles"};
        dsf_log("gearbox: driving model %u, %s", id, kNames[box.type]);
    }
    g_car = nullptr;
    InterlockedExchange(&g_shown, -2);
    g_box = box;
    InterlockedExchange(&g_car_type, box.type);
    InterlockedExchange(&g_new_car, 1);
    g_car = car;
}

// 'D' while a car that takes paddles shifts by itself, 'M' while the driver does; 0 for a car that is only the one or the other.
char shift_mode()
{
    const LONG t = g_car_type;
    return t == kDct || t == kAmt || t == kTip || paddles_shift_manual() ? (paddle_mode() ? 'M' : 'D') : 0;
}

bool gearbox_display(int* gear, float* revs, bool* handbrake, char* mode, bool* last)
{
    *last = g_last != 0;
    *mode = shift_mode();
    *handbrake = (g_switch || g_pulled >= 0) && g_handbrake;
    *gear = static_cast<int>(g_shown);
    *revs = g_revs;
    return g_active && g_wheel && g_car && *gear >= kNeutral && GetTickCount() - g_ticked < 200;
}

void mod_gearbox_init()
{
    load_types();
    static const Byte kRecordBytes[5] = {0xE8, 0x61, 0x80, 0x2F, 0x00};
    if (!patch_call(kRecordCall, reinterpret_cast<void*>(&hook_record), kRecordBytes)) dsf_log("gearbox: the shift animations stay the stick's");
    g_switch = cfg_bool("gearbox", "handbrake_toggle", true);
    g_comfort = cfg_bool("gearbox", "comfort", true);
    char wheel[MAX_PATH];  // written by tools/wheel_setup.py
    _snprintf_s(wheel, sizeof wheel, _TRUNCATE, "%s\\dsfcars-wheel.ini", dsf_plugin_dir());
    g_cfg = read_config(wheel, g_cfg);
    if (!hooks_match("gearbox", kHooks, 4) || !apply_hooks("gearbox", kHooks, 4)) return;
    g_active = true;
    const bool pedals = g_cfg.gas.index >= 0 && g_cfg.brake.index >= 0 && patch_device_state(kDeviceState);
    if (!patch_jmp(kPedalMode, reinterpret_cast<void*>(&hook_pedal_mode), sizeof kPedalModeCode, kPedalModeCode)) dsf_log("gearbox: the pedals are as the game guesses");
    dsf_log("gearbox: active (clutch pedal %s%s%s%s)", g_cfg.clutch.index < 0 ? "not set up" : "on", pedals ? ", pedals placed" : "",
            g_cfg.shifter.vid ? ", own shifter" : "", g_cfg.lever.index >= 0 || g_cfg.lever_button >= 0 ? ", real handbrake" : "");
}

#ifdef DSF_OFFLINE_TEST
namespace {
int g_test_handbrake = 0;
void __fastcall test_controls(Byte*, void*, Byte* controls) { g_test_handbrake = controls[kInHandbrake]; }
}  // namespace

// Runs the game's own gearbox code (Driver.exe is mapped) on a made-up car.
int mod_gearbox_selftest()
{
    int errors = 0;
    const auto check = [&](bool ok, int line) { if (!ok) { ++errors; printf("gearbox selftest: line %d\n", line); } };
#define GB(x) check((x), __LINE__)
    char media[60];
    GB(media_of("3 dsfcars\\cars\\forza.fh1.BMW_M3E30_91\\car.sp", media, sizeof media) && !strcmp(media, "BMW_M3E30_91"));
    GB(!media_of("3 dsfcars\\cars\\car.sp", media, sizeof media));
    const Named names[] = {{"AUD_R8", {kSeq, 0, {}}}, {"AUD_R8GT_11", {kAmt, 0, {}}}};
    GB(box_of(names, 2, "aud_r8gt_11").type == kAmt && box_of(names, 2, "AUD_R8GT_11_police").type == kAmt);
    GB(box_of(names, 2, "AUD_R8GTSpyder_12").type == kManual && box_of(names, 2, "AUD_R8_08").type == kSeq);
    Box line;
    GB(parse_line("BUG_Veyron_09\tdct\t0.91\n", media, sizeof media, line) && line.type == kDct && line.extra == 1 && line.ratio[0] == .91f);
    GB(parse_line("#5\tauto\n", media, sizeof media, line) && line.type == kAuto && line.extra == 0);
    GB(!parse_line("# car: the media name\n", media, sizeof media, line));

    Config c = g_cfg;
    GB(lever_gear(0, c) == kNeutral && lever_gear(1u << 12, c) == 1 && lever_gear(1u << 17, c) == 6 && lever_gear(1u << 18, c) == kReverse);
    GB(pedal_position(65535, c.clutch) == 0 && pedal_position(0, c.clutch) == 1000 && abs(pedal_position(32768, c.clutch) - 500) < 2);

    // Another wheel's file: pedals on Z and R that go up as they are pressed, a shifter and a handbrake of their own.
    char ini[MAX_PATH];
    GetTempPathA(sizeof ini, ini);
    strcat_s(ini, "dsf-wheel-test.ini");
    if (FILE* f = nullptr; !fopen_s(&f, ini, "w") && f) {
        fputs("[wheel]\ndevice=044F:B66E\nclutch_axis=0\ngas_axis=3\ngas_up=0\ngas_down=65535\nbrake_axis=4\nbrake_up=0\nbrake_down=1000\n"
              "shifter=044F:B660\nfirst_gear=1\nreverse=8\nshift_up=2\nshift_down=1\nhandbrake=1234:0001\nhandbrake_axis=1\nhandbrake_up=100\n"
              "handbrake_down=900\n", f);
        fclose(f);
    }
    const Config t = read_config(ini, g_cfg);
    DeleteFileA(ini);
    GB(t.vid == 0x044F && t.pid == 0xB66E && t.up == 1 && t.down == 0 && t.first == 0 && t.reverse == 7 && t.clutch.index == -1);
    GB(t.gas.index == 2 && t.brake.index == 3 && t.brake.down == 1000 && t.shifter.pid == 0xB660 && t.handbrake.vid == 0x1234);
    GB(t.lever.index == 0 && t.lever.down == 900 && t.lever_button == -1 && lever_gear(1u << 7, t) == kReverse);
    Config none = t;
    none.first = none.reverse = -1;
    GB(lever_gear(~0u, none) == kNeutral && !is_down(~0u, -1));
    GB(g_cfg.gas.index == -1 && g_cfg.shifter.vid == 0 && g_cfg.lever_button == -1);  // the G29 stays as it was
    JOYINFOEX j = {};
    j.dwZpos = 65535, j.dwRpos = 500, j.dwXpos = 500;
    GB(axis_position(j, t.gas, 0.01f) == 1000 && axis_position(j, t.brake, 0.01f) == 500 && handbrake_position(j, t) == 500);

    // The pedals where the game reads them: released 1000, down -1000, half in the middle.
    LONG dev[68] = {};
    g_gas = 1000; g_brake = 0;
    place_pedals(reinterpret_cast<Byte*>(dev));
    GB(dev[1] == -1000 && dev[5] == 1000 && dev[0] == 0 && dev[2] == 0);
    g_gas = g_brake = 0;
    // The game's guess about the pedals, through its own reading of a wheel (0x00854680): pad + 0xB0 is -1 (accelerator) to 1 (brake).
    {
        alignas(16) static Byte pad[0x200];
        static DWORD id;
        static LONG wheel_y, wheel_rz;
        struct Wheel {  // as COM has it: stdcall
            static HRESULT __stdcall state(void*, DWORD size, void* to)
            {
                memset(to, 0, size);
                at<LONG>(to, kStateY) = wheel_y, at<LONG>(to, kStateRz) = wheel_rz;
                return S_OK;
            }
            static HRESULT __stdcall info(void*, void* to) { at<DWORD>(to, 20) = id; return S_OK; }
            static HRESULT __stdcall poll(void*) { return S_OK; }
        };
        static void* table[32];
        table[9] = reinterpret_cast<void*>(&Wheel::state);
        table[15] = reinterpret_cast<void*>(&Wheel::info);
        table[25] = reinterpret_cast<void*>(&Wheel::poll);
        static void* devices[2] = {table, table};
        const auto wheel = [&](int which, DWORD product, int mode) {
            id = product;
            at<void*>(pad, kPadDevice) = &devices[which];
            at<Byte>(pad, 0xA8) = 1;
            at<int>(pad, kPadMode) = mode;
        };
        const auto read = [&](LONG y, LONG rz) {
            wheel_y = y, wheel_rz = rz;
            using Read = bool(__thiscall*)(void*, bool);
            GB(reinterpret_cast<Read>(0x00854680)(pad, true));
            return at<float>(pad, 0xB0);
        };
        const Config was = g_cfg;
        g_cfg.vid = 0x046D, g_cfg.pid = 0xC24F;
        wheel(0, 0xC24F046D, kModeUnknown);
        GB(read(0, 0) == 0 && at<int>(pad, kPadMode) == kModeUnknown);  // nothing from the wheel yet
        GB(read(-400, 1000) < -0.6f && at<int>(pad, kPadMode) == kModeTwo);  // the accelerator first, where the game says 1
        GB(fabsf(read(1000, 1000)) < 0.01f && read(1000, -1000) > 0.9f);     // no foot: nothing; the brake
        wheel(0, 0xC24F046D, kModeOnY);  // it has guessed wrong already
        GB(fabsf(read(867, 1000)) < 0.1f);  // (-0.87, the accelerator nearly floored, in the user's game)
        wheel(1, 0x1234044F, kModeUnknown);  // another wheel: the game's guess, until its brake moves
        GB(read(-400, 1000) > 0 && at<int>(pad, kPadMode) == kModeOnY && read(1000, 1000) < -0.9f);  // (the bug, as it was)
        GB(read(1000, 640) > 0 && at<int>(pad, kPadMode) == kModeTwo && fabsf(read(1000, 1000)) < 0.01f);
        wheel(1, 0x1234044F, kModeOnY);  // combined pedals: the other axis stands still
        GB(read(-700, 0) > 0.6f && read(700, 0) < -0.6f && at<int>(pad, kPadMode) == kModeOnY);
        g_cfg = was;
    }
    GB(bytes_equal(kDeviceState, kDeviceStateCode, sizeof kDeviceStateCode));

    alignas(16) static Byte car[0x1400], state[0x100];
    Byte* const box = car + kPGearbox;
    const auto fresh = [&](Type type) {
        memset(car, 0, sizeof car);
        const struct { int off; float v; } kValues[] = {  // the Alfa 8C's (vedit model_125), five of its gears
            {0x00, 400}, {0x04, 650}, {0x08, 8000}, {0x10, -.3f}, {0x14, .3115f}, {0x18, .478f}, {0x1C, .6405f}, {0x20, .7839f},
            {0x24, .9081f}, {0x30, .85f}, {0x34, .95f}, {0x38, .85f}, {0x3C, .95f}, {0x40, 0}, {0x44, .35f}, {0x48, .2392f},
            {0x4C, .011f}, {0x50, .01f}, {0x54, .2f}, {0x5C, .006f}, {0x64, .002f}, {0x68, .9f}, {0x6C, 1}, {0x70, -.1f},
            {0x78, .6f}, {0x7C, .5578f}, {0x80, .7f}, {0x84, 5}, {0x88, 4}, {0x94, 650}};
        for (const auto& v : kValues) at<float>(box, v.off) = v.v;
        at<int>(box, kGears) = 5;
        at<Byte>(box, 0x2C) = 1;
        at<int>(box, kShiftSteps) = 5;
        at<int>(box, kGear) = 1;
        g_box = {static_cast<uint8_t>(type), 0, {}};
        g_car_type = type;
        g_new_car = 1;
        g_driven = nullptr;
        g_car = car;
        g_lever = kNeutral;
        g_pedal = g_requests = g_to_auto = g_off = 0;
        g_lever_used = g_paddle_used = 1;
        g_clutch_seen = kReleased | kPressed;
        g_rest_steps = 0;
        g_cfg = c;
    };
    const auto step = [&](float speed, float throttle, float brake) {
        at<float>(car, kPThrottle) = throttle;
        at<float>(car, kPBrake) = brake;
        at<float>(box, 0x9C) = speed / (.35f * .2392f * kRadPerRpm);  // the driveline turns with the wheels
        hook_pedals(car, nullptr, state);
        hook_step(box, nullptr, speed, at<float>(state, kSDrive), 0, 0, 1, 1, 0, 0, 0);
    };

    // The hooks sit at the three calls.
    for (const Hook& h : kHooks) GB(*reinterpret_cast<const Byte*>(h.va) == 0xE8 && !bytes_equal(h.va, h.old, 5));

    // A car that is taken over stays in its gear, whatever the lever says, until the lever moves; over a pause it keeps its state.
    fresh(kManual);
    at<int>(box, kGear) = 3;
    g_lever = 5;
    for (int i = 0; i < 5; ++i) step(20, .5f, 0);
    GB(g_in == 3 && at<int>(box, kGear) == 3 && g_shown == 3);
    g_lever = kNeutral;
    step(20, 0, 0);
    GB(g_in == kNeutral);
    g_new_car = 1;  // a pause
    step(20, 0, 0);
    GB(g_in == kNeutral);
    g_car = nullptr;  // away: the game drives it
    for (int i = 0; i < 12; ++i) step(20, .3f, 0);
    g_car = car;
    g_new_car = 1;
    step(20, .3f, 0);
    GB(g_in == at<int>(box, kGear) && g_in > 0);

    // The lever in neutral when the drive starts, then moved.
    const auto take_lever = [&] {
        fresh(kManual);
        step(0, 0, 0);
        g_held = kNotHeld;
        step(0, 0, 0);
    };

    // Neutral: the engine revs, the clutch stays open, the brake never becomes a drive.
    take_lever();
    for (int i = 0; i < 50; ++i) step(0, 0.8f, 0);
    GB(at<float>(box, kClutch) == 0 && at<float>(box, kRpm) > 2000);
    step(0, 0, 1);
    GB(at<float>(state, kSDrive) == 0 && at<float>(state, kSBrake) == 1 && at<int>(box, kGear) == 1);
    // Nearly still and no pedal pressed: the game's own hold stays, in neutral and in gear; the accelerator or some speed ends it.
    const auto held = [&](float speed, float throttle) {
        at<float>(car, 0x2C) = speed;  // the velocity along the car's axis (0x4C)
        at<float>(car, 0x4C) = 1;
        step(speed, throttle, 0);
        at<float>(car, 0x2C) = at<float>(car, 0x4C) = 0;
        return at<float>(state, kSDrive) == 0 && at<float>(state, kSBrake) == 1;
    };
    GB(held(0, 0) && held(0.5f, 0) && held(-0.5f, 0) && !held(0, 0.5f) && !held(5, 0));
    // A gear goes in with the clutch down only, and follows the pedal back up.
    g_lever = 1;
    step(0, 0.3f, 0);
    GB(g_in == kNeutral && at<float>(box, kClutch) == 0);
    g_pedal = 1000;
    step(0, 0.3f, 0);
    GB(g_in == 1 && at<float>(box, kClutch) == 0);
    g_pedal = 500;
    for (int i = 0; i < 20; ++i) step(15, 0.8f, 0);
    GB(fabsf(at<float>(box, kClutch) - 0.5f) < 0.02f);
    g_pedal = 0;
    for (int i = 0; i < 20; ++i) step(15, 0.8f, 0);
    GB(at<float>(box, kClutch) > 0.98f && at<float>(box, kClutchClose) == -.1f);
    // No shift of its own at any speed; a gear the car does not have is neutral.
    for (int i = 0; i < 40; ++i) step(35, 1, 0);
    GB(at<int>(box, kGear) == 1);
    g_pedal = 1000; g_lever = 3;
    step(20, 0.5f, 0);
    GB(g_in == 3 && at<int>(box, kGear) == 3);
    g_lever = 6;
    step(20, 0.5f, 0);
    GB(g_in == kNeutral);
    // Reverse: locked out while rolling, then driven with the accelerator.
    g_lever = kReverse;
    step(20, 0, 0);
    GB(g_in == kNeutral);
    for (int i = 0; i < 2; ++i) step(0, 0, 0);
    GB(g_in == kReverse);
    g_pedal = 0;
    step(0, 0.7f, 0);
    GB(at<int>(box, kGear) == 0 && at<float>(state, kSDrive) == -0.7f);

    // Sequential: a pull is a gear, no pull is none, and a pull that would over-rev does nothing.
    fresh(kSeq);
    for (int i = 0; i < 40; ++i) step(17, 1, 0);
    GB(at<int>(box, kGear) == 1);
    g_requests = 1;
    step(17, 1, 0);
    GB(at<int>(box, kGear) == 2);
    for (int i = 0; i < 40; ++i) step(27, 1, 0);
    GB(at<int>(box, kGear) == 2 && at<Byte>(box, kShifting) == 0);
    g_requests = -1;
    step(27, 1, 0);
    GB(at<int>(box, kGear) == 2);

    // Dual clutch: automatic until a paddle, manual after it, automatic again after a long pull.
    fresh(kDct);
    for (int i = 0; i < 60; ++i) step(40, 1, 0);
    const int automatic = at<int>(box, kGear);
    GB(automatic > 2);
    g_requests = 1;
    step(40, 1, 0);
    GB(g_by_paddle && at<int>(box, kGear) == automatic + 1 && shift_mode() == 'M');
    g_to_auto = 1;
    step(40, 1, 0);
    GB(!g_by_paddle && shift_mode() == 'D');

    // A wheel without a lever: a manual car is automatic until a paddle, then holds its gear, and needs no clutch pedal.
    fresh(kManual);
    g_lever_used = 0;
    g_clutch_seen = 0;
    for (int i = 0; i < 60; ++i) step(40, 1, 0);
    const int by_itself = at<int>(box, kGear);
    GB(by_itself > 2 && shift_mode() == 'D');
    for (int i = 0; i < 60; ++i) step(20, 0.5f, 0);
    const int slower = at<int>(box, kGear);
    g_requests = 1;
    for (int i = 0; i < 40; ++i) step(20, 0.5f, 0);
    GB(at<int>(box, kGear) == slower + 1 && shift_mode() == 'M' && at<float>(box, kClutch) > 0.9f);
    g_to_auto = 1;
    step(20, 0.5f, 0);
    GB(shift_mode() == 'D');
    g_paddle_used = 0;  // neither lever nor paddles: the game's automatic
    for (int i = 0; i < 60; ++i) step(40, 1, 0);
    GB(at<int>(box, kGear) == by_itself && shift_mode() == 0 && (g_last != 0) == (by_itself == gears(box)));

    // A wheel without paddles: the lever's gear goes into a dual clutch car, not when it would over-rev, and neutral gives it back.
    fresh(kDct);
    g_cfg.up = g_cfg.down = -1;
    g_paddle_used = 0;
    for (int i = 0; i < 60; ++i) step(40, 1, 0);
    GB(at<int>(box, kGear) == by_itself && shift_mode() == 'D');
    g_lever = 1;
    for (int i = 0; i < 5; ++i) step(40, 0.5f, 0);
    GB(at<int>(box, kGear) == by_itself);
    g_lever = 2;
    for (int i = 0; i < 40; ++i) step(20, 0.5f, 0);
    GB(at<int>(box, kGear) == 2 && shift_mode() == 'M');
    g_lever = kNeutral;
    for (int i = 0; i < 10; ++i) step(20, 0.5f, 0);
    GB(shift_mode() == 'M');  // only passing through
    for (int i = 0; i < 20; ++i) step(20, 0.5f, 0);
    GB(shift_mode() == 'D');
    fresh(kSeq);  // a race car keeps the gear
    g_cfg.up = g_cfg.down = -1;
    step(20, 0.5f, 0);
    g_lever = 2;
    for (int i = 0; i < 40; ++i) step(20, 0.5f, 0);
    g_lever = kNeutral;
    for (int i = 0; i < 60; ++i) step(27, 1, 0);
    GB(at<int>(box, kGear) == 2);
    g_cfg = c;

    // No clutch pedal: the lever's gear goes in at once and the clutch closes over some steps.
    take_lever();
    g_clutch_seen = 0;
    g_lever = 1;
    step(5, 0.3f, 0);
    GB(g_in == 1 && at<float>(box, kClutch) < 0.5f);
    for (int i = 0; i < 20; ++i) step(5, 0.8f, 0);
    GB(at<float>(box, kClutch) > 0.98f);
    clutch_input(1000);  // an axis that only stands at its end is no pedal
    GB(g_pedal == 0);
    clutch_input(0);
    clutch_input(700);
    GB(g_pedal == 700 && g_clutch_seen == (kReleased | kPressed));

    // An automatic with paddles: the pulled gear is held for 8 s, then it shifts by itself again; the floored pedal ends it at once.
    fresh(kTip);
    for (int i = 0; i < 80; ++i) step(40, 0.5f, 0);
    const int cruise = at<int>(box, kGear);
    GB(cruise > 1 && cruise < gears(box) && !g_by_paddle);
    g_requests = 1;
    step(40, 0.5f, 0);
    for (int i = 0; i < 150; ++i) step(40, 0.5f, 0);
    GB(g_by_paddle && at<int>(box, kGear) == cruise + 1);
    for (int i = 0; i < 80; ++i) step(40, 0.5f, 0);
    GB(!g_by_paddle);
    g_requests = 1;
    step(18, 0.5f, 0);
    for (int i = 0; i < 40; ++i) step(18, 1, 0);
    GB(!g_by_paddle && at<int>(box, kGear) <= cruise);

    // Eight gears in six slots: the real sixth and seventh between the fifth and the top gear, in every mode.
    float road = 5;
    const auto eight = [&](Type type) {
        fresh(type);
        at<int>(box, kGears) = 6;
        at<float>(box, 0x28) = 1.3f;
        g_box.extra = 2;
        g_box.ratio[0] = 1.02f;
        g_box.ratio[1] = 1.15f;
        road = 5;
    };
    const auto settle = [&](float speed) {  // as a car does: up to the speed, not at once
        for (; road < speed; road += .25f) step(road, 1, 0);
        for (int i = 0; i < 40; ++i) step(speed, 1, 0);
        return real_gear(box);
    };
    eight(kAuto);
    const float slot = at<float>(box, 0x28);
    GB(settle(52) == 5);
    GB(settle(62) == 6 && fabsf(at<float>(box, kRpm) - 62 / (1.02f * .35f * .2392f * kRadPerRpm)) < 150);
    GB(settle(74) == 7 && at<int>(box, kGear) == 6);
    GB(settle(85) == 8 && fabsf(at<float>(box, kRpm) - 85 / (1.3f * .35f * .2392f * kRadPerRpm)) < 150);
    GB(at<float>(box, 0x28) == slot && at<float>(box, 0x20) == .7839f && at<float>(box, 0x24) == .9081f && at<int>(box, kGears) == 6);
    for (float v = 85; v > 20; v -= .5f) step(v, 0, .3f);
    GB(real_gear(box) < 6);
    eight(kSeq);
    settle(20);
    for (int want = 2; want <= 9; ++want) {
        g_requests = 1;
        for (int i = 0; i < 12; ++i) step(15 + 6.0f * (want > 8 ? 8 : want), 1, 0);
        GB(real_gear(box) == (want > 8 ? 8 : want));
        if (errors) break;
    }
    g_requests = -1;
    for (int i = 0; i < 12; ++i) step(63, 1, 0);
    GB(real_gear(box) == 7);
    eight(kManual);
    step(0, 0, 0);
    g_held = kNotHeld;
    g_pedal = 1000;
    g_lever = 6;
    step(50, 0, 0);
    GB(g_in == 6);
    g_pedal = 0;
    for (int press = 1; press <= 3; ++press) {
        g_requests = 1;
        step(50, .5f, 0);
        GB(g_in == (press > 2 ? 8 : 6 + press) && real_gear(box) == g_in);
    }
    g_pedal = 1000;
    g_lever = 5;
    step(50, .5f, 0);
    GB(real_gear(box) == 5 && at<float>(box, 0x28) == slot && g_shown == 5);
    g_lever = kNeutral;
    step(50, 0, 0);
    GB(g_shown == kNeutral && g_revs > 0);

    // A seventh gear above the game's sixth.
    eight(kAuto);
    g_box.extra = 1;
    g_box.ratio[0] = 1.3f;
    at<float>(box, 0x28) = .98f;
    GB(settle(64) == 6 && fabsf(at<float>(box, kRpm) - 64 / (.98f * .35f * .2392f * kRadPerRpm)) < 150);
    GB(settle(80) == 7 && fabsf(at<float>(box, kRpm) - 80 / (1.3f * .35f * .2392f * kRadPerRpm)) < 150 && at<float>(box, 0x28) == .98f);

    // The driver's hand: paddles for the boxes that have them, still in an automatic, and an animation of the car's own stays.
    Byte record[kVsctSize] = {}, copy[kVsctSize];
    GB(shift_record(record, kManual, copy) == record && shift_record(nullptr, kAmt, copy) == nullptr);
    static const int kPaddled[] = {kSeq, kDct, kAmt}, kStill[] = {kAuto, kTip};
    for (const int type : kPaddled) {
        Byte* const got = shift_record(record, type, copy);
        GB(got == copy && got[kVsctUp] == 5 && got[kVsctDown] == 3 && got[kVsctAuto] == 0);
    }
    for (const int type : kStill) GB(shift_record(record, type, copy)[kVsctAuto] == 1 && copy[kVsctUp] == 0);
    record[kVsctUp] = record[kVsctDown] = 6;
    GB(shift_record(record, kAmt, copy) == record);

    // Switched off, and another car: the game's own.
    fresh(kManual);
    g_off = 1;
    for (int i = 0; i < 60; ++i) step(40, 1, 0);
    GB(at<int>(box, kGear) > 2);
    fresh(kManual);
    g_car = nullptr;
    for (int i = 0; i < 60; ++i) step(40, 1, 0);
    GB(at<int>(box, kGear) > 2);

    // Left in D: early shifts for a light foot, the game's own for a floored one, no hunting, a kickdown, and down again on the way to a stop.
    g_wheel = 1;
    static const Type kInD[] = {kAuto, kTip, kDct, kAmt};
    static const float kFeet[] = {0.2f, 0.4f, 0.6f, 0.8f, 1.0f};
    for (const Type type : kInD) {
        float last = 0;
        for (const float foot : kFeet) {
            fresh(type);
            g_foot = 0;
            float speed = 1, least = 9, most = 0;
            for (int i = 0; i < 25; ++i) step(speed, foot, 0);
            for (int i = 0; i < 4000 && at<int>(box, kGear) < 5; ++i) {
                const int was = at<int>(box, kGear);
                const float share = rpm_in(box, was) / 8000;
                step(speed += 0.01f + 0.08f * foot, foot, 0);
                if (at<int>(box, kGear) < was) ++errors;
                if (at<int>(box, kGear) > was && was > 1) least = min(least, share), most = max(most, share);
            }
            GB(at<int>(box, kGear) == 5 && least > last && most < 1.02f && (foot == 1 ? least > 0.88f : fabsf(least - up_line(foot)) < 0.04f));
            dsf_log("gearbox: type %d, pedal %.1f: up at %.2f to %.2f of the redline", type, foot, least, most);
            last = least;
        }
        // A steady speed: one gear, whatever the pedal does a little of.
        fresh(type);
        g_foot = 0;
        for (int i = 0; i < 200; ++i) step(20, 0.25f, 0);
        const int cruise = at<int>(box, kGear);
        int shifts = 0;
        for (int i = 0; i < 500; ++i) {
            const int was = at<int>(box, kGear);
            step(20, 0.25f + 0.05f * (i / 25 % 2), 0);
            shifts += at<int>(box, kGear) != was;
        }
        GB(cruise >= 3 && shifts == 0 && at<int>(box, kGear) == cruise);
        for (int i = 0; i < 25; ++i) step(20, 1, 0);  // floored: down within a second
        const int kicked = at<int>(box, kGear);
        GB(kicked < cruise);
        dsf_log("gearbox: type %d at 72 km/h: gear %d, floored %d", type, cruise, kicked);
        for (float speed = 20; speed > 0; speed -= 0.1f) step(speed, 0, 0.5f);
        for (int i = 0; i < 25; ++i) step(0, 0, 0.0f);
        GB(at<int>(box, kGear) <= 1);
        GB(at<float>(box, kDownshiftAt) == .85f && at<float>(box, kUpshiftAt) == .95f && at<float>(box, 0x3C) == .95f);
    }
    g_comfort = false;
    fresh(kAuto);
    for (int i = 0; i < 200; ++i) step(20, 0.25f, 0);
    dsf_log("gearbox: the game's own at 72 km/h, a light foot: gear %d", at<int>(box, kGear));
    g_comfort = true;
    fresh(kSeq);
    g_wheel = 0;

    // The handbrake: one press puts it on, the next takes it off; another car starts without it.
    fresh(kManual);
    static Byte controls[0x20], other[0x1400];
    const auto real = g_controls;
    g_controls = reinterpret_cast<ControlsFn>(&test_controls);
    const auto brake = [&](Byte* c, int button) { controls[kInHandbrake] = static_cast<Byte>(button); hook_controls(c, nullptr, controls); return g_test_handbrake; };
    g_wheel = 1;
    g_braked = nullptr;
    g_pressed_at = static_cast<LONG>(GetTickCount());  // pressed on the wheel
    GB(brake(car, 0) == 0 && brake(car, 1) == 1 && brake(car, 1) == 1 && brake(car, 0) == 1 && controls[kInHandbrake] == 0);
    GB(brake(car, 1) == 0 && brake(car, 0) == 0 && brake(car, 1) == 1 && brake(car, 0) == 1);
    GB(brake(other, 1) == 1 && brake(other, 0) == 0);  // not the player's: as it was
    // A controller's button while the wheel is plugged in: held; it also takes off what the wheel put on.
    g_pressed_at = static_cast<LONG>(GetTickCount() - 1000);
    GB(brake(car, 1) == 1 && brake(car, 1) == 1 && brake(car, 0) == 0 && brake(car, 0) == 0 && brake(car, 1) == 1 && brake(car, 0) == 0);
    g_pressed_at = static_cast<LONG>(GetTickCount());
    GB(brake(car, 1) == 1 && brake(car, 0) == 1);
    GB(other_buttons(1u << 4 | 1u << 5 | 0x3Fu << 12 | 1u << 18, g_cfg) == 0 && other_buttons(1u, g_cfg) == 1);
    g_car = other;
    GB(brake(other, 0) == 0);
    g_pulled = 900;
    GB(brake(other, 0) == 1);  // a real handbrake is held, not switched
    g_pulled = 100;
    GB(brake(other, 0) == 0 && brake(other, 1) == 1 && brake(other, 0) == 0);
    g_pulled = -1;
    g_wheel = 0;
    GB(brake(other, 1) == 1 && brake(other, 0) == 0);  // no wheel: held, as in the game
    g_controls = real;

    // The paddles: a press is one request, a hold goes back to automatic, both turn it off.
    fresh(kDct);
    Buttons s = {};
    const uint32_t up = 1u << g_cfg.up, down = 1u << g_cfg.down;
    wheel_input(s, up, 100);
    GB(g_requests == 0);
    wheel_input(s, 0, 110);
    wheel_input(s, up, 120);
    wheel_input(s, up, 500);
    GB(g_requests == 1 && !g_to_auto);
    wheel_input(s, up, 930);
    GB(g_to_auto);
    wheel_input(s, up | down, 1000);
    wheel_input(s, up | down, 2100);
    GB(g_off == 1);
    wheel_input(s, up | down, 9000);
    GB(g_off == 1);

    g_car = nullptr;
    g_off = g_requests = g_lever_used = g_paddle_used = g_to_auto = 0;
#undef GB
    return errors;
}
#endif
