from pathlib import Path
from contextlib import contextmanager
import hashlib,json,os,re,shlex,socket,subprocess,sys,time,urllib.request,uuid

EXECUTABLE='/lge/app_ro/bin/rsi-mockup'
IDENTITY='0f6e9cda8b2e2b774eb728da0f850ac044a0d055a4b1b265449fb0f51f343dec'
NAVIGATION='/lge/navi/naviengine/package/MXNavi/MXNavi'
NAVIGATION_IDENTITY='99712bf98c4df10c0d1f209d303b92e0187fd7105c6f09ba4416fe41c4c7701b'
ROOT=Path('/tmp/bench-hashedvin-export-offline')


def rows(raw):
    data=json.loads(raw)
    if not isinstance(data,list)or len(data)!=1 or not isinstance(data[0],dict):raise ValueError('Expected one captured hashedvin record')
    row=data[0]
    if set(row)!={'MD5HashedVin','id','name','uri'}:raise ValueError('Unexpected fields in hashedvin-only snapshot')
    if not isinstance(row['MD5HashedVin'],str)or not re.fullmatch('[0-9a-fA-F]{32}',row['MD5HashedVin']):raise ValueError('Captured hashedvin differs')
    if not isinstance(row['id'],str)or str(uuid.UUID(row['id']))!=row['id']:raise ValueError('Captured hashedvin element ID differs')
    if row['name']!=''or row['uri']!='/hashedvin/hashedvin/'+row['id']:raise ValueError('Captured hashedvin URI differs')
    return data


def offline():
    if Path('/tmp/bench-hashedvin-offline').read_bytes()!=b'offline\n':raise ValueError('Explicit offline-only carrier marker is missing')
    for line in Path('/proc/net/route').read_text().splitlines()[1:]:
        a=line.split()
        if a[1]=='00000000'and a[7]=='00000000'and int(a[3],16)&1:raise ValueError('Default IPv4 route present; snapshot not published')
    for line in Path('/proc/net/ipv6_route').read_text().splitlines():
        a=line.split()
        if a[0]=='0'*32 and a[1]=='00'and int(a[8],16)&1:raise ValueError('Default IPv6 route present; snapshot not published')


def owned_ports(pid):
    proc=Path('/proc')/str(pid);inodes=set()
    for fd in(proc/'fd').iterdir():
        try:
            value=os.readlink(str(fd))
            if value.startswith('socket:['):inodes.add(value[8:-1])
        except OSError:pass
    return {int(a[1].rsplit(':',1)[1],16)for family in ['tcp','tcp6']for a in [line.split()for line in(proc/'net'/family).read_text().splitlines()[1:]]if a[3]=='0A'and a[9]in inodes}


def get(port,path):
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,*args,**kwargs):return None
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    with opener.open('http://[::1]:%d%s'%(port,path),timeout=2)as response:return json.load(response)


def navigation():
    services=get(80,'/?name=navigation').get('data',[])
    for proc in Path('/proc').glob('[0-9]*'):
        try:
            if not os.readlink(str(proc/'exe')).endswith(NAVIGATION):continue
            ports=owned_ports(int(proc.name))
            for service in services:
                port=service.get('port')
                if port in ports and service.get('name')=='navigation':
                    if hashlib.sha256((proc/'exe').read_bytes()).hexdigest()!=NAVIGATION_IDENTITY:raise ValueError('Original navigation ELF differs')
                    resource=get(port,'/navinterface/navigationStatus/')
                    if resource.get('status')=='ok'and resource.get('data'):return int(proc.name)
        except FileNotFoundError:continue
    raise ValueError('Original navigation listener is not yet available')


def command(root,port):
    if not isinstance(port,int)or not 1<=port<=65535:raise ValueError('Invalid native provider port')
    script='/bin/busybox mount -o bind '+shlex.quote(str(root))+' /lge/app_ro/sai/mockup && /bin/busybox mount -o remount,bind,ro /lge/app_ro/sai/mockup && exec '+EXECUTABLE+' -rsi-server.port='+str(port)+' --log-level=0'
    return ['/usr/bin/unshare','--mount','--propagation','private','/bin/sh','-c',script]


