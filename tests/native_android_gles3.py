from pathlib import Path
import ast,os,subprocess,sys,tempfile
ROOT=Path(__file__).resolve().parents[1]
if not(ROOT/'src/emu').is_dir():ROOT=Path.cwd()
source=Path(sys.argv[1])if len(sys.argv)>1 else ROOT/'src/emu/gl-forward'
probe=ROOT/'src/emu/gl-forward/android-gles3-probe.c'
if not probe.exists():probe=Path(__file__).with_name('android-gles3-probe.c')
angle=ROOT/'.local/angle-sdk'
tree=ast.parse((ROOT/'tests/native_android_forward_egl_fork.py').read_text());fixture=next(ast.literal_eval(n.value)for n in tree.body if isinstance(n,ast.Assign)and any(isinstance(t,ast.Name)and t.id=='fixture'for t in n.targets))
fixture=fixture.replace('execl("runtime/darwin/gl-host","gl-host",NULL);','execl(getenv("MEB_GLES3_HOST"),"gl-host",NULL);')
with tempfile.TemporaryDirectory(prefix='native-gles3-')as folder:
 w=Path(folder);(w/'metal-fixture.h').write_text(fixture);host=w/'gl-host';exe=w/'gles3'
 commands=[['cc','-O2','-I'+str(angle/'include'),'-I'+str(source),str(source/'glhost-darwin.c'),'-L'+str(angle/'lib'),'-lEGL','-lGLESv2','-lm','-o',str(host)],['cc','-O2','-pthread','-DMEB_HOST_FIXTURE','-DMAP_POPULATE=0','-DSYS_gettid=SYS_thread_selfid','-DMEB_GLES_CLIENT="'+str(source/'gles-client.c')+'"','-I'+str(w),'-I'+str(angle/'include'),str(probe),'-o',str(exe)],[str(exe)]]
 for cmd in commands:
  p=subprocess.run(cmd,capture_output=True,text=True,timeout=90,env={**os.environ,'DYLD_LIBRARY_PATH':str(angle/'lib'),'MEB_GLES3_HOST':str(host)})
  print(p.stdout,end='');print(p.stderr,end='',file=sys.stderr)
  if p.returncode:sys.exit(p.returncode)
