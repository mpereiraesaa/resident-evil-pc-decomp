"""Run lighting/deployment checks on llvmpipe without occupying the game GPU."""
from pathlib import Path
import os,sys,ctypes as C,unittest
r=Path('/home/manuel/personal/ing_pereira/engineering/resident-evil-pc-decomp')
l=Path(os.environ.get('RE1_CHECK_ROOT',str(r/'build/room3d-publication/43-room-lighting')))
os.chdir(l);sys.path.insert(0,str(l))
lib=C.CDLL('libEGL.so.1');lib.eglGetProcAddress.argtypes=[C.c_char_p];lib.eglGetProcAddress.restype=C.c_void_p
query=C.CFUNCTYPE(C.c_uint,C.c_int,C.POINTER(C.c_void_p),C.POINTER(C.c_int))(lib.eglGetProcAddress(b'eglQueryDevicesEXT'))
string=C.CFUNCTYPE(C.c_char_p,C.c_void_p,C.c_int)(lib.eglGetProcAddress(b'eglQueryDeviceStringEXT'))
devices=(C.c_void_p*16)();count=C.c_int();assert query(16,devices,C.byref(count))
software=[i for i in range(count.value) if b'EGL_MESA_device_software' in (string(devices[i],0x3055)or b'')]
assert len(software)==1,software
os.environ['GLCONTEXT_DEVICE_INDEX']=str(software[0])
import moderngl
ctx=moderngl.create_standalone_context(backend='egl');print('CHECK_RENDERER='+ctx.info['GL_RENDERER'],flush=True);assert 'llvmpipe' in ctx.info['GL_RENDERER'].lower();ctx.release()
modules=['tests.test_room3d_mansion_lighting','tests.test_room3d_modern_lighting','tests.test_mansion_lighting_deployment','tests.test_room3d_quality_tools','tests.test_room3d_reading','tests.test_scd_object_decode']
if os.environ.get('RE1_CHECK_MODULES'):modules=os.environ['RE1_CHECK_MODULES'].split(',')
suite=unittest.defaultTestLoader.discover(str(l/'tests'),top_level_dir=str(l/'tests')) if '--all' in sys.argv else unittest.defaultTestLoader.loadTestsFromNames(modules if os.environ.get('RE1_CHECK_MODULES') else modules+['tests.test_projected_shader_abi'])
result=unittest.TextTestRunner(verbosity=1).run(suite)
raise SystemExit(0 if result.wasSuccessful() else 1)
