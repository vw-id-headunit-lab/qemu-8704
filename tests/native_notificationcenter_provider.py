from pathlib import Path
import importlib.util,sys,subprocess
from unittest.mock import patch
root=Path(sys.argv[1]).resolve()if len(sys.argv)>1 else Path(__file__).resolve().parents[1]
source=root/'src/hvf_bench/guest/notificationcenter-service.py'
if not source.is_file():print('ORIGINAL_NOTIFICATIONCENTER_PROVIDER absent from boot');raise SystemExit(2)
spec=importlib.util.spec_from_file_location('original_nc_under_test',source);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
unit='[Service]\nUser=sint_sec_display_nc\nType=notify\nAmbientCapabilities=CAP_DAC_READ_SEARCH CAP_SYS_PTRACE\nExecStart=/lge/app_ro/hmi/MEBNotificationCenterApp\nNice=15\n'
argv=module.unit_command(unit,907,100)
assert argv==['/usr/sbin/capsh','--gid=100','--keep=1','--uid=907','--caps=cap_dac_read_search,cap_sys_ptrace=eip','--addamb=cap_dac_read_search,cap_sys_ptrace','--shell=/bin/sh','--','-c','exec /lge/app_ro/hmi/MEBNotificationCenterApp']
for text,uid,gid in [(unit,0,100),(unit,907,0),(unit.replace('CAP_SYS_PTRACE','CAP_SYS_ADMIN'),907,100),(unit.replace('Nice=15','Nice=0'),907,100),(unit.replace('Type=notify','Type=simple'),907,100),(unit.replace('MEBNotificationCenterApp','OTHER'),907,100)]:
    try:module.unit_command(text,uid,gid)
    except ValueError:pass
    else:raise AssertionError('Changed original notificationcenter policy accepted')
with patch.object(module.os,'setgroups')as groups,patch.object(module.os,'setpriority')as priority:
    module.child_identity([100,3003,3004]);groups.assert_called_once_with([100,3003,3004]);priority.assert_called_once_with(module.os.PRIO_PROCESS,0,15)
assert module.IDENTITY=='35ba18910b3c15d6d9379ac4822f8f259f3a685c5bf5e465ad6312ad8f94a411'
assert module.UNIT_IDENTITY=='52921ed288f841159cf49cf59132f14382b42347d0b4b9d795e1bba84c1890c8'
archive=(root/'src/hvf_bench/src/hmi_bench/archive.py').read_text();setup=(root/'src/hvf_bench/guest/native-rsi-setup.sh').read_text();init=(root/'src/hvf_bench/guest/hmi-init.sh').read_text()
assert '"notificationcenter-service.py": "notificationcenter-service.py"'in archive
assert '/usr/bin/python3 /tmp/notificationcenter-service.py </dev/null'in setup
assert setup.index('cp /navigation-log.py')<setup.index('/usr/bin/python3 /tmp/notificationcenter-service.py')
assert init.index('sh /native-rsi-setup')<init.index('sh /navigation-setup')
assert 'if ! $BB sh /native-rsi-setup; then'in init and 'ORIGINAL_NATIVE_RSI_SETUP_FAILED'in init
assert 'notifyFirstFrameComplete'not in source.read_text()and 'official_vin'not in source.read_text()
for p in [source,root/'src/hvf_bench/src/hmi_bench/archive.py']:compile(p.read_text(),str(p),'exec')
for n in ['native-rsi-setup.sh','hmi-init.sh']:
    p=subprocess.run(['/bin/sh','-n',str(root/'src/hvf_bench/guest'/n)],capture_output=True,text=True);assert p.returncode==0,p.stderr
print('ORIGINAL_NOTIFICATIONCENTER_PROVIDER pinned original ELF/unit, UID907/GID100/two original capabilities, numeric supplementary groups, Nice15; registry-owned real listener gates navigation startup')
