from pathlib import Path
import hashlib,io,json,re,secrets,socket,struct,threading,time,shlex
from PIL import Image
from hvf_guest_command import session

SOURCE='original_HVF_HMI_RFB'
_frame_lock=threading.RLock()
_input_lock=threading.Lock()
_reader=None
_input=None
_input_epoch=None
_pressed=False
_sequence=0
_mode_lock=threading.Lock()
_mode_key=None
_mode_offset=0
_mode_pending=b''
_mode_value='normal'


def context():
 s,j,_=session('linux')
 if '-accel'not in j['argv']or j['argv'][j['argv'].index('-accel')+1]!='hvf':raise ValueError('Center is not bound to HVF')
 return s,j


def owner():
 s,j=context();return s,j['qemu_pid']


def mode(directory,pid):
 global _mode_key,_mode_offset,_mode_pending,_mode_value
 path=Path(directory)/'stdout.txt'
 with _mode_lock:
  try:stat=path.stat()
  except FileNotFoundError:return 'normal'
  key=(str(directory),pid,stat.st_ino)
  if _mode_key!=key or stat.st_size<_mode_offset:
   _mode_key=key;_mode_offset=0;_mode_pending=b'';_mode_value='normal'
  with path.open('rb')as stream:
   stream.seek(_mode_offset)
   while True:
    chunk=stream.read(65536)
    if not chunk:break
    lines=(_mode_pending+chunk).split(b'\n');_mode_pending=lines.pop()
    for line in lines:
     if line.rstrip(b'\r')==b'BENCH_NATIVE_UPDATE_MODE=rem':_mode_value='rem'
     elif line.rstrip(b'\r')==b'BENCH_NATIVE_UPDATE_MODE=normal':_mode_value='normal'
   _mode_offset=stream.tell()
  return _mode_value


_rem_socket=None
_rem_epoch=None
_REM_RELAY=r'''import os,sys,time,json,select,re
port=sys.argv[1]
fd=os.open(port,os.O_RDWR|os.O_NONBLOCK)
raw=b''
while True:
 if not select.select([fd],[],[],1)[0]:continue
 try:data=os.read(fd,8192)
 except BlockingIOError:continue
 if not data:time.sleep(.01);continue
 raw+=data
 if len(raw)>32768:raw=b'';continue
 while b'\n'in raw:
  line,raw=raw.split(b'\n',1);ident=None
  try:
   request=json.loads(line);ident=request['id'];events=request['events']
   if not isinstance(ident,str)or not re.fullmatch('[0-9a-f]{16}',ident):raise ValueError('Invalid request id')
   if not isinstance(events,list)or not 1<=len(events)<=64:raise ValueError('Invalid events')
   for event in events:
    if not isinstance(event,list)or len(event)!=3 or event[0]not in('down','move','up')or any(type(x)is not int for x in event[1:])or not 0<=event[1]<1920 or not 0<=event[2]<1024:raise ValueError('Invalid REM pointer')
   if open('/tmp/bench-update/boot-mode').read().strip()!='rem':raise ValueError('Original REM inactive')
   target=os.open('/tmp/bench-update/pointer',os.O_WRONLY|os.O_NONBLOCK)
   try:
    payload=''.join('%s %d %d\n'%tuple(e)for e in events).encode('ascii')
    if os.write(target,payload)!=len(payload):raise IOError('Partial original FIFO write')
   finally:os.close(target)
   reply={'id':ident,'accepted':True}
  except Exception as error:reply={'id':ident,'error':str(error)}
  wire=(json.dumps(reply)+'\n').encode()
  try:os.write(fd,wire)
  except OSError:pass
'''


