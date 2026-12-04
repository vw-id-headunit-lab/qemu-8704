from pathlib import Path
import configparser,hashlib,json,os,pwd,shlex,subprocess,sys,time,urllib.request

EXECUTABLE='/lge/app_ro/hmi/MEBNotificationCenterApp'
IDENTITY='35ba18910b3c15d6d9379ac4822f8f259f3a685c5bf5e465ad6312ad8f94a411'
UNIT_IDENTITY='52921ed288f841159cf49cf59132f14382b42347d0b4b9d795e1bba84c1890c8'
CAPSH_IDENTITY='af0f20672db966f894bbf8e48927debc32ba61ebbfdd7c239fb80ce1d4bfa325'

def unit_command(text,uid,gid):
    parser=configparser.ConfigParser(interpolation=None);parser.read_string(text);service=parser['Service']
    if service.get('User')!='sint_sec_display_nc'or(uid,gid)!=(907,100):raise ValueError('Original notificationcenter identity differs')
    if shlex.split(service.get('ExecStart',''))!=[EXECUTABLE]:raise ValueError('Original notificationcenter command differs')
    if service.get('AmbientCapabilities','').split()!=['CAP_DAC_READ_SEARCH','CAP_SYS_PTRACE']:raise ValueError('Original notificationcenter capabilities differ')
    if service.get('Nice')!='15'or service.get('Type')!='notify':raise ValueError('Original notificationcenter unit policy differs')
    caps='cap_dac_read_search,cap_sys_ptrace'
    return ['/usr/sbin/capsh','--gid=100','--keep=1','--uid=907','--caps='+caps+'=eip','--addamb='+caps,'--shell=/bin/sh','--','-c','exec '+EXECUTABLE]

def child_identity(groups):
    os.setgroups(groups)
    os.setpriority(os.PRIO_PROCESS,0,15)

def observe(pid):
    proc=Path('/proc')/str(pid)
    if os.readlink(str(proc/'exe'))!=EXECUTABLE:raise ValueError('Notificationcenter owner differs')
    status={line.split(':',1)[0]:line.split(':',1)[1].strip()for line in(proc/'status').read_text().splitlines()if ':'in line}
    if status['Uid'].split()!=['907']*4 or status['Gid'].split()!=['100']*4:raise ValueError('Notificationcenter process identity differs')
    expected_groups=set(os.getgrouplist('sint_sec_display_nc',100))
    if set(map(int,status['Groups'].split()))!=expected_groups:raise ValueError('Notificationcenter supplementary groups differ')
    if any(int(status[key],16)!=((1<<2)|(1<<19))for key in ['CapInh','CapPrm','CapEff','CapAmb']):raise ValueError('Notificationcenter process capabilities differ')
    if os.getpriority(os.PRIO_PROCESS,pid)!=15:raise ValueError('Notificationcenter process priority differs')
    inodes=set()
    for fd in(proc/'fd').iterdir():
        try:
            value=os.readlink(str(fd))
            if value.startswith('socket:['):inodes.add(value[8:-1])
        except OSError:pass
    ports=set()
    for family in ['tcp','tcp6']:
        for line in(proc/'net'/family).read_text().splitlines()[1:]:
            fields=line.split()
            if fields[3]=='0A'and fields[9]in inodes:ports.add(int(fields[1].rsplit(':',1)[1],16))
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open('http://[::1]/?name=notificationmanager',timeout=2)as response:registry=json.loads(response.read())
    rows=[item for item in registry.get('data',[])if item.get('name')=='notificationmanager'and item.get('port')in ports]
    if len(rows)!=1:raise ValueError('Original notificationmanager registration not owned by this process')
    port=rows[0]['port']
    with opener.open('http://[::1]:%d/notificationmanager/'%port,timeout=2)as response:directory=json.loads(response.read())
    if directory.get('status')!='ok'or not isinstance(directory.get('data'),list)or not directory['data']:raise ValueError('Original notificationmanager resources unavailable')
    return dict(pid=pid,uid=907,gid=100,groups=sorted(expected_groups),nice=15,capabilities=['CAP_DAC_READ_SEARCH','CAP_SYS_PTRACE'],port=port,resources=[item['name']for item in directory['data']])

def start():
    for path,expected in [(Path(EXECUTABLE),IDENTITY),(Path('/lib/systemd/system/notificationcenter.service'),UNIT_IDENTITY),(Path('/usr/sbin/capsh'),CAPSH_IDENTITY)]:
        if hashlib.sha256(path.read_bytes()).hexdigest()!=expected:raise ValueError('Original notificationcenter source differs: '+str(path))
    user=pwd.getpwnam('sint_sec_display_nc');argv=unit_command(Path('/lib/systemd/system/notificationcenter.service').read_text(),user.pw_uid,user.pw_gid)
    owners=[]
    for proc in Path('/proc').glob('[0-9]*'):
        try:
            if os.readlink(str(proc/'exe'))==EXECUTABLE:owners.append(int(proc.name))
        except OSError:pass
    if len(owners)>1:raise RuntimeError('Multiple original notificationcenter owners; no duplicate launch')
    process=None
    if owners:pid=owners[0]
    else:
        env=dict(os.environ,LD_LIBRARY_PATH='/lge/app_ro/lib64:/usr/lib64:/usr/lib:/lib');env.pop('LD_PRELOAD',None);env.pop('DBUS_SESSION_BUS_ADDRESS',None)
        groups=os.getgrouplist(user.pw_name,user.pw_gid)
        logger=subprocess.Popen([sys.executable,'/tmp/navigation-log.py','/tmp/notificationcenter-service.log'],stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True,close_fds=True)
        try:process=subprocess.Popen(argv,env=env,cwd='/',stdin=subprocess.DEVNULL,stdout=logger.stdin,stderr=subprocess.STDOUT,start_new_session=True,close_fds=True,preexec_fn=lambda:child_identity(groups))
        finally:logger.stdin.close()
        pid=process.pid;Path('/tmp/notificationcenter-service.pid').write_text(str(pid)+'\n');print('ORIGINAL_NOTIFICATIONCENTER_LAUNCH_PID='+str(pid),flush=True)
    last=''
    for _ in range(150):
        try:
            result=observe(pid);print('ORIGINAL_NOTIFICATIONCENTER_PROVIDER_LISTENING '+json.dumps(result),flush=True);return result
        except (OSError,ValueError,KeyError)as error:last=str(error)
        if process is not None and process.poll()is not None:raise RuntimeError('Original notificationcenter exited '+str(process.returncode)+': '+last)
        if not Path('/proc',str(pid)).exists():raise RuntimeError('Original notificationcenter owner ended: '+last)
        time.sleep(.2)
    raise RuntimeError('Notificationcenter observation deadline; original process retained: '+str(pid)+' '+last)

if __name__=='__main__':start()
