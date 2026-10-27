"""Summarize bounded room-fixture telemetry; never infer visual/gameplay acceptance."""
from pathlib import Path
import argparse,json,re,hashlib

def summarize(folder):
    folder=Path(folder)
    result=json.loads((folder/'capture-result.json').read_text())
    if not result.get('passed') or result.get('steps')!=result.get('total'):
        raise ValueError('incomplete native fixture: '+str(folder))
    text=(folder/'re1_debug.log').read_text()
    frames=lambda s:[float(v) for v in re.findall(r'\[profile-frames\].*? max ([0-9.]+)',s)]
    ready=text.find('[modern-light] background preparation ready')
    after=text[ready:] if ready>=0 else text
    total=result['total']
    first=f'[gameplay-test] seq={total-1} op=inspect'
    final=f'[gameplay-test] seq={total} op=inspect'
    if first not in text or final not in text:raise ValueError('missing bounded idle endpoints')
    idle=text.split(first,1)[1].split(final,1)[0]
    idle_frames=frames(idle)
    gpu=[(int(n),float(a),float(m)) for n,a,m in re.findall(r'\[gpu-profile\] samples=(\d+) total ([0-9.]+) max ([0-9.]+)',after)]
    if len(idle_frames)<2 or not gpu or not frames(text):raise ValueError('insufficient telemetry')
    sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    return dict(scope='Fixture observations only; startup/capture/streaming contaminate whole/post-ready/GPU windows. Idle interval is between final two inspect commands, first overlapping rolling window excluded; no walking or visual acceptance implied.',
        path=str(folder),result=result,whole_max_ms=max(frames(text)),modern_ready_seen=ready>=0,
        after_ready_emitted_max_ms=max(frames(after)) if ready>=0 else None,
        idle_emitted_maxima_ms=idle_frames,idle_max_excluding_first_ms=max(idle_frames[1:]),
        gpu_samples=sum(n for n,a,m in gpu),gpu_weighted_mean_ms=sum(n*a for n,a,m in gpu)/sum(n for n,a,m in gpu),gpu_max_ms=max(m for n,a,m in gpu),
        mesh_preparation_ms=re.findall(r'mesh/material preparation: ([0-9.]+) ms',text),
        ready_lines=[s for s in text.splitlines() if 'texture stream ready' in s or 'background preparation ready' in s],
        captures={p.name:sha(p) for p in sorted(folder.glob('gameplay-*.ppm'))})

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folders',nargs='+',type=Path)
    args=parser.parse_args()
    print(json.dumps({str(p):summarize(p) for p in args.folders},indent=2))