def recovery_channel(directory,record):
 global _rem_socket,_rem_epoch
 epoch=(str(directory),record['qemu_pid'])
 if _rem_socket is not None and _rem_epoch==epoch:return _rem_socket
 if _rem_socket is not None:_rem_socket.close();_rem_socket=None
 from hvf_network import qmp
 from hvf_console import execute
 label='center-rem-input';device='center-rem-port';name='bench.rem-input';path=Path(directory)/'rem-input-channel.json';qport=record['ports']['qmp_port']
 entries=[x for x in qmp(qport,'query-chardev',{})if x['label']==label]
 if entries:
  binding=json.loads(path.read_bytes())
  if binding['epoch']!=list(epoch)or ('127.0.0.1:'+str(binding['port']))not in entries[0]['filename']:raise ValueError('REM channel binding differs')
  if qmp(qport,'qom-get',{'path':'/machine/peripheral/'+device,'property':'name'})!=name:raise ValueError('REM channel device differs')
 else:
  with socket.socket()as reserve:reserve.bind(('127.0.0.1',0));port=reserve.getsockname()[1]
  qmp(qport,'chardev-add',{'id':label,'backend':{'type':'socket','data':{'addr':{'type':'inet','data':{'host':'127.0.0.1','port':str(port)}},'server':True,'wait':False,'nodelay':True}}})
  try:qmp(qport,'device_add',{'driver':'virtserialport','id':device,'chardev':label,'name':name})
  except BaseException:qmp(qport,'chardev-remove',{'id':label});raise
  binding=dict(epoch=epoch,port=port);path.write_text(json.dumps(binding)+'\n')
 install="import glob,os,hashlib;from pathlib import Path\np=Path('/tmp/bench-update/input-relay.py')\ndata="+repr(_REM_RELAY)+"\n"+"""names=[v for v in glob.glob('/sys/class/virtio-ports/*/name')if open(v).read().strip()=='bench.rem-input']
assert len(names)==1
d='/dev/'+names[0].split('/')[-2]
pidfile=Path('/tmp/bench-update/input-relay.pid')
pid=int(pidfile.read_text())if pidfile.exists()else 0
alive=pid>0 and Path('/proc/%d/cmdline'%pid).exists() and str(p).encode()in Path('/proc/%d/cmdline'%pid).read_bytes()
same=p.exists()and p.read_text()==data
if not(alive and same):
 if alive:os.kill(pid,15)
 p.write_text(data)
 child=os.fork()
 if child==0:
  os.setsid()
  f=os.open('/tmp/bench-update/input-relay.log',os.O_WRONLY|os.O_CREAT|os.O_APPEND,0o600)
  os.dup2(f,1);os.dup2(f,2);os.close(0);os.open('/dev/null',os.O_RDONLY)
  os.execv('/usr/bin/python3',['python3',str(p),d])
 pidfile.write_text(str(child))
print('REM_RELAY_READY')
"""
 output=execute('/bin/busybox mdev -s; chroot /mnt/agl /usr/bin/python3 -c '+shlex.quote(install),timeout=8,port=record['ports']['debug_port'])
 if 'REM_RELAY_READY'not in output:raise ConnectionError('REM relay installation failed: '+output)
 _rem_socket=socket.create_connection(('127.0.0.1',binding['port']),timeout=3);_rem_socket.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1);_rem_socket.settimeout(2);_rem_epoch=epoch
 return _rem_socket


def recovery_emit(directory,record,events):
 global _rem_socket
 if any(event[2]>=1024 for event in events):raise ValueError('Outside original REM input panel')
 sock=recovery_channel(directory,record);ident=secrets.token_hex(8)
 try:
  sock.sendall((json.dumps(dict(id=ident,events=events))+'\n').encode());raw=bytearray()
  while not raw.endswith(b'\n'):
   data=sock.recv(1)
   if not data or len(raw)>1024:raise ConnectionError('REM relay acknowledgement differs')
   raw.extend(data)
  reply=json.loads(raw)
  if reply.get('id')!=ident or reply.get('accepted')is not True:raise ConnectionError('Original REM input rejected: '+str(reply))
 except BaseException:sock.close();_rem_socket=None;raise
 return 'HVF_original_REM_input_fifo'


