from pathlib import Path
import json,sys,os,subprocess,hashlib
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root/'src/emu'))
ns={'__file__':str(root/'src/emu/offline_bench_hmi_darwin.py')};exec(compile((root/'src/emu/offline_bench_hmi_darwin.py').read_bytes(),ns['__file__'],'exec'),ns)
os.environ.update(OEM_8704_OFFLINE_DEVELOPMENT='android-private-unencrypted-v1',OEM_8704_OFFLINE_BENCH='virtual-bench-v1',OEM_8704_OFFLINE_BENCH_POWER='factory-rsi-power-v1')
nodes={'/chosen':{}};stage=ns['power_stage'](nodes);chosen=nodes['/chosen'];script=chosen['oem-bench-power'].decode();records={k.removeprefix('oem-bench-hvac-'):json.loads(v)for k,v in chosen.items()if k.startswith('oem-bench-hvac-')}
original=json.loads((root/'src/hvf_bench/local/car-hvac-capture.json').read_bytes())['objects']
syntax=subprocess.run(['sh','-n'],input=script,text=True,capture_output=True)
result=dict(resources=len(records),objects=sum(map(len,records.values())),graph_matches_capture=records==original,registered='hvac:car' in script,shell_exit=syntax.returncode,write_files=sum('/hvac/'+k+'.json' in script for k in records),protection_unchanged='test ! -e /run/oem-bench-power/vehicledynamics/componentProtections.json' in script)
print(json.dumps(result,sort_keys=True));print(syntax.stderr,end='',file=sys.stderr)
assert result==dict(resources=20,objects=52,graph_matches_capture=True,registered=True,shell_exit=0,write_files=20,protection_unchanged=True)
