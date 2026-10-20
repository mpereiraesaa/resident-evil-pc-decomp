#!/usr/bin/env python3
"""Run real-driver lighting/shadow/HDR bloom invariants (requires moderngl).

Writes three diagnostic PNGs and numerical results. No game files are changed.
Run with the Room3D tools venv; this is an optional GPU gate, not a unittest import.
"""
from pathlib import Path
import argparse, subprocess, re, ast
ROOT=Path(__file__).resolve().parents[1]

def main():
    import moderngl,numpy as np,json
    from PIL import Image
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    work=args.out.resolve()/'shaders';work.mkdir(parents=True,exist_ok=True)
    includes=''.join('#include "'+str(ROOT/'src/marni'/name)+'"\n' for name in ['ModernLightingShader.h','ModernPostShader.h'])
    cpp=includes+'#include <fstream>\nint main(){std::ofstream("lighting-glsl.txt")<<ModernLightingShader(true);std::ofstream("post-vs.glsl")<<ModernPostVS(true);std::ofstream("post-ps.glsl")<<ModernPostPS(true);}'
    helper=work/'export.cpp';helper.write_text(cpp)
    subprocess.run(['g++','-std=c++17',str(helper),'-o',str(work/'export')],check=True)
    subprocess.run([str(work/'export')],cwd=work,check=True)

    ctx=moderngl.create_standalone_context(backend='egl');shared=(work/'lighting-glsl.txt').read_text()
    vs='''#version 330 core
    out vec2 uv;void main(){uv=vec2(float((gl_VertexID<<1)&2),float(gl_VertexID&2));gl_Position=vec4(uv*2-1,0,1);}'''
    fs='#version 330 core\n'+shared+'''\nin vec2 uv;out vec4 result;
    void main(){vec3 p=vec3((uv.x-.5)*3000,0,(uv.y-.5)*3000);result=vec4(mlShadeSurface(vec3(.5),p,vec3(0,-1,0),1,0,vec3(0,-3000,-2500),0,.8,0),1);}'''
    backend=(ROOT/'src/marni/MarniDX_GL.cpp').read_text()
    raw=lambda name:re.search(r'const char\* '+name+r'\s*=\s*R"\((.*?)\)";',backend,re.S)[1]
    roomvs=re.search(r'const char\* vs=R"\((.*?)\)";',backend,re.S)[1]
    roomps='#version 330 core\n'+shared+re.search(r'std::string fs=std::string\("#version 330 core\\n"\)\+ModernLightingShader\(true\)\+R"\((.*?)\)";',backend,re.S)[1]
    modelps='#version 330 core\n'+shared+re.search(r'std::string pixel=std::string\("#version 330 core\\n"\)\+ModernLightingShader\(true\)\+R"\((.*?)\)";',backend,re.S)[1]
    for name,vertex,pixel in [('room',roomvs,roomps),('dense',raw('kDenseVertexSrc'),modelps),('post',(work/'post-vs.glsl').read_text(),(work/'post-ps.glsl').read_text())]:
        linked=ctx.program(vertex_shader=vertex,fragment_shader=pixel);linked.release()
    p=ctx.program(vertex_shader=vs,fragment_shader=fs);vao=ctx.vertex_array(p,[]);color=ctx.texture((256,256),4,dtype='f4');fb=ctx.framebuffer([color]);fb.use()
    shadow=ctx.texture((6*128,32*128),4,np.full((32*128,6*128,4),255,np.uint8).tobytes());shadow.filter=(moderngl.NEAREST,moderngl.NEAREST);shadow.use(1);p['mlShadow']=1
    for name,n in [('mlPos',32),('mlColor',32),('mlDir',32),('mlShape',32),('mlActor',8),('mlHeight',8)]:
     if name in p:p[name].write(np.zeros((n,4),np.float32).tobytes())
    p['mlEnv']=(1,2,0,0);p['mlAmbient']=(.015,.02,.03,1);p['mlFog']=(0,0,0,0);p['mlEffects']=(0,0,1,0)
    pos=np.zeros((32,4),np.float32);pos[0]=(0,-1800,0,5000);p['mlPos'].write(pos.tobytes());lc=np.zeros((32,4),np.float32);lc[0]=(1,.65,.3,3);p['mlColor'].write(lc.tobytes());ld=np.zeros((32,4),np.float32);ld[:,3]=-1;p['mlDir'].write(ld.tobytes())
    def render():
     vao.render(mode=moderngl.TRIANGLES,vertices=3);return np.frombuffer(color.read(),np.float32).reshape(256,256,4).copy()
    a=render();actors=np.zeros((8,4),np.float32);actors[0]=(0,-700,0,230);p['mlActor'].write(actors.tobytes());h=np.zeros((8,4),np.float32);h[0,0]=450;p['mlHeight'].write(h.tobytes());p['mlEffects']=(0,0,1,1);b=render()
    actors[0,0]=1100;p['mlActor'].write(actors.tobytes());c=render()
    centre=lambda image:float(image[120:136,120:136,:3].mean())
    assert centre(b)<centre(a)*.3,(centre(a),centre(b));assert centre(c)>centre(a)*.9,(centre(a),centre(c))
    assert np.isfinite(a).all() and np.isfinite(b).all() and np.isfinite(c).all()
    # Light 31 exercises the expanded arrays AND the last atlas row. A 16-light
    # shader/uniform upload or wrong atlas divisor cannot pass this check.
    p['mlEffects']=(0,0,32,0)
    pos[31]=pos[0];pos[0]=0;p['mlPos'].write(pos.tobytes())
    lc[31]=lc[0];lc[0]=0;p['mlColor'].write(lc.tobytes())
    last=render();assert abs(centre(last)-centre(a))<.0001
    blocked=np.full((32*128,6*128,4),255,np.uint8);blocked[31*128:32*128,:,:2]=0
    shadow.write(blocked.tobytes());last_blocked=render()
    assert centre(last_blocked)<centre(last)*.15,(centre(last),centre(last_blocked))
    # A single opaque edge must cross continuously through a shadow texel.
    # Equal-weight four-tap PCF gives a visible 0/.5/1 staircase here.
    edgefs='#version 330 core\n'+shared+'''\nin vec2 uv;out vec4 result;
    void main(){float v=mlVisibilitySurface(vec3((uv.x-.5)*60,0,1000),vec3(0,0,-1),0);result=vec4(v,v,v,1);}'''
    edge=ctx.program(vertex_shader=vs,fragment_shader=edgefs);ev=ctx.vertex_array(edge,[])
    ep=np.zeros((32,4),np.float32);ep[0,3]=5000;edge['mlPos'].write(ep.tobytes());edge['mlShadow']=1
    edge_atlas=np.full((32*128,6*128,4),255,np.uint8)
    edge_atlas[:128,4*128:4*128+64,:2]=0;shadow.write(edge_atlas.tobytes())
    ev.render(mode=moderngl.TRIANGLES,vertices=3)
    edge_image=np.frombuffer(color.read(),np.float32).reshape(256,256,4).copy()
    transition=edge_image[128,:,0];steps=np.diff(transition)
    assert transition[0]<.0001 and transition[-1]>.9999
    assert steps.min()>-.0001 and steps.max()<.025,float(steps.max())
    assert len(np.unique(np.round(transition,4)))>40
    # A flat wall cannot shadow itself merely because its lighting normal is
    # smoothed. Collinear camera/light also exercises the Fresnel cosine limit.
    receiverfs='#version 330 core\n'+shared+'''\nin vec2 uv;out vec4 result;
    void main(){vec3 w=vec3((uv.x-.5)*8000,(uv.y-.5)*500,12000);
    result=vec4(mlRadiance(w,normalize(vec3(.6,0,-.8)),1,0,vec3(.5),1,0,vec3(0)),1);}'''
    receiver=ctx.program(vertex_shader=vs,fragment_shader=receiverfs);rv=ctx.vertex_array(receiver,[])
    for name,count in [('mlPos',32),('mlColor',32),('mlDir',32),('mlShape',32),('mlActor',8),('mlHeight',8)]:
     if name in receiver:receiver[name].write(np.zeros((count,4),np.float32).tobytes())
    for name,value in [('mlAmbient',(0,0,0,1)),('mlEffects',(0,0,1,0)),('mlEnv',(1,1,0,0))]:
     if name in receiver:receiver[name]=value
    rp=np.zeros((32,4),np.float32);rp[0,3]=30000;receiver['mlPos'].write(rp.tobytes())
    rc=np.zeros_like(rp);rc[0]=(1,1,1,3);receiver['mlColor'].write(rc.tobytes())
    rd=np.zeros_like(rp);rd[:,3]=-1;receiver['mlDir'].write(rd.tobytes());receiver['mlShadow']=1
    wall_atlas=np.full((32*128,6*128,4),255,np.uint8);shadow.write(wall_atlas.tobytes())
    rv.render(mode=moderngl.TRIANGLES,vertices=3);wall_unblocked=np.frombuffer(color.read(),np.float32).reshape(256,256,4).copy()
    cu=2*(np.arange(128)+.5)/128-1;cx,cy=np.meshgrid(cu,cu)
    depth=np.rint(12000*np.sqrt(1+cx*cx+cy*cy)/30000*65535).astype(np.uint32)
    wall_atlas[:128,4*128:5*128,0]=depth>>8;wall_atlas[:128,4*128:5*128,1]=depth&255
    shadow.write(wall_atlas.tobytes());rv.render(mode=moderngl.TRIANGLES,vertices=3)
    wall_self=np.frombuffer(color.read(),np.float32).reshape(256,256,4).copy()
    assert np.isfinite(wall_unblocked).all() and np.isfinite(wall_self).all(),'non-finite collinear Fresnel output'
    assert wall_unblocked[:,:,:3].min()>.001
    wall_visibility=wall_self[:,:,:3]/wall_unblocked[:,:,:3]
    assert wall_visibility.min()>.999,float(wall_visibility.min())
    # Fixed-exposure HDR bloom: an emissive patch must add light outside itself.
    post=ctx.program(vertex_shader=(work/'post-vs.glsl').read_text(),fragment_shader=(work/'post-ps.glsl').read_text());pv=ctx.vertex_array(post,[])
    source=np.zeros((256,256,4),np.float32);source[:,:,3]=1;source[120:136,120:136,:3]=8;tex=ctx.texture((256,256),4,source.tobytes(),dtype='f4');tex.filter=(moderngl.LINEAR,moderngl.LINEAR);tex.repeat_x=tex.repeat_y=False;tex.use(0);post['scene']=0
    post['post']=(1/256,1/256,2,0);pv.render(vertices=3);without=np.frombuffer(color.read(),np.float32).reshape(256,256,4).copy()
    post['post']=(1/256,1/256,2,.1);pv.render(vertices=3);with_bloom=np.frombuffer(color.read(),np.float32).reshape(256,256,4).copy()
    assert with_bloom[116:120,120:136,:3].mean()>without[116:120,120:136,:3].mean()+.01
    assert (with_bloom[0:20,0:20,:3]==0).all() # no full-screen brightness wash
    out=args.out.resolve();out.mkdir(parents=True,exist_ok=True)
    for name,data in [('unshadowed',a),('shadowed',b),('caster-moved',c)]:
     display=np.power(np.maximum(data[:,:,:3]*2,0)/(1+np.maximum(data[:,:,:3]*2,0)),1/2.2);Image.fromarray(np.clip(display*255,0,255).astype('uint8')[::-1]).save(out/(name+'.png'))
    Image.fromarray(np.clip(edge_image[:,:,:3]*255,0,255).astype('uint8')).save(out/'static-shadow-edge.png')
    record=dict(renderer=ctx.info['GL_RENDERER'],linked_backend_pipelines=['room','dense','post'],unshadowed_centre=centre(a),shadowed_centre=centre(b),moved_centre=centre(c),moving_shadow=True,light_31_matches_light_0=True,last_atlas_row_occludes=True,hdr_bloom_spreads_locally=True,black_remote_region_preserved=True,finite=True,static_shadow_edge_max_step=float(steps.max()),static_shadow_edge_continuous=True,smooth_receiver_self_shadow_minimum=float(wall_visibility.min()),collinear_fresnel_finite=True)
    (out/'results.json').write_text(json.dumps(record,indent=2)+'\n');print(json.dumps(record))

if __name__=='__main__':main()
