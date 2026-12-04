from pathlib import Path
import ast,hashlib,importlib.util,json,subprocess,sys,tempfile
from unittest.mock import patch
root=Path(sys.argv[1]).resolve()if len(sys.argv)>1 else Path(__file__).resolve().parents[1]
host=root/'src/hvf_bench/src/hmi_bench/hashedvin_snapshot.py';guest=root/'src/hvf_bench/guest/hashedvin-snapshot-service.py'
if not host.is_file()or not guest.is_file():print('ORIGINAL_HASHEDVIN_SNAPSHOT absent from carrier');raise SystemExit(2)
def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module
assert not {'fcntl','ctypes'}&{alias.name for node in ast.walk(ast.parse(guest.read_text()))if isinstance(node,ast.Import)for alias in node.names}
h=load('hashedvin_capture_under_test',host);g=load('hashedvin_native_under_test',guest)
with tempfile.TemporaryDirectory(prefix='meb-hashedvin-check-')as tmp:
    base=Path(tmp);source=base/'rsi/baseline/capture.json';source.parent.mkdir(parents=True);identity='9ab6635f-5234-4fde-91c9-c731f0b92ac8'
    row=dict(MD5HashedVin=hashlib.md5(b'unit-test-capture-only').hexdigest(),id=identity,name='',uri='/hashedvin/hashedvin/'+identity,vin='OMIT_THIS_TEST_FIELD',fid='OMIT_THIS_TEST_FIELD')
    raw=json.dumps(dict(status='ok',data=[row])).encode();source.write_bytes(raw);manifest=base/'manifest.jsonl';entry=dict(path='rsi/baseline/capture.json',bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest());manifest.write_text(json.dumps(entry)+'\n')
    payload=h.snapshot(source);data=json.loads(payload);assert set(data[0])=={'MD5HashedVin','id','name','uri'}and b'OMIT_THIS_TEST_FIELD'not in payload;assert g.rows(payload)==data
    for field,value in [('vin','NO_RAW_IDENTITY'),('token','NO_TOKEN')]:
        bad=[dict(data[0],**{field:value})]
        try:g.rows(json.dumps(bad))
        except ValueError:pass
        else:raise AssertionError('Unexpected field accepted')
    for field,value in [('MD5HashedVin','invalid'),('name','unexpected identity label'),('uri','https://example.invalid/'),('id','not-a-uuid')]:
        bad=[dict(data[0],**{field:value})]
        try:g.rows(json.dumps(bad))
        except ValueError:pass
        else:raise AssertionError('Malformed snapshot accepted')
    source.write_bytes(raw+b' ')
    try:h.snapshot(source)
    except ValueError:pass
    else:raise AssertionError('Changed source accepted')
    source.write_bytes(raw);manifest.write_text(json.dumps(entry)+'\n'+json.dumps(entry)+'\n')
    try:h.snapshot(source)
    except ValueError:pass
    else:raise AssertionError('Ambiguous source accepted')
    manifest.write_text(json.dumps(entry)+'\n');link=source.parent/'linked.json';link.symlink_to(source)
    try:h.snapshot(link)
    except ValueError:pass
    else:raise AssertionError('Source symlink accepted')
    argv=g.command(Path('/tmp/a quoted directory'),45678);assert argv[:5]==['/usr/bin/unshare','--mount','--propagation','private','/bin/sh']and 'remount,bind,ro'in argv[-1]and '-rsi-server.port=45678'in argv[-1]
    lock=base/'exclusive.lock'
    with g.setup_lock(lock):
        assert lock.exists()
        try:
            with g.setup_lock(lock):raise AssertionError('Duplicate setup lock acquired')
        except RuntimeError:pass
    assert not lock.exists()
    for port in [0,65536,'44891']:
        try:g.command(base,port)
        except ValueError:pass
        else:raise AssertionError('Invalid port accepted')
    snapshot=base/'snapshot.json';snapshot.write_bytes(payload);native=base/'original-native';native.write_bytes(b'native-marker');owner=base/'owner';(owner/'hashedvin').mkdir(parents=True);(owner/'hashedvin/hashedvin.json').write_bytes(payload);(owner/'owner.json').write_text('{}')
    with patch.object(g,'offline'),patch.object(g,'EXECUTABLE',str(native)),patch.object(g,'IDENTITY',hashlib.sha256(native.read_bytes()).hexdigest()),patch.object(g,'observe',return_value=dict(pid=123,port=45678)),patch.object(g.subprocess,'Popen',side_effect=AssertionError('Existing owner must not be relaunched')):
        result=g.start(snapshot,owner);assert result['reused']is True and result['pid']==123
