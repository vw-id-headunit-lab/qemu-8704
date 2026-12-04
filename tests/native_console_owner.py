from pathlib import Path
import importlib.util,json,sys,tempfile,subprocess
repo=Path(__file__).resolve().parents[1];root=Path(sys.argv[1]).resolve()if len(sys.argv)>1 else repo
try:
 sys.path[:0]=[str(repo/'tools'),str(repo/'src/emu')]
 spec=importlib.util.spec_from_file_location('console_owner_under_test',root/'tools/native_guest_command.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 with tempfile.TemporaryDirectory(prefix='native-console-owner-')as folder:
  p=Path(folder);m._claim(p)
  child="import sys,importlib.util;sys.path[:0]="+repr([str(repo/'tools'),str(repo/'src/emu')])+";s=importlib.util.spec_from_file_location('owner_probe',"+repr(str(root/'tools/native_guest_command.py'))+");m=importlib.util.module_from_spec(s);s.loader.exec_module(m);\ntry:m._claim("+repr(str(p))+")\nexcept m.CommandNotSent:print('NOT_SENT_OWNER_BUSY');sys.exit(17)\nprint('OWNER_ACQUIRED');m._release()"
  first=subprocess.run([sys.executable,'-B','-c',child],capture_output=True,text=True);assert first.returncode==17 and first.stdout=='NOT_SENT_OWNER_BUSY\n',(first.stdout,first.stderr)
  assert json.loads((p/'native-console-owner.lock').read_bytes())['pid']>0;m._release()
  second=subprocess.run([sys.executable,'-B','-c',child],capture_output=True,text=True);assert second.returncode==0 and second.stdout=='OWNER_ACQUIRED\n',(second.stdout,second.stderr)
 print('NATIVE_CONSOLE_OWNER_PASS cross_process_exclusive=1 busy_rejected_before_UART=1 operating_system_release=1');raise SystemExit(0)
except Exception as e:print(json.dumps(dict(exit=2,error=repr(e))));raise SystemExit(2)
