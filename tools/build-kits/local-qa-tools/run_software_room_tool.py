#!/usr/bin/env python3
"""Run an authoring tool on verified llvmpipe, outside the hardware GPU lease.

Example: python tools/run_software_room_tool.py --root /own/worktree \
    tools/room3d_gate.py ROOM1110 --qa-build /own/qa --no-renders

This does not change a tool's audits, files, exit status, or review rules.
It is for offline authoring only, never native game or texture inference.
"""
import argparse
import ctypes as C
import os
from pathlib import Path
import runpy
import sys


def software_context():
    lib = C.CDLL('libEGL.so.1')
    lib.eglGetProcAddress.argtypes = [C.c_char_p]
    lib.eglGetProcAddress.restype = C.c_void_p
    query_address = lib.eglGetProcAddress(b'eglQueryDevicesEXT')
    string_address = lib.eglGetProcAddress(b'eglQueryDeviceStringEXT')
    if not query_address or not string_address:
        raise RuntimeError('EGL device enumeration is unavailable')
    query = C.CFUNCTYPE(C.c_uint, C.c_int, C.POINTER(C.c_void_p), C.POINTER(C.c_int))(query_address)
    string = C.CFUNCTYPE(C.c_char_p, C.c_void_p, C.c_int)(string_address)
    devices = (C.c_void_p * 64)()
    count = C.c_int()
    if not query(len(devices), devices, C.byref(count)) or not 0 < count.value < len(devices):
        raise RuntimeError('EGL device enumeration failed or may be truncated')
    software = [i for i in range(count.value)
                if b'EGL_MESA_device_software' in (string(devices[i], 0x3055) or b'').split()]
    if len(software) != 1:
        raise RuntimeError(f'Expected one explicit software EGL device, found {software}')
    os.environ['GLCONTEXT_DEVICE_INDEX'] = str(software[0])
    import moderngl
    context = moderngl.create_standalone_context(backend='egl')
    try:
        renderer = context.info['GL_RENDERER']
        if 'llvmpipe' not in renderer.lower():
            raise RuntimeError(f'Refusing non-llvmpipe renderer: {renderer}')
        print(f'SOFTWARE_RENDERER={renderer}; EGL_DEVICE_INDEX={software[0]}', flush=True)
    finally:
        context.release()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path.cwd())
    parser.add_argument('--probe', action='store_true')
    parser.add_argument('tool', nargs='?')
    parser.add_argument('arguments', nargs=argparse.REMAINDER)
    args = parser.parse_args()
    root = args.root.resolve(strict=True)
    tool = (root / args.tool).resolve(strict=True) if args.tool else None
    if tool and (not tool.is_relative_to(root / 'tools') or not tool.is_file() or tool.suffix != '.py'):
        parser.error('Select an existing Python authoring tool inside this worktree/tools')
    if not args.probe and tool is None:
        parser.error('A tool is required unless --probe is specified')
    software_context()
    if args.probe:
        return
    os.chdir(root)
    sys.path.insert(0, str(root))
    sys.path.insert(0, str(root / 'tools'))
    sys.argv = [str(tool), *args.arguments]
    runpy.run_path(str(tool), run_name='__main__')


if __name__ == '__main__':
    main()
