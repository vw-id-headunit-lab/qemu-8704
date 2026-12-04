from pathlib import Path
import configparser,grp,hashlib,importlib.util,json,os,pwd,shlex,subprocess,sys,time,urllib.request

EXECUTABLE='/lge/app_ro/carif/carservice_app'
IDENTITY='6426e8ddf2c43fab3f06d367c29ab5b0b796ffd2501c364b6415ffd8db2a0b0b'
LIBRARY='/lge/app_ro/lib64/libMEBCarServiceLib_CarIF.so.08737'
LIBRARY_IDENTITY='7d345e1f8e112a56d294c5428e76634319008c026cce19e20422b9e809f2b2a2'

def unit_settings(text,uid,gid,groups):
    parser=configparser.ConfigParser(interpolation=None);parser.read_string(text);unit=parser['Service']
    if unit.get('User')!='sint_sec_carif_carservice'or(uid,gid)!=(963,100)or sorted(groups)!=[3003,3004]:raise ValueError('Original CarService unit identity differs')
    if shlex.split(unit.get('ExecStart',''))!=[EXECUTABLE]or unit.get('Nice')!='-3':raise ValueError('Original CarService command or priority differs')
    if unit.get('Group')or unit.get('AmbientCapabilities')or unit.get('WorkingDirectory','/')!='/':raise ValueError('Original CarService execution context differs')
    return dict(argv=[EXECUTABLE],uid=uid,gid=gid,groups=sorted(groups),nice=-3,cwd='/')

def apply_identity(settings):
    os.setpriority(os.PRIO_PROCESS,0,settings['nice']);os.setgroups(settings['groups']);os.setgid(settings['gid']);os.setuid(settings['uid'])

def owned_ports(pid):
    proc=Path('/proc')/str(pid);inodes=set()
    for fd in(proc/'fd').iterdir():
        try:
            value=os.readlink(str(fd))
            if value.startswith('socket:['):inodes.add(value[8:-1])
        except OSError:pass
    return {int(a[1].rsplit(':',1)[1],16)for family in ['tcp','tcp6']for a in [line.split()for line in(proc/'net'/family).read_text().splitlines()[1:]]if a[3]=='0A'and a[9]in inodes}

def http_json(port,path):
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,*args,**kwargs):return None
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    with opener.open('http://[::1]:%d%s'%(port,path),timeout=2)as response:
        raw=response.read(262145)
        if len(raw)>262144:raise ValueError('Original CarService metadata exceeds observation limit')
        body=json.loads(raw)
        if body.get('status')!='ok'or not isinstance(body.get('data'),list):raise ValueError('Original CarService metadata is not available')
        return body

def validate_metadata(registry,root,directory):
    rows=[r for r in registry['data']if r.get('name')=='vehicleinformation'and r.get('port')==49207]
    if len(rows)!=1 or rows[0].get('uri')!='http://[::1]:49207/vehicleinformation/'or rows[0].get('versions')!=['1.6.3']:raise ValueError('Original vehicleinformation registration differs')
    local=[r for r in root['data']if r.get('name')=='vehicleinformation']
    if len(local)!=1 or local[0].get('port')!=49207 or local[0].get('uri')!='/vehicleinformation/'or local[0].get('versions')!=['1.6.3']:raise ValueError('Original CarService root differs')
    resources=[r['name']for r in directory['data']]
    if 'vehicleData'not in resources:raise ValueError('Original vehicleData resource directory is not available')
    return dict(service='vehicleinformation',version='1.6.3',port=49207,root_services=len(root['data']),resources=resources,business_leaf_read=False)

def observe(pid):
    proc=Path('/proc')/str(pid)
    if os.readlink(str(proc/'exe'))!=EXECUTABLE:raise ValueError('Original CarService executable owner differs')
    status={line.split(':',1)[0]:line.split(':',1)[1].strip()for line in(proc/'status').read_text().splitlines()if ':'in line}
    if status['Uid'].split()!=['963']*4 or status['Gid'].split()!=['100']*4 or sorted(map(int,status['Groups'].split()))!=[3003,3004]:raise ValueError('Original CarService process identity differs')
    if any(int(status[name],16)for name in ['CapInh','CapPrm','CapEff','CapAmb']):raise ValueError('Original CarService has unexpected capabilities')
    if os.getpriority(os.PRIO_PROCESS,pid)!=-3 or 49207 not in owned_ports(pid):raise ValueError('Original CarService priority or listener differs')
    metadata=validate_metadata(http_json(80,'/?name=vehicleinformation'),http_json(49207,'/'),http_json(49207,'/vehicleinformation/'))
    return dict(metadata,pid=pid,uid=963,gid=100,groups=[3003,3004],nice=-3,capabilities=[])

def start():
    if Path('/tmp/bench-hashedvin-offline').is_file():
        spec=importlib.util.spec_from_file_location('carservice_offline_contract','/tmp/hashedvin-snapshot-service.py');offline=importlib.util.module_from_spec(spec);spec.loader.exec_module(offline);offline.offline()
    for name,expected in [(EXECUTABLE,IDENTITY),(LIBRARY,LIBRARY_IDENTITY)]:
        if hashlib.sha256(Path(name).read_bytes()).hexdigest()!=expected:raise ValueError('Original CarService executable or library differs')
    user=pwd.getpwnam('sint_sec_carif_carservice');groups=[g.gr_gid for g in grp.getgrall()if user.pw_name in g.gr_mem];settings=unit_settings(Path('/lib/systemd/system/viwics.service').read_text(),user.pw_uid,user.pw_gid,groups);pids=[]
    for proc in Path('/proc').glob('[0-9]*'):
        try:
            if os.readlink(str(proc/'exe'))==EXECUTABLE:pids.append(int(proc.name))
        except OSError:pass
    if len(pids)>1:raise ValueError('Multiple original CarService processes are present')
    process=None;pid=pids[0]if pids else None
    if pid is None:
        env=dict(os.environ,LD_LIBRARY_PATH='/lge/app_ro/lib64:/usr/lib64:/usr/lib:/lib');env.pop('LD_PRELOAD',None);env.pop('NOTIFY_SOCKET',None)
        logger=subprocess.Popen([sys.executable,'/tmp/navigation-log.py','/tmp/carservice-service.log'],stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True,close_fds=True)
        try:process=subprocess.Popen(settings['argv'],cwd=settings['cwd'],env=env,stdin=subprocess.DEVNULL,stdout=logger.stdin,stderr=subprocess.STDOUT,start_new_session=True,close_fds=True,preexec_fn=lambda:apply_identity(settings))
        finally:logger.stdin.close()
        pid=process.pid;Path('/tmp/carservice-service.pid').write_text(str(pid)+'\n');print('ORIGINAL_CARSERVICE_LAUNCH_PID='+str(pid),flush=True)
    last=''
    while True:
        try:
            result=observe(pid);print('ORIGINAL_CARSERVICE_LISTENING '+json.dumps(result),flush=True);return result
        except(OSError,ValueError,KeyError)as error:last=str(error)
        if process is not None and process.poll()is not None:raise RuntimeError('Original CarService exited with status '+str(process.returncode)+': '+last)
        if not Path('/proc',str(pid)).exists():raise RuntimeError('Original CarService process exited: '+last)
        time.sleep(.2)

if __name__=='__main__':
    if sys.argv[1:]:raise SystemExit('usage: carservice-service.py')
    start()
