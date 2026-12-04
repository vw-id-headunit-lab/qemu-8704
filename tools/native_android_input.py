from pathlib import Path
import asyncio,base64,fcntl,hashlib,json,os,secrets,shlex,struct,subprocess,tempfile,threading,time,zipfile
from hvf_console import ROOT
from hvf_qnx import owner,CURRENT
from native_domain_state import require_running,snapshot
from native_command_jobs import CommandNotSent
from native_android_gl_shared_ram import NativeMemory
import android_task_context

SOURCE=ROOT/'src/emu/android-input/MebInput.java'
JAR=ROOT/'runtime/guest/android-input/input.jar'
MANIFEST=JAR.with_name('manifest.json')
MAGIC=b'MEBIAD01'
_lock=threading.RLock()
_pipe=None
_error=None

class InputAcceptancePending(TimeoutError):
 def __init__(self,ticket):
  super().__init__('Original Android input acceptance pending; original ticket retained')
  self.ticket=ticket

class InputPipeStopped(RuntimeError):
 def __init__(self,message,*,released=False):
  super().__init__(message);self.released=released

def build():
 digest=hashlib.sha256(SOURCE.read_bytes()).hexdigest()
 if JAR.exists()and MANIFEST.exists():
  info=json.loads(MANIFEST.read_bytes());data=JAR.read_bytes()
  if info['source_sha256']==digest and info['sha256']==hashlib.sha256(data).hexdigest():return data,info
 java=ROOT/'.local/deps/openjdk-17.0.21.1';sdk=Path.home()/'Library/Android/sdk';commands=[]
 with tempfile.TemporaryDirectory(prefix='meb-input-build-')as directory:
  out=Path(directory)
  for argv in [[str(java/'bin/javac'),'-source','8','-target','8','-classpath',str(sdk/'platforms/android-30/android.jar'),'-d',str(out),str(SOURCE)],[str(sdk/'build-tools/36.0.0/d8'),'--min-api','30','--output',str(out),str(out/'MebInput.class')]]:
   r=subprocess.run(argv,capture_output=True,text=True,env=dict(os.environ,JAVA_HOME=str(java)));commands.append(dict(argv=argv,stdout=r.stdout,stderr=r.stderr,exit=r.returncode));r.check_returncode()
  JAR.parent.mkdir(parents=True,exist_ok=True);temp=JAR.with_suffix('.tmp')
  with zipfile.ZipFile(temp,'w')as archive:archive.writestr(zipfile.ZipInfo('classes.dex',date_time=(2026,1,1,0,0,0)),(out/'classes.dex').read_bytes(),compress_type=zipfile.ZIP_DEFLATED)
  temp.replace(JAR)
 data=JAR.read_bytes();info=dict(profile='original-android-inputmanager-ring-v1',source=str(SOURCE.relative_to(ROOT)),source_sha256=digest,sha256=hashlib.sha256(data).hexdigest(),bytes=len(data),uid=2000,original_api='android.hardware.input.InputManager.injectInputEvent',injection_mode=0,commands=commands)
 MANIFEST.write_text(json.dumps(info,ensure_ascii=False,indent=2)+'\n');return data,info

def record_path(session):return Path(session)/'native-android-input.json'
def save(path,data):
 temp=path.with_suffix('.tmp');temp.write_text(json.dumps(data,ensure_ascii=False)+'\n');temp.chmod(0o600);temp.replace(path)

