import re
import struct
import subprocess
from pathlib import Path

root = Path(__file__).resolve().parent
llvm = Path(r"C:\Program Files\LLVM\bin")
imps = [
    ("_VirtualProtect@16", "KERNEL32.dll"),
    ("_CreateFileA@28", "KERNEL32.dll"),
    ("_WriteFile@20", "KERNEL32.dll"),
    ("_CloseHandle@4", "KERNEL32.dll"),
    ("_GetModuleFileNameA@12", "KERNEL32.dll"),
    ("_Sleep@4", "KERNEL32.dll"),
    ("_CreateThread@24", "KERNEL32.dll"),
    ("_AddVectoredExceptionHandler@8", "KERNEL32.dll"),
]
objs = []
for n, dll in imps:
    s = f"{n}\0{dll}\0".encode()
    o = root / (re.sub(r"\W", "_", n) + ".obj")
    o.write_bytes(struct.pack("<HHHHIIHH", 0, 0xFFFF, 0, 0x14C, 0, len(s), 0, 3 << 2) + s)
    objs.append(str(o))
lib = root / "imports.lib"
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
        f"/Fo{root / 'g.obj'}",
        str(root / "guard.cpp"),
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
        f"/out:{root / 'dsf_replayguard.asi'}",
        str(root / "g.obj"),
        str(lib),
    ],
    capture_output=True,
    text=True,
    check=False,
)
print(r.stdout, r.stderr)
