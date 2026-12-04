from pathlib import Path
import importlib.util,json,hashlib,sys,tempfile,types
repo=Path(__file__).resolve().parents[1];root=Path(sys.argv[1]).resolve()if len(sys.argv)>1 else repo
try:
 spec=importlib.util.spec_from_file_location('fixture_hvf_qnx',root/'tools/hvf_qnx.py');q=importlib.util.module_from_spec(spec);spec.loader.exec_module(q)
 with tempfile.TemporaryDirectory(prefix='native-seed-lineage-')as folder:
  q.ROOT=Path(folder).resolve();q.RUNNER=q.ROOT/'runner.py';base=q.ROOT/'var/hvf';base.mkdir(parents=True)
  def make(name,parent=None,verified=False):
   s=base/name;s.mkdir();image=s/'ufs-vh2-lun0-overlay.qcow2';image.write_bytes(name.encode());origin=dict(path=str(image),owner='VM4 / UFS VH2',base_read_only=True)
   dev={}
   if parent:
    digest=hashlib.sha256((parent/'ufs-vh2-lun0-overlay.qcow2').read_bytes()).hexdigest();origin.update(prior_guest_written_data=str(parent),prior_overlay_sha256=digest);dev['private_android_seed']=dict(validated=True,source=str(parent),image_sha256=digest)
   for name,value in [('integrity.json',dict(exit_code=0,original_unchanged=True)),('ufs-lun0-base-integrity.json',dict(unchanged_stat=True)),('android-ufs-overlay.json',origin),('offline-development.json',dev)]: (s/name).write_text(json.dumps(value))
   if verified:(s/'nonce-proof').write_text('verified')
   return s
  good=make('good',verified=True);short=make('short',good);preparation=base/'preparation';preparation.mkdir()
  local=types.ModuleType('android_local_shell');local.read_verified_proof=lambda s:False
  native=types.ModuleType('offline_android_seed');native._native_command_proof=lambda s:(s/'nonce-proof').is_file()
  before={n:sys.modules.get(n)for n in ['android_local_shell','offline_android_seed']};sys.modules.update(android_local_shell=local,offline_android_seed=native)
  def descriptor(s,seed=None):return dict(session=str(s),argv=[str(q.RUNNER),'--output',str(s)],android_seed=str(seed)if seed else None)
  try:
   assert q.completed_android_seed(descriptor(good))==good
   assert q.completed_android_seed(descriptor(short))==good
   assert q.completed_android_seed(descriptor(preparation,short))==good
   panic=make('panic',good,verified=True);(panic/'native-runtime-state.json').write_text(json.dumps(dict(running=False,stop_reason='offline-observed-el2-recursive-panic')))
   assert q.completed_android_seed(descriptor(panic))==good
   old=(good/'ufs-vh2-lun0-overlay.qcow2').read_bytes();(good/'ufs-vh2-lun0-overlay.qcow2').write_bytes(b'changed')
   try:q.completed_android_seed(descriptor(short))
   except ValueError as e:assert 'changed'in str(e)
   else:raise AssertionError('Changed ancestor promoted')
   (good/'ufs-vh2-lun0-overlay.qcow2').write_bytes(old)
   try:q.completed_android_seed(descriptor(preparation,preparation))
   except ValueError:pass
   else:raise AssertionError('Cycle accepted')
  finally:
   for n,v in before.items():
    if v is None:sys.modules.pop(n,None)
    else:sys.modules[n]=v
 print('NATIVE_SEED_LINEAGE_PASS original_nonce_required=1 clean_short_run_skipped=1 ancestor_hash_checked=1 preparation_resumed=1 no_synthetic_proof=1');raise SystemExit(0)
except Exception as e:print(json.dumps(dict(exit=2,error=repr(e))));raise SystemExit(2)