class InputPipe:
 def __init__(self,record):
  self.record=record;self.s=Path(record['session']);self.qemu=record['qemu_pid'];self.native_pid=record['guest_pid'];self.nonce=bytes.fromhex(record['nonce']);self.memory=None;self.lease=None;self.sequence=0;self.pressed=False;self.pending_receipt=None
  fd=os.open(self.s/'native-android-input-owner.lock',os.O_RDWR|os.O_CREAT|os.O_CLOEXEC|os.O_NOFOLLOW,0o600)
  try:fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
  except BaseException:os.close(fd);raise
  self.lease=fd
  try:
   self.memory=NativeMemory(self.s,self.qemu);m=self.memory;rows=android_task_context.capture(m.symbols,m.read)
   if rows['issues']:raise BlockingIOError('Original Android task list changed')
   matches=[r for r in rows['tasks']if r['pid']==self.native_pid and r['comm']in('meb-input','main')]
   if len(matches)!=1:raise ProcessLookupError('Owned Android input process not observed')
   self.task=int(matches[0]['task'],16);self.mm=m.read(self.task+0x4d8);found=[]
   services=[x for x in rows['tasks']if x['comm']=='system_server'and m.read(int(x['task'],16)+0x4d8)]
   if len(services)!=1:raise BlockingIOError('Original InputManager service generation not uniquely ready')
   service=services[0];self.service_task=int(service['task'],16);self.service_pid=service['pid'];self.service_mm=m.read(self.service_task+0x4d8)
   if not self.service_mm:raise BlockingIOError('Original InputManager service address space not ready')
   expected=(record.get('input_service_pid'),record.get('input_service_mm'))
   if expected[0]is not None and expected!=(self.service_pid,hex(self.service_mm)):raise InputPipeStopped('Original InputManager service changed before binding',released=record.get('pointer_released')is True)
   for v in m.maps(self.mm):
    if v['file']is not None or not v['flags']&2:continue
    for a in range(v['start'],v['end'],65536):
     length=min(65536,v['end']-a)
     try:data=m.user_raster(self.mm,a,length)
     except(ValueError,KeyError,AssertionError,BlockingIOError):
      for page in range(a,a+length,4096):
       try:self.find(m.user(self.mm,page,min(4160,v['end']-page)),page,v,found)
       except(ValueError,KeyError,AssertionError,BlockingIOError):continue
      continue
     self.find(data,a,v,found)
   found=list({(q,vma)for q,vma in found})
   if len(found)!=1:raise BlockingIOError('Owned input buffer not uniquely ready')
   self.queue,self.vma=found[0];self.owner();h=self.header();self.pressed=bool(h[7]);self.sequence=h[3]
  except BaseException:self.close();raise
 def find(self,data,origin,vma,found):
  at=0
  while True:
   i=data.find(MAGIC,at)
   if i<0:break
   at=i+1;q=origin+i
   if q%4 or q+4096>vma['end']:continue
   raw=self.memory.user(self.mm,q,64)
   if raw[:8]==MAGIC and raw[32:48]==self.nonce and struct.unpack_from('<4I',raw,48)==(self.native_pid,2000,128,4096)and struct.unpack_from('<I',raw,8)[0]==1:found.append((q,vma['vma']))
 def owner(self):
  if owner()!=(self.s,self.qemu):raise ValueError('Android input owner epoch differs')
  require_running(self.s,self.qemu,4);m=self.memory;m.epoch();service=m.read(self.service_task+0x5f0)
  if not service or m.read(service+0x68)!=m.names['init_pid_ns']or m.read(service+0x60)&0xffffffff!=self.service_pid or m.read(self.service_task+0x4d8)!=self.service_mm:raise InputPipeStopped('Original InputManager service generation ended',released=True)
  p=m.read(self.task+0x5f0)
  if not p or m.read(p+0x68)!=m.names['init_pid_ns']or m.read(p+0x60)&0xffffffff!=self.native_pid or m.read(self.task+0x4d8)!=self.mm:raise ProcessLookupError('Owned Android input PID/mm ended')
  start,end=m.read(self.vma),m.read(self.vma+8)
  if not start<=self.queue or self.queue+4096>end or not m.read(self.vma+0x50)&2:raise ValueError('Owned Android input VMA changed')
 def header(self):
  raw=self.memory.user(self.mm,self.queue,64);h=struct.unpack('<16I',raw)
  if raw[:8]!=MAGIC or raw[32:48]!=self.nonce or h[2]!=1 or h[12:]!=(self.native_pid,2000,128,4096):raise ValueError('Owned Android input identity differs')
  if h[6]:raise InputPipeStopped('Original InputManager pipe error '+str(h[6]),released=not bool(h[7]))
  if (h[3]-h[4])&0xffffffff>128:raise ValueError('Owned Android input indices differ')
  return h
 def held_display(self,h):
  if not h[7]:return None
  record=struct.unpack('<6I',self.memory.user(self.mm,self.queue+64+((h[4]-1)%128)*24,24))
  if record[0]!=h[4]or record[1]not in(1,2)or record[4]not in(0,1):raise BlockingIOError('Original Android held display changed')
  return record[4]
 def remember_release(self,released):
  if self.record.get('pointer_released')is released:return
  path=record_path(self.s);saved=json.loads(path.read_bytes())
  if any(saved.get(k)!=self.record.get(k)for k in ('session','qemu_pid','nonce','guest_pid')):raise ValueError('Input pointer journal identity changed')
  saved['pointer_released']=released;save(path,saved);self.record['pointer_released']=released
 def write(self,address,data):
  m=self.memory
  while data:
   n=min(len(data),4096-(address&4095));m.store(m.user_page(self.mm,address),data[:n]);address+=n;data=data[n:]
 def emit(self,events,epoch,display):
  if epoch!=str(self.s)+':'+str(self.qemu)or display not in(0,1):raise ValueError('Android input display or epoch differs')
  if not isinstance(events,list)or not 1<=len(events)<=64:raise ValueError('Expected Android pointer events')
  self.owner();h=self.header();producer,consumer=h[3],h[4];active_display=self.held_display(h);pressed=bool(h[7]);kinds={'down':1,'move':2,'up':3}
  if getattr(self,'pending_receipt',None)is not None or producer!=consumer:raise BlockingIOError('Previous original Android input acceptance pending; no new events sent')
  if(producer-consumer)&0xffffffff>128-len(events):raise BlockingIOError('Owned Android input ring full')
  if pressed and display!=active_display:raise ValueError('Android input held display differs')
  for item in events:
   if not isinstance(item,list)or len(item)!=3 or item[0]not in kinds or any(type(x)is not int for x in item[1:])or not 0<=item[1]<1920 or not 0<=item[2]<1080:raise ValueError('Android pointer coordinates differ')
   if(item[0]=='down')==pressed:raise ValueError('Android input gesture order differs')
   pressed=item[0]!='up'
  started=time.monotonic();queued=time.time();position=producer
  for action,x,y in events:
   sequence=(position+1)&0xffffffff;self.write(self.queue+64+(position%128)*24,struct.pack('<6I',sequence,kinds[action],x,y,display,0));position=sequence
  self.owner();before=self.header()
  if before[3]!=producer:raise ValueError('Android input producer changed')
  self.remember_release(False);self.write(self.queue+12,struct.pack('<I',position));self.pressed=pressed;self.sequence=position
  ticket=dict(epoch=epoch,sequence=position,events=[list(e)for e in events],display=display,started=started,queued=queued);self.pending_receipt=ticket
  while time.monotonic()-started<2:
   result=self.poll_receipt(ticket)
   if result is not None:return result
   time.sleep(.002)
  raise InputAcceptancePending(ticket)
 def poll_receipt(self,ticket):
  if self.pending_receipt is not ticket:raise ValueError('Original Android input receipt ticket differs')
  self.owner();receipt=self.header();position=ticket['sequence']
  if receipt[3]!=position:raise ValueError('Original Android input published sequence changed')
  if any((position-receipt[i])&0xffffffff>len(ticket['events'])for i in(4,5)):raise ValueError('Original Android input receipt sequence outside published range')
  if receipt[4]!=position or receipt[5]!=position:return None
  result=dict(epoch=ticket['epoch'],session=str(self.s),qemu_pid=self.qemu,guest_pid=self.native_pid,sequence=position,accepted_sequence=receipt[5],events=ticket['events'],display=ticket['display'],source='original_android_inputmanager_async_private_ring',queued_unix=ticket['queued'],accepted_unix=time.time(),latency_ms=(time.monotonic()-ticket['started'])*1000,pressed=bool(receipt[7]));self.remember_release(not bool(receipt[7]));self.pending_receipt=None;return result

 def close(self):
  if self.memory:self.memory.close();self.memory=None
  if self.lease is not None:os.close(self.lease);self.lease=None

