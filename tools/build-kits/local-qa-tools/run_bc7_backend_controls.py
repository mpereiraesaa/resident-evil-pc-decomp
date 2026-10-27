"""Private production backend controls; no game, installation or activation."""
from pathlib import Path
import fcntl,hashlib,json,os,subprocess,time
r=Path('/home/manuel/personal/ing_pereira/engineering/resident-evil-pc-decomp')
w=r/'build/room3d-publication/43-bc7-integration';q=r/'build/bc7-native-current';tools=q/'tools'
study=json.loads((w/'build/bc7-study/report.json').read_text())
record={'scope':'Actual32-bit production D3D11 sampled-mip/GL stored-block controls only; no whole-game loading/memory/pacing or material-content approval.','source_head':subprocess.check_output(['git','-C',str(w),'rev-parse','a1aad3d'],text=True).strip(),'results':[],'helpers':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in tools.glob('check-backend-*')}}
base_env=dict(os.environ,__NV_PRIME_RENDER_OFFLOAD='1',__GLX_VENDOR_LIBRARY_NAME='nvidia',WINEPREFIX=str(r/'build/qa/wineprefix-2'),WINEDEBUG='-all',WINEDLLOVERRIDES='d3dcompiler_47=n')
scratch=q/'control-current.bc7'
def save(): (q/'backend-controls.json').write_text(json.dumps(record,indent=2)+'\n')
def exercise(name,width,height,blob):
 scratch.write_bytes(blob)
 commands=[('d3d11',['wine',str(tools/'check-backend-d3d32.exe'),'Z:'+str(scratch),str(width),str(height)],{}),('gl33',[str(tools/'check-backend-gl32'),str(scratch),str(width),str(height)],{}),('gl42',[str(tools/'check-backend-gl32'),str(scratch),str(width),str(height)],{'RE1_BC7_GL_CORE42':'1'})]
 for backend,cmd,extra in commands:
  start=time.monotonic();done=subprocess.run(cmd,env=dict(base_env,**extra),text=True,capture_output=True,timeout=120)
  item={'source':name,'dimensions':[width,height],'blocks_sha256':hashlib.sha256(blob).hexdigest(),'backend':backend,'seconds':time.monotonic()-start,'exit':done.returncode,'stdout':done.stdout,'stderr':done.stderr}
  record['results'].append(item);save();print(name,backend,done.returncode,done.stdout[-220:],flush=True)
  if done.returncode:raise RuntimeError('Backend control failed; inspect backend-controls.json')
 scratch.unlink()
with (r/'build/texgen/gpu.lock').open('a') as lock:
 fcntl.flock(lock,fcntl.LOCK_EX)
 try:
  for width,height in [(4,4),(68,40),(16384,4)]:
   size=0;cw,ch=width,height
   while True:
    size+=((cw+3)//4)*((ch+3)//4)*16
    if cw==ch==1:break
    cw,ch=max(1,cw//2),max(1,ch//2)
   # Opaque black mode1 BC7, including padded/tail blocks. D3D independently
   # decodes and point-load-compares all pixels at every mip.
   exercise(f'synthetic-{width}x{height}',width,height,(bytes([2])+bytes(15))*(size//16))
  for m in study['maps']:
   cache=m['cache'];p=w/'build/bc7-study/cache'/cache['cache_file'];data=p.read_bytes();blob=data[64:]
   assert len(blob)==cache['block_bytes'] and hashlib.sha256(blob).hexdigest()==m['blocks_sha256']
   exercise(m['name'],cache['width'],cache['height'],blob)
  record['completed']=True;save()
 finally:
  if scratch.exists():scratch.unlink()
