from pathlib import Path
import ast,asyncio,sys,json,time,types
root=Path(sys.argv[1]).resolve()if len(sys.argv)>1 else Path(__file__).resolve().parents[1]
try:
 tree=ast.parse((root/'tools/hvf_dashboard.py').read_text());worker=next(n for n in tree.body if isinstance(n,ast.AsyncFunctionDef)and n.name=='worker');status=next(n for n in worker.body if isinstance(n,ast.AsyncFunctionDef)and n.name=='status')
 status.body=[ast.Global(names=n.names)if isinstance(n,ast.Nonlocal)else n for n in status.body];module=ast.fix_missing_locations(ast.Module(body=[status],type_ignores=[]))
 async def check():
  gate=asyncio.Event()
  async def native_services():await gate.wait();return time.monotonic(),{}
  native='/original-native-fixture';pid=17
  def session(guest):return Path(native),dict(qemu_pid=pid),0
  env=dict(asyncio=asyncio,time=time,render_session=lambda _: (Path('/center-fixture'),dict(qemu_pid=18),0),locks={'linux':None,'android':None},session=session,qnx_status=lambda:dict(live=True),web=types.SimpleNamespace(json_response=lambda x:x),native_services=native_services,native_probe_epoch=(native,pid),native_probe_started=time.monotonic()-21)
  def result(epoch):
   f=asyncio.get_running_loop().create_future();f.set_result((time.monotonic()-20,dict(session=epoch[0],qemu_pid=epoch[1],framework_boot_completed=True,stdout='Service activity: found\nService window: found\nService package: found\n')));return f
  env['center_live']=types.SimpleNamespace(proof=dict(session=native,qemu_pid=pid,guest_pid=19,frame_source='original-fixture'),proof_at=time.monotonic());env['qnx_owner']=lambda:(Path(native),pid)
  def redundant_pixels(**kwargs):raise AssertionError('status sampled redundant pixels')
  env['native_hmi_sample']=redundant_pixels
  env['native_probe']=result((native,pid));exec(compile(module,'dashboard_status_under_test','exec'),env)
  initial=env['native_probe'];first=await env['status'](None);assert first['center']['live']is True,first
  assert first['android']['framework_services_ready']is True and first['android']['framework_observation_age_seconds']>=20,first
  second=await env['status'](None);assert env['native_probe']is initial and second['android']['framework_services_ready']is True and 'framework_pending'not in second,second
  env['native_probe']=asyncio.get_running_loop().create_future();env['native_probe'].set_result((time.monotonic()-20,dict(session=native,qemu_pid=pid,framework_boot_completed=False,stdout='')));first=await env['status'](None);assert first['android']['framework_pending']is True and first['android']['framework_services_ready']is False,first
  refresh=env['native_probe'];assert not refresh.done();refresh.cancel()
  env['native_probe']=result(('/old-native-fixture',16));env['native_probe_epoch']=('/old-native-fixture',16)
  stale=await env['status'](None);assert stale['android']['framework_services_ready']is False and stale['android']['framework_boot_completed']is None,stale;env['native_probe'].cancel()
  env['native_probe']=result(('/wrong-owner-fixture',16));env['native_probe_epoch']=(native,pid)
  wrong=await env['status'](None);assert wrong['android']['framework_services_ready']is False and 'owner changed'in wrong['android']['framework_error'],wrong;env['native_probe'].cancel()
 asyncio.run(check());print('DASHBOARD_SERVICES_OBSERVATION_PASS ready_epoch_no_repeat_probe=1 booting_epoch_refresh=1 observation_age_exposed=1 no_old_epoch_ready=1 no_wrong_owner_ready=1');raise SystemExit(0)
except Exception as e:print(json.dumps(dict(exit=2,error=repr(e))));raise SystemExit(2)
