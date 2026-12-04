from pathlib import Path
import configparser,hashlib,json,os,pwd,re,shlex,subprocess,sys,time,urllib.request

EXECUTABLE='/lge/app_ro/account/account'
IDENTITY='1f97d386e2115bef9a2d24bbec974b9b57d48e85d761411780845a832fb73e80'
CAPSH_IDENTITY='af0f20672db966f894bbf8e48927debc32ba61ebbfdd7c239fb80ce1d4bfa325'

def unit_command(text,uid,gid,register=True):
    parser=configparser.ConfigParser(interpolation=None);parser.read_string(text);unit=parser['Service']
    if unit.get('User')!='sint_sec_account' or unit.get('Group')!='users' or (uid,gid)!=(2005,100):raise ValueError('Original account unit identity differs')
    if shlex.split(unit.get('ExecStart',''))!=[EXECUTABLE,'--log-level=0']:raise ValueError('Original account command differs')
    if unit.get('AmbientCapabilities','').split()!=['CAP_SYS_NICE']:raise ValueError('Original account capabilities differ')
    command='exec '+EXECUTABLE+' --log-level=0'+(''if register else' -rsi-server.register=false')
    return ['/usr/sbin/capsh','--groups=','--gid='+str(gid),'--keep=1','--uid='+str(uid),'--caps=cap_sys_nice=eip','--addamb=cap_sys_nice','--shell=/bin/sh','--','-c',command]

def prepare(directory=Path('/data/lge/account'),ownership=True):
    for path in [directory,directory/'cfg',directory/'image']:
        if path.is_symlink():raise ValueError('Account persistence directory is a symlink')
        path.mkdir(mode=0o755,parents=False,exist_ok=True)
        if not path.is_dir():raise ValueError('Account persistence path is not a directory')
        if ownership:os.chown(str(path),2005,100)


def import_headunit(source=Path('/tmp/bench-headunit-input.json'),directory=Path('/data/lge/account'),ownership=True):
    source=Path(source)
    if not source.is_file():return dict(imported=False)
    if source.is_symlink():raise ValueError('Headunit input is a symlink')
    raw=source.read_bytes();data=json.loads(raw)
    if set(data)!={'fid','vin','capture_sha256'} or not isinstance(data['fid'],str) or re.fullmatch('[A-Za-z0-9._ -]{23}',data['fid']) is None:
        raise ValueError('Captured original FID input differs')
    if not isinstance(data['vin'],str) or re.fullmatch('[A-HJ-NPR-Z0-9]{17}',data['vin']) is None:raise ValueError('Original captured VIN differs')
    if re.fullmatch('[0-9a-f]{64}',data['capture_sha256']) is None:
        raise ValueError('Captured original FID provenance differs')
    directory=Path(directory);files={'fid':data['fid'].encode('ascii'),'official_vin':data['vin'].encode('ascii')}
    for name,value in files.items():
        target=directory/'cfg'/name
        if target.is_symlink() or(target.exists() and target.read_bytes()not in(b'',value)):raise ValueError('Different original account identity already exists')
    prepare(directory,ownership=ownership)
    for name,value in files.items():
        target=directory/'cfg'/name
        if target.exists() and target.read_bytes()==value:continue
        temporary=target.with_name(name+'.headunit-'+str(os.getpid()))
        with temporary.open('xb')as stream:stream.write(value)
        temporary.chmod(0o600)
        if ownership:os.chown(str(temporary),2005,100)
        temporary.replace(target)
    return dict(imported=True,fid_bytes=23,raw_vin_staged=True,input_sha256=hashlib.sha256(raw).hexdigest(),capture_sha256=data['capture_sha256'])


