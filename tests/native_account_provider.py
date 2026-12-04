from pathlib import Path
import hashlib,importlib.util,json,os,subprocess,sys,tempfile
from unittest.mock import patch

root=Path(sys.argv[1]).resolve()if len(sys.argv)>1 else Path(__file__).resolve().parents[1]
source=root/'src/hvf_bench/guest/account-service.py'
if not source.is_file():print('ORIGINAL_ACCOUNT_PROVIDER absent from boot');raise SystemExit(2)
spec=importlib.util.spec_from_file_location('account_service_under_test',source);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
unit='''[Service]
User=sint_sec_account
Group=users
AmbientCapabilities=CAP_SYS_NICE
ExecStart=/lge/app_ro/account/account --log-level=0
'''
argv=module.unit_command(unit,2005,100)
assert argv==['/usr/sbin/capsh','--groups=','--gid=100','--keep=1','--uid=2005','--caps=cap_sys_nice=eip','--addamb=cap_sys_nice','--shell=/bin/sh','--','-c','exec /lge/app_ro/account/account --log-level=0']
for text,uid,gid in [(unit,0,100),(unit,2005,0),(unit.replace('CAP_SYS_NICE','CAP_SYS_ADMIN'),2005,100),(unit.replace('--log-level=0','--log-level=1'),2005,100),(unit.replace('Group=users','Group=root'),2005,100)]:
    try:module.unit_command(text,uid,gid)
    except ValueError:pass
    else:raise AssertionError('Changed original unit accepted')
assert module.unit_command(unit,2005,100,register=False)[-1]=='exec /lge/app_ro/account/account --log-level=0 -rsi-server.register=false'
assert module.IDENTITY=='1f97d386e2115bef9a2d24bbec974b9b57d48e85d761411780845a832fb73e80'
with tempfile.TemporaryDirectory(prefix='meb-account-provider-test-')as directory:
    parent=Path(directory);account=parent/'account'
    with patch.object(module.os,'chown')as chown:module.prepare(account)
    assert chown.call_count==3
    assert all(call.args[1:]==(2005,100)for call in chown.call_args_list)
    assert {p.name for p in account.iterdir()}=={'cfg','image'}
    assert list((account/'cfg').iterdir())==[]
    payload=account/'cfg'/'vin';payload.write_bytes(b'EXISTING_IDENTITY_INPUT');before=hashlib.sha256(payload.read_bytes()).digest()
    with patch.object(module.os,'chown'):module.prepare(account)
    assert hashlib.sha256(payload.read_bytes()).digest()==before
    assert not(account/'cfg'/'official_vin').exists()
    linked=parent/'linked';linked.symlink_to(account,target_is_directory=True)
    with patch.object(module.os,'chown'):
        try:module.prepare(linked)
        except ValueError:pass
        else:raise AssertionError('Persistence symlink accepted')
archive=(root/'src/hvf_bench/src/hmi_bench/archive.py').read_text();setup=(root/'src/hvf_bench/guest/native-rsi-setup.sh').read_text();init=(root/'src/hvf_bench/guest/hmi-init.sh').read_text()
assert '"account-service.py": "account-service.py"'in archive
assert '/usr/bin/python3 /tmp/account-service.py'in setup
assert setup.index('cp /navigation-log.py')<setup.index('/usr/bin/python3 /tmp/account-service.py')
assert '--navigation-services-only'in setup and 'ORIGINAL_EMPTY_ACCOUNT_PROVIDER_DEFERRED_FOR_CAPTURED_HASH'not in setup
assert setup.index('cp /hashedvin-snapshot-service.py')<setup.index('/usr/bin/python3 /tmp/account-service.py')
assert init.index('sh /native-rsi-setup')<init.index('sh /navigation-setup')
result=subprocess.run(['/bin/sh','-n',str(root/'src/hvf_bench/guest/native-rsi-setup.sh')],capture_output=True,text=True);assert result.returncode==0,result.stderr
print('ORIGINAL_ACCOUNT_PROVIDER pinned ELF, stock UID/GID/capability, owned empty persistence and unchanged identity input; startup archived before navigation; provider and identity readiness separate')
