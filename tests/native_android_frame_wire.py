from pathlib import Path
import ast,json,shlex,sys
r=Path(sys.argv[1]).resolve()if len(sys.argv)>1 else Path(__file__).resolve().parents[1]
try:
 tree=ast.parse((r/'tools/native_android_frame.py').read_text());command=next(ast.literal_eval(x.value)for x in tree.body if isinstance(x,ast.Assign)and any(isinstance(t,ast.Name)and t.id=='COMMAND'for t in x.targets))
 assert shlex.split(command.replace('&&',' && ').replace('>',' > '))==['screencap','-p','>','/data/local/tmp/meb-nav-android.png','&&','sha256sum','/data/local/tmp/meb-nav-android.png','&&','base64','/data/local/tmp/meb-nav-android.png']
 wire='echo MEBB_0000000000000000; /system/bin/sh -c '+shlex.quote(command)+' 2>&1; printf '+shlex.quote('\\nMEBE_0000000000000000:%s\\n')+' "$?"'
 assert len(wire.encode())+1<=240,len(wire.encode())+1
 print('NATIVE_ANDROID_FRAME_WIRE_PASS wire_bytes='+str(len(wire.encode())+1)+' original_screencap_sha256_base64=1 no_source_staging=1 no_media_scan_broadcast=1');raise SystemExit(0)
except Exception as e:print(json.dumps(dict(exit=2,error=repr(e))));raise SystemExit(2)