def observe_process(pid):
    proc=Path('/proc')/str(pid)
    if os.readlink(str(proc/'exe'))!=EXECUTABLE:raise ValueError('Original account executable owner differs')
    status={line.split(':',1)[0]:line.split(':',1)[1].strip()for line in(proc/'status').read_text().splitlines()if ':'in line}
    if status['Uid'].split()!=['2005']*4 or status['Gid'].split()!=['100']*4:raise ValueError('Original account process identity differs')
    if any(int(status[field],16)!=(1<<23)for field in ['CapInh','CapPrm','CapEff','CapAmb']):raise ValueError('Original account process capabilities differ')
    inodes=set()
    for fd in(proc/'fd').iterdir():
        try:
            value=os.readlink(str(fd))
            if value.startswith('socket:['):inodes.add(value[8:-1])
        except OSError:pass
    listener=False
    for kind in ['tcp','tcp6']:
        for line in(proc/'net'/kind).read_text().splitlines()[1:]:
            fields=line.split()
            if int(fields[1].rsplit(':',1)[1],16)==30002 and fields[3]=='0A'and fields[9]in inodes:listener=True
    if not listener:raise ValueError('Original account listener is not owned by this process')
    return dict(pid=pid,uid=2005,gid=100,capabilities=['CAP_SYS_NICE'],port=30002)

def observe(pid):
    observe_process(pid)
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open('http://[::1]/?name=hashedvin',timeout=2)as response:registry=json.loads(response.read())
    rows=[x for x in registry['data']if x['name']=='hashedvin'and x['port']==30002]
    if len(rows)!=1:raise ValueError('Original hashedvin registration is ambiguous')
    with opener.open('http://[::1]:30002/hashedvin/',timeout=2)as response:root=json.loads(response.read())
    if root.get('status')!='ok'or not isinstance(root.get('data'),list)or not root['data']:raise ValueError('Original hashedvin resource directory is not available')
    with opener.open('http://[::1]:30002/hashedvin/hashedvin/',timeout=2)as response:leaf=json.loads(response.read())
    if leaf.get('status')!='ok'or not isinstance(leaf.get('data'),list):raise ValueError('Original hashedvin data response differs')
    return dict(pid=pid,uid=2005,gid=100,capabilities=['CAP_SYS_NICE'],port=30002,service_id=rows[0]['id'],resources=[x['name']for x in root['data']],identity_records=len(leaf['data']),has_identity=any(x.get('vin')and x.get('MD5HashedVin')for x in leaf['data']))

def registration_disabled(pid):
    return b'-rsi-server.register=false'in(Path('/proc')/str(pid)/'cmdline').read_bytes().split(b'\0')

def http_json(port,path,data=None):
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,*args,**kwargs):return None
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    request=urllib.request.Request('http://[::1]:%d%s'%(port,path),data=None if data is None else json.dumps(data).encode(),method='GET'if data is None else'PUT',headers={'Content-Type':'application/json'})
    with opener.open(request,timeout=2)as response:
        raw=response.read(262145)
        if len(raw)>262144:raise ValueError('Account metadata exceeds observation limit')
        body=json.loads(raw)if raw else dict(status='ok')
        if body.get('status')!='ok':raise ValueError('Original account metadata is not ready')
        return body

def publish_navigation_services(pid):
    result=observe_process(pid)
    if not registration_disabled(pid):raise ValueError('Original account automatic registration is not disabled')
    catalog=http_json(30002,'/')['data'];before=http_json(80,'/?$limit=200')['data'];hashed=[r for r in before if r.get('name')=='hashedvin'];names=['colorservicemanagement','colortokenmanagement'];versions=['1.6.2','1.2.1']
    for name,version in zip(names,versions):
        rows=[r for r in catalog if r.get('name')==name]
        if len(rows)!=1:raise ValueError('Original account service metadata differs')
        row=rows[0]
        if row.get('port')!=30002 or row.get('uri')!='/'+name+'/'or row.get('versions')!=[version]:raise ValueError('Original account service endpoint differs')
        http_json(30002,row['uri']);current=http_json(80,'/?$limit=200')['data'];registered=[r for r in current if r.get('name')==name];uri='http://[::1]:30002'+row['uri']
        if registered:
            if len(registered)!=1 or registered[0].get('port')!=30002 or registered[0].get('uri')!=uri or registered[0].get('versions')!=row['versions']:raise ValueError('Existing account service source differs')
        else:http_json(80,'/'+name,dict(row,uri=uri))
    after=http_json(80,'/?$limit=200')['data']
    if [r for r in after if r.get('name')=='hashedvin']!=hashed:raise ValueError('Identity registry changed during account publication')
    for name in names:
        rows=[r for r in after if r.get('name')==name]
        if len(rows)!=1 or rows[0].get('port')!=30002 or rows[0].get('uri')!='http://[::1]:30002/'+name+'/':raise ValueError('Selected account registration is not available')
    return dict(result,services=names,automatic_registration=False,hashedvin_registry_unchanged=True)

