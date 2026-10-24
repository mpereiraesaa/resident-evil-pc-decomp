#!/usr/bin/env python3
"""Render the actual room fragment shader to verify authored camera dimming.

Run via the software room-tool runner to keep the game GPU free. No images,
compiled helpers, or shader files survive this check. Requires moderngl/numpy.
"""
from pathlib import Path
import argparse, json, re, subprocess, tempfile
import moderngl
import numpy as np
ROOT = Path(__file__).resolve().parents[1]

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reference', default='HEAD', help='revision for unchanged default output comparison')
    args=parser.parse_args()
    revision=subprocess.check_output(['git','rev-parse','--verify',args.reference+'^{commit}'],cwd=ROOT,text=True).strip()
    ctx = moderngl.create_standalone_context(backend='egl')
    try:
        backend = (ROOT/'src/marni/MarniDX_GL.cpp').read_text()
        pixel = re.search(r'std::string fs=std::string\("#version 330 core\\n"\)\+ModernLightingShader\(true,true\)\+R"\((.*?)\)";', backend, re.S)[1]
        old = subprocess.check_output(['git','show',revision+':src/marni/MarniDX_GL.cpp'], cwd=ROOT, text=True)
        reference = re.search(r'std::string fs=std::string\("#version 330 core\\n"\)\+ModernLightingShader\(true,true\)\+R"\((.*?)\)";', old, re.S)[1]
        with tempfile.TemporaryDirectory(prefix='re1-shade-') as temporary:
            directory = Path(temporary)
            source = directory/'export.cpp'
            source.write_text('#include "'+str(ROOT/'src/marni/ModernLightingShader.h')+'"\n#include <iostream>\nint main(){std::cout<<ModernLightingShader(true,true);}')
            subprocess.run(['g++','-std=c++17',str(source),'-o',str(directory/'export')], check=True)
            shared = subprocess.check_output([str(directory/'export')], text=True)
        vertex = '''#version 330 core
out vec2 vUV;out vec4 vColor;out vec3 vView,vWorld,vNormal;out float vAO,vEmission,vDensity;
uniform float emissionValue;
void main(){vec2 p=vec2(float((gl_VertexID<<1)&2),float(gl_VertexID&2));gl_Position=vec4(p*2-1,0,1);vUV=p;vColor=vec4(.6,.7,.8,1);vView=vec3(0,0,1000);vWorld=vec3(p.x*1000,0,p.y*1000);vNormal=vec3(0,-1,0);vAO=1;vEmission=emissionValue;vDensity=1;}
'''
        texture=ctx.texture((2,2),4,bytes([120,150,180,255])*4);texture.use(0)
        colour=ctx.texture((16,16),4,dtype='f4');depth=ctx.depth_texture((16,16));frame=ctx.framebuffer([colour],depth);frame.use();ctx.enable(moderngl.DEPTH_TEST)
        def setup(fragment):
            p=ctx.program(vertex_shader=vertex,fragment_shader='#version 330 core\n'+shared+fragment)
            for name,value in {'image':0,'eye':(0,-2000,-2000,0),'projection':(160,1,1,1),'center':(0,0,0,.5),'surface':(.8,0,0,0),'mlEnv':(1,1,0,0),'mlAmbient':(.15,.2,.25,1),'mlFog':(0,0,0,0),'mlEffects':(0,0,0,0)}.items():
                if name in p:p[name].value=value
            p['ModernLighting'].binding=2
            packed=np.zeros((p['ModernLighting'].size//16,4),np.float32)
            packed[0]=(1,1,0,0);packed[1]=(.15,.2,.25,1)
            block=ctx.buffer(packed.tobytes())
            return p,ctx.vertex_array(p,[]),packed,block
        current,vao,current_frame,current_block=setup(pixel)
        before,previous,old_frame,old_block=setup(reference)
        def render(p,v,packed,block,enabled,mode,shade,emission):
            packed[0]=(enabled,1,0,0);block.write(packed.tobytes());block.bind_to_uniform_block(2)
            p['draw']=(mode,0,shade,0);p['emissionValue']=emission
            frame.clear();v.render(vertices=3)
            result=np.frombuffer(colour.read(),np.float32).reshape(16,16,4).copy()
            depth_result=np.frombuffer(depth.read(),np.float32).copy()
            assert np.isfinite(result).all() and np.isfinite(depth_result).all()
            assert np.allclose(depth_result,.5,atol=1e-6), 'depth changed'
            return result
        rows=[]
        for enabled in (0,1):
            for mode in (0,1,2):
                for emission in (0,1):
                    base=render(current,vao,current_frame,current_block,enabled,mode,1,emission)
                    assert np.max(base[:,:,:3])>0, 'blank baseline'
                    original=render(before,previous,old_frame,old_block,enabled,mode,1,emission)
                    assert np.array_equal(base,original),('default changed',enabled,mode,emission)
                    for shade in (0,.13,.17,.5):
                        actual=render(current,vao,current_frame,current_block,enabled,mode,shade,emission)
                        expected=base.copy()
                        if mode<1.5:expected[:,:,:3]*=shade
                        assert np.allclose(actual,expected,rtol=2e-6,atol=1e-7),(enabled,mode,shade,emission,float(np.max(np.abs(actual-expected))))
                        assert np.array_equal(actual[:,:,3],base[:,:,3]),'alpha changed'
                        rows.append(dict(modern=enabled,mode=mode,shade=shade,emission=emission,max_error=float(np.max(np.abs(actual-expected)))))
        print(json.dumps(dict(renderer=ctx.info['GL_RENDERER'],reference=revision,cases=len(rows),default_bit_identical=True,production_ubo=True,depth_invariant=True,max_error=max(x['max_error'] for x in rows)),indent=2))
    finally:ctx.release()

if __name__=='__main__':main()
