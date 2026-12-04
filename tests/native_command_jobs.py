from pathlib import Path
import asyncio,importlib.util,json,sys,tempfile,threading
root=Path(sys.argv[1]).resolve()if len(sys.argv)>1 else Path(__file__).resolve().parents[1]
try:
 spec=importlib.util.spec_from_file_location('command_jobs_stage',root/'tools/native_command_jobs.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 async def check():
  with tempfile.TemporaryDirectory()as folder:
   s=Path(folder);entered=threading.Event();release=threading.Event();calls=[];owner=lambda:(s,17)
   def run(guest,command):
    calls.append((guest,command));entered.set();release.wait(3);return dict(session=str(s),qemu_pid=17,command=command,stdout='ORIGINAL_FIXTURE_RECEIPT\n',exit=0)
   jobs=m.CommandJobs(owner,run,lambda j:False);identity='1'*32
   a=asyncio.create_task(jobs.execute('android','fixture-command',identity))
   while not entered.is_set():await asyncio.sleep(.001)
   b=asyncio.create_task(jobs.execute('android','fixture-command',identity));await asyncio.sleep(.01);a.cancel()
   try:await a
   except asyncio.CancelledError:pass
   assert len(calls)==1;release.set();result=await b;assert len(calls)==1 and await jobs.execute('android','fixture-command',identity)==result
   revived=m.CommandJobs(owner,lambda *_:(_ for _ in()).throw(AssertionError('Completed job resent')),lambda j:False);assert await revived.execute('android','fixture-command',identity)==result
   for guest,command,key in [('android','changed-command',identity),('android','fixture-command','invalid')]:
    try:await jobs.execute(guest,command,key)
    except ValueError:pass
    else:raise AssertionError('Job identity collision accepted')
   pending='2'*32;path=s/('native-command-job-'+pending+'.json');path.write_text(json.dumps(dict(request_id=pending,guest='android',command='fixture-pending',session=str(s),qemu_pid=17,phase='running')))
   try:await revived.execute('android','fixture-pending',pending)
   except RuntimeError:pass
   else:raise AssertionError('Lost receipt resent without evidence')
   ticket=s/'native-console-source-android.json';saved=json.loads(path.read_bytes());ticket.write_text(json.dumps(saved));assert m.native_can_resume(saved)
   ticket.write_text(json.dumps(dict(saved,command='other')));assert not m.native_can_resume(saved)
   attempts=[];sent=[]
   def guarded(guest,command):
    attempts.append(1)
    if len(attempts)==1:raise m.CommandNotSent('Fixture prompt not yet observed; no command sent')
    sent.append(1);return dict(session=str(s),qemu_pid=17,command=command,stdout='REAL_FIXTURE_AFTER_PROMPT\n',exit=0)
   gate=m.CommandJobs(owner,guarded,lambda j:False);identity='3'*32
   try:await gate.execute('android','prompt-fixture',identity)
   except m.CommandNotSent:pass
   else:raise AssertionError('Unobserved prompt accepted')
   assert json.loads((s/('native-command-job-'+identity+'.json')).read_bytes())['phase']=='not_sent'
   assert (await gate.execute('android','prompt-fixture',identity))['exit']==0 and len(sent)==1
   import importlib.util
   from unittest.mock import patch
   repo=Path(__file__).resolve().parents[1];sys.path[:0]=[str(repo/'tools'),str(repo/'src/emu')]
   spec=importlib.util.spec_from_file_location('epoch_preflight_under_test',root/'tools/native_guest_command.py');native=importlib.util.module_from_spec(spec);spec.loader.exec_module(native)
   with patch.object(native,'_epoch',('/old-native',16)),patch.object(native,'_bridge',object()),patch.object(native,'session',return_value=(s,{'qemu_pid':17},0)):
    try:native._controller('android')
    except native.CommandNotSent:pass
    else:raise AssertionError('Stale epoch rejected after send or without typed not-sent proof')
   print('NATIVE_COMMAND_JOBS_PASS concurrent_same_ID_send_once=1 observer_cancel_does_not_cancel_execution=1 completed_result_survives_service_reload=1 collision_rejected=1 no_unproven_resend=1')
 asyncio.run(check());raise SystemExit(0)
except Exception as e:print(json.dumps(dict(exit=2,error=repr(e))));raise SystemExit(2)