def local_ssoa():
    precheck=Path('/lge/app_ro/ssoa/precheck_ssoa_dir.sh')
    if hashlib.sha256(precheck.read_bytes()).hexdigest()!='6fb36dc342902c6e231c76e5264fcb8371a225979eccc1b53245eec41864ab13':raise ValueError('Original SSOA directory initializer differs')
    prepared=subprocess.run(['/bin/sh',str(precheck)],capture_output=True,text=True)
    if prepared.returncode:raise RuntimeError('Original SSOA directory initialization failed: '+prepared.stderr)
    rows=[]
    for unit,name,user,digest,unit_digest,caps in [
        ('alias','alias-manager','sint_sec_alias_manager','59631c884ec39f1792220dc61d47de9204a502d6ca2a17e86e0a8a6ebd6f3f14','ab283dc1eb2cdefe8b6f0c67c0003b0aaae0452a78888cb4f2b342a7e0ef9e69',[]),
        ('manifest','manifest-manager','sint_sec_manifest_manager','3cbadeeb1bb45126165428ee491cd9ff7933e33e8b250e5a03ed2443674eae68','bc2bb433072d4d2b4d5c5b77dfce93ca3f53c01846df0b35ff48cc73b83e3c02',['cap_dac_read_search','cap_fowner']),
        ('sitm','sitm','sint_sec_sitm','66598455fad48f84f031c2a5eaf944fc0bb615ae084f671b42b580e27a8ce926','af0495b125d9b3c3684fdc163443e967a6728625f9215d8876a14bb494cb62be',[]),
    ]:
        executable='/lge/app_ro/ssoa/'+name;unit_path=Path('/lib/systemd/system/'+unit+'.service')
        if hashlib.sha256(Path(executable).read_bytes()).hexdigest()!=digest or hashlib.sha256(unit_path.read_bytes()).hexdigest()!=unit_digest:raise ValueError('Original SSOA executable or unit differs: '+unit)
        identity=pwd.getpwnam(user);groups=os.getgrouplist(user,identity.pw_gid);pid=None;process=None
        for proc in Path('/proc').glob('[0-9]*'):
            try:
                if os.readlink(str(proc/'exe'))==executable:
                    if pid is not None:raise ValueError('Ambiguous original SSOA owner: '+unit)
                    pid=int(proc.name)
            except OSError:pass
        if pid is None:
            env=dict(os.environ,LD_LIBRARY_PATH='/lge/app_ro/lib64:/usr/lib64:/usr/lib:/lib');env.pop('LD_PRELOAD',None)
            if caps:
                argv=['/usr/sbin/capsh','--groups='+','.join(map(str,groups)),'--gid='+str(identity.pw_gid),'--keep=1','--uid='+str(identity.pw_uid),'--caps='+','.join(caps)+'=eip','--addamb='+','.join(caps),'--shell=/bin/sh','--','-c','exec '+executable];options={}
            else:argv=[executable];options=dict(user=identity.pw_uid,group=identity.pw_gid,extra_groups=groups)
            logger=subprocess.Popen([sys.executable,'/tmp/navigation-log.py','/tmp/'+name+'-native.log'],stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True,close_fds=True)
            try:process=subprocess.Popen(argv,env=env,cwd='/',stdin=subprocess.DEVNULL,stdout=logger.stdin,stderr=subprocess.STDOUT,start_new_session=True,close_fds=True,**options)
            finally:logger.stdin.close()
            pid=process.pid
        for _ in range(30):
            if process is not None and process.poll()is not None:raise RuntimeError('Original SSOA process exited: '+unit+' '+str(process.returncode))
            if os.readlink('/proc/'+str(pid)+'/exe')==executable:break
            time.sleep(.05)
        else:raise RuntimeError('Original SSOA launch remains pending: '+unit+' '+str(pid))
        status={line.split(':',1)[0]:line.split(':',1)[1].strip()for line in Path('/proc',str(pid),'status').read_text().splitlines()if ':'in line}
        expected=12 if caps else 0
        if status['Uid'].split()!=[str(identity.pw_uid)]*4 or status['Gid'].split()!=[str(identity.pw_gid)]*4 or any(int(status[k],16)!=expected for k in ['CapInh','CapPrm','CapEff','CapAmb']):raise ValueError('Original SSOA process identity differs: '+unit)
        rows.append(dict(unit=unit,pid=pid,uid=identity.pw_uid,gid=identity.pw_gid,capabilities=caps))
    return rows


