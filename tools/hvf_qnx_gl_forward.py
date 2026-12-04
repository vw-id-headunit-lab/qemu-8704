from pathlib import Path
import sys,os,json,asyncio,subprocess,secrets,time,base64,shlex,hashlib,re
ROOT=Path(__file__).resolve().parents[1];STATE=ROOT/'var/hvf/qnx-gl-forward.json'
BRIDGE_ADDRESS='fd53:7cb8:383:3::f108'
from hvf_qnx_gl_channel import create
from hvf_console import execute
from hvf_guest_command import session

def validate_recovery_contract(previous,private_path,native_session,native_pid):
 private_path=Path(private_path);private=json.loads(private_path.read_bytes())
 if (previous.get('pid'),previous.get('linux_qemu_pid'))!=(private['relay_owner'],private['linux_qemu_pid']):raise ValueError('Native relay lineage differs')
 if previous.get('bridge_address')!=BRIDGE_ADDRESS:raise ValueError('Native relay address differs')
 token=previous['token'];port=previous['relay_port']
 if not re.fullmatch('[a-f0-9]{32}',token)or not isinstance(port,int)or not 1<=port<=65535:raise ValueError('Native relay endpoint invalid')
 if any(lo<=port<=hi for lo,hi in ((29700,29799),(29816,29816),(47000,49151),(49200,49799))):raise ValueError('Native relay port conflicts with original redirects')
 image=Path(private['private_ifs']).read_bytes()
 if hashlib.sha256(image).hexdigest()!=private['private_ifs_sha256']or image.count((str(port)+'\n'+token+'\n').encode())!=1:raise ValueError('Original native client endpoint differs')
 floor=max([private['channel_floor'],previous.get('channel_floor',0),*map(int,previous.get('channels',{}))])
 if not 0<=floor<0x7fffffff:raise ValueError('Native relay channel sequence exhausted')
 return dict(token=token,port=port,floor=floor,private_path=str(private_path),native_session=str(native_session),native_qemu_pid=native_pid,previous_worker=previous['pid'],previous_carrier=previous['linux_qemu_pid'],previous_state_sha256=hashlib.sha256(STATE.read_bytes()).hexdigest())

def native_recovery(previous):
 from hvf_qnx import owner
 s,pid=owner()
 for old in (previous['pid'],previous['linux_qemu_pid']):
  if subprocess.run(['ps','-p',str(old),'-o','pid='],capture_output=True).returncode==0:raise ValueError('Native relay recovery requires the old carrier and worker to have ended')
 return validate_recovery_contract(previous,s/'qnx-gl-forward-private.json',s,pid)

def ensure(resume_native=False):
 channel=create()
 if STATE.exists():
  j=json.loads(STATE.read_text())
  if j['linux_qemu_pid']==channel['qemu_pid']:
   p=subprocess.run(['ps','-p',str(j['pid']),'-o','command='],capture_output=True,text=True)
   if p.returncode==0 and str(Path(__file__).resolve())in p.stdout:
    if j.get('bridge_address')!=BRIDGE_ADDRESS:raise ValueError('Existing private GL relay needs explicit endpoint migration')
    for _ in range(1200):
     j=json.loads(STATE.read_text())
     if j.get('relay_port'):return j
     if subprocess.run(['ps','-p',str(j['pid']),'-o','command='],capture_output=True).returncode:raise RuntimeError('Same GL forward worker ended during preparation')
     time.sleep(.1)
    raise TimeoutError('Same owned GL forward worker still preparing; retained')
 with (ROOT/'var/hvf/qnx-gl-forward.stdout').open('ab')as out,(ROOT/'var/hvf/qnx-gl-forward.stderr').open('ab')as err:
  child=subprocess.Popen([sys.executable,'-B',str(Path(__file__).resolve()),'--worker']+(['--resume-native']if resume_native else []),cwd=ROOT,stdout=out,stderr=err,start_new_session=True)
 for _ in range(1200):
  if STATE.exists():
   j=json.loads(STATE.read_text())
   if j.get('pid')==child.pid and j.get('relay_port'):return j
  if child.poll()is not None:raise RuntimeError('GL forward worker ended; inspect qnx-gl-forward.stderr')
  time.sleep(.1)
 raise TimeoutError('Same owned GL worker preparing; retained')

