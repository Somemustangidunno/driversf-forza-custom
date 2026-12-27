// The gear the player's car is in, drawn left of the HUD's damage bar: 1 to 8, N or R. White, turning green towards the best
// point to shift up, red at the limiter.
// Only while a steering wheel is connected and the player drives (mod_gearbox publishes both; pause, Shift, cutscenes: nothing).
//
// Drawn over the finished frame just before Driver.exe's one IDirect3DDevice9::Present call (0x00BB2950 to 0x00BB2959), which
// is replaced. (An entry written into the device's vtable was put back by d3d9.dll: nothing was drawn, 2026-12-27.)
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <d3d9.h>

#include <initializer_list>
#include <math.h>
#include <stdint.h>
#include <string.h>

#include "overlay.h"
#include "patch.h"
#include "shared.h"

int overlay_shape(OverlayVertex* out, const float (*p)[2], int corners, uint32_t colour)
{
    float edge[kOverlayCorners][2];
    for (int i = 0; i < corners; ++i) {  // each corner moved out so that both its sides move by one pixel
        const float* a = p[(i + corners - 1) % corners];
        const float* b = p[(i + 1) % corners];
        const float l1 = hypotf(p[i][0] - a[0], p[i][1] - a[1]), l2 = hypotf(b[0] - p[i][0], b[1] - p[i][1]);
        const float n1x = (p[i][1] - a[1]) / l1, n1y = (a[0] - p[i][0]) / l1, n2x = (b[1] - p[i][1]) / l2, n2y = (p[i][0] - b[0]) / l2;
        const float k = 1.0f / (1.0f + n1x * n2x + n1y * n2y);
        edge[i][0] = p[i][0] + (n1x + n2x) * k;
        edge[i][1] = p[i][1] + (n1y + n2y) * k;
    }
    int n = 0;
    const auto put = [&](const float* q, uint32_t c) { out[n++] = {q[0], q[1], 0.0f, 1.0f, c}; };
    for (int i = 1; i + 1 < corners; ++i) { put(p[0], colour); put(p[i], colour); put(p[i + 1], colour); }
    const uint32_t clear = colour & 0x00FFFFFF;
    for (int i = 0; i < corners; ++i) {
        const int j = (i + 1) % corners;
        put(p[i], colour); put(p[j], colour); put(edge[j], clear);
        put(p[i], colour); put(edge[j], clear); put(edge[i], clear);
    }
    return n;
}

