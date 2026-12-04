from pathlib import Path
import importlib.util,json,sys,tempfile,hashlib
from unittest.mock import patch
repo=Path(__file__).resolve().parents[1];root=Path(sys.argv[1]).resolve()if len(sys.argv)>1 else repo
try:
 sys.path[:0]=[str(repo/'tools'),str(repo/'src/emu')]
 spec=importlib.util.spec_from_file_location('receipt_owner_under_test',root/'tools/native_guest_command.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 with tempfile.TemporaryDirectory(prefix='native-receipt-owner-')as folder:
  s=Path(folder);capture=s/'exynos-uart.bin';begin='MEBB_'+'1'*16;end='MEBE_'+'1'*16
  raw=(begin+'\n2000\n5.4.131-android11-fixture\n\n'+end+':0\n').encode();capture.write_bytes(raw)
  ticket=dict(guest='android',session=str(s),qemu_pid=17,command='id -u; uname -r',prefix='',capture=str(capture),start=0,begin=begin,end=end,framing=2)
  result=m._receipt(ticket);assert result['stdout']=='2000\n5.4.131-android11-fixture\n'
  archive=s/'native-console-commands.jsonl';archive.write_text(json.dumps(dict(ticket,result=result))+'\n');capture.write_bytes(raw+b'new unrelated UART output\n')
  identity=m._identity_from_archive(s,17,'android');assert identity['uid']==2000 and identity['reused_identity_nonce']==begin and identity['proof']['raw_sha256']==hashlib.sha256(raw).hexdigest()
  assert m._identity_from_archive(s,18,'android')is None and m._identity_from_archive(s,17,'linux')is None
  pending=dict(ticket,command='actual-user-command');sent=[];archived=[]
  class Bridge:
   def serial(self,*args):sent.append(args);raise AssertionError('Native command resent')
  with patch.object(m,'_pending',{'android':pending}),patch.object(m,'_archive',side_effect=lambda *args:archived.append(args)):
   for command,prefix in [('framework-observer','getprop sys.boot_completed; '),('actual-user-command','getprop sys.boot_completed; ')]:
    try:m._exchange(Bridge(),'android',command,prefix=prefix,reuse_completed=True)
    except m.CommandNotSent:pass
    else:raise AssertionError('Another request stole the original receipt')
    assert m._pending['android']==pending and not sent and not archived
   class MustNotWait:
    def __enter__(self):raise AssertionError('Busy guest lock waited before typed not-sent rejection')
    def __exit__(self,*args):pass
   with patch.dict(m._runs,android=MustNotWait()):
    try:m.run('android','framework-observer',observe_framework=True)
    except m.CommandNotSent:pass
    else:raise AssertionError('Busy native user command was not rejected immediately')
   reused=m._exchange(Bridge(),'android','actual-user-command',reuse_completed=True)
   assert reused['stdout']==result['stdout']and reused['reused_completed_nonce']==begin and not sent and len(archived)==1 and 'android'not in m._pending
  journal=s/'native-console-command-android.json';journal.write_text(json.dumps(pending))
  class ResumedBridge(Bridge):
   def __init__(self,session,direct_console=False):self.session=Path(session)
   def close(self):pass
  with patch.object(m,'_bridge',None),patch.object(m,'_epoch',None),patch.object(m,'_pending',{}),patch.object(m,'_identities',{}),patch.object(m,'session',return_value=(s,dict(qemu_pid=17),0)),patch.object(m,'NativeInteractiveConsole',ResumedBridge):
   try:
    actual=m.run('android','actual-user-command');assert actual['uid']==2000 and actual['command']=='actual-user-command'and actual['stdout']==result['stdout']and actual['identity_proof']['raw_sha256']==identity['proof']['raw_sha256']and not sent
   finally:m.close()
  capture.write_bytes(raw.replace(b'2000',b'2001'))
  try:m._identity_from_archive(s,17,'android')
  except ValueError:pass
  else:raise AssertionError('Changed archived UID accepted')
 print('NATIVE_CONSOLE_RECEIPT_OWNERSHIP_PASS observer_cannot_steal_receipt=1 wrong_prefix_not_sent=1 same_command_exact_nonce_reused=1 archived_UID_reopened_and_verified=1 reload_does_not_resend=1 fixture_not_guest_UI=1');raise SystemExit(0)
except Exception as error:print(json.dumps(dict(exit=2,error=repr(error))));raise SystemExit(2)