class FrameReader:
 def __init__(self,s,j):
  self.epoch=(str(s),j['qemu_pid']);self.socket=socket.create_connection(('127.0.0.1',j['ports']['rfb_port']),timeout=5);self.socket.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
  try:
   if self.read(12)!=b'RFB 003.008\n':raise ValueError('HVF RFB version differs')
   self.socket.sendall(b'RFB 003.008\n');count=self.read(1)[0]
   if not count or 1 not in self.read(count):raise ValueError('Expected loopback RFB security')
   self.socket.sendall(b'\1')
   if self.read(4)!=bytes(4):raise ValueError('HVF RFB handshake failed')
   self.socket.sendall(b'\1');self.width,self.height=struct.unpack('>HH',self.read(4));self.read(16);length=struct.unpack('>I',self.read(4))[0]
   if length>4096:raise ValueError('RFB name length differs')
   self.read(length)
   if(self.width,self.height)!=(1920,1080):raise ValueError('HVF center dimensions differ')
   self.socket.sendall(struct.pack('>BBBBBBBBHHHBBBxxx',0,0,0,0,16,16,0,1,31,63,31,11,5,0));self.socket.sendall(struct.pack('>BBHi',2,0,1,0))
   self.image=Image.new('RGB',(self.width,self.height));self.digest=None;self.encoded=None
   self.guest_pid=None
  except BaseException:self.socket.close();raise
 def read(self,count):
  chunks=[]
  while count:
   data=self.socket.recv(min(count,1024*1024))
   if not data:raise ConnectionError('HVF RFB closed')
   chunks.append(data);count-=len(data)
  return b''.join(chunks)
 def sample(self,image_format):
  self.socket.sendall(struct.pack('>BBHHHH',3,0,0,0,self.width,self.height))
  while True:
   kind=self.read(1)[0]
   if kind==2:continue
   if kind==3:
    length=struct.unpack('>xxxI',self.read(7))[0]
    if length>1024*1024:raise ValueError('RFB clipboard size differs')
    self.read(length);continue
   if kind!=0:raise ValueError('RFB message differs')
   count=struct.unpack('>xH',self.read(3))[0]
   if count>4096:raise ValueError('RFB rectangle count differs')
   for _ in range(count):
    x,y,w,h,encoding=struct.unpack('>HHHHi',self.read(12))
    if encoding!=0 or not w or not h or x+w>self.width or y+h>self.height:raise ValueError('RFB rectangle differs')
    self.image.paste(Image.frombytes('RGB',(w,h),self.read(w*h*2),'raw','BGR;16'),(x,y))
   break
  captured=time.monotonic();digest=hashlib.sha256(self.image.tobytes()).hexdigest()
  if digest!=self.digest or self.encoded is None or image_format!=self.image_format:
   out=io.BytesIO();self.image.save(out,format=image_format,**({'quality':88}if image_format=='JPEG'else{}));self.encoded=out.getvalue();self.digest=digest;self.image_format=image_format
  return self.encoded,dict(session=self.epoch[0],qemu_pid=self.epoch[1],guest_pid=self.guest_pid,width=self.width,height=self.height,frame_source=SOURCE,hmi_mode=mode(Path(self.epoch[0]),self.epoch[1]),frame_age_seconds=time.monotonic()-captured,image_sha256=digest,HMI_RGBA_sha256=digest,native_planes=[],captured_monotonic=captured)


def sample(*,image_format='PNG'):
 global _reader
 if image_format not in('PNG','JPEG'):raise ValueError('Expected PNG or JPEG')
 with _frame_lock:
  s,j=context();epoch=(str(s),j['qemu_pid'])
  try:
   if _reader is not None and _reader.epoch!=epoch:_reader.socket.close();_reader=None
   if _reader is None:_reader=FrameReader(s,j)
   data,proof=_reader.sample(image_format)
   if proof['hmi_mode']=='rem':
    with _input_lock:recovery_channel(s,j)
   if owner()!=(s,j['qemu_pid']):raise ValueError('HVF center owner changed during read')
   return data,proof
  except BaseException:
   if _reader is not None:_reader.socket.close();_reader=None
   raise


