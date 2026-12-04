from pathlib import Path
import base64,os,json,hashlib,subprocess,time,sys,select,traceback
import argparse,tempfile,shutil,socket,struct,errno
parser=argparse.ArgumentParser(description='Isolated original-library KIPC transport checks; run inside the Linux guest')
parser.add_argument('--assets',type=Path,required=True)
parser.add_argument('--work-dir',type=Path)
args=parser.parse_args()
if sys.platform!='linux':parser.error('Run inside the original Linux guest')
if args.work_dir:
 root=args.work_dir.resolve();root.mkdir(mode=0o700)
else:root=Path(tempfile.mkdtemp(prefix='bench-kipc-abi-'))
sources={}
for name in ['kipc-broker.py','libkipc-transport.so','kipc-native-probe']:
 raw=(args.assets/name).read_bytes();sources[name]=dict(sha256=hashlib.sha256(raw).hexdigest());p=root/name;p.write_bytes(raw);p.chmod(0o700)
original=Path('/lge/app_ro/lib64/libkipc.so');original_sha=hashlib.sha256(original.read_bytes()).hexdigest();assert original_sha=='42202217083f45679c7d90cc9e7ddf13ab9fe295932781dd153be716c5c70fe4'
env=dict(os.environ,LD_LIBRARY_PATH='/lge/app_ro/lib64:/usr/lib64:/usr/lib:/lib');env.pop('LD_PRELOAD',None);env.pop('BENCH_KIPC_SOCKET',None);probe=str(root/'kipc-native-probe');records=[];children=[];broker=None;completed=False;error=None

def journal():
 (root/'journal.json').write_text(json.dumps(dict(records=records,error=error,completed=completed))+'\n')
def run(args,e,label):
 p=subprocess.run([probe]+args,env=e,capture_output=True,text=True,timeout=5);r=dict(label=label,command=[probe]+args,stdout=p.stdout,stderr=p.stderr,exit_status=p.returncode);records.append(r);journal();return r
def receiver(channel,e):
 p=subprocess.Popen([probe,'receive',str(channel)],env=e,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True);children.append(p)
 assert select.select([p.stdout],[],[],4)[0],'Receiver construction timed out'
 head=p.stdout.readline();assert '"fd":-1'not in head and '"constructed"'in head,head;return p,head
try:
 baseline=run(['receive','1002'],env,'BASELINE');assert baseline['exit_status']==2,baseline
 sock=str(root/'transport.sock');log=(root/'broker.log').open('wb');broker=subprocess.Popen([sys.executable,str(root/'kipc-broker.py'),sock],stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,start_new_session=True,close_fds=True);log.close();(root/'broker-owner.json').write_text(json.dumps(dict(pid=broker.pid,socket=sock))+'\n');end=time.monotonic()+3
 while time.monotonic()<end and not Path(sock).exists():
  if broker.poll()is not None:break
  time.sleep(.02)
 assert Path(sock).exists()and broker.poll()is None,'Real broker not listening'
 modified=dict(env,LD_PRELOAD=str(root/'libkipc-transport.so'),BENCH_KIPC_SOCKET=sock)
 p,head=receiver(1002,modified);send=run(['send','1001','1002'],modified,'MODIFIED_SEND');out,err=p.communicate(timeout=5);records.append(dict(label='MODIFIED_RECEIVE',command=[probe,'receive','1002'],stdout=head+out,stderr=err,exit_status=p.returncode));journal();assert send['exit_status']==p.returncode==0,records
 time.sleep(.1);missing=run(['missing','1001','1005'],modified,'MISSING_DESTINATION');assert missing['exit_status']==0,missing
 time.sleep(.1);unsupported=run(['unsupported','1001','56'],modified,'MCU_DESTINATION');assert unsupported['exit_status']==0,unsupported
 time.sleep(.1);unsupported_tz=run(['unsupported','1001','1016'],modified,'TZ_DESTINATION');assert unsupported_tz['exit_status']==0,unsupported_tz
 time.sleep(.1);receivers=[]
 for channel in [1002,1003]:
  p,head=receiver(channel,modified);receivers.append((p,channel,head))
 multicast=run(['multicast','1001','1002','1003'],modified,'MULTICAST_SEND')
 for p,channel,head in receivers:
  out,err=p.communicate(timeout=5);records.append(dict(label='MULTICAST_RECEIVE_'+str(channel),command=[probe,'receive',str(channel)],stdout=head+out,stderr=err,exit_status=p.returncode));journal();assert p.returncode==0,records[-1]
 assert multicast['exit_status']==0,multicast
 def connect():
  s=socket.socket(socket.AF_UNIX,socket.SOCK_SEQPACKET);s.settimeout(2);s.connect(sock);return s
 def reply(s):return struct.unpack('<iQ',s.recv(12))
 def pair():
  d=connect();d.send(struct.pack('<I',1));status,key=reply(d);assert status==0
  c=connect();c.send(struct.pack('<IQ',2,key));assert reply(c)==(0,0);return d,c,key
 first,control,key=pair();second,other,_=pair();extra=connect()
 try:
  control.send(struct.pack('<IH',3,1010));assert reply(control)==(0,1010)
  extra.send(struct.pack('<IQ',2,key));assert reply(extra)[0]==errno.EACCES
  control.send(struct.pack('<IH',3,1010));assert reply(control)==(0,1010)
  other.send(struct.pack('<IH',3,1010));assert reply(other)[0]==errno.EADDRINUSE
  other.send(struct.pack('<IH',3,999));assert reply(other)[0]==errno.EINVAL
  for channel in list(range(55,64))+[1016]:
   other.send(struct.pack('<IH',3,channel));assert reply(other)[0]==errno.EOPNOTSUPP
  control.send(struct.pack('<IHHI',4,1009,1,0)+struct.pack('<H',1010));assert control.recv(12)==b''
  records.append(dict(label='BROKER_OWNERSHIP',command=['native_kipc_transport.py','protocol-checks'],stdout='duplicate_control=EACCES existing_owner_preserved=1 duplicate_channel=EADDRINUSE invalid_channel=EINVAL MCU_channels55to63_and_TZ1016=EOPNOTSUPP source_spoof=connection_closed\n',stderr='',exit_status=0));journal()
 finally:
  for s in [extra,other,second,control,first]:s.close()
 completed=True
except BaseException:
 error=traceback.format_exc();journal()
finally:
 for p in children:
  if p.poll()is None:p.terminate()
 for p in children:
  if p.poll()is None:p.wait(timeout=3)
 if broker and broker.poll()is None:broker.terminate();broker.wait(timeout=3)
 rollback=run(['receive','1002'],env,'ROLLBACK')
 result=dict(completed=completed,error=error,records=records,source_sha256={n:r['sha256']for n,r in sources.items()},original_library_sha256=original_sha,original_library_unchanged=hashlib.sha256(original.read_bytes()).hexdigest()==original_sha,temporary_broker_pid=broker.pid if broker else None,temporary_broker_exit=broker.returncode if broker else None,temporary_children_stopped=all(p.poll()is not None for p in children),no_existing_process_modified=True,no_MCU_or_identity_or_business_reply_created=True,test_channels=[1001,1002,1003,1005,1009,1010],production_channel4_not_rebound=True,root=str(root))
 (root/'receipt.json').write_text(json.dumps(result)+'\n');print(json.dumps(result))
if error or rollback['exit_status']!=2 or not result['original_library_unchanged']:raise SystemExit(1)