def ready():return _pipe is not None and _error is None
def status():return dict(input_ready=ready(),input_error=_error,input_profile='original-android-inputmanager-ring-v1')
def emit(events,epoch,display):
 global _error
 with _lock:
  if _pipe is None:raise RuntimeError('Original Android input pipe is initializing')
  pipe=_pipe;ticket=None
  try:result=pipe.emit(events,epoch,display);_error=None
  except InputAcceptancePending as pending:ticket=pending.ticket;result=None;_error=None
  except BaseException as error:
   _error=repr(error)
   if isinstance(error,InputPipeStopped):pipe.remember_release(error.released)
   raise
 while result is None:
  time.sleep(.002)
  with _lock:
   if _pipe is not pipe:raise InputPipeStopped('Original Android input generation retired before acceptance',released=pipe.record.get('pointer_released')is True)
   try:result=pipe.poll_receipt(ticket);_error=None
   except BaseException as error:
    _error=repr(error)
    if isinstance(error,InputPipeStopped):pipe.remember_release(error.released)
    raise
 with _lock:
  with(pipe.s/'native-android-input-events.jsonl').open('a')as f:f.write(json.dumps(result)+'\n')
 return result

def bind(record):
 global _pipe,_error
 with _lock:
  if _pipe is not None:return
  candidate=InputPipe(record)
  try:
   header=candidate.header()
   if record.get('phase')=='binding'and record.get('input_service_pid')is None:
    if not(header[3]==header[4]==header[5]==0 and not header[7]):raise RuntimeError('Unrecorded input service generation has pending events')
    raise InputPipeStopped('Unbound legacy helper service generation unrecorded',released=True)
  except BaseException:candidate.close();raise
  _pipe=candidate;_error=None
  record=dict(record,phase='ready',queue=hex(_pipe.queue),input_service_pid=_pipe.service_pid,input_service_mm=hex(_pipe.service_mm),pointer_released=header[3]==header[4]==header[5]and not bool(header[7]),bound_unix=time.time());save(record_path(_pipe.s),record);_pipe.record=record

