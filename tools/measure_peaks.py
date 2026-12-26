"""Measure every car's conversion memory peak, for tools/batches/car-peaks.json (port_batch.worker_ram).

Each car of the given builds (their work/<media>.job.json, as port_batch wrote them) is converted again by port_batch's own
one-car worker (`port_batch _worker JOB`) in a Windows job object of its own; the job's peak committed memory
(PeakJobMemoryUsed: the worker and anything it starts) is the car's peak. The cars' outputs go to --out, never to the
builds. Results are kept in --out/peaks.json as they come (a run started again skips the cars it has), and written as
{media@game: MiB} to --table at the end (a police or variant build of a car counts with its base car: the larger peak).

    python tools/measure_peaks.py out/build out/build-police out/build-supersnake out/build-jack --out out/peaks
"""

from __future__ import annotations

import argparse
import ctypes
import json
import os
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from dsfforza.build import _win32, port_batch  # noqa: E402

SPARE = 3 << 30  # memory left for the rest of the PC while cars are measured
TIMEOUT = 3 * 3600  # s: one car


def peaks(job) -> tuple[int, int]:
    """(PeakJobMemoryUsed, PeakProcessMemoryUsed) of a job object, bytes."""
    info = _win32.JobExtendedLimits()
    ok = _win32._kernel32().QueryInformationJobObject(
        job, _win32.JOB_OBJECT_EXTENDED_LIMIT_INFORMATION, ctypes.byref(info), ctypes.sizeof(info), None
    )
    return (int(info.PeakJobMemoryUsed), int(info.PeakProcessMemoryUsed)) if ok else (0, 0)


def load_jobs(builds: list[Path], out: Path) -> list[tuple[str, Path, dict]]:
    """(result key, its output folder, the job rewritten to write there) per car of the builds."""
    jobs = []
    for build in builds:
        for path in sorted((build / "work").glob("*.job.json")):
            job = json.loads(path.read_text(encoding="utf-8"))
            folder = out / build.name
            folder.mkdir(parents=True, exist_ok=True)
            job["chunk"] = str(folder / f"{job['media']}.chnk")
            job["report"] = str(folder / f"{job['media']}.json")
            if job.get("sound_dir"):
                job["sound_dir"] = str(folder / "sound")
            jobs.append((f"{build.name}/{job['media']}", folder, job))
    return jobs


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("builds", nargs="+", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--table", type=Path, default=REPO / "tools" / "batches" / "car-peaks.json")
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 4) // 2))
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    results_path = args.out / "peaks.json"
    results = json.loads(results_path.read_text(encoding="utf-8")) if results_path.exists() else {}
    jobs = [j for j in load_jobs(args.builds, args.out) if j[0] not in results]
    # heaviest first (the old table's guess), so the big cars do not start last and run on alone
    jobs.sort(key=lambda j: -port_batch.worker_ram(j[2]))
    total = len(jobs) + len(results)
    print(f"{len(jobs)} cars to measure ({len(results)} done before), up to {args.workers} at a time", flush=True)
    running: list[tuple] = []  # (key, job object, process, log file, reserved bytes, started)
    started_all = time.time()

    def finish(item, timed_out=False):
        key, jobh, _proc, log, _reserve, began = item
        job_peak, proc_peak = peaks(jobh)
        log.close()
        report_path = Path(by_key[key]["report"])
        report = json.loads(report_path.read_text(encoding="utf-8")) if report_path.exists() else {}
        results[key] = {
            "car": port_batch._car_key(by_key[key]),
            "peak_mib": job_peak >> 20,
            "process_peak_mib": proc_peak >> 20,
            "seconds": round(time.time() - began, 1),
            "ok": bool(report.get("ok")) and not timed_out,
            "error": "timeout" if timed_out else report.get("error"),
        }
        _win32.close_handle(jobh)
        tmp = results_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(results, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        tmp.replace(results_path)
        r = results[key]
        done = len(results)
        print(
            f"[{done}/{total}] {key}: {r['peak_mib']} MiB, {r['seconds']} s{'' if r['ok'] else ' FAILED ' + str(r['error'])[:120]}",
            flush=True,
        )

    by_key = {k: j for k, _, j in load_jobs(args.builds, args.out)}
    queue = list(jobs)
    while queue or running:
        for item in list(running):
            if item[2].poll() is not None:
                running.remove(item)
                finish(item)
            elif time.time() - item[5] > TIMEOUT:
                item[2].kill()
                item[2].wait()
                running.remove(item)
                finish(item, timed_out=True)
        while queue and len(running) < args.workers:
            key, folder, job = queue[0]
            reserve = port_batch.worker_ram(job)
            available = _win32.memory_bytes()[1] or 0
            # the running cars have not all reached their peak: count what they may still take
            still = sum(max(0, r[4] - peaks(r[1])[0]) for r in running)
            if running and available - still - reserve < SPARE:
                break
            queue.pop(0)
            job_path = folder / f"{job['media']}.job.json"
            job_path.write_text(json.dumps(job, indent=1), encoding="utf-8")
            log = (folder / f"{job['media']}.log").open("w", encoding="utf-8")
            jobh = _win32.create_job_object(_win32.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE, extended=True)
            proc = subprocess.Popen(
                [sys.executable, "-m", "dsfforza.build.port_batch", "_worker", str(job_path)],
                stdout=log,
                stderr=subprocess.STDOUT,
                cwd=str(REPO),
                env={**os.environ, "PYTHONUNBUFFERED": "1", **port_batch.WORKER_ENV},
                creationflags=0x4,  # CREATE_SUSPENDED: it joins its job object before it runs
            )
            _win32.assign_to_job(jobh, proc._handle)
            _resume(proc.pid)
            running.append((key, jobh, proc, log, reserve, time.time()))
        time.sleep(1)

    table = {}
    for r in results.values():
        if r["ok"] and r["peak_mib"]:
            table[r["car"]] = max(table.get(r["car"], 0), r["peak_mib"])
    old = json.loads(args.table.read_text(encoding="utf-8")) if args.table.exists() else {}
    merged = {**old, **table}
    args.table.write_text(json.dumps(dict(sorted(merged.items())), indent=1) + "\n", encoding="utf-8")
    failed = [k for k, r in results.items() if not r["ok"]]
    print(
        f"{len(table)} cars measured into {args.table} in {(time.time() - started_all) / 3600:.1f} h; {len(failed)} failed: {', '.join(failed)}"
    )
    return 0


def _resume(pid: int) -> None:
    """Resume a process started suspended (it joins its job object before it runs)."""
    ntdll = ctypes.WinDLL("ntdll")
    k32 = _win32._kernel32()
    handle = k32.OpenProcess(0x0800, False, pid)  # PROCESS_SUSPEND_RESUME
    try:
        ntdll.NtResumeProcess(handle)
    finally:
        k32.CloseHandle(handle)


if __name__ == "__main__":
    sys.exit(main())
