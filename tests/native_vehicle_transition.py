import ast,json,sys
from pathlib import Path
s=ast.parse((Path(sys.argv[1])/'tools/hvf_dashboard.py' if len(sys.argv)>1 else Path(__file__).resolve().parents[1]/'tools/hvf_dashboard.py').read_bytes());nodes=[n for n in s.body if isinstance(n,ast.FunctionDef)and n.name=='vehicle_state'];ns={};exec('import json,re,time',ns);exec(compile(ast.Module(body=nodes,type_ignores=[]),'vehicle_state','exec'),ns)
rows=[dict(name=n,switchValue='IDLE',uri='/vehicledynamics/vehicleStates/00000000-0000-0000-0000-00000000000'+str(i))for i,n in enumerate(('keyContact','ignition','comfortReadyState'))]
power=[dict(powerstates='on',uri='/vehicledynamics/powermanagement/00000000-0000-0000-0000-000000000009')]
def call():
 r=ns['vehicle_state'](dict(exit=0,stdout='MEB_VEHICLE_STATES\n'+json.dumps(dict(data=rows))+'\nMEB_VEHICLE_POWER\n'+json.dumps(dict(data=power)),session='/same-fixture',qemu_pid=17));return {k:r[k]for k in ('ready','started')}
results={'idle_on':call()}
for row in rows:row['switchValue']='ON'
results['on']=call()
rows[0]['switchValue']='OFF';results['partial']=call()
for row in rows:row['switchValue']='OFF'
power[0]['powerstates']='standby';results['off']=call()
rows[0]['switchValue']='UNKNOWN';results['unknown']=call()
print(json.dumps(results,sort_keys=True))
assert results==dict(idle_on=dict(ready=True,started=None),on=dict(ready=True,started=True),partial=dict(ready=True,started=None),off=dict(ready=True,started=False),unknown=dict(ready=False,started=None))
