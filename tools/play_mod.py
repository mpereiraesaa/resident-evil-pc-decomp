#!/usr/bin/env python3
"""Normal play on this Linux development setup, using the prepared Wine/SDL/DXVK runtime.

Build and asset preparation are separate. --check validates paths without
starting Wine or touching the GPU. No QA input/scene fixtures are inherited.
"""
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
PLAY = ROOT / 'build/room3d-playtest'
RUNTIME = ROOT / 'build/wine9-runtime'
PREFIX = ROOT / 'build/wine9-prefix'
WINE = RUNTIME / 'usr/lib/wine/wine'
BASE = RUNTIME / 'usr/lib/i386-linux-gnu/wine'


def environment():
    blocked = ('RE1_TEST_', 'RE1_QA', 'RE1_GAMEPLAY_TEST', 'RE1_MODEL_VIEW', 'RE1_ENTITY_OBJ_EXPORT')
    env = {key: value for key, value in os.environ.items() if not key.startswith(blocked)}
    env.update(WINEPREFIX=str(PREFIX), WINEARCH='win32', WINELOADER=str(WINE),
               WINESERVER=str(RUNTIME / 'usr/lib/wine/wineserver32'),
               WINEDLLPATH=str(BASE / 'i386-windows') + ':' + str(BASE / 'i386-unix'),
               WINEDLLOVERRIDES='d3d11,dxgi=n;mscoree,mshtml=;zlib1=n',
               WINEDEBUG='-all', DXVK_FRAME_RATE='60', DXVK_LOG_LEVEL='error', DXVK_LOG_PATH='none',
               DXVK_CONFIG='dxvk.numCompilerThreads = 2',
               DXVK_STATE_CACHE_PATH=str(PLAY / 'shader-cache'),
               RE1_HD_MODELS='1', RE1_HD_MODELS_DIR=os.environ.get('RE1_HD_MODELS_DIR', str(ROOT / 'assets/hd-models')))
    env['LD_LIBRARY_PATH'] = ':'.join(filter(None, [str(RUNTIME / 'usr/lib/i386-linux-gnu'),
                                                   str(BASE / 'i386-unix'), env.get('LD_LIBRARY_PATH', '')]))
    env['PATH'] = str(RUNTIME / 'usr/lib/wine') + ':' + env.get('PATH', '')
    env.setdefault('RE1_DEBUGLOG', '0')
    if Path('/proc/driver/nvidia/version').exists():
        env.update(__NV_PRIME_RENDER_OFFLOAD='1', __GLX_VENDOR_LIBRARY_NAME='nvidia',
                   __VK_LAYER_NV_optimus='NVIDIA_only', DXVK_FILTER_DEVICE_NAME='NVIDIA')
    return env


def check():
    for path in [WINE, RUNTIME / 'usr/lib/wine/wineserver32', PLAY / 'residentevil.exe']:
        if not path.is_file():
            raise RuntimeError(f'Missing prepared runtime/build: {path}')
    for name in ['d3d11.dll', 'dxgi.dll']:
        path = PREFIX / 'drive_c/windows/system32' / name
        if not path.is_file() or path.stat().st_size < 65536:
            raise RuntimeError(f'Missing native DXVK library: {path}; refusing graphics fallback')
    for path in [PLAY / 'mods/Stage1', ROOT / 'assets/hd-models']:
        if not path.is_dir():
            raise RuntimeError(f'Missing mod assets: {path}')


def main():
    check()
    if sys.argv[1:] == ['--check']:
        print('Prepared normal-play paths valid: Wine/SDL, native DXVK, HD assets, 60 FPS limit.')
        return
    (PLAY / 'shader-cache').mkdir(exist_ok=True)
    os.chdir(PLAY)
    os.execve(WINE, [str(WINE), './residentevil.exe', *sys.argv[1:]], environment())


if __name__ == '__main__':
    try:
        main()
    except RuntimeError as error:
        raise SystemExit(str(error))
