from pathlib import Path
import hashlib,io,json,os,subprocess,tempfile,zipfile

ROOT=Path(__file__).resolve().parents[2]
PROFILE='original-late-result-v2'
SOURCE=Path(__file__).with_name('hmi-android-launch')/'StatusChangedTimeoutableResponseImpl.java'
ORIGINAL=ROOT/'src/hvf_bench/local/compile/hmi.jar'
ASSET=ROOT/'var/inputs/derived/hmi/android-launch-recovery.jar'
PREFIX='de/vw/mib/asl/internal/androidcontrol/service/impl/'
CLASS=PREFIX+'StatusChangedTimeoutableResponseImpl'
ORIGINAL_SHA='41b158f69c5fa46c2d2cabb8a579f4c78071211adbcc259151969e6b32b184ca'
PARENT_SHA='43f3809d9b91ecae3da11dca07918db56188a7499fadbce396cef74669a8dce1'
SOURCE_SHA='148c355c1e615670768ee5243571a887ee2b287e3114f59aa22b8ca9984aba65'
JAR_SHA='e9ed57717a14c51f40561c1fe52bda0a6555fb1912385b48d8847c63e17f4f0e'
NODE='oem-bench-android-launch-recovery'
GUEST='/run/oem-bench-android-launch-recovery.jar'

def selected(environ=None):
    env=os.environ if environ is None else environ
    value=env.get('MEB_NATIVE_ANDROID_LAUNCH','')
    if not value:return False
    if value!=PROFILE or env.get('OEM_8704_OFFLINE_DEVELOPMENT')!='android-private-unencrypted-v1' or env.get('OEM_8704_GL_FORWARD_BOOT')!='original-hmi-egl-v1':raise ValueError('Android launch recovery profile differs')
    return True

def original():
    with zipfile.ZipFile(ORIGINAL)as jar:
        if hashlib.sha256(jar.read(CLASS+'.class')).hexdigest()!=ORIGINAL_SHA or hashlib.sha256(jar.read(PREFIX+'StatusChangedResponseImpl.class')).hexdigest()!=PARENT_SHA:raise ValueError('Original Android launch response ABI differs')

def validate(raw):
    with zipfile.ZipFile(io.BytesIO(raw))as jar:
        if set(jar.namelist())!={CLASS+'.class',CLASS+'$TimerAppEntryTransactionTimed.class'}:raise ValueError('Android launch recovery classes differ')
        for name in jar.namelist():
            data=jar.read(name)
            if data[:4]!=b'\xca\xfe\xba\xbe' or int.from_bytes(data[6:8],'big')!=52:raise ValueError('Android launch recovery is not Java 8')
    return raw

def assets():
    original()
    if hashlib.sha256(SOURCE.read_bytes()).hexdigest()!=SOURCE_SHA:raise ValueError('Android launch recovery source differs')
    raw=validate(ASSET.read_bytes())
    if hashlib.sha256(raw).hexdigest()!=JAR_SHA:raise ValueError('Android launch recovery artifact differs')
    return raw

def build(jdk=None):
    original()
    if hashlib.sha256(SOURCE.read_bytes()).hexdigest()!=SOURCE_SHA:raise ValueError('Android launch recovery source differs')
    jdk=Path(jdk or os.environ.get('JAVA_HOME') or ROOT/'.local/deps/openjdk-17.0.21.1')
    with tempfile.TemporaryDirectory(prefix='meb-android-launch-build-')as directory:
        classes=Path(directory)/'classes';classes.mkdir()
        command=[str(jdk/'bin/javac'),'--release','8','-proc:none','-encoding','UTF-8','-cp',str(ORIGINAL),'-d',str(classes),str(SOURCE)]
        result=subprocess.run(command,capture_output=True,text=True)
        record=dict(command=command,stdout=result.stdout,stderr=result.stderr,exit=result.returncode,source_sha256=SOURCE_SHA,original_class_sha256=ORIGINAL_SHA)
        if result.returncode:raise RuntimeError(json.dumps(record))
        output=io.BytesIO()
        with zipfile.ZipFile(output,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=9)as jar:
            for path in sorted(classes.rglob('*.class')):
                info=zipfile.ZipInfo(path.relative_to(classes).as_posix(),(1980,1,1,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;info.external_attr=0o100644<<16
                jar.writestr(info,path.read_bytes())
        raw=validate(output.getvalue());ASSET.parent.mkdir(parents=True,exist_ok=True)
        if ASSET.exists() and ASSET.read_bytes()!=raw:raise FileExistsError('Existing Android launch recovery artifact differs')
        if not ASSET.exists():
            with ASSET.open('xb')as stream:stream.write(raw)
        if ASSET.read_bytes()!=raw:raise OSError('Android launch recovery artifact readback differs')
        record.update(path=str(ASSET),bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
        return record

def stage(nodes):
    if not selected():return ''
    raw=assets()
    if NODE in nodes['/chosen']:raise ValueError('Nested Android launch recovery')
    nodes['/chosen'][NODE]=raw
    return ('p='+GUEST+';[ ! -e "$p" ]||exit 78;/bin/cat /sys/firmware/devicetree/base/chosen/'+NODE+' >"$p"||exit 78;'+"printf '%s  %s\\n' "+JAR_SHA+' "$p"|/usr/bin/sha256sum -c -||exit 78;')

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser();parser.add_argument('--build',action='store_true');parser.add_argument('--jdk',type=Path);args=parser.parse_args()
    if args.build:print(json.dumps(build(args.jdk),ensure_ascii=False))
    else:print(json.dumps(dict(path=str(ASSET),bytes=len(assets()),sha256=JAR_SHA)))
