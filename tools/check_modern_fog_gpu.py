#!/usr/bin/env python3
"""Real-driver deferred fog/foreground/HDR parity gate; no game assets required."""
from pathlib import Path
import argparse,subprocess,json,hashlib
ROOT=Path(__file__).resolve().parents[1]
def main():
 import moderngl,numpy as np
 from PIL import Image
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--out',type=Path,required=True)
 parser.add_argument('--width',type=int,default=640);parser.add_argument('--height',type=int,default=360)
 args=parser.parse_args();out=args.out.resolve();out.mkdir(parents=True,exist_ok=True)
 export=out/'export.cpp';export.write_text('#include "'+str(ROOT/'src/marni/ModernFogShader.h')+'"\n#include "'+str(ROOT/'src/marni/ModernPostShader.h')+'"\n#include <fstream>\nint main(){std::ofstream("shared.glsl")<<ModernLightingShader(true);std::ofstream("common.glsl")<<ModernFogCommon(true);std::ofstream("fog.glsl")<<ModernFogPS(true);std::ofstream("composite.glsl")<<ModernFogCompositePS(true);std::ofstream("fog-ubo.glsl")<<ModernFogPS(true,true);std::ofstream("composite-ubo.glsl")<<ModernFogCompositePS(true,true);std::ofstream("post-vs.glsl")<<ModernPostVS(true);std::ofstream("post-ps.glsl")<<ModernPostPS(true);std::ofstream("capacity.txt")<<ModernLight::MaxLights;std::ofstream("bytes.txt")<<sizeof(ModernLight::Frame);}')
 subprocess.run(['g++','-std=c++17',str(export),'-o',str(out/'export')],check=True);subprocess.run([str(out/'export')],cwd=out,check=True)
 W,H=args.width,args.height
 if W<340 or H<330:parser.error('Foreground probes require width >= 340 and height >= 330')
 ctx=moderngl.create_standalone_context(backend='egl');L=int((out/'capacity.txt').read_text());LW,LH=(W+3)//4,(H+3)//4
 vs=(out/'post-vs.glsl').read_text();shared=(out/'shared.glsl').read_text();common=(out/'common.glsl').read_text()
 reference=ctx.program(vertex_shader=vs,fragment_shader='#version 330 core\n'+shared+common+'''uniform sampler2D fogDepth;uniform vec3 baseRadiance;in vec2 uv;out vec4 color;
 void main(){float depth=textureLod(fogDepth,uv,0).r;if(depth>=.999999){color=vec4(.2,.1,.3,.65);return;}
 color=vec4(mlFinish(baseRadiance,mfWorld(uv,depth),mlCamera[0].xyz),.65);}''')
 lowprogram=ctx.program(vertex_shader=vs,fragment_shader=(out/'fog.glsl').read_text());composite=ctx.program(vertex_shader=vs,fragment_shader=(out/'composite.glsl').read_text())
 ubolow=ctx.program(vertex_shader=vs,fragment_shader=(out/'fog-ubo.glsl').read_text());ubocomposite=ctx.program(vertex_shader=vs,fragment_shader=(out/'composite-ubo.glsl').read_text())
 for program in (ubolow,ubocomposite):program['ModernLighting'].binding=2
 post=ctx.program(vertex_shader=vs,fragment_shader=(out/'post-ps.glsl').read_text());post['scene']=0;post['post']=(1/W,1/H,1.65,.1)
 pos=np.zeros((L,4),np.float32);pos[-1]=(0,-1000,4000,16000);colors=np.zeros_like(pos);colors[-1]=(1,.65,.35,5);directions=np.zeros_like(pos);directions[:,3]=-1;shape=np.zeros_like(pos)
 camera=np.array([[0,0,0,H],[1,0,0,0],[0,1,0,0],[0,0,1,0]],np.float32);env=(1,1.65,.00003,0);fog=(.045,.05,.065,.08);screen=(W*.6875,H*.9166667,W/2,H/2)
 base=np.array([.06,.035,.02],np.float32)
 for program in (reference,lowprogram,composite):
  for name,value in [('mlPos',pos),('mlColor',colors),('mlDir',directions),('mlShape',shape),('mlCamera',camera)]:
   if name in program:program[name].write(value.tobytes())
  for name,value in [('mlEnv',env),('mlFog',fog),('mlEffects',(0,0,L,0)),('mlScreen',screen),('mlPipeline',(0,W,H,0)),('mlShadow',1),('fogDepth',0),('baseRadiance',tuple(base))]:
   if name in program:program[name]=value
 composite['fogScene']=0;composite['fogDepth']=2;composite['fogImage']=3
 ubolow['mlShadow']=1;ubolow['fogDepth']=0;ubocomposite['mlShadow']=1;ubocomposite['fogScene']=0;ubocomposite['fogDepth']=2;ubocomposite['fogImage']=3
 packed=np.zeros((int((out/'bytes.txt').read_text())//16,4),np.float32);packed[0]=env;packed[2]=fog;packed[3]=(0,0,L,0)
 packed[4:4+L]=pos;packed[4+L:4+2*L]=colors;packed[4+2*L:4+3*L]=directions;packed[4+3*L:4+4*L]=shape
 packed[4+4*L+8:4+4*L+12]=camera;packed[4+4*L+12]=screen;packed[-1]=(1,W,H,0)
 ubo=ctx.buffer(packed.tobytes());ubo.bind_to_uniform_block(2)
 shadowdata=np.full((L*128,768,4),255,np.uint8);shadow=ctx.texture((768,L*128),4,shadowdata.tobytes());shadow.filter=(moderngl.NEAREST,moderngl.NEAREST);shadow.use(1)
 def texture(w,h,dtype='f4'):
  t=ctx.texture((w,h),4,dtype=dtype);t.filter=(moderngl.NEAREST,moderngl.NEAREST);t.repeat_x=t.repeat_y=False;return t,ctx.framebuffer([t])
 forward,ff=texture(W,H);low,lf=texture(LW,LH,'f2');combined,cf=texture(W,H);display,df=texture(W,H)
 vaos={p:ctx.vertex_array(p,[]) for p in (reference,lowprogram,composite,ubolow,ubocomposite,post)}
 y,x=np.mgrid[:H,:W];z=np.minimum(16000,2000*screen[1]/np.maximum(H-(y+.5)-H/2,1)).astype(np.float32)
 foreground=(x>=240)&(x<254)&(y>=55)&(y<310);thin=(x==327)&(y>=30)&(y<330);z[foreground]=1800;z[thin]=1200;z[:,:20]=131072
 # Match the game's D24 depth precision before the RGBA16F fog reduction.
 depth=ctx.texture((W,H),1,(np.round((z-1)/131071*16777215)/16777215).astype(np.float32).tobytes(),dtype='f4');depth.filter=(moderngl.NEAREST,moderngl.NEAREST);depth.repeat_x=depth.repeat_y=False
 xy=np.stack([(x+.5-screen[2])*z/screen[0],(H-y-.5-screen[3])*z/screen[1],z],axis=-1);trans=np.exp(-env[2]*np.linalg.norm(xy,axis=-1));baseImage=np.zeros((H,W,4),np.float32);baseImage[:,:,:3]=base*trans[:,:,None]+np.array(fog[:3])*(1-trans[:,:,None]);baseImage[:,:,3]=.65;baseImage[:,:20]=(.2,.1,.3,.65)
 scene=ctx.texture((W,H),4,baseImage.tobytes(),dtype='f4');scene.filter=(moderngl.NEAREST,moderngl.NEAREST)
 def draw(program,fb,width,height):fb.use();ctx.viewport=(0,0,width,height);vaos[program].render(vertices=3)
 def read(t,w=W,h=H):return np.frombuffer(t.read(),np.float32).reshape(h,w,4).copy()
 def render(lowshader=lowprogram,compshader=composite):
  depth.use(0);draw(lowshader,lf,LW,LH);scene.use(0);depth.use(2);low.use(3);draw(compshader,cf,W,H);return read(combined)
 results=[]
 for spot,blocked in [(False,False),(True,False),(False,True)]:
  directions[-1]=(0,0,-1,.5) if spot else (0,0,0,-1)
  for p in (reference,lowprogram,composite):p['mlDir'].write(directions.tobytes())
  packed[4+2*L:4+3*L]=directions;ubo.write(packed.tobytes())
  shadowdata[:]=255
  if blocked:shadowdata[(L-1)*128:,:,:2]=0
  shadow.write(shadowdata.tobytes());depth.use(0);draw(reference,ff,W,H);expected=read(forward);candidate=render();uniform=render(ubolow,ubocomposite)
  assert np.isfinite(candidate).all() and np.isfinite(uniform).all()
  assert np.max(np.abs(candidate-uniform))<.00001
  error=np.abs(candidate[:,:,:3]-expected[:,:,:3]);fgerror=float(error[foreground].max());thinerror=float(error[thin].max())
  # A broad plane interpolates smoothly; permit bounded sub-code RGB error.
  # A two-pixel surface missing from low depth must use the exact fallback.
  assert fgerror<.0001,fgerror
  assert thinerror<.000001,thinerror
  assert np.max(np.abs(candidate[:,:20]-expected[:,:20]))<.000001
  assert np.max(np.abs(candidate[:,:,3]-.65))<.000001
  if blocked:assert float(error.max())<.00001
  else:assert float(np.max(expected[:,:,:3]-baseImage[:,:,:3]))>.0001
  # Bloom/tone receives the full composite HDR, not a fog-free bright pass.
  forward.filter=(moderngl.LINEAR,moderngl.LINEAR);combined.filter=(moderngl.LINEAR,moderngl.LINEAR)
  forward.use(0);draw(post,df,W,H);tone_reference=read(display);combined.use(0);draw(post,df,W,H);tone_candidate=read(display)
  toneError=np.abs(tone_candidate[:,:,:3]-tone_reference[:,:,:3]);assert float(np.percentile(toneError,99))<.004
  result=dict(spot=spot,blocked=blocked,max_rgb_error=float(error.max()),p99_rgb_error=float(np.percentile(error,99)),foreground_max_rgb_error=fgerror,thin_foreground_max_rgb_error=thinerror,max_tone_error=float(toneError.max()),p99_tone_error=float(np.percentile(toneError,99)));results.append(result)
  if not spot and not blocked:
   for label,a in [('reference',tone_reference),('deferred',tone_candidate),('difference',np.clip(toneError*20,0,1))]:Image.fromarray(np.clip(np.flipud(a[:,:,:3])*255,0,255).astype(np.uint8)).save(out/(label+'.png'))
 # A dense finite fixture exercises all nodes, not just the final array entry.
 # Keep the total power of the preceding reference source unchanged.
 for l in range(L):
  angle=l*6.283185307/L;pos[l]=(np.sin(angle)*560,-1000,np.cos(angle)*560+4000,16000);colors[l]=(1,.65,.35,5/L)
 dense=[]
 for spot,blocked in [(False,False),(True,False),(False,True)]:
  directions[:]=(0,0,-1,.5) if spot else (0,0,0,-1)
  for program in(reference,lowprogram,composite):
   for name,value in [('mlPos',pos),('mlColor',colors),('mlDir',directions)]:
    if name in program:program[name].write(value.tobytes())
  packed[4:4+L]=pos;packed[4+L:4+2*L]=colors;packed[4+2*L:4+3*L]=directions;ubo.write(packed.tobytes())
  shadowdata[:]=255
  if blocked:shadowdata[(L//2)*128:,:,:2]=0
  shadow.write(shadowdata.tobytes());depth.use(0);draw(reference,ff,W,H);expected=read(forward)
  candidate=render();uniform=render(ubolow,ubocomposite)
  assert np.isfinite(candidate).all() and np.isfinite(uniform).all()
  assert float(np.max(np.abs(candidate-uniform)))<.00001
  error=np.abs(candidate[:,:,:3]-expected[:,:,:3]);fgerror=float(error[foreground].max());thinerror=float(error[thin].max())
  assert fgerror<.0001,fgerror
  assert thinerror<.000001,thinerror
  assert float(np.max(np.abs(candidate[:,:20]-expected[:,:20])))<.000001
  assert float(np.max(np.abs(candidate[:,:,3]-.65)))<.000001
  forward.use(0);draw(post,df,W,H);tone_reference=read(display);combined.use(0);draw(post,df,W,H);tone_candidate=read(display)
  toneError=np.abs(tone_candidate[:,:,:3]-tone_reference[:,:,:3]);assert float(np.percentile(toneError,99))<.004
  dense.append(dict(lights=L,spot=spot,half_sources_blocked=blocked,foreground_max_rgb_error=fgerror,thin_foreground_max_rgb_error=thinerror,max_tone_error=float(toneError.max()),p99_tone_error=float(np.percentile(toneError,99))))
  if not spot and not blocked:
   for label,a in [('dense-reference',tone_reference),('dense-deferred',tone_candidate),('dense-difference',np.clip(toneError*20,0,1))]:Image.fromarray(np.clip(np.flipud(a[:,:,:3])*255,0,255).astype(np.uint8)).save(out/(label+'.png'))
 record=dict(renderer=ctx.info['GL_RENDERER'],source_sha256=hashlib.sha256((out/'fog.glsl').read_bytes()+(out/'composite.glsl').read_bytes()).hexdigest(),width=W,height=H,depth_quantized_24bit=True,frame_bytes=packed.nbytes,depth_aware_foreground=True,thin_foreground_preserved=True,clear_background_preserved=True,scene_alpha_preserved=True,scalar_matches_std140=True,hdr_bloom_includes_fog=True,results=results,dense=dense)
 (out/'results.json').write_text(json.dumps(record,indent=2)+'\n');print(json.dumps(record,indent=2))
if __name__=='__main__':main()
