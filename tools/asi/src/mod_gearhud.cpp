// The gear the player's car is in, drawn left of the HUD's damage bar: 1 to 8, N or R. White, turning green towards the best
// point to shift up, red at the limiter.
// Only while a steering wheel is connected and the player drives (mod_gearbox publishes both; pause, Shift, cutscenes: nothing).
//
// Drawn over the finished frame in IDirect3DDevice9::Present. The device is reached through Driver.exe's one import of
// Direct3DCreate9 (IAT 0x00DC95B0, called through the thunk 0x00CE4E78): the slot is wrapped, then CreateDevice in the
// IDirect3D9 vtable, then Present in the device's. Each wrapper calls what it found there, so other plugins' hooks stay.
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <d3d9.h>

#include <initializer_list>
#include <math.h>
#include <stdint.h>
#include <string.h>

#include "patch.h"
#include "shared.h"

namespace {

constexpr uint32_t kCreateImport = 0x00DC95B0;
constexpr int kCreateDeviceSlot = 16, kPresentSlot = 17;

// On the HUD's 1280 x 720 canvas the damage bar (2d_cardamage_front) starts at x 977.5 and spans y 629 to 655
// (research/cockpit.md, "Exact driving HUD keep-out"). The letter stands on the bar's lower edge, left of it.
constexpr float kRight = 966.0f, kBottom = 654.0f, kWidth = 22.0f, kHeight = 36.0f, kStroke = 5.0f, kSlant = 0.14f;
// Shares of the redline, chosen (the user, 2026-12-27: from 65 to 70%, red at the most): the colour starts to change, is green (the
// automatic itself shifts at 0.95, p183), is red (the limiter holds the engine about the redline).
constexpr float kGreenFrom = 0.65f, kGreenAt = 0.92f, kRedAt = 0.98f;
constexpr D3DCOLOR kWhite = 0xFFF2F2F2, kGreen = 0xFF28E048, kRed = 0xFFFF2418;

using CreateFn = IDirect3D9*(WINAPI*)(UINT);
using CreateDeviceFn = HRESULT(__stdcall*)(IDirect3D9*, UINT, D3DDEVTYPE, HWND, DWORD, D3DPRESENT_PARAMETERS*, IDirect3DDevice9**);
using PresentFn = HRESULT(__stdcall*)(IDirect3DDevice9*, const RECT*, const RECT*, HWND, const RGNDATA*);
CreateFn g_create = nullptr;
CreateDeviceFn g_create_device = nullptr;
PresentFn g_present = nullptr;

struct Line { signed char x0, y0, x1, y1; };  // on a 2 x 4 grid, y down

// The strokes of each sign; a line of zeros ends it.
constexpr int kMaxLines = 5;
const Line kSigns[10][kMaxLines + 1] = {
    {{0, 4, 0, 0}, {0, 0, 2, 0}, {2, 0, 2, 2}, {2, 2, 0, 2}, {1, 2, 2, 4}},  // R
    {{0, 1, 1, 0}, {1, 0, 1, 4}},                                            // 1
    {{0, 0, 2, 0}, {2, 0, 2, 2}, {2, 2, 0, 2}, {0, 2, 0, 4}, {0, 4, 2, 4}},  // 2
    {{0, 0, 2, 0}, {2, 0, 2, 4}, {0, 2, 2, 2}, {0, 4, 2, 4}},                // 3
    {{0, 0, 0, 2}, {0, 2, 2, 2}, {2, 0, 2, 4}},                              // 4
    {{2, 0, 0, 0}, {0, 0, 0, 2}, {0, 2, 2, 2}, {2, 2, 2, 4}, {2, 4, 0, 4}},  // 5
    {{2, 0, 0, 0}, {0, 0, 0, 4}, {0, 4, 2, 4}, {2, 4, 2, 2}, {2, 2, 0, 2}},  // 6
    {{0, 0, 2, 0}, {2, 0, 1, 4}},                                            // 7
    {{0, 0, 2, 0}, {0, 0, 0, 4}, {2, 0, 2, 4}, {0, 2, 2, 2}, {0, 4, 2, 4}},  // 8
    {{0, 4, 0, 0}, {0, 0, 2, 4}, {2, 4, 2, 0}},                              // N
};

struct Vertex { float x, y, z, w; D3DCOLOR colour; };
constexpr DWORD kFormat = D3DFVF_XYZRHW | D3DFVF_DIFFUSE;
constexpr int kMaxVertices = kMaxLines * 30 * 2;

// One stroke as two triangles, with a one pixel wide fading edge on each of its four sides.
int stroke(Vertex* out, float x0, float y0, float x1, float y1, float half, D3DCOLOR colour)
{
    const float dx = x1 - x0, dy = y1 - y0, len = sqrtf(dx * dx + dy * dy);
    if (len == 0) return 0;
    const float ux = dx / len, uy = dy / len;
    float in[4][2], edge[4][2];
    for (int i = 0; i < 4; ++i) {
        const float along = i == 0 || i == 3 ? -1.0f : 1.0f, side = i < 2 ? -1.0f : 1.0f;
        const float cx = along < 0 ? x0 : x1, cy = along < 0 ? y0 : y1;
        for (int k = 0; k < 2; ++k) {
            const float r = half + k;  // the ends reach half a stroke past the points: the corners close
            float* p = k ? edge[i] : in[i];
            p[0] = cx + ux * along * r - uy * side * r;
            p[1] = cy + uy * along * r + ux * side * r;
        }
    }
    int n = 0;
    const auto put = [&](const float* p, D3DCOLOR c) { out[n++] = {p[0], p[1], 0.0f, 1.0f, c}; };
    for (int i : {0, 1, 2, 0, 2, 3}) put(in[i], colour);
    const D3DCOLOR clear = colour & 0x00FFFFFF;
    for (int i = 0; i < 4; ++i) {
        const int j = (i + 1) % 4;
        put(in[i], colour); put(in[j], colour); put(edge[j], clear);
        put(in[i], colour); put(edge[j], clear); put(edge[i], clear);
    }
    return n;
}

D3DCOLOR colour_at(float revs)
{
    if (revs >= kRedAt) return kRed;
    float t = (revs - kGreenFrom) / (kGreenAt - kGreenFrom);
    t = t < 0 ? 0 : t > 1 ? 1 : t;
    D3DCOLOR out = 0xFF000000;
    for (int shift = 0; shift < 24; shift += 8) {
        const float a = static_cast<float>(kWhite >> shift & 255), b = static_cast<float>(kGreen >> shift & 255);
        out |= static_cast<D3DCOLOR>(a + (b - a) * t + 0.5f) << shift;
    }
    return out;
}

// The sign and its shadow for a back buffer of this size. gear: 0 reverse, 1 to 8, -1 neutral.
int build_sign(Vertex* out, int gear, float revs, float width, float height)
{
    if (gear < -1 || gear > 8) return 0;
    const Line* sign = kSigns[gear < 0 ? 9 : gear];
    const float s = height / 720.0f, left = width / 2 + (kRight - kWidth - 640.0f) * s, top = (kBottom - kHeight) * s;
    const float half = kStroke / 2 * s, w = kWidth * s - 2 * half, h = kHeight * s - 2 * half;
    const D3DCOLOR front = gear > 0 ? colour_at(revs) : kWhite;
    int n = 0;
    for (int pass = 0; pass < 2; ++pass) {
        const float shift = pass ? 0.0f : 1.5f * s;
        for (const Line* l = sign; l->x0 | l->y0 | l->x1 | l->y1; ++l) {
            const auto x = [&](int gx, int gy) { return left + half + shift + w * gx / 2.0f + (h - h * gy / 4.0f) * kSlant; };
            const auto y = [&](int gy) { return top + half + shift + h * gy / 4.0f; };
            n += stroke(out + n, x(l->x0, l->y0), y(l->y0), x(l->x1, l->y1), y(l->y1), half, pass ? front : 0xB0000000);
        }
    }
    return n;
}

void draw(IDirect3DDevice9* device)
{
    int gear;
    float revs;
    if (!gearbox_display(&gear, &revs)) return;
    IDirect3DSurface9 *back = nullptr, *target = nullptr, *depth = nullptr;
    IDirect3DStateBlock9* state = nullptr;
    if (FAILED(device->GetBackBuffer(0, 0, D3DBACKBUFFER_TYPE_MONO, &back)) || !back) return;
    D3DSURFACE_DESC size = {};
    back->GetDesc(&size);
    static Vertex vertices[kMaxVertices];
    const int n = build_sign(vertices, gear, revs, static_cast<float>(size.Width), static_cast<float>(size.Height));
    if (n && SUCCEEDED(device->CreateStateBlock(D3DSBT_ALL, &state)) && state) {
        device->GetRenderTarget(0, &target);
        device->GetDepthStencilSurface(&depth);
        device->SetRenderTarget(0, back);
        device->SetDepthStencilSurface(nullptr);
        if (SUCCEEDED(device->BeginScene())) {
            device->SetPixelShader(nullptr);
            device->SetVertexShader(nullptr);
            device->SetTexture(0, nullptr);
            device->SetFVF(kFormat);
            const struct { D3DRENDERSTATETYPE state; DWORD value; } kStates[] = {
                {D3DRS_ZENABLE, D3DZB_FALSE}, {D3DRS_CULLMODE, D3DCULL_NONE}, {D3DRS_FILLMODE, D3DFILL_SOLID}, {D3DRS_LIGHTING, FALSE},
                {D3DRS_FOGENABLE, FALSE}, {D3DRS_STENCILENABLE, FALSE}, {D3DRS_ALPHATESTENABLE, FALSE}, {D3DRS_SCISSORTESTENABLE, FALSE},
                {D3DRS_CLIPPLANEENABLE, 0}, {D3DRS_SRGBWRITEENABLE, FALSE}, {D3DRS_COLORWRITEENABLE, 0xF}, {D3DRS_ALPHABLENDENABLE, TRUE},
                {D3DRS_SEPARATEALPHABLENDENABLE, FALSE}, {D3DRS_BLENDOP, D3DBLENDOP_ADD}, {D3DRS_SRCBLEND, D3DBLEND_SRCALPHA},
                {D3DRS_DESTBLEND, D3DBLEND_INVSRCALPHA}};
            for (const auto& r : kStates) device->SetRenderState(r.state, r.value);
            device->SetTextureStageState(0, D3DTSS_COLOROP, D3DTOP_SELECTARG1);
            device->SetTextureStageState(0, D3DTSS_COLORARG1, D3DTA_DIFFUSE);
            device->SetTextureStageState(0, D3DTSS_ALPHAOP, D3DTOP_SELECTARG1);
            device->SetTextureStageState(0, D3DTSS_ALPHAARG1, D3DTA_DIFFUSE);
            device->SetTextureStageState(1, D3DTSS_COLOROP, D3DTOP_DISABLE);
            device->DrawPrimitiveUP(D3DPT_TRIANGLELIST, n / 3, vertices, sizeof(Vertex));
            device->EndScene();
        }
        if (target) device->SetRenderTarget(0, target);
        device->SetDepthStencilSurface(depth);
        state->Apply();
    }
    if (state) state->Release();
    if (depth) depth->Release();
    if (target) target->Release();
    back->Release();
}

HRESULT __stdcall h_present(IDirect3DDevice9* device, const RECT* a, const RECT* b, HWND c, const RGNDATA* d)
{
    draw(device);
    return g_present(device, a, b, c, d);
}

template <class Fn>
bool wrap_slot(void* object, int slot, Fn hook, Fn& original)
{
    void** const entry = *static_cast<void***>(object) + slot;
    if (*entry == reinterpret_cast<void*>(hook)) return true;
    DWORD old = 0;
    if (!VirtualProtect(entry, sizeof *entry, PAGE_EXECUTE_READWRITE, &old)) return false;
    original = reinterpret_cast<Fn>(*entry);
    *entry = reinterpret_cast<void*>(hook);
    VirtualProtect(entry, sizeof *entry, old, &old);
    return true;
}

HRESULT __stdcall h_create_device(IDirect3D9* self, UINT adapter, D3DDEVTYPE type, HWND window, DWORD flags, D3DPRESENT_PARAMETERS* p,
                                  IDirect3DDevice9** out)
{
    const HRESULT hr = g_create_device(self, adapter, type, window, flags, p, out);
    if (SUCCEEDED(hr) && out && *out) {
        const bool ok = wrap_slot(*out, kPresentSlot, &h_present, g_present);
        dsf_log("gearhud: device %p, %ux%u, %s", static_cast<void*>(*out), p ? p->BackBufferWidth : 0, p ? p->BackBufferHeight : 0,
                ok ? "drawing on" : "not hooked");
    }
    return hr;
}

IDirect3D9* WINAPI h_create(UINT version)
{
    IDirect3D9* const d3d = g_create(version);
    if (d3d) wrap_slot(d3d, kCreateDeviceSlot, &h_create_device, g_create_device);
    return d3d;
}

}  // namespace

