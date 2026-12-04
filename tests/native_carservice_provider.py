from pathlib import Path
import importlib.util,json,subprocess,sys
from unittest.mock import patch,call

root=Path(sys.argv[1]).resolve()if len(sys.argv)>1 else Path(__file__).resolve().parents[1]
source=root/'src/hvf_bench/guest/carservice-service.py'
if not source.is_file():print('ORIGINAL_CARSERVICE_PROVIDER_ABSENT');raise SystemExit(2)
spec=importlib.util.spec_from_file_location('original_carservice_under_test',source);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
unit='[Service]\nUser=sint_sec_carif_carservice\nExecStart=/lge/app_ro/carif/carservice_app\nNice=-3\n'
settings=module.unit_settings(unit,963,100,[3004,3003]);assert settings==dict(argv=['/lge/app_ro/carif/carservice_app'],uid=963,gid=100,groups=[3003,3004],nice=-3,cwd='/')
for text,uid,gid,groups in [(unit,0,100,[3003,3004]),(unit,963,0,[3003,3004]),(unit,963,100,[]),(unit.replace('Nice=-3','Nice=0'),963,100,[3003,3004]),(unit+'AmbientCapabilities=CAP_SYS_ADMIN\n',963,100,[3003,3004]),(unit.replace('carservice_app','carifservice'),963,100,[3003,3004])]:
    try:module.unit_settings(text,uid,gid,groups)
    except ValueError:pass
    else:raise AssertionError('Changed original unit accepted')
with patch.object(module.os,'setpriority')as priority,patch.object(module.os,'setgroups')as groups,patch.object(module.os,'setgid')as gid,patch.object(module.os,'setuid')as uid:
    module.apply_identity(settings);priority.assert_called_once_with(module.os.PRIO_PROCESS,0,-3);groups.assert_called_once_with([3003,3004]);gid.assert_called_once_with(100);uid.assert_called_once_with(963)
registry=dict(data=[dict(name='vehicleinformation',port=49207,uri='http://[::1]:49207/vehicleinformation/',versions=['1.6.3'])]);directory=dict(data=[dict(name='vehicleData')]);native=dict(data=[dict(name='vehicleinformation',port=49207,uri='/vehicleinformation/',versions=['1.6.3'])]);result=module.validate_metadata(registry,native,directory);assert result['root_services']==1 and not result['business_leaf_read']
for r,n,d in [(dict(data=[]),native,directory),(dict(data=registry['data']*2),native,directory),(registry,native,dict(data=[])),(registry,dict(data=[dict(native['data'][0],port=39027)]),directory)]:
    try:module.validate_metadata(r,n,d)
    except ValueError:pass
    else:raise AssertionError('Foreign or missing original metadata accepted')
text=source.read_text();assert '/vehicleinformation/vehicleData/'not in text and 'rsi-server.port'not in text and 'terminate('not in text and 'kill('not in text
setup=(root/'src/hvf_bench/guest/native-rsi-setup.sh').read_text();archive=(root/'src/hvf_bench/src/hmi_bench/archive.py').read_text();assert '"carservice-service.py": "carservice-service.py"'in archive
assert setup.index('cp /navigation-log.py')<setup.index('/usr/bin/python3 /tmp/carservice-service.py')<setup.index('/usr/bin/python3 /tmp/account-service.py')
assert setup.index('cp /hashedvin-snapshot-service.py')<setup.index('/usr/bin/python3 /tmp/carservice-service.py')
assert '/tmp/carservice-launch.log 2>&1 || exit'in setup
z=subprocess.run(['/bin/sh','-n',str(root/'src/hvf_bench/guest/native-rsi-setup.sh')],capture_output=True,text=True);assert z.returncode==0,z.stderr
compile(text,str(source),'exec')
print('ORIGINAL_CARSERVICE_PROVIDER_PASS pinned original ELF/library; stock UID963/GID100/groups3003,3004/nice-3/no capabilities; metadata-only owned49207; archived and awaited before account; no VIN/FID/auth input or business leaf read')
