#!/usr/bin/env python3
"""Compare the actual room shader with/without its opaque-depth prepass.

Run with the Room3D tools venv under the shared GPU lock. Tests textured bump
normals, receiver derivatives, D24 ties, draw order, partial coverage and an
alpha layer. Uses separate depth attachments exactly like the game backends.
"""
from pathlib import Path
import argparse, subprocess, re, json, statistics, hashlib, ctypes
import numpy as np
import moderngl
from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--out',type=Path,required=True)
args=parser.parse_args();out=args.out.resolve();out.mkdir(parents=True,exist_ok=True)
(out/'export.cpp').write_text('#include "'+str(ROOT/'src/marni/ModernLightingShader.h')+'"\n#include <fstream>\nint main(){std::ofstream("shared.glsl")<<ModernLightingShader(true,true);std::ofstream("bytes.txt")<<sizeof(ModernLight::Frame);}')
subprocess.run(['g++','-std=c++17',str(out/'export.cpp'),'-o',str(out/'export')],check=True)
subprocess.run([str(out/'export')],cwd=out,check=True)
shared=(out/'shared.glsl').read_text();backend=(ROOT/'src/marni/MarniDX_GL.cpp').read_text()
vs=re.search(r'const char\* vs=R"\((.*?)\)";',backend,re.S)[1]
body=re.search(r'std::string fs=std::string\("#version 330 core\\n"\)\+ModernLightingShader\(true,true\)\+R"\((.*?)\)";',backend,re.S)[1]
fs='#version 330 core\n'+shared+body
ctx=moderngl.create_standalone_context(backend='egl');w,h=640,360
p=ctx.program(vertex_shader=vs,fragment_shader=fs)
p['ModernLighting'].binding=2
frame=np.zeros((int((out/'bytes.txt').read_text())//16,4),np.float32)
frame[0]=(1,1.35,0,0);frame[1]=(.055,.065,.085,1);frame[3]=(0,0,64,1)
a=np.arange(64)*np.pi/32;frame[4:68,0]=np.sin(a)*560;frame[4:68,1]=-1800;frame[4:68,2]=np.cos(a)*560+1000;frame[4:68,3]=15000
frame[68:132]=(1,.9,.72,.05);frame[132:196,3]=-1;frame[260]=(0,-600,1200,230);frame[273,0]=450
ubo=ctx.buffer(frame.tobytes());ubo.bind_to_uniform_block(2)
presentation=np.zeros(16,np.float32);presentation[[0,5,10,12,13,15]]=[2/w,-2/h,1,-1,1,1]
p['presentation'].write(presentation.tobytes())
for name,value in [('eye',(0,-3000,-4000,0)),('right',(1,0,0,0)),('down',(0,.8660254,-.5,0)),('forward',(0,.5,.8660254,0)),('projection',(400,1,1,100)),('center',(w/2,h/2,1/131071,-1/131071)),('surface',(.8,0,.4,0))]:p[name]=value
rng=np.random.default_rng(2082);pixels=rng.integers(100,240,(64,64,4),dtype=np.uint8);pixels[:,:,3]=255
texture=ctx.texture((64,64),4,pixels.tobytes());texture.build_mipmaps();texture.filter=(moderngl.LINEAR_MIPMAP_LINEAR,moderngl.LINEAR);texture.use(0);p['image']=0
shadow=ctx.texture((768,8192),4,np.full((8192,768,4),255,np.uint8).tobytes());shadow.filter=(moderngl.NEAREST,moderngl.NEAREST);shadow.use(1);p['mlShadow']=1
blank=ctx.texture((1,1),1,np.ones(1,np.float32).tobytes(),dtype='f4');p['roomOcclusion']=2
color=ctx.texture((w,h),4,dtype='f4');depth=ctx.depth_texture((w,h));main=ctx.framebuffer([color],depth)
occlusion=ctx.texture((w,h),1,dtype='f4');occlusion.filter=(moderngl.NEAREST,moderngl.NEAREST);occlusion.repeat_x=occlusion.repeat_y=False
predepth=ctx.depth_texture((w,h));pre=ctx.framebuffer([occlusion],predepth)
# Check the actual attachment precision: the game uses D24, including its ties.
gl=ctypes.CDLL('libGL.so.1');depth_formats=[]
for attachment in [depth,predepth]:
 attachment.use(4);value=ctypes.c_int();gl.glGetTexLevelParameteriv(0x0de1,0,0x1003,ctypes.byref(value));depth_formats.append(value.value)
assert depth_formats==[0x81a6,0x81a6],depth_formats

points=[(-5000,-1000),(5000,-1000),(5000,14000),(-5000,14000)];corners=[0,1,2,0,2,3]
def geometry(heights,partial):
 data=[]
 for i,y in enumerate(heights+[-100]):
  for k in corners:
   x,z=points[k];u,v=[(0,0),(8,0),(8,8),(0,8)][k]
   if partial and i<len(heights):x=x*(1-i*.045)+i*180;z=z*(1-i*.035)+i*210
   alpha=.35 if i==len(heights) else 1
   data.append([x,y,z,u,v,u,v,u,v,.4+i*.015,.35+i*.025,.3+i*.035,alpha,0,-1,0,1,0,1])
 return np.asarray(data,np.float32)
buffer=ctx.buffer(reserve=9*6*76)
vao=ctx.vertex_array(p,[(buffer,'3f 2f 2f 2f 4f 3f 1f 1f 1f','position','uv','tile','grain','color','normal','ao','emission','density')])
ctx.enable(moderngl.DEPTH_TEST);ctx.depth_func='<='

def render(order,optimized,overlay):
 blank.use(2);ctx.disable(moderngl.BLEND);main.use();main.depth_mask=True;main.clear(0,0,0,0,depth=1)
 if optimized:
  pre.use();pre.depth_mask=True;pre.clear(1,0,0,1,depth=1);p['draw']=(0,0,1,1)
  for i in order:vao.render(vertices=6,first=i*6)
  main.use();main.depth_mask=True;occlusion.use(2)
 p['draw']=(0,0,1,-1 if optimized else 0)
 for i in order:vao.render(vertices=6,first=i*6)
 if overlay:
  ctx.enable(moderngl.BLEND);ctx.blend_func=(moderngl.SRC_ALPHA,moderngl.ONE_MINUS_SRC_ALPHA);main.depth_mask=False;vao.render(vertices=6,first=len(order)*6);main.depth_mask=True;ctx.disable(moderngl.BLEND)

cases=[('single',[0],[0],False),('back-to-front',list(range(8)),list(range(7,-1,-1)),False),('front-to-back',list(range(8)),list(range(8)),False),('coplanar',[0]*8,list(range(8)),False),('partial-overlap',list(range(8)),[7,2,6,0,1,5,4,3],False),('quantized-ties',[0,.00001,-.00001,.00002],list(range(4)),False),('alpha-overlay',list(range(8)),list(range(8)),True)]
records=[]
for name,heights,order,overlay in cases:
 buffer.write(geometry([v*100 for v in heights],name=='partial-overlap').tobytes());times={False:[],True:[]};images={}
 for repeat in range(8):
  for optimized in [False,True][::1 if repeat%2 else -1]:
   with ctx.query(time=True) as timer:render(order,optimized,overlay)
   ctx.finish()
   if repeat>=2:times[optimized].append(timer.elapsed/1e6)
   if repeat==7:images[optimized]=np.frombuffer(color.read(),np.float32).reshape(h,w,4).copy()
 assert np.isfinite(images[False]).all() and np.isfinite(images[True]).all()
 difference=float(np.max(np.abs(images[False]-images[True])));assert difference==0,(name,difference)
 visible=int(np.count_nonzero(images[False][:,:,3]));assert visible>w*h//10,(name,visible)
 record=dict(case=name,max_difference=difference,visible_pixels=visible,baseline_ms=statistics.median(times[False]),prepass_ms=statistics.median(times[True]));records.append(record);print(json.dumps(record),flush=True)
 if name=='partial-overlap':
  for label,image in [('baseline',images[False]),('prepass',images[True])]:
   rgb=np.maximum(image[:,:,:3],0);rgb=(rgb/(1+rgb))**(1/2.2);Image.fromarray(np.clip(np.flipud(rgb)*255,0,255).astype(np.uint8)).save(out/(label+'.png'))
record=dict(renderer=ctx.info['GL_RENDERER'],shader_sha256=hashlib.sha256(fs.encode()).hexdigest(),frame_bytes=frame.nbytes,depth_internal_formats=depth_formats,separate_depth_attachments=True,production_room_vertex_and_fragment=True,cases=records)
(out/'results.json').write_text(json.dumps(record,indent=2)+'\n')
