"""Builds dsf_panelstate.asi (x86, no CRT) with LLVM: python tools/panelstate/build.py   ->  tools/panelstate/dsf_panelstate.asi
Put the .asi in the game's plugins folder (with the game closed). Same way as tools/replayguard/build.py."""

import re
import struct
import subprocess
from pathlib import Path

root = Path(__file__).resolve().parent
llvm = Path(r"C:\Program Files\LLVM\bin")
imps = [
    ("_VirtualProtect@16", "KERNEL32.dll"),
    ("_IsBadReadPtr@8", "KERNEL32.dll"),
    ("_CreateFileA@28", "KERNEL32.dll"),
    ("_WriteFile@20", "KERNEL32.dll"),
    ("_CloseHandle@4", "KERNEL32.dll"),
    ("_GetModuleFileNameA@12", "KERNEL32.dll"),
]
work = root / "build"
work.mkdir(exist_ok=True)
objs = []
for name, dll in imps:  # import library members written by hand: no SDK needed
    s = f"{name}\0{dll}\0".encode()
    o = work / (re.sub(r"\W", "_", name) + ".obj")
    o.write_bytes(struct.pack("<HHHHIIHH", 0, 0xFFFF, 0, 0x14C, 0, len(s), 0, 3 << 2) + s)
    objs.append(str(o))
lib = work / "imports.lib"
lib.unlink(missing_ok=True)
subprocess.run([str(llvm / "llvm-ar.exe"), "rcs", str(lib), *objs], check=True)
subprocess.run(
    [
        str(llvm / "clang-cl.exe"),
        "--target=i686-pc-windows-msvc",
        "/nologo",
        "/c",
        "/O1",
        "/Oi-",
        "/GS-",
        "/Zl",
        "/EHs-",
        "/GR-",
        "/W3",
        "/std:c++17",
        f"/Fo{work / 'p.obj'}",
        str(root / "panelstate.cpp"),
    ],
    check=True,
)
r = subprocess.run(
    [
        str(llvm / "lld-link.exe"),
        "/nologo",
        "/dll",
        "/machine:x86",
        "/entry:DllMain@12",
        "/nodefaultlib",
        "/subsystem:windows",
        f"/out:{root / 'dsf_panelstate.asi'}",
        str(work / "p.obj"),
        str(lib),
    ],
    capture_output=True,
    text=True,
    check=False,
)
print(r.stdout, r.stderr)