async def worker(resume_native=False):
 channel=create();previous=json.loads(STATE.read_bytes())if STATE.exists()else{};floor=0
 if previous.get('linux_qemu_pid')==channel['qemu_pid']and previous.get('session')==channel['session']:floor=max([previous.get('channel_floor',0),*map(int,previous.get('channels',{}))])
 recovery=native_recovery(previous)if resume_native else None
 if recovery:floor=recovery['floor']
 if not 0<=floor<0x7fffffff:raise ValueError('Private QNX channel sequence exhausted')
 token=secrets.token_hex(16);directory=Path(channel['session'])/'qnx-gl-forward';directory.mkdir(exist_ok=True);state=dict(pid=os.getpid(),linux_qemu_pid=channel['qemu_pid'],session=channel['session'],channel_host_port=channel['host_port'],bridge_address=BRIDGE_ADDRESS,channel_floor=floor,token=token,channels={});children={};tasks={}
 if recovery:
  token=recovery['token'];state.update(token=token,native_session=recovery['native_session'],native_qemu_pid=recovery['native_qemu_pid'],recovery={k:v for k,v in recovery.items()if k not in ('token','private_path')})
 def save():
  tmp=STATE.with_name(STATE.name+'.'+str(os.getpid())+'.tmp');tmp.write_text(json.dumps(state,indent=2)+'\n');tmp.chmod(0o600);tmp.replace(STATE)
 reader,writer=await asyncio.open_connection('127.0.0.1',channel['host_port']);lock=asyncio.Lock();save()
 _,_,debug=session('linux');address=await asyncio.to_thread(execute,'/bin/busybox ip -6 addr replace '+BRIDGE_ADDRESS+'/64 dev eth0.3 preferred_lft 0 && /bin/busybox ip -6 addr show dev eth0.3',10,port=debug)
 if BRIDGE_ADDRESS not in address:raise RuntimeError('Private QNX graphics address was not observed')
 raw=(ROOT/'src/hvf_bench/guest/qnx-gl-relay.py').read_bytes();encoded=base64.b64encode(raw).decode();await asyncio.to_thread(execute,'rm -f /mnt/agl/tmp/qnx-gl-relay-ready.json; : >/mnt/agl/tmp/qnx-gl-relay.b64',5,port=debug)
 for off in range(0,len(encoded),2500):await asyncio.to_thread(execute,"printf '%s' '"+encoded[off:off+2500]+"' >>/mnt/agl/tmp/qnx-gl-relay.b64",5,port=debug)
 command="/bin/busybox base64 -d /mnt/agl/tmp/qnx-gl-relay.b64 >/mnt/agl/tmp/qnx-gl-relay.py; /bin/busybox chroot /mnt/agl /usr/bin/python3 /tmp/qnx-gl-relay.py "+token+' '+str(floor)+(' '+str(recovery['port'])if recovery else '')+" </dev/null >/mnt/agl/tmp/qnx-gl-relay.log 2>&1 3>&- &"
 await asyncio.to_thread(execute,command,5,port=debug)
 for _ in range(80):
  out=await asyncio.to_thread(execute,'cat /mnt/agl/tmp/qnx-gl-relay-ready.json 2>/dev/null',3,port=debug)
  try:j=json.JSONDecoder().raw_decode(out)[0]
  except ValueError:await asyncio.sleep(.1);continue
  assert j['token_sha256']==hashlib.sha256(token.encode()).hexdigest()
  if recovery and j['port']!=recovery['port']:raise ValueError('Recovered relay changed the original native port')
  state['relay_port']=j['port'];state['relay_pid']=j['pid'];state['guest_device']=j['device']
  if recovery:
   p=Path(recovery['private_path']);private=json.loads(p.read_bytes());private.setdefault('relay_migrations',[]).append({k:v for k,v in recovery.items()if k not in ('token','private_path')});private.update(relay_owner=os.getpid(),linux_qemu_pid=channel['qemu_pid'],channel_floor=floor);temp=p.with_suffix('.migration.tmp');temp.write_text(json.dumps(private,indent=2)+'\n');temp.chmod(0o600);temp.replace(p)
  save();break
 else:raise RuntimeError('Guest GL relay not ready')
 async def send(kind,ident,data=b''):
  async with lock:writer.write(struct.pack('>BII',kind,ident,len(data))+data);await writer.drain()
 async def replies(ident,child):
  while True:
   data=await child.stdout.read(65536)
   if not data:break
   state['channels'][str(ident)]['reply_bytes']+=len(data);await send(2,ident,data)
  state['channels'][str(ident)]['exit']=await child.wait();save();await send(4,ident)
 import struct
 while True:
  kind,ident,n=struct.unpack('>BII',await reader.readexactly(9))
  if kind not in [1,2,4]or n>65536 or(kind==1 and n!=48)or(kind==4 and n):raise ValueError('QNX relay frame invalid')
  data=await reader.readexactly(n)if n else b''
  if kind==1:
   magic,pid,version,key=struct.unpack('<8sII32s',data);assert magic==b'QNXGLV1\0'and version==1 and key==token.encode()and pid>1
   folder=directory/('qnx-'+str(pid)+'-'+str(ident));folder.mkdir(exist_ok=False)
   env={k:v for k,v in os.environ.items()if not k.startswith(('MHI2_','MEB_QNX_GL_'))};env.update(DYLD_LIBRARY_PATH=str(ROOT/'.local/angle-sdk/lib'),MEB_QNX_GL_STRICT='original-gtf-v1',MEB_QNX_GL_ORIGINAL_PID=str(pid),MHI2_GL_FRAME=str(folder/'frame.ppm'),MHI2_GL_TRACE='1')
   with(folder/'stderr.txt').open('wb')as err:child=await asyncio.create_subprocess_exec(str(ROOT/'runtime/darwin/gl-host'),stdin=asyncio.subprocess.PIPE,stdout=asyncio.subprocess.PIPE,stderr=err,env=env)
   children[ident]=child;state['channels'][str(ident)]=dict(qnx_pid=pid,host_pid=child.pid,folder=str(folder),request_bytes=0,reply_bytes=0,source='original_qnx_gles_forward');tasks[ident]=asyncio.create_task(replies(ident,child));save()
  elif kind==2:
   child=children.get(ident)
   if child and child.returncode is None:child.stdin.write(data);await child.stdin.drain();state['channels'][str(ident)]['request_bytes']+=len(data)
  else:
   child=children.pop(ident,None)
   if child and child.returncode is None:child.stdin.close()
  save()

if __name__=='__main__':
 if len(sys.argv)>1 and sys.argv[1]=='--worker':asyncio.run(worker('--resume-native'in sys.argv))
 else:
  j=ensure('--resume-native'in sys.argv);print(json.dumps({k:v for k,v in j.items()if k!='token'},indent=2))