def observe(root,expected):
    owner=json.loads((root/'owner.json').read_text());pid=owner['pid'];proc=Path('/proc')/str(pid)
    if not os.readlink(str(proc/'exe')).endswith(EXECUTABLE)or hashlib.sha256((proc/'exe').read_bytes()).hexdigest()!=IDENTITY:raise ValueError('Original snapshot provider owner differs')
    port=owner['port']
    if port not in owned_ports(pid):raise ValueError('Snapshot listener is not owned by original process')
    if os.readlink(str(proc/'ns/mnt'))==owner['parent_namespace']:raise ValueError('Snapshot mount namespace is not private')
    if hashlib.sha256(Path('/lge/app_ro/sai/mockup/services').read_bytes()).hexdigest()!=owner['parent_services_sha256']:raise ValueError('Parent original service fixture changed')
    services=get(80,'/?name=hashedvin').get('data',[])
    if len([x for x in services if x.get('name')=='hashedvin'and x.get('port')==port])!=1:raise ValueError('Snapshot registration differs')
    directory=get(port,'/')
    if directory.get('status')!='ok'or [x.get('name')for x in directory.get('data',[])]!=['hashedvin']:raise ValueError('Private provider exposes unexpected services')
    response=get(port,'/hashedvin/hashedvin/')
    if response.get('status')!='ok'or rows(json.dumps(response.get('data')))!=expected:raise ValueError('Native hashedvin response differs from original capture')
    return dict(pid=pid,port=port,records=1,fields=sorted(expected[0]),raw_vin_staged=False,private_namespace=True)


@contextmanager
def setup_lock(path):
    try:fd=os.open(str(path),os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    except FileExistsError:raise RuntimeError('Snapshot launch is already owned; no duplicate process started')from None
    try:
        os.write(fd,(str(os.getpid())+'\n').encode('ascii'))
        yield
    finally:
        os.close(fd)
        path.unlink()


def start(source=Path('/tmp/bench-hashedvin-snapshot.json'),root=ROOT):
    offline();raw=source.read_bytes();expected=rows(raw)
    if hashlib.sha256(Path(EXECUTABLE).read_bytes()).hexdigest()!=IDENTITY:raise ValueError('Original rsi-mockup ELF differs')
    if root.is_symlink():raise ValueError('Snapshot directory is a symlink')
    root.mkdir(mode=0o700,exist_ok=True)
    with setup_lock(root/'launch.lock'):
        if(root/'owner.json').exists():
            if rows((root/'hashedvin/hashedvin.json').read_bytes())!=expected:raise ValueError('Existing snapshot contains different input')
            result=observe(root,expected);result['reused']=True;return result
        deadline=time.monotonic()+120;last=''
        while time.monotonic()<deadline:
            try:nav=navigation();break
            except (OSError,ValueError,KeyError)as error:last=type(error).__name__;time.sleep(.2)
        else:raise RuntimeError('Original navigation observation deadline; no native process restarted: '+last)
        offline()
        directory=root/'hashedvin'
        if directory.is_symlink():raise ValueError('Snapshot resource directory is a symlink')
        directory.mkdir(mode=0o700,exist_ok=True)
        target=directory/'hashedvin.json'
        if target.exists()or target.is_symlink():raise ValueError('Unowned snapshot input already exists')
        with target.open('xb')as stream:stream.write(raw)
        target.chmod(0o600);(root/'services').write_text('hashedvin:system\n')
        services=Path('/lge/app_ro/sai/mockup/services');before=hashlib.sha256(services.read_bytes()).hexdigest()
        with socket.socket(socket.AF_INET6)as listener:listener.bind(('::1',0));port=listener.getsockname()[1]
        argv=command(root,port);env=dict(os.environ,LD_LIBRARY_PATH='/lge/app_ro/lib64:/usr/lib64:/usr/lib:/lib');env.pop('LD_PRELOAD',None)
        logger=subprocess.Popen([sys.executable,'/tmp/navigation-log.py','/tmp/hashedvin-export-offline.log'],stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True,close_fds=True)
        try:process=subprocess.Popen(argv,env=env,cwd='/lge/app_ro/sai',stdin=subprocess.DEVNULL,stdout=logger.stdin,stderr=subprocess.STDOUT,start_new_session=True,close_fds=True)
        finally:logger.stdin.close()
        owner=dict(pid=process.pid,logger_pid=logger.pid,argv=argv,port=port,raw_vin_staged=False,parent_services_sha256=before,parent_namespace=os.readlink('/proc/self/ns/mnt'),navigation_pid=nav,status='launched-private-namespace')
        temporary=root/'owner.json.next';temporary.write_text(json.dumps(owner)+'\n');temporary.chmod(0o600);temporary.replace(root/'owner.json')
        print('ORIGINAL_HASHEDVIN_SNAPSHOT_LAUNCH_PID='+str(process.pid),flush=True)
        deadline=time.monotonic()+30;last=''
        while time.monotonic()<deadline:
            try:return observe(root,expected)
            except (OSError,ValueError,KeyError)as error:last=type(error).__name__
            if process.poll()is not None:raise RuntimeError('Original snapshot provider exited '+str(process.returncode)+': '+last)
            time.sleep(.2)
        raise RuntimeError('Native snapshot observation deadline; process retained: '+str(process.pid)+' '+last)


if __name__=='__main__':print('ORIGINAL_HASHEDVIN_SNAPSHOT_PROVIDER_LISTENING '+json.dumps(start()),flush=True)