sys.path.insert(0,str(root/'src/hvf_bench/src'))
from hmi_bench.config import Config
from hmi_bench import archive
cfg=json.loads((root/'config/hvf-8704.json').read_text());assert 'navigation_hashedvin_export'in cfg and 'vehicle_identity'not in cfg and 'navigation_uplink'not in cfg
assert 'navigation_hashedvin_export'in Config(root/'config/hvf-8704.json',dict(navigation_hashedvin_export=Path('capture'))).required('hmi')
try:archive.build_initramfs(Config(Path('test.json'),dict(navigation_hashedvin_export=Path('capture'),vehicle_identity=Path('private'))),'hmi',60)
except ValueError as error:assert 'one vehicle identity input'in str(error)
else:raise AssertionError('Two identity input routes accepted')
try:archive.build_initramfs(Config(Path('test.json'),dict(navigation_hashedvin_export=Path('capture'),navigation_uplink=Path('uplink'))),'hmi',60)
except ValueError as error:assert 'offline-only'in str(error)
else:raise AssertionError('Captured identity and uplink accepted together')
with tempfile.TemporaryDirectory(prefix='meb-hashedvin-policy-')as tmp:
    base=Path(tmp);(base/'config').mkdir();(base/'config/navigation-uplink.json').write_text('{"enabled":true}')
    with patch.object(archive,'PROJECT',base/'src/hvf_bench'):
        try:archive.build_initramfs(Config(Path('test.json'),dict(navigation_hashedvin_export=Path('capture'))),'hmi',60)
        except ValueError as error:assert 'explicit offline policy'in str(error)
        else:raise AssertionError('Enabled external policy accepted')
a=(root/'src/hvf_bench/src/hmi_bench/archive.py').read_text();setup=(root/'src/hvf_bench/guest/navigation-setup.sh').read_text()
for member in ['bench-hashedvin-snapshot.json','hashedvin-snapshot-service.py','bench-hashedvin-offline']:assert member in a and member in setup
assert setup.index('$B sh /navigation-run')<setup.index('/usr/bin/python3 /tmp/hashedvin-snapshot-service.py')
rsi=(root/'src/hvf_bench/guest/native-rsi-setup.sh').read_text();assert 'if [ -f /bench-hashedvin-snapshot.json ]; then'in rsi and 'account_options=--navigation-services-only'in rsi
assert rsi.index('account_options=--navigation-services-only')<rsi.index('/usr/bin/python3 /tmp/account-service.py')
assert 'ORIGINAL_EMPTY_ACCOUNT_PROVIDER_DEFERRED_FOR_CAPTURED_HASH'not in rsi
assert rsi.index('cp /bench-hashedvin-offline')<rsi.index('/usr/bin/python3 /tmp/account-service.py')
p=subprocess.run(['/bin/sh','-n',str(root/'src/hvf_bench/guest/native-rsi-setup.sh')],capture_output=True,text=True);assert p.returncode==0,p.stderr
assert '0o100600'in a and 'target.chmod(0o600)'in a and 'chmod 0600'in setup
assert 'process.kill('not in guest.read_text()and 'process.terminate('not in guest.read_text()
for p in [host,guest,root/'src/hvf_bench/src/hmi_bench/archive.py',root/'src/hvf_bench/src/hmi_bench/config.py']:compile(p.read_text(),str(p),'exec')
p=subprocess.run(['/bin/sh','-n',str(root/'src/hvf_bench/guest/navigation-setup.sh')],capture_output=True,text=True);assert p.returncode==0,p.stderr
print('ORIGINAL_HASHEDVIN_SNAPSHOT manifest-bound four-field capture; raw-VIN excluded; offline-only image; original native private namespace; single identity provider; navigation-listener ordering; existing owner reused')