def observe_headunit(source=Path('/tmp/bench-headunit-input.json')):
    supplied=json.loads(Path(source).read_bytes());response=http_json(30002,'/hashedvin/hashedvin/')
    rows=response.get('data',[])
    if len(rows)!=1 or rows[0].get('fid')!=supplied['fid'] or rows[0].get('MD5HashedVin','').lower()!=hashlib.md5(supplied['vin'].encode('ascii')).hexdigest():raise ValueError('Original account headunit collection not yet matches original input')
    return dict(headunit_records=1,fid_bytes=len(rows[0]['fid']),fid_sha256=hashlib.sha256(rows[0]['fid'].encode('ascii')).hexdigest(),matches_original_capture=True)


def start(navigation_only=False):
    if navigation_only:
        import importlib.util
        spec=importlib.util.spec_from_file_location('account_offline_contract','/tmp/hashedvin-snapshot-service.py');offline=importlib.util.module_from_spec(spec);spec.loader.exec_module(offline);offline.offline()
    if hashlib.sha256(Path(EXECUTABLE).read_bytes()).hexdigest()!=IDENTITY:raise ValueError('Original account ELF differs')
    if hashlib.sha256(Path('/usr/sbin/capsh').read_bytes()).hexdigest()!=CAPSH_IDENTITY:raise ValueError('Original capability launcher differs')
    headunit=import_headunit()
    if headunit['imported']:
        print('ORIGINAL_HEADUNIT_INPUT_STAGED '+json.dumps(headunit),flush=True)
        print('ORIGINAL_LOCAL_SSOA '+json.dumps(local_ssoa()),flush=True)
    account=pwd.getpwnam('sint_sec_account');argv=unit_command(Path('/lib/systemd/system/account.service').read_text(),account.pw_uid,account.pw_gid,register=not navigation_only)
    pid=None;process=None
    for proc in Path('/proc').glob('[0-9]*'):
        try:
            if os.readlink(str(proc/'exe'))==EXECUTABLE:pid=int(proc.name);break
        except OSError:pass
    if pid is None:
        prepare()
        env=dict(os.environ,LD_LIBRARY_PATH='/lge/app_ro/account/lib:/lge/app_ro/lib64:/usr/lib64:/usr/lib:/lib');env.pop('LD_PRELOAD',None)
        logger=subprocess.Popen([sys.executable,'/tmp/navigation-log.py','/tmp/account-service.log'],stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True,close_fds=True)
        try:process=subprocess.Popen(argv,env=env,stdin=subprocess.DEVNULL,stdout=logger.stdin,stderr=subprocess.STDOUT,start_new_session=True,close_fds=True)
        finally:logger.stdin.close()
        pid=process.pid;Path('/tmp/account-service.pid').write_text(str(pid)+'\n');print('ORIGINAL_ACCOUNT_LAUNCH_PID='+str(pid),flush=True)
    last=''
    for _ in range(150):
        try:
            result=publish_navigation_services(pid)if navigation_only else observe(pid)
            if headunit['imported']:result.update(observe_headunit())
            print('ORIGINAL_ACCOUNT_PROVIDER_LISTENING '+json.dumps(result),flush=True);return result
        except (OSError,ValueError,KeyError)as error:last=str(error)
        if process is not None and process.poll()is not None:raise RuntimeError('Original account exited with status '+str(process.returncode)+': '+last)
        if not Path('/proc',str(pid)).exists():raise RuntimeError('Original account process exited: '+last)
        time.sleep(.2)
    raise RuntimeError('Original account provider observation deadline; process retained: '+str(pid)+' '+last)

if __name__=='__main__':
    if sys.argv[1:]not in([],['--navigation-services-only']):raise SystemExit('usage: account-service.py [--navigation-services-only]')
    start(navigation_only=bool(sys.argv[1:]))
