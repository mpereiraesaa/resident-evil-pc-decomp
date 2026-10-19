#!/usr/bin/env python3
"""Observe an original new-game scene handing fixed shots back to modern view.

No debug room jump, control teardown, scenario flags, enemy freeze or actor warp.
Only normal title/dialogue keys and observational inspect/capture commands.
Run in a fresh isolated output and this worktree's private Wine prefix.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import time
from check_room3d_runtime import bounded_game_sessions, install_room_fixture, stop_owned_test_processes


@bounded_game_sessions
def run(args):
    output=args.out.resolve()
    if output.exists():raise ValueError('Choose a fresh output directory')
    output.mkdir(parents=True)
    shutil.copy2(args.exe,output/'residentevil.exe')
    meshes=list(args.fixtures.glob('room*/room*.obj'))+args.extra_room
    hashes={}
    for mesh in meshes:
        # Do not accidentally install development base OBJs as runtime names.
        if not re.fullmatch(r'room[1-7][0-9a-fA-F]{2}[01]',mesh.stem):continue
        before=hashlib.sha256(mesh.read_bytes()).hexdigest()
        install_room_fixture(mesh,output/'mods'/('Stage'+mesh.stem[4]),mesh.stem)
        assert hashlib.sha256((output/'mods'/('Stage'+mesh.stem[4])/mesh.name).read_bytes()).hexdigest()==before
        hashes[mesh.stem]=before
    if not {'room1060','room1050'}.issubset(hashes):
        raise ValueError('Original Chris opening requires frozen room1060 and room1050 meshes')
    assets='Z:'+str(args.assets.resolve()).replace('/','\\')
    (output/'config.ini').write_text(f'[Display]\nFullScreen=0\nWidth=854\nHeight=480\nBitDepth=32\nVSync=1\n[Assets]\nPath={assets}\nVersion=USA\nMods=mods\n[Save]\nPath=saves\n[Game]\nMode=OG\nSkipUnskippableFmv=1\nSkipDoorAnimations=1\nModernCamera=1\n[Debug]\nEnableDebug=0\n')
    keys=[(13,1000,150),(13,5000,150),(67,8000,150),(67,11000,150),(13,14000,150)]
    # Large frozen rooms can finish loading after the initial title keys.
    # Repeat normal confirm/dialogue input through the observation window.
    keys += [(key,18000+i*5000+offset,120) for i in range(55)
             for key,offset in [(13,0),(67,1400)]]
    (output/'test-keys.txt').write_text(','.join(f'{key}:{start}-{hold}' for key,start,hold in keys)+'\n#1\n')
    env=dict(os.environ,WINEPREFIX=str(args.prefix.resolve()),WINEDEBUG='-all',RE1_DEBUGLOG='1',
             RE1_TEST_BACKGROUND='1',RE1_TEST_KEYS_FILE='test-keys.txt',RE1_ROOM3D_TRACE='1',
             RE1_GAMEPLAY_TEST_FILE='story-command.txt',RE1_MODERN_CAMERA='1',RE1_MODERN_CAMERA_TRACE='1',
             __NV_PRIME_RENDER_OFFLOAD='1',__GLX_VENDOR_LIBRARY_NAME='nvidia',__VK_LAYER_NV_optimus='NVIDIA_only')
    env.pop('RE1_TEST_KEYS',None)
    sequence=0;last_command=0;script_shots=set();capture_context=[];free_since=None;result={}
    process=None;start=time.monotonic()
    try:
        with (output/'wine.log').open('w') as wine:
            process=subprocess.Popen(['wine','./residentevil.exe'],cwd=output,env=env,stdout=wine,stderr=subprocess.STDOUT)
            while time.monotonic()-start<args.timeout and process.poll() is None:
                path=output/'re1_debug.log';log=path.read_text(errors='replace') if path.exists() else ''
                winelog=(output/'wine.log').read_text(errors='replace')
                if 'wine: Unhandled' in winelog:
                    result['fatal_exception']=True;break
                traces=list(re.finditer(r'\[modern-trace\] room=([0-9A-F]+) cam=\d+ anim=(\d+) beh=\d+ msg=[0-9A-F]+ lock=(\d+)',log))
                scripted=[m for m in traces if m[2]=='8' or m[3]=='1']
                last_script=scripted[-1].start() if scripted else -1
                activations=list(re.finditer(r'\[modern-camera\] active in stage (\d+) room ([0-9A-F]+)',log))
                free=bool(scripted and traces and traces[-1][2]!='8' and traces[-1][3]=='0' and activations and activations[-1].start()>last_script)
                if free:
                    if free_since is None:free_since=time.monotonic()
                else:free_since=None
                now=time.monotonic()
                if now-last_command>=1:
                    sequence+=1;last_command=now
                    current=traces[-1] if traces else None
                    shot=(current[1],re.search(r'cam=(\d+)',current[0])[1]) if current and (current[2]=='8' or current[3]=='1') else None
                    capture=bool(shot and shot not in script_shots) or bool(free_since and now-free_since>2)
                    command='capture' if capture else 'inspect'
                    temporary=output/'story-command.tmp';temporary.write_text(f'{sequence} -1 0 {command}\n');temporary.replace(output/'story-command.txt')
                    if capture:
                        capture_context.append(dict(sequence=sequence,scripted_camera=shot,elapsed=round(now-start,2)))
                        if shot:script_shots.add(shot)
                if free_since and now-free_since>4 and re.search(r'\[gameplay-test\] view=1 .*freeze=0 .*menu=0 lock=0',log[last_script:]):
                    result['passed']=True;break
                time.sleep(.25)
            result.setdefault('passed',False)
    except KeyboardInterrupt:
        result['interrupted']=True;result['passed']=False
    finally:
        if process is not None:
            if process.poll() is None:process.terminate()
            stop_owned_test_processes(output,env)
            try:process.wait(timeout=5)
            except subprocess.TimeoutExpired:process.kill();process.wait()
    frames=sorted(p.name for p in output.glob('gameplay-*.ppm'))
    result['frames']=frames
    result['capture_context']=capture_context
    if len(frames)<2:result['passed']=False
    result.update(elapsed_seconds=round(time.monotonic()-start,2),mesh_sha256=hashes,
                  executable_sha256=hashlib.sha256((output/'residentevil.exe').read_bytes()).hexdigest(),
                  scope='Original scripted animation/camera lock followed by modern view; captures and trace review required.')
    (output/'result.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))
    return 0 if result['passed'] else 1


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('exe','assets','fixtures','out','prefix'):p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--extra-room',type=Path,action='append',default=[])
    p.add_argument('--timeout',type=float,default=300)
    raise SystemExit(run(p.parse_args()))
