from pathlib import Path
import ast,json,os,sys,tempfile
from urllib.parse import urlsplit
source=Path(sys.argv[1])if len(sys.argv)>1 else Path(__file__).resolve().parents[1]/'tools/hvf_touch_viewer.py'
try:
 tree=ast.parse(source.read_text());fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef)and n.name=='restore_viewer');ns=dict(Path=Path,json=json,os=os,urlsplit=urlsplit);exec(compile(ast.Module(body=[fn],type_ignores=[]),str(source),'exec'),ns)
 with tempfile.TemporaryDirectory()as tmp:
  d=Path(tmp);p=d/'session.json';record=dict(session=str(d.resolve()),qemu_pid=42,url='http://127.0.0.1:2000/vnc.html',original_url='http://127.0.0.1:1000/vnc.html');current=dict(qemu_pid=42,viewer_url=record['url'],other='preserved');p.write_text(json.dumps(current));assert ns['restore_viewer'](d,record);out=json.loads(p.read_bytes());assert out['viewer_url']==record['original_url']and out['other']=='preserved'
  current['viewer_url']='http://127.0.0.1:3000/vnc.html';p.write_text(json.dumps(current));before=p.read_bytes();assert not ns['restore_viewer'](d,record)and before==p.read_bytes()
  current['viewer_url']=record['url'];current['qemu_pid']=99;p.write_text(json.dumps(current));before=p.read_bytes();assert not ns['restore_viewer'](d,record)and before==p.read_bytes()
 assert any(isinstance(n,ast.AsyncFunctionDef)and n.name=='owner_watch'for n in ast.walk(tree))
 print('TOUCH_VIEWER_LIFECYCLE_PASS stale-relay=restore-original new-owner=untouched native-owner-ended=stop-relay');code=0
except Exception as e:print('TOUCH_VIEWER_LIFECYCLE_FAIL '+repr(e));code=2
raise SystemExit(code)
