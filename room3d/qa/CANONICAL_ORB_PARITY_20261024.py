"""Production/default and private eagle migration parity, CPU only; no exports."""
from pathlib import Path
import copy,hashlib,json,os,random,subprocess,sys,types
import numpy as np
W=Path(__file__).resolve().parents[2]
R=Path(subprocess.check_output(['git','rev-parse','--path-format=absolute','--git-common-dir'],cwd=W,text=True).strip()).parent
sys.path.insert(0,str(W/'tools'))
import room3d_handmade as handmade
import room3d_reading as reading

def sha(text):return hashlib.sha256(text.encode()).hexdigest()
def module(text,path,name):
    m=types.ModuleType(name);m.__file__=str(path);sys.modules[name]=m
    exec(compile(text,str(path),'exec'),m.__dict__);return m

def available():
    free=int(next(line.split()[1] for line in Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:')))*1024
    assert free>=8*1024**3
    return free

def build(mod,data,rdt):
    free=available();random.seed(1060);np.random.seed(1060)
    builder=mod.Builder(copy.deepcopy(data),rdt);mesh=builder.build()
    return mesh,builder.rig.__dict__,free

def main():
    baseline='26c5af1'
    paths=['tools/room3d_handmade.py','tools/room3d_reading.py']
    old={p:subprocess.check_output(['git','show',baseline+':'+p],cwd=W,text=True) for p in paths}
    hm=module(old[paths[0]],W/paths[0],'orb_canonical_baseline_handmade')
    rm=module(old[paths[1]],W/paths[1],'orb_canonical_baseline_reading');rm.Mesh=hm.Mesh
    rows=[]
    for name in ('ROOM1110','ROOM1080','ROOM1060'):
        data=reading.load_reading(W/'room3d/readings'/f'{name}.toml');rdt=R/f'assets/USA/Stage{name[4]}/{name}.RDT'
        before,rig,free=build(rm,data,rdt);after,newrig,_=build(reading,data,rdt)
        assert before.lines==after.lines and rig==newrig
        rows.append(dict(room=name,default_mesh_byte_identical=True,rig_identical=True,sha256=sha('\n'.join(after.lines)),mem_available_before=free))
    private=R/'build/room3d-publication/43-eagle-materials'
    ph=(private/paths[0]).read_text();pr=(private/paths[1]).read_text()
    pm=module(ph,private/paths[0],'orb_private_handmade')
    pb=module(pr,private/paths[1],'orb_private_reading');pb.Mesh=pm.Mesh
    paired=[]
    for name in ('ROOM1110','ROOM6110'):
        data=reading.load_reading(private/'room3d/readings'/f'{name}.toml');rdt=R/f'assets/USA/Stage{name[4]}/{name}.RDT'
        before,rig,free=build(pb,data,rdt);after,newrig,_=build(reading,data,rdt)
        assert before.lines==after.lines, 'private migration changed actual authored mesh'
        assert rig==newrig and len(newrig['lights'])==5
        paired.append(dict(room=name,actual_mesh_bytes_identical=True,ordered_rig_identical=True,lights=len(newrig['lights']),triangles=after.triangles,vertices=after.vertex_count,sha256=sha('\n'.join(after.lines)),reading_sha256=hashlib.sha256((private/'room3d/readings'/f'{name}.toml').read_bytes()).hexdigest(),mem_available_before=free))
    result=dict(scope='Actual canonical Builder/mesh parity before paint/export; no native, material, orbit, final room or performance acceptance',baseline_commit=baseline,default_rooms=rows,private_eagle_pair=paired,source_sha256={p:sha((W/p).read_text()) for p in paths},private_source_sha256={paths[0]:sha(ph),paths[1]:sha(pr)})
    Path(__file__).with_suffix('.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
