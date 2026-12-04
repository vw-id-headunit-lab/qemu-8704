from pathlib import Path
import configparser,grp,hashlib,json,os,pwd,shlex,subprocess,time,urllib.request

EXECUTABLE='/lge/app_ro/androidcontrol/androidcontrol'
IDENTITY='0fed485250827951cf0d9bd6de3bdabdff2bed61d6371c306354ad38700e4494'
UNIT='/lib/systemd/system/androidcontrol.service'
UNIT_IDENTITY='b916490beaf8a5d83e06e3ae88854358e1a7ff34ea73055efe1b72761811c7f0'

def settings(text,uid,gid,groups):
 p=configparser.ConfigParser(interpolation=None);p.read_string(text);s=p['Service']
 if s.get('User')!='sint_sec_androidcontrol'or s.get('Group')!='video'or(uid,gid)!=(2009,44):raise ValueError('Original AndroidControl identity differs')
 if shlex.split(s.get('ExecStart',''))!=[EXECUTABLE,'--log-level=0']or s.get('Type')!='simple':raise ValueError('Original AndroidControl command differs')
 if shlex.split(s.get('Environment',''))!=['XDG_RUNTIME_DIR=/run/platform/weston']or s.get('AmbientCapabilities')or s.get('WorkingDirectory','/')!='/':raise ValueError('Original AndroidControl context differs')
 return dict(argv=[EXECUTABLE,'--log-level=0'],uid=uid,gid=gid,groups=sorted(groups))

def identity(s):
 os.setgroups(s['groups']);os.setgid(s['gid']);os.setuid(s['uid'])

def owners():
 result=[]
 for p in Path('/proc').glob('[0-9]*'):
  try:
   if os.readlink(str(p/'exe'))==EXECUTABLE:result.append(int(p.name))
  except OSError:pass
 return result

def observe(pid,s):
 proc=Path('/proc')/str(pid)
 if os.readlink(str(proc/'exe'))!=EXECUTABLE:raise ValueError('AndroidControl owner differs')
 status={a.split(':',1)[0]:a.split(':',1)[1].strip()for a in(proc/'status').read_text().splitlines()if ':'in a}
 if status['Uid'].split()!=['2009']*4 or status['Gid'].split()!=['44']*4 or sorted(map(int,status['Groups'].split()))!=s['groups']:raise ValueError('AndroidControl live identity differs')
 if any(int(status[k],16)for k in ['CapInh','CapPrm','CapEff','CapAmb']):raise ValueError('AndroidControl capabilities differ')
 sockets=set()
 for fd in(proc/'fd').iterdir():
  try:
   value=os.readlink(str(fd))
   if value.startswith('socket:['):sockets.add(value[8:-1])
  except OSError:pass
 ports={int(a[1].rsplit(':',1)[1],16)for family in ['tcp','tcp6']for a in [line.split()for line in(proc/'net'/family).read_text().splitlines()[1:]]if a[3]=='0A'and a[9]in sockets}
 if 49703 not in ports:raise ValueError('Original AndroidControl listener not ready')
 opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
 with opener.open('http://[::1]:49703/androidcontrol/',timeout=2)as response:body=json.loads(response.read(262144))
 if body.get('status')!='ok'or not body.get('data'):raise ValueError('Original AndroidControl resources not ready')
 return dict(pid=pid,uid=2009,gid=44,groups=s['groups'],port=49703,resources=[x['name']for x in body['data']],capabilities=[])

def start():
 for n,sha in [(EXECUTABLE,IDENTITY),(UNIT,UNIT_IDENTITY)]:
  if hashlib.sha256(Path(n).read_bytes()).hexdigest()!=sha:raise ValueError('Original AndroidControl file differs: '+n)
 u=pwd.getpwnam('sint_sec_androidcontrol');gid=grp.getgrnam('video').gr_gid;s=settings(Path(UNIT).read_text(),u.pw_uid,gid,os.getgrouplist(u.pw_name,gid));pids=owners()
 if len(pids)>1:raise ValueError('Multiple original AndroidControl processes')
 process=None
 if pids:pid=pids[0]
 else:
  env=dict(os.environ,LD_LIBRARY_PATH='/lge/app_ro/lib64:/usr/lib64:/usr/lib:/lib',XDG_RUNTIME_DIR='/run/platform/weston');env.pop('LD_PRELOAD',None);env.pop('DBUS_SESSION_BUS_ADDRESS',None)
  with open('/tmp/androidcontrol-service.log','ab',buffering=0)as log:process=subprocess.Popen(s['argv'],cwd='/',env=env,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,start_new_session=True,close_fds=True,preexec_fn=lambda:identity(s))
  pid=process.pid;Path('/tmp/androidcontrol-service.pid').write_text(str(pid)+'\n');print('ORIGINAL_ANDROIDCONTROL_LAUNCH_PID='+str(pid),flush=True)
 last=''
 for _ in range(100):
  try:result=observe(pid,s);print('ORIGINAL_ANDROIDCONTROL_LISTENING '+json.dumps(result),flush=True);return result
  except(OSError,ValueError,KeyError)as e:last=str(e)
  if process is not None and process.poll()is not None:raise RuntimeError('Original AndroidControl exited '+str(process.returncode)+': '+last)
  time.sleep(.2)
 raise RuntimeError('Original AndroidControl observation deadline; process retained '+str(pid)+' '+last)

if __name__=='__main__':start()
