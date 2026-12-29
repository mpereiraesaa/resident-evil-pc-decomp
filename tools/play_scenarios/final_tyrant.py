# Beat the rooftop Tyrant in a running play session (see docs/PLAY_SESSION.md).
import sys,time,math,threading
sys.path.insert(0,__import__('os').path.join(__import__('os').path.dirname(__file__),'..'))
import play_session as ps
W=[(17000,11000),(24000,11500),(27000,16500),(27000,23500),(23500,27000),(17500,23500),(17500,16500),(23500,19500),(14000,11500),(20500,10500),(27000,12500),(27000,20000),(26500,27000),(20500,27000),(20500,20500),(14000,17000)]
t0=time.time(); n=0
def shot():
    global n; n+=1
    try: ps.shot('z%d'%n)
    except (Exception,SystemExit): pass
def view():
    s=ps.read_state();p=s['player'];e=[x for x in s['enemies'] if x[1]==ps_id]
    return s,p,(e[0] if e else None)
ps_id=[k for k,v in ps.ENEMIES.items() if v=='tyrant_2'][0]
def seg(ax,az,bx,bz,px,pz):
    dx,dz=bx-ax,bz-az;l=dx*dx+dz*dz or 1;t=max(0,min(1,((px-ax)*dx+(pz-az)*dz)/l));return math.hypot(ax+t*dx-px,az+t*dz-pz)
def flee(p,e):
    best=None
    for w in W:
        d=math.hypot(w[0]-p['x'],w[1]-p['z'])
        if d<1500: continue
        far=math.hypot(w[0]-e[3],w[1]-e[5]); s=min(seg(p['x'],p['z'],*w,e[3],e[5]),4500)*2-abs(far-9000)*.7-(4000 if far>11500 else 0)-d*.1
        if best is None or s>best[0]: best=(s,w)
    w=best[1]; r=ps.send([f'walk {w[0]} {w[1]} 600 1'],8); return w,r['result']
rocket=False
mode=sys.argv[1] if len(sys.argv)>1 else 'all'
while time.time()-t0<200:
    s,p,e=view()
    if s['room']!=3 or e is None or p['health']<0: print('end',s['stage'],s['room'],p['health'],e);break
    d=math.hypot(e[3]-p['x'],e[5]-p['z'])
    print('%5.1f'%(time.time()-t0),(p['x'],p['z']),'hp',p['health'],'ty',(e[3],e[5]),'hp',e[2],'d%d'%d,'beh',e[7],s['result'],'ctl',s['control'],'cd',s.get('countdown'),flush=True)
    if not s['control']: ps.send(['wait 5']); shot() if n<60 else 0; continue
    if e[2]<0: print('TYRANT DOWN'); break
    z=[a for a in ps.zones(s) if a['slot']==1 and a.get('item') and a['press']]
    inv=dict(ps.inventory(s))
    has=[k for k in inv if 'rocket' in k]
    if z and not has:
        print('ROCKET',z[0]); shot()
        if d<4500 : print(flee(p,e)); continue
        try: ps.use(1,True)
        except (Exception,SystemExit) as x: print('use',x)
        for _ in range(12):
            s=ps.read_state()
            if any('rocket' in k for k,_ in ps.inventory(s)): break
            ps.send(['wait 2']); 
            if 'yes' in dir(ps): pass
            import subprocess; subprocess.run(['python3','tools/play_session.py','yes'],stdout=subprocess.DEVNULL)
        for _ in range(12):
            if ps.read_state()['control']: break
            ps.send(['raw 80 2','wait 2'])
        continue
    if has and not rocket:
        ps.item(has[0],'equip'); rocket=True; shot(); continue
    heal=[k for k in ('mix_green_red','green_herb','mix_green_red_') if k in inv]
    if p["health"]<(48 if not (z or rocket) else 60) and heal and d>1500:
        print('  heal',heal[0])
        try: ps.item(heal[0],'use')
        except (Exception,SystemExit) as x: print(x)
        ps.send(['wait 4']); continue
    if not rocket and inv.get('bazooka_explosive')==0 and inv.get('explosive_rounds'):
        print('  reload')
        try: ps.item('explosive_rounds','combine','bazooka_explosive')
        except (Exception,SystemExit) as x: print(x)
        ps.send(['wait 2']); continue
    if not rocket and e[2]<=200 and d<9000 and not z: print('  dodge',flee(p,e)); continue
    if d<(3300 if not rocket else 5000): print('  flee',flee(p,e)); continue
    if rocket or inv.get('bazooka_explosive') or inv.get('explosive_rounds') :
        r=ps.send(['fight -1 70'],8); print('  shot',r['result'],inv); shot() if n<70 else 0
        if r['result']=='empty' and not rocket and inv.get('explosive_rounds'):
            print('  reload'); 
            try: ps.item('explosive_rounds','combine','bazooka_explosive')
            except (Exception,SystemExit) as x: print(x)
    else: 
        print('  flee',flee(p,e))
s=ps.read_state(); ps.describe(s)
