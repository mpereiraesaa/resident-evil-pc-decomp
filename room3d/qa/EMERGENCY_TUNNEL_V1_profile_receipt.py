"""Read-only, bounded telemetry receipt; never treats capture-v1 as a passing walk."""
from pathlib import Path
import argparse,hashlib,json,re,subprocess
from datetime import datetime,timezone

def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def parse(root):
 case=root/'build/lighting-emergency-tunnel-current/walk-lit-v1-chris';log=case/'session/re1_debug.log';raw=log.read_bytes();lines=raw.decode('utf-8',errors='replace').splitlines()
 starts=[(i+1,re.search(r'pass (fixed|modern) from',s)[1]) for i,s in enumerate(lines) if re.search(r'\[qa\].*pass (fixed|modern) from',s)]
 bounds={'startup':(0,starts[0][0]),'fixed':(starts[0][0],starts[1][0]),'modern':(starts[1][0],len(lines)+1)}
 def phase(line):return next(k for k,(a,b)in bounds.items()if a<line<b)
 reached={};blocked=[]
 for mode in [0,1]:
  records=[{'line':i+1,'waypoint':int(m[1]),'ticks_to_target':int(m[2])}for i,s in enumerate(lines)if(m:=re.search(rf'\[qa\] room 5 01 pass {mode} wp (\d+) reached.*ticks=(\d+)',s))]
  reached[['fixed','modern'][mode]]={'count':len(records),'unique_waypoints':sorted({x['waypoint']for x in records}),'sum_reached_leg_ticks':sum(x['ticks_to_target']for x in records),'max_reached_leg_ticks':max(x['ticks_to_target']for x in records),'records':records}
 blocked=[{'line':i+1,'text':s}for i,s in enumerate(lines)if'[qa]'in s and'blocked'in s]
 frames=[];averages=[];gpu=[];previous=0
 for i,s in enumerate(lines,1):
  if(m:=re.search(r'\[profile-frames\] ms: p50 ([\d.]+) p95 ([\d.]+) p99 ([\d.]+) max ([\d.]+), over25ms (\d+)/(\d+)',s)):
   frames.append(dict(line=i,phase_at_report=phase(i),previous_report_line=previous,entire_report_interval_within_phase=previous>bounds[phase(i)][0],p50_ms=float(m[1]),p95_ms=float(m[2]),p99_ms=float(m[3]),max_ms=float(m[4]),over25_count=int(m[5]),interval_count=int(m[6])));previous=i
  if(m:=re.search(r'\[profile\] ([\d.]+) fps, ms/frame: camera ([\d.]+) room3d ([\d.]+) tmd ([\d.]+) present ([\d.]+), other ([-\d.]+)',s)):
   averages.append(dict(line=i,phase_at_report=phase(i),**dict(zip(['fps','camera','room3d','tmd','present','other'],map(float,m.groups())))))
  if(m:=re.search(r'\[gpu-profile\] samples=(\d+) total ([\d.]+) max ([\d.]+) ms',s)):
   gpu.append(dict(line=i,phase_at_report=phase(i),samples=int(m[1]),mean_total_ms=float(m[2]),max_total_ms=float(m[3])))
 def summary(rows):
  return {'reports':len(rows),'observed_present_interval_max_ms':max(x['max_ms']for x in rows),'observed_intervals':sum(x['interval_count']for x in rows),'over25_intervals':sum(x['over25_count']for x in rows),'maxima_are_rounded_logged_values':True}
 summary_frames={'whole_log':summary(frames)}
 for mode in bounds:
  r=[x for x in frames if x['phase_at_report']==mode];summary_frames[mode+'_report_location']=summary(r)
  r=[x for x in r if x['entire_report_interval_within_phase']];summary_frames[mode+'_bounded_report_intervals']=summary(r)if r else None
 shots=[];short=[]
 for p in sorted((case/'session').glob('qa-*.ppm')):
  with p.open('rb')as f:header=[f.readline()for _ in range(3)]
  assert header[0]==b'P6\n'and header[2]==b'255\n';w,h=map(int,header[1].split());expected=sum(map(len,header))+w*h*3;actual=p.stat().st_size
  shots.append(p.name)
  if actual!=expected:short.append(dict(path=str(p.relative_to(root)),expected_bytes=expected,actual_bytes=actual,missing_bytes=expected-actual,sha256=digest(p),stat={'mtime_ns':p.stat().st_mtime_ns,'ctime_ns':p.stat().st_ctime_ns,'inode':p.stat().st_ino}))
 original_path=root/'room3d/qa/ROOM5010_WALK_CAPTURE_FAILURE_20261024.json';original=json.loads(original_path.read_text());final_entry=original['capture_files']['qa-s5-r01-w36-v3.ppm'];current=short[0]
 assert current['sha256']==final_entry['sha256'] and current['actual_bytes']==final_entry['bytes'],'original receipt differs'
 provenance={'original_receipt_path':str(original_path.relative_to(root)),'original_receipt_sha256':digest(original_path),'original_final_entry':final_entry,'manager':original['manager'],'current_equals_committed_final_entry':True,'no_snapshot_mismatch_observed':True,'decoder_512_error_is_not_file_shortfall':True,'file_mtime_before_manager_finished':current['stat']['mtime_ns']/1e9<original['manager']['finished']}
 sources=['src/game/Profile.cpp','src/game/Profile.h','src/game/QaMode.cpp','src/game/GameLoop.cpp','src/game/Rendering.cpp','src/marni/MarniDX.cpp','src/game/Room3D.cpp']
 return dict(observed_utc=datetime.now(timezone.utc).isoformat(),original_failure_provenance=provenance,status='FAILED capture-v1; route reach telemetry only, not passing walk or performance acceptance',source_main_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True).strip(),inputs={str(log.relative_to(root)):{'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest()},str((case/'plan.txt').relative_to(root)):{'sha256':digest(case/'plan.txt')}},source_hashes={p:digest(root/p)for p in sources},route_starts=starts,route_reached=reached,blocked_records=blocked,qa_done_lines=[i+1 for i,s in enumerate(lines)if s.strip()=='[qa] done'],frame_summaries=summary_frames,frame_reports=frames,profile_average_maxima={k:max(x[k]for x in averages)for k in ['camera','room3d','tmd','present','other']},gpu={'reports':len(gpu),'reported_samples':sum(x['samples']for x in gpu),'observed_sampled_total_max_ms':max(x['max_total_ms']for x in gpu),'reports_data':gpu},texture_stream_records=[{'line':i+1,'text':s}for i,s in enumerate(lines)if'texture stream ready:'in s],screenshots={'file_count':len(shots),'fixed_files':sum('-vf.'in n for n in shots),'modern_numeric_files':sum(bool(re.search(r'-v\d+\.',n))for n in shots),'malformed_files':short,'method':'headers and stat for all PPMs; hash only malformed capture, no image copies'},limits={'max_simulation_tick_measured':False,'capture_free_walk_window_proven':False,'timestamps_in_log':False,'frame_interval_timestamps_or_window_ids':False,'capture_start_end_records':False,'capture_cost_separable':False,'gpu_covers_every_frame':False,'unflushed_final_partial_profile_windows_reported':False})
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',type=Path,required=True);a=p.parse_args();print(json.dumps(parse(a.root),indent=2))
