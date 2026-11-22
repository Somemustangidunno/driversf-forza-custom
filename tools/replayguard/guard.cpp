// dsf_replayguard: stops three crashes of Driver SF 1.04 (Driver.exe, base 0x400000) by guarding null reads.
//  A 0x749aa8  replay recorder: record whose owner pointer [rec+0x58] is null -> skip the record
//  B 0x74af09  replay recorder: entry not in its bucket chain (walk reaches null) -> leave it, advance
//  C 0x47b1d6  vehicle query: handle lookup returned null (wrecked/removed vehicle) -> zero outputs, return
typedef unsigned char U8; typedef unsigned int U32; typedef void* H;
extern "C" {
__declspec(dllimport) int __stdcall VirtualProtect(void*, U32, U32, U32*);
__declspec(dllimport) H __stdcall CreateFileA(const char*, U32, U32, void*, U32, U32, H);
__declspec(dllimport) int __stdcall WriteFile(H, const void*, U32, U32*, void*);
__declspec(dllimport) int __stdcall CloseHandle(H);
__declspec(dllimport) U32 __stdcall GetModuleFileNameA(H, char*, U32);
__declspec(dllimport) void __stdcall Sleep(U32);
__declspec(dllimport) H __stdcall CreateThread(void*, U32, U32 (__stdcall*)(void*), void*, U32, U32*);
}
static volatile U32 hits[3];
static U8 caves[256];
static char logbuf[128];

static void put32(U8* p, U32 v) { *(U32*)p = v; }
static U8* jmp(U8* p, U32 from, U32 to) { *p = 0xE9; put32(p + 1, to - (from + 5)); return p + 5; }
static U8* inc(U8* p, int i) { p[0] = 0xFF; p[1] = 0x05; put32(p + 2, (U32)&hits[i]); return p + 6; }

