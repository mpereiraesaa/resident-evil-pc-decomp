#!/usr/bin/env python3
"""Run JSON fixture/input scenarios in a private Wine prefix.

Completion of a scenario is a transport check, not a gameplay correctness
assertion. Inspect logged health/ammo/transitions and captured frames as well.
Each step has `after` seconds since the previous step, optional `command`
(runtime fixture command), optional `keys` [[virtual key,start ms,hold ms]].
Movement steps may specify `stop_on_room`: [stage, hex-room] to release input
when walkable navigation first loads that destination, before walking into a wall.
"""
import argparse,json,os,time,shutil,hashlib
from pathlib import Path
from check_room3d_runtime import run, install_room_fixture

class Driver:
    def __init__(self,steps,stage,room):
        self.steps=steps;self.stage=stage;self.room=room;self.index=0;self.start=None;self.pending=None
        self.stop_on_room=None
    def prepare(self,out):
        # Install the complete frozen connected set before the source room
        # validates destination revisions. Production mods are also complete
        # before launch. Never reference the other agent's live build output.
        if not os.environ.get('RE1_TEST_CONNECTED_FIXTURES'):return
        fixture_root=Path(os.environ['RE1_TEST_CONNECTED_FIXTURES'])
        for directory in sorted(fixture_root.glob('room*')):
            mesh=directory/(directory.name+'.obj')
            if mesh.is_file():
                install_room_fixture(mesh,out/'mods'/('Stage'+directory.name[4]),directory.name)
    def __call__(self,out,log,send_keys):
        now=time.monotonic()
        if self.stop_on_room is not None:
            stage,room,offset=self.stop_on_room
            if f'[modern-stairs] loaded stage={stage} room={room:02X} ' in log[offset:]:
                send_keys([]);self.stop_on_room=None
        if self.start is None:
            self.start=now
        if self.pending is not None:
            if f'[gameplay-test] rejected seq={self.pending} ' in log:
                raise RuntimeError(f'Game rejected fixture command {self.pending}')
            if f'[gameplay-test] seq={self.pending} ' not in log:return False
            self.pending=None;self.start=now
        if self.index==len(self.steps):return now-self.start>2
        step=self.steps[self.index]
        if now-self.start<step.get('after',0):return False
        if 'keys' in step:
            send_keys(step['keys'])
            if 'stop_on_room' in step:
                stage,room=step['stop_on_room']
                if isinstance(room,str):room=int(room,16)
                self.stop_on_room=(stage,room,len(log))
        if 'command' in step:
            self.pending=self.index+1
            p=out/'gameplay-command.txt';tmp=p.with_suffix('.tmp')
            stage=-1 if step.get('current',False) else step.get('stage',self.stage);room=step.get('room',self.room)
            if isinstance(room,str):room=int(room,16)
            tmp.write_text(f'{self.pending} {stage} {room:x} {step["command"]}\n');tmp.replace(p)
        self.index+=1;self.start=now
        return False

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ('exe','assets','mesh','out','scenario','prefix'):p.add_argument('--'+arg,type=Path,required=True)
    p.add_argument('--room',type=lambda s:int(s,16),default=1);p.add_argument('--stage',type=int,default=1)
    p.add_argument('--character',choices=('chris','jill'),default='chris')
    p.add_argument('--camera',choices=('modern','fixed'),default='modern');a=p.parse_args()
    os.environ['WINEPREFIX']=str(a.prefix.resolve())
    os.environ['RE1_GAMEPLAY_TEST_FILE']='gameplay-command.txt'
    os.environ['RE1_MODERN_CAMERA']='1' if a.camera=='modern' else '0'
    driver=Driver(json.loads(a.scenario.read_text()),a.stage,a.room)
    result=run(a.exe,a.assets,a.mesh,a.out,timeout=220,target_room=a.room,stage=a.stage,character=a.character,gameplay_driver=driver)
    result['camera_mode']=a.camera
    result['character']=a.character
    result['navigation_profiles']={p.relative_to(a.out/'mods').as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
                                   for p in (a.out/'mods').rglob('*.stairs')}
    result['scenario_steps_completed']=driver.index;result['scenario_steps']=len(driver.steps)
    result['scope']='Scenario transport and mesh load only; gameplay requires inspecting shot, health, ammo, transition and screenshot evidence.'
    (a.out/'result.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2));raise SystemExit(0 if result['passed'] else 1)
