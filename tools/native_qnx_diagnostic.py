from pathlib import Path
import hashlib,json,mmap,struct,time
from hvf_qnx import ROOT,owner
from native_domain_state import require_running

MAGIC=b'MEBQNX_DIAGNOSTIC_V1'.ljust(24,b'\0')
HEADER=struct.Struct('<24sIIIIiI')
_cache={}
_last={}

def decode(raw,*,allow_partial=False):
 if len(raw)<HEADER.size:raise ValueError('QNX diagnostic header incomplete')
 magic,sequence,version,pid,length,status,flags=HEADER.unpack_from(raw)
 if magic!=MAGIC or version!=1 or not sequence or sequence&1 or not 1<pid<0x80000000 or not 0<length<=65536 or flags!=int(length==65536):raise ValueError('QNX diagnostic publication incomplete')
 captured=len(raw)-HEADER.size
 if captured!=length and not(allow_partial and 0<captured<length):raise ValueError('QNX diagnostic length differs')
 return dict(sequence=sequence,original_qnx_observer_pid=pid,system_status=status,command_exit=status>>8 if status>=0 and status&127==0 else None,published_length=length,captured_length=captured,truncated=bool(flags)or captured<length,truncated_by_capture=captured<length,text=raw[HEADER.size:].decode('utf-8','backslashreplace'),raw_sha256=hashlib.sha256(raw).hexdigest())

def sample():
 s,pid=owner();require_running(s,pid,2);private=json.loads((s/'qnx-gl-forward-private.json').read_bytes());core=ROOT/'runtime/guest/qnx-gl/libmeb-qnx-gl-forward.so'
 if private['assets']['libmeb-qnx-gl-forward.so']!=hashlib.sha256(core.read_bytes()).hexdigest():raise ValueError('QNX diagnostic producer asset differs')
 key=(str(s),pid);positions=_cache.get(key,[]);results=[];opened=[]
 try:
  for name,start,end in [('mach-virt.ram.temporary-ram',0x50000000,0x60000000),('exynos-vm2-factory-ram.temporary-ram',0,None)]:
   p=s/name
   if p.is_symlink():raise ValueError('QNX RAM backing redirected')
   f=p.open('rb');mm=mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ);f.close();opened.append(mm);end=len(mm)if end is None else end
   if not 0<=start<end<=len(mm):raise ValueError('QNX RAM bank geometry differs')
   candidates=[offset for file,offset in positions if file==name]
   if not positions:
    at=start
    while True:
     at=mm.find(MAGIC,at,end)
     if at<0:break
     candidates.append(at);at+=len(MAGIC)
     if len(candidates)>4096:raise ValueError('QNX diagnostic scan exceeded bound')
   for offset in candidates:
    if offset%4096+HEADER.size>4096:continue
    header=mm[offset:offset+HEADER.size]
    if len(header)!=HEADER.size:continue
    length=HEADER.unpack(header)[4]
    if not 0<length<=65536 or offset+HEADER.size+length>end:continue
    captured=min(length,4096-offset%4096-HEADER.size)
    raw=mm[offset:offset+HEADER.size+captured]
    if mm[offset:offset+HEADER.size]!=header:continue
    try:record=decode(raw,allow_partial=True)
    except ValueError:continue
    record.update(backing=str(p),backing_offset=offset);results.append(record)
  if not results:
   _cache.pop(key,None);raise ValueError('No complete original QNX private diagnostic publication observed')
  newest=max(x['sequence']for x in results);selected=[x for x in results if x['sequence']==newest]
  if len({x['raw_sha256']for x in selected})!=1:raise ValueError('QNX diagnostic copies disagree')
  row=selected[0];_cache[key]=[(Path(x['backing']).name,x['backing_offset'])for x in results]
  identity=(key,row['original_qnx_observer_pid'],row['backing'],row['backing_offset']);prior=_last.get(identity);_last[identity]=row['sequence']
  if prior==row['sequence']:_cache.pop(key,None)
  assert owner()==(s,pid)
  return dict(row,session=str(s),qemu_pid=pid,observed_unix=time.time(),previous_sequence=prior,sequence_advanced=None if prior is None else row['sequence']>prior,scope='Read-only private diagnostic output of actual original QNX commands; single physical page only, not a virtual-memory unwind or guest boot/UI/network acceptance')
 finally:
  for mm in opened:mm.close()

if __name__=='__main__':print(json.dumps(sample(),ensure_ascii=False,indent=2))
