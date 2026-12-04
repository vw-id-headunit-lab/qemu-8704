from pathlib import Path
import hashlib,json,os,struct,time,threading
from native_domain_state import require_running,snapshot
from functools import lru_cache
from hvf_console import ROOT
_lock=threading.Lock()
_bound=None
_latest=None
SHA='c2a246bbf7c85e17325678262c1db535348038f6ed1b1ba06b0cd722db3e3109'

@lru_cache(maxsize=2)
def symbol_table(stamp):
 data=json.loads((ROOT/'var/inputs/symbols/linux-symbols.json').read_bytes())
 if data['sha256']!=SHA:raise ValueError('Original execution-clock symbols differ')
 names={x['name']:int(x['address'],16)for x in data['symbols']}
 if names['jiffies_64']!=names['jiffies']or names['jiffies_64']!=0xffffffc011096980:raise ValueError('Original clock address differs')
 return names

def require_advancing_clock(session,pid,*,after_unix=0):
 global _bound,_latest
 s=Path(session)
 with _lock:
  now=time.monotonic()
  if _latest and _latest['epoch']==(str(s),pid)and now-_latest['observed_monotonic']<.08 and _latest.get('observed_unix',0)>after_unix:return dict(_latest)
  if not snapshot(s,pid,3)['running']:return advancing_android_clock(s,pid)
  load=next(x for x in json.loads((s/'kernel-loads.json').read_bytes())if x['guest']=='linux')
  st=(ROOT/'var/inputs/symbols/linux-symbols.json').stat();names=symbol_table((st.st_ino,st.st_size,st.st_mtime_ns))
  if load['kernel_sha256']!=SHA:raise ValueError('Original execution-clock kernel differs')
  if names['jiffies_64']!=names['jiffies']:raise ValueError('Original execution-clock symbols differ')
  original=Path(load['kernel']);stamp=original.stat();identity=(str(s),pid,stamp.st_ino,stamp.st_size,stamp.st_mtime_ns)
  if _bound!=identity:
   if hashlib.sha256(original.read_bytes()).hexdigest()!=SHA:raise ValueError('Original execution-clock input hash differs')
   _bound=identity
  address=load['physical']+names['jiffies_64']-names['_text']
  if not 0x40000000<=address<address+8<=0x100000000:raise ValueError('Original execution-clock mapping differs')
  require_running(s,pid,3)
  fd=os.open(s/'mach-virt.ram.temporary-ram',os.O_RDONLY|os.O_NOFOLLOW)
  try:
   if os.fstat(fd).st_size!=0xc0000000:raise ValueError('Original execution RAM differs')
   with original.open('rb')as f:header=f.read(2048)
   if os.pread(fd,2048,load['physical']-0x40000000)!=header:raise ValueError('Original execution-clock loaded header differs')
   def clock():return struct.unpack('<Q',os.pread(fd,8,address-0x40000000))[0]
   before=clock();deadline=time.monotonic()+.06
   while time.monotonic()<deadline:
    time.sleep(.002);after=clock()
    if 0<((after-before)&0xffffffffffffffff)<10000:
     _latest=dict(source='original_VM3_kernel_jiffies_advanced_read_only',epoch=(str(s),pid),kernel_sha256=SHA,physical=hex(address),before=before,after=after,observed_monotonic=time.monotonic(),observed_unix=time.time());return dict(_latest)
  finally:os.close(fd)
  raise ValueError('Original kernel execution clock did not advance')

_android_memory=None
_android_bound=None

def advancing_android_clock(session,pid):
 global _android_memory,_android_bound,_latest
 from native_android_gl_shared_ram import NativeMemory
 s=Path(session);require_running(s,pid,4)
 load=next(x for x in json.loads((s/'kernel-loads.json').read_bytes())if x['guest']=='android')
 expected='471ce1178f76ae9b4dfba3f87110bfef4f31e432574dafda7f89330f87ca3a29'
 if load['kernel_sha256']!=expected or load['physical']!=0xa0080000:raise ValueError('Original Android execution-clock kernel differs')
 original=Path(load['kernel']);stamp=original.stat();identity=(str(s),pid,stamp.st_ino,stamp.st_size,stamp.st_mtime_ns)
 if _android_bound!=identity:
  if hashlib.sha256(original.read_bytes()).hexdigest()!=expected:raise ValueError('Original Android execution-clock input hash differs')
  _android_bound=identity
 if _android_memory is None or(_android_memory.session,_android_memory.pid)!=(s,pid):
  if _android_memory is not None:_android_memory.close()
  _android_memory=NativeMemory(s,pid)
 m=_android_memory;m.epoch();m.cache.clear()
 if m.symbols['sha256']!=expected:raise ValueError('Original Android clock symbols differ')
 with original.open('rb')as f:header=f.read(2048)
 if m.physical(load['physical'],2048)!=header:raise ValueError('Original Android clock loaded header differs')
 before=m.read(m.names['jiffies_64']);deadline=time.monotonic()+.06
 while time.monotonic()<deadline:
  time.sleep(.002);m.epoch();after=m.read(m.names['jiffies_64'])
  if 0<((after-before)&0xffffffffffffffff)<10000:
   _latest=dict(source='original_VM4_kernel_jiffies_advanced_read_only',epoch=(str(s),pid),kernel_sha256=expected,before=before,after=after,observed_monotonic=time.monotonic(),observed_unix=time.time());return dict(_latest)
 raise ValueError('Original Android kernel execution clock did not advance')
