"""Loader of the native room tools (tools/native/*.cpp).

The library is compiled on first use into build/native and again when its
source changes. `library()` is None without a compiler, or with
RE1_NATIVE=0: callers then keep their Python path.
"""
import ctypes
import os
import subprocess
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "tools" / "native" / "room3d_raster.cpp"
TARGET = ROOT / "build" / "native" / "room3d_raster.so"
_lock = threading.Lock()
_library, _tried = None, False


def _build():
    if TARGET.exists() and TARGET.stat().st_mtime >= SOURCE.stat().st_mtime:
        return
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    temporary = TARGET.with_name(f"{TARGET.name}.{os.getpid()}.tmp")
    subprocess.run([os.environ.get("CXX", "g++"), "-std=c++17", "-O2", "-ffp-contract=off", "-shared", "-fPIC",
                    str(SOURCE), "-o", str(temporary)], check=True, capture_output=True, text=True)
    os.replace(temporary, TARGET)


def library():
    global _library, _tried
    with _lock:
        if _tried:
            return _library
        _tried = True
        if os.environ.get("RE1_NATIVE") == "0":
            return None
        try:
            _build()
            lib = ctypes.CDLL(str(TARGET))
        except (OSError, subprocess.CalledProcessError) as error:
            print(f"native room tools unavailable, using Python: {getattr(error, 'stderr', None) or error}", file=sys.stderr)
            return None
        c_double_p, c_char_p, c_int, c_void_p = ctypes.POINTER(ctypes.c_double), ctypes.c_char_p, ctypes.c_int, ctypes.c_void_p
        lib.r3_open.argtypes, lib.r3_open.restype = [c_char_p], c_void_p
        lib.r3_close.argtypes, lib.r3_close.restype = [c_void_p], None
        lib.r3_material.argtypes = [c_void_p, c_char_p, c_double_p, c_void_p, c_int, c_int, c_int]
        lib.r3_material.restype = None
        lib.r3_render.argtypes = [c_void_p, c_double_p, c_double_p, ctypes.c_double, c_int, c_int,
                                  c_char_p, c_char_p, c_char_p, c_void_p, c_void_p]
        lib.r3_render.restype = None
        _library = lib
        return _library
