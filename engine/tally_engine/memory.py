"""How much memory this computer has, and what that allows.

On a desktop the person's own memory is the limit, not a shared server's.
The figures here come from measuring (bench/README.md): the engine needs
about 1.9 GB a million cases at 40 variables, which is some 15 times the
Parquet file and about 5 times the same data as CSV. A file whose estimate
would not fit in the memory free now is not refused: the person is told
before it is opened, and may open it anyway. One that would take more than
half the memory free to read is read a batch of columns at a time
(datasets.read_in_pieces), which needs a fraction of it.

Read with the standard library alone: /proc/meminfo on Linux, the
GlobalMemoryStatusEx call on Windows, and on macOS the total from sysconf
(macOS does not say what is free in one number, so the total stands in).
"""
from __future__ import annotations

import os
import sys

MB = 1024 * 1024
GB = 1024 * MB

# How many bytes of memory reading a file of each kind whole takes, for each
# byte of the file (bench/README.md; the compressed kinds are estimates from
# their usual compression). Past half the memory free, the file is read a
# batch of columns at a time instead (datasets.read_in_pieces).
PER_BYTE = {
    "csv": 5, "tsv": 5, "txt": 5, "json": 6, "jsonl": 6, "ndjson": 6,
    "sav": 9, "por": 9, "dta": 9, "sas7bdat": 9, "xpt": 9,
    "zsav": 15, "omv": 15, "rds": 15, "rdata": 15, "rda": 15, "parquet": 15, "xlsx": 40, "xlsm": 40, "xlsb": 40, "ods": 40, "xls": 20,
    "sqlite": 12, "sqlite3": 12, "db": 12, "db3": 12,
}
# The most a file of each kind took at its peak through everything a person
# does with it (opening, the data check, a change, analyses, a download),
# over the memory the engine held before, with about a fifth more for
# safety: measured with bench/measure.py up to 10 million cases (#23).
# Kinds not measured are taken at reading them whole.
PEAK_PER_BYTE = {"csv": 2.5, "tsv": 2.5, "txt": 2.5, "parquet": 7}
SMALLEST_UPLOAD = 300 * MB          # what the shared server allowed: never less
LARGEST_UPLOAD = 4 * GB
MOST_CLUSTERED = 10_000             # hierarchical clustering: past this it takes minutes


def total() -> int | None:
    """The computer's memory in bytes, or None where it cannot be read."""
    if sys.platform == "win32":
        status = _windows()
        return status[0] if status else None
    try:
        return int(os.sysconf("SC_PHYS_PAGES")) * int(os.sysconf("SC_PAGE_SIZE"))
    except (ValueError, OSError, AttributeError):
        return None


def available() -> int | None:
    """Memory free for a new task now, in bytes; the total where the
    system does not say (macOS); None where neither can be read."""
    if sys.platform == "win32":
        status = _windows()
        return status[1] if status else None
    try:
        with open("/proc/meminfo", encoding="ascii") as f:
            for line in f:
                if line.startswith("MemAvailable:"):
                    return int(line.split()[1]) * 1024
    except (OSError, ValueError, IndexError):
        pass
    return total()


def _windows() -> tuple[int, int] | None:
    import ctypes

    class Status(ctypes.Structure):
        _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
    s = Status()
    s.dwLength = ctypes.sizeof(Status)
    try:
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(s)):
            return int(s.ullTotalPhys), int(s.ullAvailPhys)
    except (AttributeError, OSError):
        pass
    return None


def upload_limit(memory: int | None = None) -> int:
    """The largest file Tally opens: an eighth of the computer's memory
    (so its estimate fits with room to spare), never less than 300 MB and
    never more than 4 GB."""
    memory = total() if memory is None else memory
    if not memory:
        return SMALLEST_UPLOAD
    return max(SMALLEST_UPLOAD, min(LARGEST_UPLOAD, memory // 8))


def needed(size: int, ext: str) -> int:
    """About how much memory reading a file of this size and kind whole takes."""
    return size * PER_BYTE.get(ext.lower(), 10)


def peak(size: int, ext: str) -> int:
    """About the most memory working on a file of this size and kind takes,
    read in pieces where it would not fit whole."""
    ext = ext.lower()
    return int(size * PEAK_PER_BYTE[ext]) if ext in PEAK_PER_BYTE else needed(size, ext)


def too_big(size: int, ext: str, free: int | None = None) -> dict | None:
    """None when a file should fit; otherwise what to tell the person
    before it is opened: the estimate, the memory free and a message."""
    free = available() if free is None else free
    want = peak(size, ext)
    if not free or want <= free * 0.8:
        return None
    return {
        "needed_bytes": want, "available_bytes": free,
        "message": (f"Opening this file may take about {gb(want)} of memory, and this computer has "
                    f"{gb(free)} free. It may run out part way and close Tally. Close other programs "
                    f"first, or open a smaller part of the file (fewer columns or rows)."),
    }


def most_clustered(free: int | None = None) -> int:
    """The most cases hierarchical clustering takes: its distances between
    every pair of cases (8 bytes each, held about three times over) must fit
    in half the memory free, and past 10,000 it would take minutes."""
    free = available() if free is None else free
    if not free:
        return 3000
    fits = int(((free / 2) / (8 * 1.5)) ** 0.5)
    return max(1000, min(MOST_CLUSTERED, fits // 100 * 100))


def whole_cells(free: int | None = None) -> int:
    """The most cells (cases times variables) the data check reads as one
    table; past it, a batch of variables at a time, with the same answer.
    The check takes about 60 bytes a cell held whole, which must fit in a
    quarter of the memory free: 20 million cells on most computers, fewer
    on one with little free."""
    free = available() if free is None else free
    if not free:
        return 5_000_000
    return int(max(1_000_000, min(20_000_000, free / 4 / 60)))


def gb(n: int) -> str:
    return f"{n / GB:.1f} GB" if n >= GB else f"{max(1, round(n / MB)):,} MB"


_last_given = 0.0
_giving = __import__("threading").Lock()


def give_back(every: float = 2.0) -> bool:
    """Hand memory the engine has finished with back to the system, after
    a step that used a lot (opening, a change, the check, a download,
    closing a file). Python's allocator and pyarrow's keep freed memory for
    reuse; on a laptop with little memory it is better given back, so
    other programs (and Tally's own window) have it. At most once every few
    seconds, and never two at once. Returns whether it ran."""
    import gc
    import time

    global _last_given
    if time.monotonic() - _last_given < every or not _giving.acquire(blocking=False):
        return False
    try:
        _last_given = time.monotonic()
        gc.collect()
        try:
            import pyarrow as pa

            pa.default_memory_pool().release_unused()
        except Exception:       # noqa: BLE001  (an older pyarrow, or none: nothing to give back there)
            pass
        if sys.platform.startswith("linux"):
            try:
                import ctypes

                ctypes.CDLL("libc.so.6").malloc_trim(0)
            except (OSError, AttributeError):       # not glibc (musl): it gives memory back by itself
                pass
        return True
    finally:
        _giving.release()