def close():
 global _pipe
 with _lock:
  if _pipe is not None:_pipe.close();_pipe=None

def health():
 global _error
 with _lock:
  if _pipe is None:raise ProcessLookupError('Owned Android input pipe not bound')
  try:_pipe.owner();_pipe.header()
  except Exception as error:_error=repr(error);raise
  _error=None

def retire(record,error):
 path=record_path(record['session']);saved=json.loads(path.read_bytes())
 if any(saved.get(k)!=record.get(k)for k in ('session','qemu_pid','nonce','guest_pid')):raise ValueError('Input retirement identity changed')
 saved.update(phase='retired',retired_unix=time.time(),retired_reason=repr(error));save(path,saved)

async def bootstrap(jobs,stop):
 global _error
 while not stop.is_set():
  await bootstrap_once(jobs,stop)
  if _pipe is None:continue
  while not stop.is_set():
   await asyncio.sleep(.5)
   try:await asyncio.to_thread(health)
   except (InputPipeStopped,ProcessLookupError)as error:
    with _lock:
     if _pipe is not None and not(getattr(error,'released',False)or _pipe.record.get('pointer_released')is True):
      _error=repr(error);continue
     if _pipe is not None:retire(_pipe.record,error)
     close();_error=repr(error)
    break
   except (OSError,ValueError,AssertionError,BlockingIOError)as error:_error=repr(error)

