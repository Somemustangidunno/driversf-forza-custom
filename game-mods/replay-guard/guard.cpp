// dsf_replayguard: stops eighteen crashes of Driver SF 1.04 (Driver.exe, base 0x400000) by guarding null reads.
//  A 0x749aa8  replay recorder: record whose owner pointer [rec+0x58] is null -> skip the record
//  B 0x74af09  replay recorder: entry not in its bucket chain (walk reaches null) -> leave it, advance
//  C 0x47b1d6  vehicle query: handle lookup returned null (wrecked/removed vehicle) -> zero outputs, return
//  E 0x74c6d3  replay recorder's entry loop: the vehicle looked up for an entry is null (or a small garbage value) -> skip the entry: no record, next entry (0x74cd1c). It jumped to the loop's other branch, which used the vehicle all the same: sites H, K, M, N and a crash in the getter at 0x7142b0 (2026-12-14 22:13) came after it
//  F 0x8ce9c0  "is state 3" helper (cmp [ecx+0x544],3) called with a null this (the replay recorder's loop at 0x74c7d9) -> return false
//  G 0x88f55d  float getter (fld [esi+0x48f0]) called with a null this (crashed 2026-12-09 while driving) -> return 0.0
//  H 0x8cd310  vehicle member getter (mov ecx,[ecx+0x558]) called with a null this (crashed 2026-12-11 after a pursuit started) -> store 0 in the out pointer, return
//  I 0x8e4bc0  field setter (mov [ecx],eax) called with a null this by the vehicle method at 0x8cf1a0, whose [this+0x550] sub-object was null (crashed 2026-12-11 23:04) -> skip the store
//  J 0x749c8e  replay recorder's record update: [vehicle+0x5b4] null (the sub-object site G already saw) -> skip the rest of this record (crashed 2026-12-12 13:04)
//  K 0x427090  field getter (mov eax,[ecx+0x5ac]) called with a null this -> return 0 (crashed 2026-12-12 12:58)
//  M 0x40d4d0  state getter (mov eax,[ecx+0x544]; ret) called with a null this by the replay recorder's loop at 0x74c901 (crashed 2026-12-12 14:02) -> return 0
//  N 0x74c924  replay recorder's loop, after site M: the sub-object 0x8cd210 returns for a null vehicle (0x5a4) is read -> its flags read as 0 (crashed 2026-12-14 19:16)
//  L 0x74ada8 / 0x74adc8  replay recorder's hash lookup (769 buckets) walking a stale object's chain: a vectored handler makes it return "not found" (crashed 2026-12-10, twice on 2026-12-12)
//  D 0x74b130  replay recorder's record pool (108-byte cells): free list head null with a non-zero free count -> hand out a spare cell;
//               a non-null head that can't be read (the cave's own load faulted, cave+0xa4: crashed 2026-12-18 04:24 switching cameras)
//               goes the same way through the vectored handler
//  O 0x749874 / 0x749879  replay recorder's other 769-bucket lookup (0x749850, marks an entry: [node+0x68] = 1) walking a stale chain:
//               the vectored handler returns from it as "not found" (its one caller, 0x7561e7, ignores the result) (crashed 2026-12-16 21:52)
//  P 0x74b15c  replay recorder's record pool, the bump branch (no free cell): the cell at the pool's top pointer can't be written ->
//               the handler gives a spare cell, as site D (its caller, 0x74b3a1, writes through the returned cell) (crashed 2026-12-16 17:02,
//               and at 0x74b3ef on 2026-12-18 when the first version returned the bad cell)
//  Q 0x7a5e7c  keyed list update (0x7a5e50, thiscall: list at this+0x5030, nodes matched on [node+0x18]): a key not in the list left
//               esi null and the store [esi+0x60] crashed (2026-12-18 05:42, a totalled #11 Saleen): the vectored handler leaves through
//               the function's own exit (0x7a5f1d: pop edi; pop esi; ret 0xc). Not a code patch: 0x7a5e78 is the found path's jump target
//               (the first version patched 0x7a5e76..7b and the game crashed on startup, 2026-12-18 09:38)
//  R 0x749a32 / 0x749a37  the recorder's next-free-key lookup (0x749a10) walking a stale chain: "not found" (crashed 2026-12-18 18:00, felony 4)
//  S 0x74afb0 / 0x74afb9  the recorder's unlink (0x74af80): a bucket-head node missing from the [this+0x3c10] list: that unlink skipped
//               (another player's dump, 2026-12-21 07:42)
//  T 0x414516  a vehicle's null sub-object [vehicle+0x578]: an empty one in its place (another player's dump, 2026-12-21 08:42)
//  U 0x428cdd  the same null sub-object, read for 0x4270e0 (its one caller): the empty one, no entries (crashed 2026-12-26 15:54, felony 5)
//  All three through the vectored handler (no code bytes changed).
typedef unsigned char U8; typedef unsigned int U32; typedef void* H;
extern "C" {
__declspec(dllimport) int __stdcall VirtualProtect(void*, U32, U32, U32*);
__declspec(dllimport) H __stdcall CreateFileA(const char*, U32, U32, void*, U32, U32, H);
__declspec(dllimport) int __stdcall WriteFile(H, const void*, U32, U32*, void*);
__declspec(dllimport) int __stdcall CloseHandle(H);
__declspec(dllimport) U32 __stdcall GetModuleFileNameA(H, char*, U32);
__declspec(dllimport) void __stdcall Sleep(U32);
__declspec(dllimport) H __stdcall CreateThread(void*, U32, U32 (__stdcall*)(void*), void*, U32, U32*);
__declspec(dllimport) void* __stdcall AddVectoredExceptionHandler(U32, long (__stdcall*)(void*));
}
static volatile U32 hits[24];
static U8 spare[256 * 108];
// T, U: a vehicle whose sub-object [vehicle+0x578] (0x8ce490) is not there yet (a car just added: the Felony Rework's fake SWAT at
// felony 5) reads as this empty one: its +0x78 field points at zeros, so the list it heads has no entries (0x4270e0 returns 0)
static U8 emptyList[256];
static U32 emptySub[0x100 / 4] = {};
static U32 spareAt;
static U32 dLoad, dBail; // site D's load of the free list head ([eax]) and its bail (the spare cell)
static U8 caves[1024];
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
static void patch6(U32 at, U8* cave) { // jmp cave + 1 nop over 6 bytes
    U32 old; VirtualProtect((void*)at, 6, 0x40, &old);
    jmp((U8*)at, at, (U32)cave); ((U8*)at)[5] = 0x90;
    VirtualProtect((void*)at, 6, old, &old);
}
static void patch(U32 at, U8* cave) { // jmp cave + 2 nops over 7 bytes
    U32 old; VirtualProtect((void*)at, 7, 0x40, &old);
    jmp((U8*)at, at, (U32)cave); ((U8*)at)[5] = 0x90; ((U8*)at)[6] = 0x90;
    VirtualProtect((void*)at, 7, old, &old);
}
// L: a stale object's hash chain (the lookup at 0x74ad80: this = ecx, key, one more argument, ret 8; pushes ebx, ebp, esi) hands the walk
// a garbage node: an access violation at one of its two compares (0x74ada8, 0x74adc8) makes it return 0, as "not found" does.
struct Rec { U32 code, flags; void* next; U32 addr; };
struct Ptrs { Rec* rec; U8* ctx; };
static long __stdcall veh(void* ep) {
    Ptrs* e = (Ptrs*)ep;
    if (e->rec->code != 0xC0000005) return 0;
    U32* c = (U32*)e->ctx; // x86 CONTEXT: Esi 0xA0, Ebx 0xA4, Eax 0xB0, Ebp 0xB4, Eip 0xB8, Esp 0xC4
    U32 at = e->rec->addr;
    if (at == 0x7a5e7c && c[0xA0 / 4] == 0) { // Q: esi (the node) null: out through the function's exit
        c[0xB8 / 4] = 0x7a5f1d; hits[16]++; return -1;
    }
    if (dLoad && at == dLoad) { // D: the free list head is garbage: a spare cell, as for a null head
        c[0xB8 / 4] = dBail; return -1;
    }
    if (at == 0x749a32 || at == 0x749a37) { // R: the key lookup at 0x749a10 (next free key; ecx = this, esi = the key tried)
        // walked a stale chain: "not found", as its own null end does (0x749a3d: the key is taken, the counter moves on)
        c[0xB8 / 4] = 0x749a3d; hits[17]++; return -1;
    }
    if ((at == 0x74afb0 || at == 0x74afb9) && c[0xA0 / 4] > 0xFFFF) { // S: the unlink at 0x74af80 (esi = the node, the head of its
        // bucket) walks the list at [this+0x3c10] past its end: the node isn't in it, so only that unlink is left out (eax = the node,
        // on at 0x74afc6: the bucket takes the node's next, the node goes to the free list as usual)
        c[0xB0 / 4] = c[0xA0 / 4]; c[0xB8 / 4] = 0x74afc6; hits[18]++; return -1;
    }
    if (at == 0x414516 && c[0xAC / 4] < 0x10000) { // T: a vehicle's sub-object [vehicle+0x578] (0x8ce490) null (ecx): the empty one
        emptySub[0x78 / 4] = (U32)emptyList; c[0xAC / 4] = (U32)emptySub; hits[19]++; return -1;  // (the read is done again)
    }
    if (at == 0x428cdd && c[0xB0 / 4] < 0x10000) { // U: the same null sub-object (eax), its +0x80 and +0x78 read for 0x4270e0
        emptySub[0x78 / 4] = (U32)emptyList; c[0xB0 / 4] = (U32)emptySub; hits[20]++; return -1;  // (crashed 2026-12-26 15:54 at felony 5)
    }
    if (at == 0x749874 || at == 0x749879) { // O: eax 0 ("not found"), to the function's own epilogue (pop esi; ret 4)
        c[0xB0 / 4] = 0; c[0xB8 / 4] = 0x74987f; hits[14]++; return -1;
    }
    if (at == 0x74b15c) { // P: the record goes into a spare cell (as site D's), which the function returns: its caller (0x74b3a6 on)
        // writes through the returned cell, so it must be a real one (2026-12-18: returning the pool's bad top crashed at 0x74b3ef)
        U8* cell = spare + (spareAt % 256) * 108;
        spareAt = (spareAt + 1) & 255;
        const U32* src = *(const U32**)(c[0xC4 / 4] + 0xC);  // the record argument ([esp+0xc] in this branch: esi, edi pushed)
        U32* dst = (U32*)(cell + 8);
        for (int i = 0; i < 0x19; i++) dst[i] = src[i];
        c[0xB0 / 4] = (U32)cell;   // eax: the cell
        c[0xB8 / 4] = 0x74b164;    // pop edi; pop esi; ret 4 (the pool's top and counts untouched, as site D leaves them)
        hits[15]++;
        return -1;
    }
    if (at != 0x74ada8 && at != 0x74adc8) return 0;
    U32* sp = (U32*)c[0xC4 / 4];
    c[0xA0 / 4] = sp[0]; c[0xB4 / 4] = sp[1]; c[0xA4 / 4] = sp[2]; c[0xB8 / 4] = sp[3]; c[0xB0 / 4] = 0; c[0xC4 / 4] = (U32)(sp + 6);
    hits[11]++;
    return -1;
}
static U32 __stdcall watcher(void*) {
    U32 seen[24] = {};
    for (;;) { Sleep(2000); for (int i = 0; i < 24; i++) if (hits[i] != seen[i]) { seen[i] = hits[i]; log("guard fired (site, total):", i, seen[i]); } }
}
extern "C" int __stdcall DllMain(H, U32 reason, void*) {
    if (reason != 1) return 1;
    static const U8 oA[7] = {0x83, 0xb9, 0x44, 0x05, 0, 0, 3}, oB[7] = {0x8b, 0xd0, 0x8b, 0x40, 4, 0x3b, 0xc6}, oC[7] = {0x8b, 0x44, 0x24, 0x0c, 0x8b, 0x48, 0x78}, oE[11] = {0x8b, 0x8d, 0xa0, 0xef, 0xff, 0xff, 0xe8, 0xf8, 0x0d, 0xcc, 0xff}, oD[6] = {0x8b, 0x18, 0x85, 0xff, 0x74, 0x0b}, oG[6] = {0xd9, 0x86, 0xf0, 0x48, 0, 0}, oH[6] = {0x8b, 0x89, 0x58, 0x05, 0, 0}, oI[6] = {0x8b, 0x44, 0x24, 4, 0x89, 1};
    U32 old; VirtualProtect(caves, sizeof caves, 0x40, &old);
    U8 *a = caves, *p;
    bool okA = same(0x749aa8, oA, 7), okB = same(0x74af07, oB, 7), okC = same(0x47b1d2, oC, 7), okD = same(0x74b130, oD, 6), okE = same(0x74c6cd, oE, 11), okF = same(0x8ce9c0, oA, 7), okG = same(0x88f55d, oG, 6), okH = same(0x8cd310, oH, 6), okI = same(0x8e4bc0, oI, 6) && ((U8*)0x8e4bc6)[0] == 0xc2;
    static const U8 oJ[6] = {0x8b, 0x82, 0xb4, 5, 0, 0}, oK[6] = {0x8b, 0x81, 0xac, 5, 0, 0};
    static const U8 oM[6] = {0x8b, 0x81, 0x44, 5, 0, 0};
    static const U8 oN[6] = {0x8b, 0x8d, 0x40, 0xef, 0xff, 0xff};
    bool okN = same(0x74c924, oN, 6) && ((U8*)0x74c92a)[0] == 0x8b;
    bool okM = same(0x40d4d0, oM, 6) && ((U8*)0x40d4d6)[0] == 0xc3;
    bool okJ = same(0x749c8e, oJ, 6) && ((U8*)0x749c94)[0] == 0xf3, okK = same(0x427090, oK, 6) && ((U8*)0x427096)[0] == 0xc3;
    log("stock bytes A B C D E F G H:", okA | okB << 4 | okC << 8 | okD << 12 | okE << 16 | okF << 20 | okG << 24 | okH << 28, okI);
    // A: cmp ecx,0x10000; jb bail; cmp [ecx+0x544],3; jmp 0x749aaf; bail: inc; pop ebp; pop ebx; add esp,0xec; ret
    U8* A = a; p = A;
    *p++ = 0x81; *p++ = 0xF9; put32(p, 0x10000); p += 4; *p++ = 0x72; U8* jz = p++;  // cmp ecx,0x10000; jb bail (null or a small garbage value: 0x676 crashed the game 2026-12-09)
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
    // D: test eax,eax; jz bail; mov ebx,[eax]; test edi,edi; je 0x74b141; jmp 0x74b136;
    //    bail: inc; eax = next of 256 spare cells; copy the 0x19 dwords of the argument to cell+8 (the original's job); pop ebx edi esi; ret 4
    U8* D = p = (U8*)(((U32)p + 15) & ~15u);
    *p++ = 0x85; *p++ = 0xC0; *p++ = 0x74; jz = p++;
    dLoad = (U32)p;
    *p++ = 0x8B; *p++ = 0x18; *p++ = 0x85; *p++ = 0xFF; *p++ = 0x0F; *p++ = 0x84; put32(p, 0x74b141 - ((U32)p + 4)); p += 4;
    p = jmp(p, (U32)p, 0x74b136); *jz = (U8)(p - (jz + 1));
    dBail = (U32)p;
    p = inc(p, 3);
    *p++ = 0xA1; put32(p, (U32)&spareAt); p += 4;                       // mov eax,[spareAt]
    *p++ = 0x8D; *p++ = 0x58; *p++ = 0x01;                              // lea ebx,[eax+1]
    *p++ = 0x81; *p++ = 0xE3; put32(p, 0xFF); p += 4;                   // and ebx,255
    *p++ = 0x89; *p++ = 0x1D; put32(p, (U32)&spareAt); p += 4;          // mov [spareAt],ebx
    *p++ = 0x6B; *p++ = 0xC0; *p++ = 0x6C;                              // imul eax,eax,108
    *p++ = 0x05; put32(p, (U32)spare); p += 4;                          // add eax,spare
    *p++ = 0x8D; *p++ = 0x78; *p++ = 0x08;                              // lea edi,[eax+8]
    *p++ = 0x8B; *p++ = 0x74; *p++ = 0x24; *p++ = 0x10;                 // mov esi,[esp+0x10]
    *p++ = 0xB9; put32(p, 0x19); p += 4;                                // mov ecx,0x19
    *p++ = 0xF3; *p++ = 0xA5;                                           // rep movsd
    *p++ = 0x5B; *p++ = 0x5F; *p++ = 0x5E; *p++ = 0xC2; *p++ = 0x04; *p++ = 0;
    // E: mov ecx,[ebp-0x1060]; cmp ecx,0x10000; jb bail; call 0x40d4d0; jmp 0x74c6d8; bail: inc; jmp 0x74cd1c (the entry's end: jmp to the next entry)
    U8* E = p = (U8*)(((U32)p + 15) & ~15u);
    *p++ = 0x8B; *p++ = 0x8D; put32(p, 0xFFFFEFA0); p += 4; *p++ = 0x81; *p++ = 0xF9; put32(p, 0x10000); p += 4; *p++ = 0x72; jz = p++;
    *p++ = 0xE8; put32(p, 0x40d4d0 - ((U32)p + 4)); p += 4;
    p = jmp(p, (U32)p, 0x74c6d8); *jz = (U8)(p - (jz + 1));
    p = inc(p, 4); p = jmp(p, (U32)p, 0x74cd1c);
    // F: cmp ecx,0x10000; jb bail; cmp [ecx+0x544],3; jmp 0x8ce9c7; bail: inc; xor al,al; ret 4
    U8* F = p = (U8*)(((U32)p + 15) & ~15u);
    *p++ = 0x81; *p++ = 0xF9; put32(p, 0x10000); p += 4; *p++ = 0x72; jz = p++;  // cmp ecx,0x10000; jb bail (null or a small garbage value)
    *p++ = 0x83; *p++ = 0xB9; put32(p, 0x544); p += 4; *p++ = 3;
    p = jmp(p, (U32)p, 0x8ce9c7); *jz = (U8)(p - (jz + 1));
    p = inc(p, 5); *p++ = 0x32; *p++ = 0xC0; *p++ = 0xC2; *p++ = 0x04; *p++ = 0;
    // G: test esi,esi; jz bail; fld [esi+0x48f0]; jmp 0x88f563; bail: inc; fldz; jmp 0x88f563
    U8* G = p = (U8*)(((U32)p + 15) & ~15u);
    *p++ = 0x85; *p++ = 0xF6; *p++ = 0x74; jz = p++;
    *p++ = 0xD9; *p++ = 0x86; put32(p, 0x48F0); p += 4;
    p = jmp(p, (U32)p, 0x88f563); *jz = (U8)(p - (jz + 1));
    p = inc(p, 6); *p++ = 0xD9; *p++ = 0xEE; p = jmp(p, (U32)p, 0x88f563);
    // H: cmp ecx,0x10000; jb bail; mov ecx,[ecx+0x558]; jmp 0x8cd316; bail: inc; mov eax,[esp+4]; mov dword [eax],0; ret 4
    U8* H = p = (U8*)(((U32)p + 15) & ~15u);
    *p++ = 0x81; *p++ = 0xF9; put32(p, 0x10000); p += 4; *p++ = 0x72; jz = p++;
    *p++ = 0x8B; *p++ = 0x89; put32(p, 0x558); p += 4;
    p = jmp(p, (U32)p, 0x8cd316); *jz = (U8)(p - (jz + 1));
    p = inc(p, 7); *p++ = 0x8B; *p++ = 0x44; *p++ = 0x24; *p++ = 4; *p++ = 0xC7; *p++ = 0x00; put32(p, 0); p += 4; *p++ = 0xC2; *p++ = 4; *p++ = 0;
    // I: cmp ecx,0x10000; jb bail; mov eax,[esp+4]; mov [ecx],eax; jmp 0x8e4bc6 (ret 4); bail: inc; ret 4
    U8* I = p = (U8*)(((U32)p + 15) & ~15u);
    *p++ = 0x81; *p++ = 0xF9; put32(p, 0x10000); p += 4; *p++ = 0x72; jz = p++;
    *p++ = 0x8B; *p++ = 0x44; *p++ = 0x24; *p++ = 4; *p++ = 0x89; *p++ = 1;
    p = jmp(p, (U32)p, 0x8e4bc6); *jz = (U8)(p - (jz + 1));
    p = inc(p, 8); *p++ = 0xC2; *p++ = 4; *p++ = 0;
    // J: mov eax,[edx+0x5b4]; cmp eax,0x10000; jb bail; jmp 0x749c94; bail: inc; jmp 0x749d75 (pop edi, then the function's normal ending)
    U8* J = p = (U8*)(((U32)p + 15) & ~15u);
    *p++ = 0x8B; *p++ = 0x82; put32(p, 0x5B4); p += 4;
    *p++ = 0x3D; put32(p, 0x10000); p += 4; *p++ = 0x72; jz = p++;
    p = jmp(p, (U32)p, 0x749c94); *jz = (U8)(p - (jz + 1));
    p = inc(p, 9); p = jmp(p, (U32)p, 0x749d75);
    // K: cmp ecx,0x10000; jb bail; mov eax,[ecx+0x5ac]; jmp 0x427096 (ret); bail: inc; xor eax,eax; ret
    U8* K = p = (U8*)(((U32)p + 15) & ~15u);
    *p++ = 0x81; *p++ = 0xF9; put32(p, 0x10000); p += 4; *p++ = 0x72; jz = p++;
    *p++ = 0x8B; *p++ = 0x81; put32(p, 0x5AC); p += 4;
    p = jmp(p, (U32)p, 0x427096); *jz = (U8)(p - (jz + 1));
    p = inc(p, 10); *p++ = 0x31; *p++ = 0xC0; *p++ = 0xC3;
    // M: cmp ecx,0x10000; jb bail; mov eax,[ecx+0x544]; jmp 0x40d4d6 (ret); bail: inc; xor eax,eax; ret
    U8* M = p = (U8*)(((U32)p + 15) & ~15u);
    *p++ = 0x81; *p++ = 0xF9; put32(p, 0x10000); p += 4; *p++ = 0x72; jz = p++;
    *p++ = 0x8B; *p++ = 0x81; put32(p, 0x544); p += 4;
    p = jmp(p, (U32)p, 0x40d4d6); *jz = (U8)(p - (jz + 1));
    p = inc(p, 12); *p++ = 0x31; *p++ = 0xC0; *p++ = 0xC3;
    // N: mov ecx,[ebp-0x10c0]; cmp ecx,0x10000; jb bail; jmp 0x74c92a; bail: inc; xor edx,edx; jmp 0x74c92d (the flags read as 0)
    U8* N = p = (U8*)(((U32)p + 15) & ~15u);
    *p++ = 0x8B; *p++ = 0x8D; put32(p, 0xFFFFEF40); p += 4;
    *p++ = 0x81; *p++ = 0xF9; put32(p, 0x10000); p += 4; *p++ = 0x72; jz = p++;
    p = jmp(p, (U32)p, 0x74c92a); *jz = (U8)(p - (jz + 1));
    p = inc(p, 13); *p++ = 0x31; *p++ = 0xD2; p = jmp(p, (U32)p, 0x74c92d);
    log("stock bytes J K M N:", okJ | okK << 4 | okM << 8 | okN << 12, 0);
    if (okN) patch6(0x74c924, N);
    if (okM) patch6(0x40d4d0, M);
    if (okJ) patch6(0x749c8e, J);
    if (okK) patch6(0x427090, K);
    AddVectoredExceptionHandler(1, veh);
    if (okI) patch6(0x8e4bc0, I);
    if (okH) patch6(0x8cd310, H);
    if (okG) patch6(0x88f55d, G);
    if (okE) patch6(0x74c6cd, E);
    if (okF) patch(0x8ce9c0, F);
    if (okA) patch(0x749aa8, A);
    if (okB) patch(0x74af07, B);
    if (okC) patch(0x47b1d2, C);
    if (okD) patch6(0x74b130, D);
    log("guards installed, cave bytes:", (U32)(p - caves), 0);
    CreateThread(0, 0, watcher, 0, 0, 0);
    return 1;
}