void mod_gearhud_init()
{
    if (!cfg_bool("gearbox", "enabled", true)) return;
    g_create = *reinterpret_cast<CreateFn*>(kCreateImport);
    const auto hook = &h_create;
    if (!g_create || !patch_bytes(kCreateImport, &hook, sizeof hook, &g_create)) {
        dsf_log("gearhud: Direct3DCreate9 import not wrapped, no gear on the HUD");
        return;
    }
    dsf_log("gearhud: active");
}

#ifdef DSF_OFFLINE_TEST
int mod_gearhud_selftest()
{
    int errors = 0;
    static Vertex v[kMaxVertices + 1];
    for (int gear = -1; gear <= 8; ++gear) {
        const float s = 1440 / 720.0f;
        const int n = build_sign(v, gear, 0.5f, 2560, 1440);
        if (n <= 0 || n % 3 || n > kMaxVertices) ++errors;
        for (int i = 0; i < n; ++i)  // left of the bar, on the screen, about on the letter's box
            if (v[i].x < (kRight - kWidth - 2) * s || v[i].x > 977.5f * s || v[i].y < (kBottom - kHeight - 2) * s || v[i].y > (kBottom + 3) * s) {
                ++errors;
                break;
            }
    }
    if (build_sign(v, 9, 0, 2560, 1440) || build_sign(v, -2, 0, 2560, 1440)) ++errors;
    const auto shown = [&](int gear, float revs) { const int n = build_sign(v, gear, revs, 1920, 1080); return n > 0 ? v[n / 2].colour : 0; };
    if (shown(3, 0.3f) != kWhite || shown(3, 0.65f) != kWhite || shown(3, 0.95f) != kGreen || shown(3, 1.0f) != kRed) ++errors;
    if (shown(0, 1.0f) != kWhite || shown(-1, 1.0f) != kWhite) ++errors;
    for (float r = 0.66f; r < 0.92f; r += 0.02f)  // on its way: the red share only falls
        if ((shown(3, r) >> 16 & 255) >= (shown(3, r - 0.02f) >> 16 & 255)) ++errors;
    return errors;
}
#endif
