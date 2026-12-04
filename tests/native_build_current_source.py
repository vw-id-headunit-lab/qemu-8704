from pathlib import Path
import importlib.util,json,sys,tempfile
repo=Path(__file__).resolve().parents[1];root=Path(sys.argv[1]).resolve()if len(sys.argv)>1 else repo
sys.path.insert(0,str(repo/'tools'))
try:
 spec=importlib.util.spec_from_file_location('native_build_fixture',root/'tools/macos_runtime.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 with tempfile.TemporaryDirectory(prefix='meb-build-input-')as folder:
  p=Path(folder);m.ROOT=p;m.BUILD=p/'.local/build/darwin';m.SOURCE=m.BUILD/'qemu-11.1.0';m.NATIVE=m.BUILD/'native';m.RUNTIME=p/'runtime/darwin'
  for d in [m.SOURCE/'target/arm',p/'native/overrides/target/arm',m.NATIVE,m.RUNTIME]:d.mkdir(parents=True,exist_ok=True)
  (m.SOURCE/'target/arm/helper.c').write_bytes(b'old compiler input');(p/'native/overrides/target/arm/helper.c').write_bytes(b'current compiler input')
  (m.RUNTIME/'build.json').write_text(json.dumps(dict(existing_profile='preserved')))
  def command(args,cwd=None):
   if args[0]=='ninja':
    (m.NATIVE/'qemu-system-aarch64').write_bytes((m.SOURCE/'target/arm/helper.c').read_bytes());(m.NATIVE/'qemu-img').write_bytes(b'image-tool')
  m.command=command;report=m.build(1)
  assert (m.RUNTIME/'qemu-system-aarch64').read_bytes()==b'current compiler input','stale compiler input deployed'
  assert report['existing_profile']=='preserved','existing runtime metadata lost'
  assert report['upstream_sha256']=='6ee1d1a61f68212476b27108c26da5f449dc09b626d42f8279ba0dc2e08fa858'
 print('NATIVE_BUILD_SOURCE_PASS current_override=compiled prepared_tree_without_archive=builds metadata=preserved')
except Exception as e:print('NATIVE_BUILD_SOURCE_FAIL '+repr(e));raise SystemExit(2)
