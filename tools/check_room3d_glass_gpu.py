#!/usr/bin/env python3
"""Check alpha composition/depth with the production GL room shader.

Requires the Room3D tools environment and an EGL OpenGL3.3 context. Run under
its shared GPU lease. The backend's existing blend/depth state is reproduced;
production object ordering is checked separately by room3d_render_test.cpp.
This is a component regression, not native-game or whole-room acceptance.
"""
import argparse
from pathlib import Path
import re,subprocess,json,hashlib
import numpy as np
import moderngl
from PIL import Image

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    w=Path(__file__).resolve().parents[1];out=args.out.resolve();out.mkdir(parents=True,exist_ok=True);shared_header=w/'src/marni/ModernLightingShader.h';helper=out/'export.cpp';helper.write_text('#include "'+str(shared_header)+'"\n#include <iostream>\nint main(){std::cout<<sizeof(ModernLight::Frame)<<std::endl<<ModernLightingShader(true,true);}')
    subprocess.run(['g++','-std=c++17',str(helper),'-o',str(out/'export')],check=True);exported=subprocess.check_output([str(out/'export')],text=True);frame_size,shared=exported.split('\n',1);frame=np.zeros((int(frame_size)//16,4),np.float32);frame[1]=(.2,.2,.2,1)
    backend=(w/'src/marni/MarniDX_GL.cpp').read_text();vs=re.search(r'const char\* vs=R"\((.*?)\)";',backend,re.S)[1];fs='#version 330 core\n'+shared+re.search(r'std::string fs=std::string\("#version 330 core\\n"\)\+ModernLightingShader\(true(?:,true)?\)\+R"\((.*?)\)";',backend,re.S)[1]
    ctx=moderngl.create_standalone_context(backend='egl');info={k:ctx.info.get(k)for k in ['GL_VENDOR','GL_RENDERER','GL_VERSION']}
    program=ctx.program(vertex_shader=vs,fragment_shader=fs);program['ModernLighting'].binding=2;ubo=ctx.buffer(frame.tobytes());ubo.bind_to_uniform_block(2);color=ctx.texture((256,256),4,dtype='f4');depth=ctx.depth_texture((256,256));fbo=ctx.framebuffer([color],depth);fbo.use();ctx.enable(moderngl.DEPTH_TEST);ctx.depth_func='<=';ctx.blend_func=(moderngl.SRC_ALPHA,moderngl.ONE_MINUS_SRC_ALPHA)
    present=np.zeros(16,np.float32);present[[0,5,10,12,13,15]]=[2/256,-2/256,1,-1,1,1];program['presentation'].write(present.tobytes())
    for name,value in [('eye',(0,0,0,0)),('right',(1,0,0,0)),('down',(0,1,0,0)),('forward',(0,0,1,0)),('projection',(128,1,1,1)),('center',(128,128,.0001,0)),('draw',(0,0,1,0)),('surface',(.3,0,0,0)),('mlAmbient',(.2,.2,.2,1)),('mlEffects',(0,0,0,0)),('mlFog',(0,0,0,0))]:
     if name in program:program[name]=value
    white=ctx.texture((1,1),4,bytes([255]*4));white.use(0);white.use(1);white.use(2)
    for name,unit in [('image',0),('mlShadow',1),('roomOcclusion',2)]:
     if name in program:program[name]=unit
    objects={}
    def vao(z,rgba,extent=1):
     key=(z,tuple(rgba),extent)
     if key in objects:return objects[key]
     points=np.array([[-extent,-extent],[extent,-extent],[extent,extent],[-extent,-extent],[extent,extent],[-extent,extent]],np.float32)*z
     values={'position':np.column_stack([points,np.full(6,z)]),'uv':np.zeros((6,2)),'tile':np.zeros((6,2)),'grain':np.zeros((6,2)),'color':np.tile(rgba,(6,1)),'normal':np.tile([0,0,-1],(6,1)),'ao':np.ones((6,1)),'emission':np.zeros((6,1)),'density':np.ones((6,1))}
     bindings=[(ctx.buffer(np.asarray(v,np.float32).tobytes()),str(v.shape[1])+'f',name)for name,v in values.items()if name in program];v=ctx.vertex_array(program,bindings);objects[key]=v;return v
    background=(2000,(.2,.3,.4,1),1);pane=(1000,(.1,.5,.9,.25),1);far=(1500,(.9,.7,.1,.4),1)
    def read():return np.frombuffer(color.read(),np.float32).reshape(256,256,4).copy()
    def draw(item,alpha=False):
     ctx.enable(moderngl.BLEND)if alpha else ctx.disable(moderngl.BLEND);fbo.depth_mask=not alpha;vao(*item).render(mode=moderngl.TRIANGLES)
    def reset():fbo.depth_mask=True;fbo.clear(0,0,0,1,depth=1)
    def sample(item):reset();draw(item);return read()
    rows=[];lit_means={}
    for lit in [0,1]:
     frame[0]=(lit,1,0,0);ubo.write(frame.tobytes())
     for z in [800,1200]:
      actor=(z,(.8,.2,.1,1),.25);reset();draw(background);draw(actor);base=read();old_depth=depth.read()
      opaque_pane=sample((pane[0],(*pane[1][:3],1),pane[2]))
      reset();draw(background);draw(actor);draw(pane,True);actual=read();new_depth=depth.read();assert old_depth==new_depth,'alpha wrote depth'
      expected=base[:,:,:3].copy();mask=np.ones((256,256),bool)
      if z<pane[0]:mask[96:160,96:160]=False
      expected[mask]=opaque_pane[:,:,:3][mask]*.25+base[:,:,:3][mask]*.75
      delta=float(np.abs(actual[:,:,:3]-expected).max());assert delta<.00002,(lit,z,delta);assert np.isfinite(actual).all()
      if z==800:lit_means[lit]=float(actual[:,:,:3].mean())
      image=out/f'lit-{lit}-actor-{z}.png';rgb=np.maximum(actual[:,:,:3],0);Image.fromarray(np.clip((rgb/(1+rgb))**(1/2.2)*255,0,255).astype(np.uint8)[::-1]).save(image)
      rows.append({'lit':bool(lit),'actor_z':z,'alpha_max_rgb_error':delta,'depth_unchanged':True,'png':image.name})
     # Two non-intersecting panes: ordering must affect the result and match the
     # far-to-near analytical composition of production shader colors.
     bg=sample(background);far_full=sample((far[0],(*far[1][:3],1),far[2]));near_full=sample((pane[0],(*pane[1][:3],1),pane[2]));reset();draw(background);draw(far,True);draw(pane,True);actual=read();expected=near_full[:,:,:3]*.25+(far_full[:,:,:3]*.4+bg[:,:,:3]*.6)*.75
     error=float(np.abs(actual[:,:,:3]-expected).max());assert error<.00002,error
     reset();draw(background);draw(pane,True);draw(far,True);wrong=read();sensitivity=float(np.abs(actual[:,:,:3]-wrong[:,:,:3]).max());assert sensitivity>.001
     rows.append({'lit':bool(lit),'overlapping_panes_max_error':error,'wrong_order_difference':sensitivity})
    assert abs(lit_means[0]-lit_means[1])>.001,'Frame UBO lighting toggle had no effect'
    result={'scope':'Actual GL driver, production GL room shader/Frame UBO, alpha/depth composition controls. Backend state reproduced from existing DrawMesh; renderer object order is independently covered by32-bit production harness. Not native Linux game or room acceptance.','renderer':info,'frame_size_bytes':int(frame_size),'lit_means':lit_means,'shader_sha256':{'vertex':hashlib.sha256(vs.encode()).hexdigest(),'fragment':hashlib.sha256(fs.encode()).hexdigest()},'checks':rows};(out/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2),flush=True)

if __name__=='__main__':
    main()
