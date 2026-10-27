"""Install only a current-main executable after matching the native-tested PE sections."""
from pathlib import Path
import argparse,hashlib,os,stat,struct,subprocess,tempfile
r=Path('/home/manuel/personal/ing_pereira/engineering/resident-evil-pc-decomp')
p=argparse.ArgumentParser();p.add_argument('--expected-main',required=True);p.add_argument('--expected-installed-sha',required=True);p.add_argument('--reference',type=Path,required=True);a=p.parse_args()
def main():return subprocess.check_output(['git','rev-parse','HEAD'],cwd=r,text=True).strip()
def sha(b):return hashlib.sha256(b).hexdigest()
def sections(b):
 assert b[:2]==b'MZ';pe=struct.unpack_from('<I',b,60)[0];assert b[pe:pe+4]==b'PE\0\0';assert struct.unpack_from('<H',b,pe+4)[0]==0x14c;assert struct.unpack_from('<H',b,pe+24)[0]==0x10b
 n=struct.unpack_from('<H',b,pe+6)[0];start=pe+24+struct.unpack_from('<H',b,pe+20)[0];result={}
 for i in range(n):
  off=start+40*i;name=b[off:off+8].rstrip(b'\0');size,pos=struct.unpack_from('<II',b,off+16);assert pos+size<=len(b);result[name]=(size,sha(b[pos:pos+size]))
 return result
assert main()==a.expected_main
assert subprocess.check_output(['git','branch','--show-current'],cwd=r,text=True).strip()=='main'
assert not subprocess.check_output(['git','status','--porcelain'],cwd=r,text=True).strip()
source=r/'build/windows-cross/residentevil.exe';dest=r/'build/room3d-playtest/residentevil.exe'
new=source.read_bytes();reference=a.reference.read_bytes();assert sections(new)==sections(reference)
old=dest.read_bytes();assert sha(old)==a.expected_installed_sha
mode=stat.S_IMODE(dest.stat().st_mode)
def write(data):
 fd,name=tempfile.mkstemp(prefix='.renderer-install-',dir=dest.parent)
 try:
  with os.fdopen(fd,'wb') as out:out.write(data);out.flush();os.fsync(out.fileno())
  os.chmod(name,mode);os.replace(name,dest)
 finally:
  if os.path.exists(name):os.unlink(name)
try:
 assert main()==a.expected_main
 write(new)
 assert sha(dest.read_bytes())==sha(new)
 assert main()==a.expected_main
except BaseException:
 write(old);raise
print('Current-main exe installed and verified; in-memory rollback only, no retained backup.')
print('main',a.expected_main,'old_sha256',sha(old),'new_sha256',sha(new),'native_reference_sha256',sha(reference))
