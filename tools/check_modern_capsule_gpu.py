#!/usr/bin/env python3
"""Compare production capsule culling against the original GPU shadow equation.

Requires the Room3D tools venv and exclusive GPU lock. Writes numerical parity
and alternating GPU timing results, including short/vertical rays and self
receivers. Does not launch the game or change installed files.
"""
from pathlib import Path
import subprocess,re,json,hashlib,statistics
import numpy as np
import moderngl
import argparse
ROOT=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--out',type=Path,required=True);args=parser.parse_args()
root=ROOT;out=args.out.resolve();out.mkdir(parents=True,exist_ok=True)
(out/'export.cpp').write_text('#include "'+str(root/'src/marni/ModernLightingShader.h')+'"\n#include <fstream>\nint main(){std::ofstream("original.glsl")<<ModernLightingShader(true);}')
subprocess.run(['g++','-std=c++17',str(out/'export.cpp'),'-o',str(out/'export')],check=True);subprocess.run([str(out/'export')],cwd=out,check=True)
shared=(out/'original.glsl').read_text()
reference="""float referenceShadow(F3 p,F3 lamp,float self) {
 F3 ray=lamp-p;float len=length(ray);ray/=max(len,1.0);float visibility=1.0;
 for(int j=0;j<8;++j){if(float(j)>=mlEffects.w)break;F3 c=mlActor[j].xyz;float rad=mlActor[j].w;
  if(self>0.5 && length(p-c)<mlHeight[j].x+rad*2.0)continue;
  // Alternate closest points on finite light ray and vertical capsule segment.
  float t=clamp(dot(c-p,ray),0.0,len);F3 q=p+ray*t;
  F3 cp=F3(c.x,clamp(q.y,c.y-mlHeight[j].x,c.y+mlHeight[j].x),c.z);
  t=clamp(dot(cp-p,ray),0.0,len);float d=length(p+ray*t-cp);
  float penumbra=rad*.3+max(t,0.0)*.015;
  visibility*=mix3(1.0,smoothstep(rad-penumbra,rad+penumbra,d),step(25.0,t)*step(t,len-25.0));
 }return visibility;
}
"""
ctx=moderngl.create_standalone_context(backend='egl');w,h=1024,512;rng=np.random.default_rng(2081)
points=rng.uniform(-20000,20000,(h,w,3)).astype('f4');lamps=rng.uniform(-20000,20000,(h,w,3)).astype('f4')
# Include short and vertical light rays, self-shadow receivers, and cap/edge probes.
lamps[:32]=points[:32]+rng.uniform(-.2,.2,(32,w,3));lamps[32:64,:,0]=points[32:64,:,0];lamps[32:64,:,2]=points[32:64,:,2]
points[64:128]=rng.uniform(-1500,1500,(64,w,3));lamps[64:128]=rng.uniform(-1500,1500,(64,w,3))
vs='#version 330 core\nout vec2 uv;void main(){uv=vec2(float((gl_VertexID<<1)&2),float(gl_VertexID&2));gl_Position=vec4(uv*2-1,0,1);}'
inputs='\nuniform sampler2D points,lamps;in vec2 uv;out vec4 result;'
fs='#version 330 core\n'+shared+reference+inputs+'''\nvoid main(){vec3 p=texture(points,uv).xyz,l=texture(lamps,uv).xyz;
float a=referenceShadow(p,l,step(.5,uv.x)),b=mlActorShadow(p,l,step(.5,uv.x));result=vec4(a,b,abs(a-b),1);}'''
p=ctx.program(vertex_shader=vs,fragment_shader=fs);vao=ctx.vertex_array(p,[])
for slot,data in [(2,points),(3,lamps)]:
 t=ctx.texture((w,h),3,data.tobytes(),dtype='f4');t.filter=(moderngl.NEAREST,moderngl.NEAREST);t.use(slot)
p['points']=2;p['lamps']=3
actors=np.zeros((8,4),np.float32);actors[:,:3]=rng.uniform(-800,800,(8,3));actors[:,3]=rng.uniform(100,350,8)
heights=np.zeros((8,4),np.float32);heights[:,0]=rng.uniform(100,1200,8)
p['mlActor'].write(actors.tobytes());p['mlHeight'].write(heights.tobytes())
color=ctx.texture((w,h),4,dtype='f4');fb=ctx.framebuffer([color]);fb.use();records=[]
for count in [0,1,2,8]:
 p['mlEffects']=(0,0,0,count);vao.render(vertices=3);a=np.frombuffer(color.read(),np.float32).reshape(h,w,4)
 diff=a[:,:,2];r=dict(actors=count,samples=w*h,max_difference=float(diff.max()),changed=int(np.count_nonzero(diff>1e-6)),shadowed_samples=int(np.count_nonzero(a[:,:,0]<.999)));assert np.isfinite(a).all();assert r['changed']==0,r
 if count:assert r['shadowed_samples']>100,r
 records.append(r)
# Time the actual shader function for a floor and a dense 64-node chandelier.
w,h=640,360;points=np.zeros((h,w,3),np.float32);points[:,:,0]=np.linspace(-5000,5000,w)[None,:];points[:,:,2]=np.linspace(-3000,3000,h)[:,None]
pt=ctx.texture((w,h),3,points.tobytes(),dtype='f4');pt.filter=(moderngl.NEAREST,moderngl.NEAREST);pt.use(2)
color=ctx.texture((w,h),4,dtype='f4');fb=ctx.framebuffer([color]);fb.use();programs=[]
for name,fun in [('original','referenceShadow'),('candidate','mlActorShadow')]:
 fs='#version 330 core\n'+shared+reference+inputs+'''\nvoid main(){vec3 p=texture(points,uv).xyz;float light=0;
 for(int l=0;l<64;++l){float angle=float(l)*.09817477;vec3 lamp=vec3(sin(angle)*560,-3000,cos(angle)*560+1300);light+='''+fun+'''(p,lamp,0);}result=vec4(light/64,0,0,1);}'''
 prog=ctx.program(vertex_shader=vs,fragment_shader=fs);prog['points']=2;prog['mlActor'].write(actors.tobytes());prog['mlHeight'].write(heights.tobytes());prog['mlEffects']=(0,0,0,1)
 programs.append((name,ctx.vertex_array(prog,[])))
values={name:[]for name,_ in programs};images={}
for repeat in range(24):
 for name,vao in programs[::1 if repeat%2 else -1]:
  with ctx.query(time=True) as timer:vao.render(vertices=3)
  ctx.finish()
  if repeat>=4:values[name].append(timer.elapsed/1e6)
  if repeat==23:images[name]=np.frombuffer(color.read(),np.float32).copy()
assert np.array_equal(images['original'],images['candidate'])
r=dict(renderer=ctx.info['GL_RENDERER'],parity=records,benchmark={name:dict(median_ms=statistics.median(v),samples_ms=v)for name,v in values.items()},identical_benchmark_images=True)
(out/'result.json').write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(r,indent=2))
