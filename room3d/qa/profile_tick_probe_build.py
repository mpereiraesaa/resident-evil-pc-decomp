"""Build tiny CPU-only baseline/observed probes; never runs Wine or changes sources."""
from pathlib import Path
import argparse,hashlib,subprocess
ROOT=Path(__file__).resolve().parents[2]
FLAGS=['-std=c++17','-O2','-fomit-frame-pointer','-ffunction-sections','-fdata-sections']
def run(command,**kw):subprocess.run(command,cwd=ROOT,check=True,**kw)
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True);p.add_argument('--candidate',type=Path,help='link actual candidate Windows platform/Profile TUs');p.add_argument('--candidate-linux',type=Path,help='link actual candidate Linux platform/Profile TUs');a=p.parse_args();
    if a.candidate and a.candidate_linux:p.error('choose one actual platform')
    out=a.out.resolve();out.mkdir(parents=True,exist_ok=True)
    available=next(int(x.split()[1])*1024 for x in Path('/proc/meminfo').read_text().splitlines()if x.startswith('MemAvailable:'));assert available>=8*1024**3
    source=ROOT/'src/game/Profile.cpp'
    if not a.candidate and not a.candidate_linux:
        assert hashlib.sha256(source.read_bytes()).hexdigest()=='970a8f4836cfa1831e56787261acb28a1b2e5352c97068a384d88e7be1806cc5','Baseline changed; do not silently compare different clocks'
    probe=[str(ROOT/'room3d/qa'/name)for name in ['profile_tick_real_clock_probe.cpp','profile_tick_globals_layout.cpp']]
    common=['clang++','--target=i686-w64-windows-gnu',*FLAGS,'-fms-extensions','-Wno-everything','-Isrc','-Isrc/game','-DWIN32','-D_WINDOWS','-DNDEBUG']
    if a.candidate or a.candidate_linux:
        candidate=(a.candidate or a.candidate_linux).resolve()
        for header in ['src/game/Profile.h','src/Globals.h','src/system/AssetPath.h']:
            assert hashlib.sha256((ROOT/header).read_bytes()).digest()==hashlib.sha256((candidate/header).read_bytes()).digest(),'Probe header ABI requires re-review'
        if a.candidate_linux:
            native=['g++','-m32',*FLAGS,'-I'+str(candidate/'src'),'-idirafter','/usr/include/x86_64-linux-gnu']
            for name,path in [('Profile',candidate/'src/game/Profile.cpp'),('platform',candidate/'src/platform/linux/platform.cpp')]:
                run([*native,'-c',str(path),'-o',str(out/(name+'.o'))])
            run([*native,'-DPROFILE_PROBE_REAL_PLATFORM',*probe,str(out/'Profile.o'),str(out/'platform.o'),'-Wl,--gc-sections','-o',str(out/'profile-platform')])
            return
        for name,path in [('Profile',candidate/'src/game/Profile.cpp'),('platform',candidate/'src/platform/win32/platform.cpp')]:
            run([*common,'-c',str(path),'-o',str(out/(name+'.o'))])
        run([*common,'-DPROFILE_PROBE_REAL_PLATFORM',*probe,str(out/'Profile.o'),str(out/'platform.o'),'-static','-static-libgcc','-static-libstdc++','-Wl,--gc-sections','-lwinmm','-luser32','-o',str(out/'profile-platform.exe')])
        return
    run([*common,'-c',str(source),'-o',str(out/'Profile-win.o')])
    needle='''        TickInvalid();return;
    }
    const double pre='''
    text=source.read_text();assert text.count(needle)==1
    # Fail-only observation. The arithmetic/comparisons and acceptance remain
    # unchanged, but code generation/timing may differ; baseline is separate.
    observed='#include "Profile.h"\nvoid ProfileProbeRejected(const ProfileTickSample&,long double);\n'+text.replace(needle,'''        ProfileProbeRejected(sample,(long double)end);TickInvalid();return;
    }
    const double pre=''')
    run([*common,'-x','c++','-c','-','-o',str(out/'Profile-observed-win.o')],input=observed,text=True)
    for suffix,obj in [('baseline','Profile-win.o'),('observed','Profile-observed-win.o')]:
        run([*common,*probe,str(out/obj),'-static','-static-libgcc','-static-libstdc++','-Wl,--gc-sections','-o',str(out/f'profile-{suffix}.exe')])
    run(['g++','-m32',*FLAGS,'-Isrc',*probe,str(source),'-Wl,--gc-sections','-o',str(out/'profile-linux')])
if __name__=='__main__':main()