namespace {

// mov edx, [ecx+0x44]; push ebx x 4 (0); push eax (the device); call edx
constexpr uint32_t kPresentSite = 0x00BB2950;
const uint8_t kPresentBytes[10] = {0x8B, 0x51, 0x44, 0x53, 0x53, 0x53, 0x53, 0x50, 0xFF, 0xD2};

// On the HUD's 1280 x 720 canvas the damage bar (2d_cardamage_front) starts at x 977.5 and spans y 629 to 655
// (research/cockpit.md, "Exact driving HUD keep-out"). The letter stands on the bar's lower edge, left of it.
// Shaped as the HUD's speed digits (a seven segment display, the unlit segments faintly there), and as large.
constexpr float kRight = 970.0f, kBottom = 654.0f, kWidth = 20.0f, kHeight = 37.0f, kStroke = 5.0f, kGap = 0.5f, kSlant = 0.148f;
constexpr uint8_t kLit = 0xE6, kUnlit = 0x26;

// Shares of the redline, chosen (the user, 2026-12-27: from 65 to 70%, red at the most): the colour starts to change, is green (the
// automatic itself shifts at 0.95, p183), is red (the limiter holds the engine about the redline).
constexpr float kGreenFrom = 0.65f, kGreenAt = 0.92f, kRedAt = 0.98f;
constexpr D3DCOLOR kWhite = 0xFFF2F2F2, kGreen = 0xFF28E048, kRed = 0xFFFF2418;

// Segments a to g, bit 0 to 6: top, upper right, lower right, bottom, lower left, upper left, middle.
constexpr uint8_t kSigns[10] = {
    0x50,                                            // r
    0x06, 0x5B, 0x4F, 0x66, 0x6D, 0x7D, 0x07, 0x7F,  // 1 to 8
    0x54,                                            // n
};

bool g_gear = false;  // the gear is shown ([gearhud] show, and [gearbox] is on)

using Vertex = OverlayVertex;
constexpr DWORD kFormat = D3DFVF_XYZRHW | D3DFVF_DIFFUSE;
constexpr int kMaxCorners = kOverlayCorners;
constexpr int kMaxVertices = 8 * kOverlayShapeVertices;  // the segments and the handbrake's line

// The corners of segment 0 to 6 in a digit w wide and h high with strokes t thick; returns how many.
int segment(int which, float w, float h, float t, float g, float (*p)[2])
{
    const float m = h / 2, u = t / 2;
    const float shapes[7][kMaxCorners][2] = {
        {{g, 0}, {w - g, 0}, {w - t - g, t}, {t + g, t}},                                      // a
        {{w, g}, {w, m - g}, {w - u, m - g}, {w - t, m - u - g}, {w - t, t + g}},              // b
        {{w - u, m + g}, {w, m + g}, {w, h - g}, {w - t, h - t - g}, {w - t, m + u + g}},      // c
        {{t + g, h - t}, {w - t - g, h - t}, {w - g, h}, {g, h}},                              // d
        {{0, m + g}, {u, m + g}, {t, m + u + g}, {t, h - t - g}, {0, h - g}},                  // e
        {{0, g}, {t, t + g}, {t, m - u - g}, {u, m - g}, {0, m - g}},                          // f
        {{u + g, m}, {t + g, m - u}, {w - t - g, m - u}, {w - u - g, m}, {w - t - g, m + u}, {t + g, m + u}},  // g
    };
    const int corners = which == 0 || which == 3 ? 4 : which == 6 ? 6 : 5;
    memcpy(p, shapes[which], sizeof(float) * 2 * corners);
    return corners;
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

// The sign for a back buffer of this size, with a red line under it while the handbrake is on.
// gear: 0 reverse, 1 to 8, -1 neutral.
int build_sign(Vertex* out, int gear, float revs, bool handbrake, float width, float height)
{
    if (gear < -1 || gear > 8) return 0;
    const float s = height / 720.0f, w = kWidth * s, h = kHeight * s;
    const float left = width / 2 + (kRight - 640.0f) * s - w - h * kSlant, top = (kBottom - kHeight) * s;
    const D3DCOLOR colour = (gear > 0 ? colour_at(revs) : kWhite) & 0x00FFFFFF;
    const uint8_t lit = kSigns[gear < 0 ? 9 : gear];
    float p[kMaxCorners][2];
    int n = 0;
    for (int i = 0; i < 7; ++i) {
        const int corners = segment(i, w, h, kStroke * s, kGap * s, p);
        for (int k = 0; k < corners; ++k) {
            p[k][0] += left + (h - p[k][1]) * kSlant;
            p[k][1] += top;
        }
        n += overlay_shape(out + n, p, corners, lit >> i & 1 ? colour | static_cast<D3DCOLOR>(kLit) << 24
                                                     : (kWhite & 0x00FFFFFF) | static_cast<D3DCOLOR>(kUnlit) << 24);
    }
    if (handbrake) {
        const float y = (kBottom + 3.0f) * s;
        const float line[4][2] = {{left, y}, {left + w, y}, {left + w, y + 2.5f * s}, {left, y + 2.5f * s}};
        n += overlay_shape(out + n, line, 4, kRed);
    }
    return n;
}

void draw(IDirect3DDevice9* device)
{
    int gear = -2;
    float revs = 0;
    bool handbrake = false;
    const bool gearbox = g_gear && gearbox_display(&gear, &revs, &handbrake);
    static Vertex vertices[kMaxVertices + kEmpShapes * kOverlayShapeVertices];
    if (!gearbox && !emp_overlay(vertices, 1280, 720)) return;  // nothing to show: most frames
    IDirect3DSurface9 *back = nullptr, *target = nullptr, *depth = nullptr;
    IDirect3DStateBlock9* state = nullptr;
    if (FAILED(device->GetBackBuffer(0, 0, D3DBACKBUFFER_TYPE_MONO, &back)) || !back) return;
    D3DSURFACE_DESC size = {};
    back->GetDesc(&size);
    const float width = static_cast<float>(size.Width), height = static_cast<float>(size.Height);
    int n = gearbox ? build_sign(vertices, gear, revs, handbrake, width, height) : 0;
    n += emp_overlay(vertices + n, width, height);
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
            const HRESULT hr = device->DrawPrimitiveUP(D3DPT_TRIANGLELIST, n / 3, vertices, sizeof(Vertex));
            device->EndScene();
            static bool logged = false;
            if (!logged) dsf_log("gearhud: first drawn, gear %d, %ux%u, result %08lX", gear, size.Width, size.Height, hr);
            logged = true;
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
    return device->Present(a, b, c, d);
}

}  // namespace

void mod_gearhud_init()
{
    g_gear = cfg_bool("gearhud", "gear", true) && cfg_bool("gearbox", "enabled", true);
    uint8_t code[10] = {0x53, 0x53, 0x53, 0x53, 0x50, 0xE8};  // the same pushes, then our function
    const uint32_t offset = static_cast<uint32_t>(reinterpret_cast<uintptr_t>(&h_present)) - (kPresentSite + sizeof code);
    memcpy(code + 6, &offset, 4);
    if (!patch_bytes(kPresentSite, code, sizeof code, kPresentBytes)) {
        dsf_log("gearhud: the Present call is not the known one, nothing is drawn on the HUD");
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
        const int n = build_sign(v, gear, 0.5f, true, 2560, 1440);
        if (n != 2 * 30 + 4 * 39 + 48 + 30) ++errors;  // segments of four, five and six corners, and the line
        for (int i = 0; i < n; ++i)                    // left of the bar, about on the digit's box
            if (v[i].x < (kRight - kWidth - 8) * s || v[i].x > 975.0f * s || v[i].y < (kBottom - kHeight - 2) * s || v[i].y > (kBottom + 8) * s) {
                ++errors;
                break;
            }
    }
    if (build_sign(v, 9, 0, false, 2560, 1440) || build_sign(v, -2, 0, false, 2560, 1440)) ++errors;
    // The upper right segment (the second one: after the top's 30 vertices) is lit in 1 to 4, 7 and 8.
    const auto shown = [&](int gear, float revs) { build_sign(v, gear, revs, false, 1920, 1080); return v[30].colour; };
    const auto opaque = [](D3DCOLOR c) { return (c & 0x00FFFFFF) | static_cast<D3DCOLOR>(kLit) << 24; };
    if (shown(3, 0.3f) != opaque(kWhite) || shown(3, 0.65f) != opaque(kWhite) || shown(3, 0.95f) != opaque(kGreen) || shown(3, 1.0f) != opaque(kRed)) ++errors;
    if (shown(5, 1.0f) >> 24 != kUnlit || shown(6, 1.0f) >> 24 != kUnlit) ++errors;
    for (float r = 0.66f; r < 0.92f; r += 0.02f)  // on its way: the red share only falls
        if ((shown(3, r) >> 16 & 255) >= (shown(3, r - 0.02f) >> 16 & 255)) ++errors;
    if (*reinterpret_cast<const uint8_t*>(kPresentSite + 5) != 0xE8) ++errors;
    return errors;
}
#endif
