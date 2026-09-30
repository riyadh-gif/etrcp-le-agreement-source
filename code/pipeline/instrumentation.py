#!/usr/bin/env python3
"""
instrumentation.py — shared timing + memory profiling helper (Alice & Bob).

Usage:
    from instrumentation import StageTimer, record_stage

    with StageTimer() as t:
        do_work()
    record_stage("MITA_Skenario1", "alice", "mr_generate_key", t.wall_ms, t.peak_kb)

CSV schema (output/perf_log.csv):
    timestamp,scenario,side,stage,wall_ms,peak_kb,cpu_ms,extra
"""
import os
import csv
import time
import tracemalloc
import resource
from datetime import datetime


class StageTimer:
    """Context manager: wall-clock (perf_counter) + peak memory (tracemalloc) + CPU (rusage)."""
    def __init__(self):
        self.wall_ms = 0.0
        self.peak_kb = 0
        self.cpu_ms = 0.0
        self._t0 = None
        self._cpu0 = None
        self._own_trace = False

    def __enter__(self):
        if not tracemalloc.is_tracing():
            tracemalloc.start()
            self._own_trace = True
        tracemalloc.reset_peak()
        self._t0 = time.perf_counter()
        ru = resource.getrusage(resource.RUSAGE_SELF)
        self._cpu0 = ru.ru_utime + ru.ru_stime
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.wall_ms = (time.perf_counter() - self._t0) * 1000.0
        _, peak_bytes = tracemalloc.get_traced_memory()
        self.peak_kb = peak_bytes // 1024
        ru = resource.getrusage(resource.RUSAGE_SELF)
        self.cpu_ms = ((ru.ru_utime + ru.ru_stime) - self._cpu0) * 1000.0
        if self._own_trace:
            tracemalloc.stop()
        return False


def record_stage(output_dir, scenario, side, stage, wall_ms, peak_kb, cpu_ms=None, extra=""):
    """Append one row to output/perf_log.csv. Creates dir + header if needed."""
    os.makedirs(output_dir, exist_ok=True)
    path = os.path.join(output_dir, "perf_log.csv")
    new = not os.path.exists(path)
    with open(path, 'a', newline='') as f:
        w = csv.writer(f)
        if new:
            w.writerow(["timestamp", "scenario", "side", "stage",
                        "wall_ms", "peak_kb", "cpu_ms", "extra"])
        w.writerow([
            datetime.utcnow().isoformat(timespec='seconds'),
            scenario, side, stage,
            f"{wall_ms:.3f}",
            int(peak_kb),
            f"{cpu_ms:.3f}" if cpu_ms is not None else "",
            extra,
        ])


def rusage_children_ms():
    """Cumulative child wall-equivalent CPU (utime+stime) since process start, in ms."""
    ru = resource.getrusage(resource.RUSAGE_CHILDREN)
    return (ru.ru_utime + ru.ru_stime) * 1000.0


def rusage_children_maxrss_kb():
    """Peak RSS across all terminated children, in KB (Linux)."""
    ru = resource.getrusage(resource.RUSAGE_CHILDREN)
    return int(ru.ru_maxrss)  # Linux: already KB