static void log(const char* s, U32 a, U32 b) {
    int n = 0; for (; s[n] && n < 100; n++) logbuf[n] = s[n];
    const char* hx = "0123456789abcdef";
    for (int k = 0; k < 2; k++) { U32 v = k ? b : a; logbuf[n++] = ' ';
        for (int i = 7; i >= 0; i--) logbuf[n++] = hx[(v >> (i * 4)) & 15]; }
    logbuf[n++] = '\r'; logbuf[n++] = '\n';
    static char path[300]; U32 L = GetModuleFileNameA(0, path, 260); while (L && path[L - 1] != 92 && path[L - 1] != 47) L--;
    const char* tail = "plugins/dsf_replayguard.log"; for (int i = 0; ; i++) { path[L + i] = tail[i]; if (!tail[i]) break; }
    H f = CreateFileA(path, 4, 1, 0, 4, 0x80, 0); // APPEND_DATA, share read, OPEN_ALWAYS
    if (f != (H)-1) { U32 w; WriteFile(f, logbuf, n, &w, 0); CloseHandle(f); }
}
static bool same(U32 at, const U8* want, int n) { for (int i = 0; i < n; i++) if (((U8*)at)[i] != want[i]) return false; return true; }
static void patch(U32 at, U8* cave) { // jmp cave + 2 nops over 7 bytes
    U32 old; VirtualProtect((void*)at, 7, 0x40, &old);
    jmp((U8*)at, at, (U32)cave); ((U8*)at)[5] = 0x90; ((U8*)at)[6] = 0x90;
    VirtualProtect((void*)at, 7, old, &old);
}
static U32 __stdcall watcher(void*) {
    U32 seen[3] = {0, 0, 0};
    for (;;) { Sleep(2000); for (int i = 0; i < 3; i++) if (hits[i] != seen[i]) { seen[i] = hits[i]; log("guard fired (site, total):", i, seen[i]); } }
}
extern "C" int __stdcall DllMain(H, U32 reason, void*) {
    if (reason != 1) return 1;
    static const U8 oA[7] = {0x83, 0xb9, 0x44, 0x05, 0, 0, 3}, oB[7] = {0x8b, 0xd0, 0x8b, 0x40, 4, 0x3b, 0xc6}, oC[7] = {0x8b, 0x44, 0x24, 0x0c, 0x8b, 0x48, 0x78};
    U32 old; VirtualProtect(caves, sizeof caves, 0x40, &old);
    U8 *a = caves, *p;
    bool okA = same(0x749aa8, oA, 7), okB = same(0x74af07, oB, 7), okC = same(0x47b1d2, oC, 7);
    log("stock bytes A B C:", okA | okB << 4 | okC << 8, 0);
    // A: test ecx,ecx; jz bail; cmp [ecx+0x544],3; jmp 0x749aaf; bail: inc; pop ebp; pop ebx; add esp,0xec; ret
    U8* A = a; p = A;
    *p++ = 0x85; *p++ = 0xC9; *p++ = 0x74; U8* jz = p++;
    *p++ = 0x83; *p++ = 0xB9; put32(p, 0x544); p += 4; *p++ = 3;
    p = jmp(p, (U32)p, 0x749aaf); *jz = (U8)(p - (jz + 1));
    p = inc(p, 0); *p++ = 0x5D; *p++ = 0x5B; *p++ = 0x81; *p++ = 0xC4; put32(p, 0xEC); p += 4; *p++ = 0xC3;
    // B: loop: mov edx,eax; test eax,eax; jz bail; mov eax,[eax+4]; cmp eax,esi; jne loop; jmp 0x74af10;
    //    bail: inc; mov esi,[esp+0x10]; mov edx,[esi+4]; mov [esp+0x10],edx; jmp 0x74af6a
    U8* B = p = (U8*)(((U32)p + 15) & ~15u);
    *p++ = 0x89; *p++ = 0xC2; *p++ = 0x85; *p++ = 0xC0; *p++ = 0x74; jz = p++;
    *p++ = 0x8B; *p++ = 0x40; *p++ = 4; *p++ = 0x3B; *p++ = 0xC6; *p++ = 0x75; *p = (U8)(B - (p + 1)); p++;
    p = jmp(p, (U32)p, 0x74af10); *jz = (U8)(p - (jz + 1));
    p = inc(p, 1); *p++ = 0x8B; *p++ = 0x74; *p++ = 0x24; *p++ = 0x10; *p++ = 0x8B; *p++ = 0x56; *p++ = 4;
    *p++ = 0x89; *p++ = 0x54; *p++ = 0x24; *p++ = 0x10; p = jmp(p, (U32)p, 0x74af6a);
    // C: mov eax,[esp+0xc]; test eax,eax; jz bail; mov ecx,[eax+0x78]; jmp 0x47b1d9;
    //    bail: inc; zero the three outputs at [esp+0x1c],[esp+0x20],[esp+0x24]; mov eax,[esp+0x14]; pop edi esi ebp ecx; ret 0x14
    U8* C = p = (U8*)(((U32)p + 15) & ~15u);
    *p++ = 0x8B; *p++ = 0x44; *p++ = 0x24; *p++ = 0x0C; *p++ = 0x85; *p++ = 0xC0; *p++ = 0x74; jz = p++;
    *p++ = 0x8B; *p++ = 0x48; *p++ = 0x78; p = jmp(p, (U32)p, 0x47b1d9); *jz = (U8)(p - (jz + 1));
    p = inc(p, 2);
    for (U8 off = 0x1C; off <= 0x24; off += 4) { *p++ = 0x8B; *p++ = 0x4C; *p++ = 0x24; *p++ = off; *p++ = 0xC7; *p++ = 0x01; put32(p, 0); p += 4; }
    *p++ = 0x8B; *p++ = 0x44; *p++ = 0x24; *p++ = 0x14; *p++ = 0x5F; *p++ = 0x5E; *p++ = 0x5D; *p++ = 0x59; *p++ = 0xC2; *p++ = 0x14; *p++ = 0;
    if (okA) patch(0x749aa8, A);
    if (okB) patch(0x74af07, B);
    if (okC) patch(0x47b1d2, C);
    log("guards installed, cave bytes:", (U32)(p - caves), 0);
    CreateThread(0, 0, watcher, 0, 0, 0);
    return 1;
}