def input_context(epoch):
 global _input,_input_epoch,_pressed
 s,j=context();actual=str(s)+':'+str(j['qemu_pid'])
 if epoch!=actual:raise ValueError('HVF input epoch differs')
 key=(epoch,mode(s,j['qemu_pid']))
 if _input_epoch!=key:
  if _input is not None:_input.close()
  _input=None;_input_epoch=key;_pressed=False
 if _input is None and key[1]=='normal':
  _input=socket.create_connection(('127.0.0.1',j['ports']['input_port']),timeout=5);_input.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
 return s,j


def input_vehicle(action):
 global _input
 ident=secrets.token_hex(8);_input.sendall(('vehicle '+ident+' '+action+'\n').encode());raw=bytearray()
 try:
  deadline=time.monotonic()+5
  while True:
   raw.clear()
   while not raw.endswith(b'\n'):
    if time.monotonic()>=deadline:raise TimeoutError('HVF input acknowledgement deadline')
    b=_input.recv(1)
    if not b or len(raw)>255:raise ConnectionError('HVF input acknowledgement differs')
    raw.extend(b)
   fields=raw.decode('ascii').strip().split()
   if len(fields)!=3 or fields[0]!='vehicle'or not re.fullmatch('[0-9a-f]{16}',fields[1])or fields[2]not in('started','stopped','waiting','disabled'):raise ValueError('HVF input acknowledgement differs')
   if fields[1]==ident:break
  if action!='status'and fields[2]not in('started','stopped'):raise ValueError('HVF vehicle adapter is not ready')
  return True if fields[2]=='started'else False if fields[2]=='stopped'else None
 except BaseException:_input.close();_input=None;raise


def vehicle_status(epoch):
 with _input_lock:
  s,j=input_context(epoch)
  if mode(s,j['qemu_pid'])=='rem':return None
  return input_vehicle('status')


def vehicle(started,epoch):
 if type(started)is not bool:raise ValueError('Vehicle started must be boolean')
 with _input_lock:
  s,j=input_context(epoch)
  if mode(s,j['qemu_pid'])=='rem':raise ValueError('Vehicle power requires normal HMI mode')
  result=input_vehicle('start'if started else'stop')
  if result is not started:raise RuntimeError('HVF power transition has not completed')
  return result


def emit(events,epoch):
 global _pressed,_sequence,_input
 if not isinstance(events,list)or not 1<=len(events)<=64:raise ValueError('Expected 1..64 HVF pointer events')
 for event in events:
  if not isinstance(event,list)or len(event)!=3 or event[0]not in('down','move','up')or any(type(v)is not int for v in event[1:])or not 0<=event[1]<1920 or not 0<=event[2]<1080:raise ValueError('HVF pointer event differs')
 with _input_lock:
  s,j=input_context(epoch);state=_pressed
  for action,x,y in events:
   if(action=='down')==state:raise ValueError('HVF input gesture order differs')
   state=action!='up'
  try:
   if mode(s,j['qemu_pid'])=='rem':source=recovery_emit(s,j,events)
   else:
    _input.sendall(''.join(f'{action} {x} {y}\n'for action,x,y in events).encode());input_vehicle('status');source='HVF_original_HMI_bench_pointer'
   _pressed=state
  except BaseException:
   if _input is not None:_input.close();_input=None
   raise
  _sequence+=len(events);result=dict(session=str(s),qemu_pid=j['qemu_pid'],epoch=epoch,sequence=_sequence,events=events,source=source,adapter_acknowledged=True,queued_unix=time.time())
  with(s/'center-touch-events.jsonl').open('a')as f:f.write(json.dumps(result)+'\n')
  return result


def close():
 global _reader,_input,_rem_socket
 with _frame_lock:
  if _reader is not None:_reader.socket.close();_reader=None
 with _input_lock:
  if _input is not None:_input.close();_input=None
  if _rem_socket is not None:_rem_socket.close();_rem_socket=None