async def bootstrap_once(jobs,stop):
 global _error
 jar,manifest=await asyncio.to_thread(build)
 while not stop.is_set():
  try:
   s,pid=owner();observed=snapshot(s,pid,4)
   if not observed['running']:
    _error='Original Android input waiting for VM4 RUN; flags='+hex(observed['flags']);await asyncio.sleep(.5);continue
   break
  except(FileNotFoundError,ValueError,ProcessLookupError)as error:_error=str(error);await asyncio.sleep(.5)
 else:return
 path=record_path(s);retained=json.loads(path.read_bytes())if path.exists()else None
 resuming=retained is not None and(retained.get('session'),retained.get('qemu_pid'))==(str(s),pid)and retained.get('phase')in('upload','binding','ready')
 while not stop.is_set():
  if owner()!=(s,pid):raise ValueError('Original Android bootstrap epoch changed')
  if resuming:break
  try:
   async with jobs.locks['android']:check=await asyncio.to_thread(jobs.run,'android','test -d /data/local/tmp && service check input')
  except(CommandNotSent,TimeoutError)as error:_error=str(error);await asyncio.sleep(1);continue
  except RuntimeError as error:
   if str(error)!='Native heartbeat unavailable; original command retained':raise
   _error=str(error);await asyncio.sleep(1);continue
  if check['exit']==0 and check['stdout'].strip()=='Service input: found':break
  _error='Original Android private data directory or InputManager not ready';await asyncio.sleep(1)
 else:return
 path=record_path(s);previous_record=None
 if path.exists():
  record=json.loads(path.read_bytes())
  if(record['session'],record['qemu_pid'],record['jar_sha256'])!=(str(s),pid,manifest['sha256']):raise ValueError('Owned Android input bootstrap binding differs')
  if record['phase']=='retired':previous_record=record;record=None
 else:record=None
 if record is None:
  record=dict(profile=manifest['profile'],session=str(s),qemu_pid=pid,jar_sha256=manifest['sha256'],nonce=secrets.token_hex(16),phase='upload',index=0);record['directory']='/data/local/tmp/mi'+record['nonce'][:8]
  if previous_record:
   record['retired_generations']=previous_record.get('retired_generations',[])+[{k:v for k,v in previous_record.items()if k!='retired_generations'}]
   record['reuse_directory']=previous_record['directory']
  current=json.loads(CURRENT.read_bytes());seed=current.get('android_seed')if previous_record is None else None
  if seed:
   previous=Path(seed);receipt=record_path(previous);integrity=previous/'integrity.json'
   if previous.parent==s.parent and receipt.is_file()and integrity.is_file():
    old=json.loads(receipt.read_bytes());proof=json.loads(integrity.read_bytes());directory=old.get('directory','')
    if old.get('session')==str(previous)and old.get('jar_sha256')==manifest['sha256']and old.get('phase')=='ready'and proof.get('exit_code')==0 and proof.get('original_unchanged')is True and directory.startswith('/data/local/tmp/mi')and len(directory)==26 and all(c in '0123456789abcdef'for c in directory[-8:]):record['reuse_directory']=directory
  save(path,record)
 d=record['directory'];encoded=base64.b64encode(jar).decode();commands=[]
 if record.get('reuse_directory'):
  previous=record['reuse_directory']
  commands.append('s='+previous+'/input.jar; d='+d+'; test "$(sha256sum "$s" | cut -d\' \' -f1)" = '+manifest['sha256']+' && mkdir -p "$d" && chmod 700 "$d" && cp "$s" "$d/input.jar"')
 else:
  for offset in range(0,len(encoded),1600):commands.append('d='+d+'; mkdir -p "$d"; chmod 700 "$d"; printf %s '+shlex.quote(encoded[offset:offset+1600])+(' >'if offset==0 else' >>')+'"$d/j.b64"')
  commands.append('d='+d+'; base64 -d "$d/j.b64" >"$d/input.jar"; rm -f "$d/j.b64"; test "$(sha256sum "$d/input.jar" | cut -d\' \' -f1)" = '+manifest['sha256'])
 commands.append('d='+d+'; CLASSPATH="$d/input.jar" app_process /system/bin --nice-name=meb-input MebInput '+record['nonce']+' >"$d/log" 2>&1 </dev/null & echo $!')
 while record['index']<len(commands)and not stop.is_set():
  index=record['index'];ident=hashlib.sha256((record['nonce']+str(index)).encode()).hexdigest()[:32]
  if index==len(commands)-1 and record.get('input_service_pid')is None:
   memory=NativeMemory(s,pid)
   try:
    rows=android_task_context.capture(memory.symbols,memory.read)
    if rows['issues']:raise BlockingIOError('Original input service generation changed during launch')
    services=[x for x in rows['tasks']if x['comm']=='system_server'and memory.read(int(x['task'],16)+0x4d8)]
    if len(services)!=1:raise BlockingIOError('Original input service generation not uniquely ready for launch')
    service=services[0];record.update(input_service_pid=service['pid'],input_service_mm=hex(memory.read(int(service['task'],16)+0x4d8)),pointer_released=True);save(path,record)
   except BlockingIOError as error:_error=str(error);await asyncio.sleep(1);continue
   finally:memory.close()
  try:result=await jobs.execute('android',commands[index],ident)
  except(CommandNotSent,TimeoutError):await asyncio.sleep(1);continue
  except RuntimeError as error:
   if str(error)!='Native heartbeat unavailable; original command retained':raise
   _error=str(error);await asyncio.sleep(1);continue
  if result['exit']!=0:raise RuntimeError('Android input bootstrap failed: '+result['stdout'])
  if index==len(commands)-1:
   lines=result['stdout'].strip().splitlines()
   if not lines or not lines[-1].isdigit():raise ValueError('Owned Android input process receipt absent')
   record['guest_pid']=int(lines[-1]);record['phase']='binding'
  record['index']+=1;save(path,record)
 while not stop.is_set():
  try:await asyncio.to_thread(bind,record);return
  except InputPipeStopped as error:
   _error=repr(error)
   if error.released or record.get('pointer_released')is True:retire(record,error);close();return
   await asyncio.sleep(2)
  except ProcessLookupError as error:
   if record['phase']=='ready'and record.get('pointer_released')is True:retire(record,error);return
   _error=str(error);await asyncio.sleep(2)
  except(BlockingIOError,ValueError)as error:
   _error=str(error);await asyncio.sleep(2)
