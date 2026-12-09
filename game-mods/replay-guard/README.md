# dsf_replayguard

ASI plugin (`plugins/dsf_replayguard.asi`) that stops seven Driver.exe 1.04 crashes caused by null reads
(replay recorder, vehicle query, a float getter). Each guard is a code cave; the site list is at the top of
`guard.cpp`. It logs to `plugins/dsf_replayguard.log` ("guard fired (site, total)").

Build: `python build.py` (needs LLVM clang-cl and lld-link in `C:\Program Files\LLVM\bin`).
Not installed by `install.cmd`: copy `dsf_replayguard.asi` to `<game>\plugins\` by hand.
