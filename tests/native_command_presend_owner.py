from pathlib import Path
import importlib.util,sys,asyncio,tempfile,json
from unittest.mock import patch
R=Path(__file__).resolve().parents[1]
if not(R/'tools').is_dir():R=Path.cwd()
sys.path[:0]=[str(R/'tools'),str(R/'src/emu')];source=Path(sys.argv[1])if len(sys.argv)>1 else R/'tools'
def module(name,file):
 s=importlib.util.spec_from_file_location(name,file);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
m=module('presend_jobs_under_test',source/'native_command_jobs.py');n=module('presend_native_under_test',source/'native_guest_command.py')
async def main():
 result={}
 with tempfile.TemporaryDirectory()as folder:
  s=Path(folder);owner_calls=[];runs=[]
  def absent_owner():raise ValueError('QNX owner is not reporting live execution')
  def forbidden_run(*args):raise AssertionError('Context preflight executed payload')
  gate=m.CommandJobs(absent_owner,forbidden_run,lambda _:False);typed=False
  try:await gate.execute('android','fixture-context-presend','c'*32)
  except m.CommandNotSent:typed=True
  except ValueError:pass
  result['context_owner_typed_without_job_or_send']=typed and not list(s.glob('native-command-job-*.json'))
  def owner():
   owner_calls.append(1)
   if len(owner_calls)==2:raise ValueError('QNX owner is not reporting live execution')
   return(s,17)
  def run(g,c):runs.append((g,c));return dict(session=str(s),qemu_pid=17,command=c,stdout='FIXTURE_ACTUAL_CALL\n',exit=0)
  jobs=m.CommandJobs(owner,run,lambda _:False);rid='a'*32;first=None
  try:await jobs.execute('android','fixture-owner-presend',rid)
  except Exception as e:first=e
  saved=json.loads((s/('native-command-job-'+rid+'.json')).read_text());result['owner_preflight_typed_not_sent']=isinstance(first,m.CommandNotSent)and saved['phase']=='not_sent'and len(runs)==0
  try:
   a=await jobs.execute('android','fixture-owner-presend',rid);b=await jobs.execute('android','fixture-owner-presend',rid);result['same_ID_resume_once_then_cached']=a==b and len(runs)==1
  except Exception:result['same_ID_resume_once_then_cached']=False
  result['actual_fixture_run_calls']=len(runs)
  calls=[]
  def unknown(g,c):calls.append(1);raise ValueError('QNX owner is not reporting live execution')
  jobs=m.CommandJobs(lambda:(s,17),unknown,lambda _:False);rid='b'*32
  try:await jobs.execute('android','fixture-unknown-during-run',rid)
  except ValueError:pass
  phase=json.loads((s/('native-command-job-'+rid+'.json')).read_text())['phase'];blocked=False
  try:await jobs.execute('android','fixture-unknown-during-run',rid)
  except RuntimeError:blocked=True
  result['unknown_after_run_keeps_receipt_no_replay']=phase=='needs_receipt'and blocked and len(calls)==1
  for case,which,error in [('controller_owner','session','QNX owner is not reporting live execution'),('constructor_focus','NativeInteractiveConsole','No recent live focus from the native QMP owner')]:
   with patch.object(n,'_bridge',None),patch.object(n,'_epoch',None),patch.object(n,'_claim')as claim,patch.object(n,'_release')as release,patch.object(n,'session',return_value=(s,{'qemu_pid':17},0)):
    with patch.object(n,which,side_effect=ValueError(error)):
     typed=False
     try:n._controller('android')
     except n.CommandNotSent:typed=True
     except ValueError:pass
     result[case+'_typed_presend']=typed and claim.call_count==(0 if case=='controller_owner'else 1)and release.call_count==(0 if case=='controller_owner'else 1)
  with patch.object(n,'_bridge',None),patch.object(n,'_epoch',None),patch.object(n,'_claim'),patch.object(n,'_release')as release,patch.object(n,'session',return_value=(s,{'qemu_pid':17},0)),patch.object(n,'NativeInteractiveConsole',side_effect=ValueError('Different native identity')):
   foreign=False
   try:n._controller('android')
   except ValueError:foreign=True
   result['foreign_constructor_error_not_reclassified']=foreign and release.call_count==1
 print(json.dumps(result));return 0 if all(v for k,v in result.items()if k!='actual_fixture_run_calls')else 87
raise SystemExit(asyncio.run(main()))
