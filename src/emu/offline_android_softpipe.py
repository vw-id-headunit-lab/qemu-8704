from pathlib import Path
import hashlib,io,json,shutil,subprocess,tempfile
from functools import lru_cache
import original_8704_vm as vm

PROFILE='mesa-cpu-dualabi-v2'
METAL_PROFILE='native-metal-owned-ram-v1'
def active_profile():
 import os
 return METAL_PROFILE if os.environ.get('MEB_NATIVE_ANDROID_GRAPHICS')==METAL_PROFILE else PROFILE
LABEL='u:object_r:same_process_hal_file:s0'
ROOT=vm.ROOT/'src/hvf_android/runtime/renderer/softpipe'
LAYOUT=(('aarch64',1,'lib64'),('armv7',2,'lib'))
EXTRA_NAMES={'aarch64':{'libLLVM-15.so'},'armv7':set()}
NAMES={'libGLES_meb.so','mbegl.so','mbgles1.so','mbgles2.so','mbglapi.so','swrast_dri.so','libc++_shared.so'}

def selected(environ=None):
 import os
 env=os.environ if environ is None else environ
 return env.get('MEB_NATIVE_ANDROID_GRAPHICS','')in(PROFILE,METAL_PROFILE)

def asset_names(arch, profile=None):
 profile=active_profile() if profile is None else profile
 if profile==METAL_PROFILE and arch=='aarch64':return {'libGLES_meb.so','mbforward.so'}
 return NAMES|EXTRA_NAMES[arch]

def assets():
 from elftools.elf.elffile import ELFFile
 meta=json.loads((ROOT/'provenance.json').read_bytes());source=ROOT.parents[3]/'emu/android-softpipe/native-egl.c'
 if meta['profile']!=PROFILE or meta['mesa']['llvm']!={'aarch64':'15.0.7','armv7':False} or meta['wrapper_source_sha256']!=hashlib.sha256(source.read_bytes()).hexdigest():raise ValueError('Private CPU graphics provenance differs')
 if set(meta['files'])-{'aarch64/mbforward.so'}!={a+'/'+n for a,_,_ in LAYOUT for n in NAMES|EXTRA_NAMES[a]}:raise ValueError('Require complete paired Android graphics ABIs')
 if active_profile()==METAL_PROFILE:
  forward=meta.get('forward',{});assert forward.get('profile')==METAL_PROFILE and 'aarch64/mbforward.so'in meta['files']
  for rel,digest in forward['sources'].items():
   if hashlib.sha256((vm.ROOT/rel).read_bytes()).hexdigest()!=digest:raise ValueError('Owned RAM graphics source differs: '+rel)
 dispatch=source.with_name('gles3-dispatch.inc')
 if not dispatch.is_file()or hashlib.sha256(dispatch.read_bytes()).hexdigest()!=meta.get('wrapper_dispatch_sha256'):raise ValueError('Native EGL core dispatch differs')
 result={}
 for arch,loop,libdir in LAYOUT:
  libraries={}
  for name in asset_names(arch):
   key=arch+'/'+name;p=ROOT/key;raw=p.read_bytes();row=meta['files'][key];elf=ELFFile(io.BytesIO(raw));needed=[t.needed for t in elf.get_section_by_name('.dynamic').iter_tags()if t.entry.d_tag=='DT_NEEDED']
   if p.is_symlink()or len(raw)!=row['bytes']or hashlib.sha256(raw).hexdigest()!=row['sha256']or needed!=row['needed']:raise ValueError('Pinned CPU library differs: '+key)
   if elf['e_type']!='ET_DYN'or elf['e_machine']!=('EM_AARCH64'if arch=='aarch64'else'EM_ARM'):raise ValueError('Non-JIT renderer ABI differs')
   if set(needed)-NAMES-EXTRA_NAMES[arch]-{'libc.so','libm.so','libdl.so','liblog.so'}:raise ValueError('Unresolved private CPU dependency: '+key+' '+repr(needed))
   libraries[name if name=='libGLES_meb.so'else'meb/'+name]=raw
  result[arch]=libraries
 return result

@lru_cache(maxsize=1)
def original_mapper_abis():
 from offline_android_backend import RawView
 from android_sparse import PartitionView,partitions
 from dissect.extfs import ExtFS
 from elftools.elf.elffile import ELFFile
 base=vm.ROOT/'var/inputs/support/abox-dsp-native/virtual-lun0-dsp/ufs-lun0.raw';meta=json.loads(base.with_suffix('.json').read_bytes());row=next(p for p in meta['partitions']if p['slot']==48);result={}
 with base.open('rb')as f:
  view=RawView(f,row['first']*4096,row['payload']['bytes']);fs=ExtFS(PartitionView(view,next(p for p in partitions(view)if p['name']=='vendor_a')))
  for arch,_,libdir in LAYOUT:
   path='/'+libdir+'/hw/android.hardware.graphics.mapper@4.0-impl.so';node=fs.get(path);raw=node.open().read();elf=ELFFile(io.BytesIO(raw));exports={s.name for s in elf.get_section_by_name('.dynsym').iter_symbols()if s['st_shndx']!='SHN_UNDEF'}
   lock='_Z17mali_gralloc_lockPK13native_handle'+('m'if arch=='aarch64'else'y')+'iiiiPPv';unlock='_Z19mali_gralloc_unlockPK13native_handle'
   if not {lock,unlock}<=exports:raise ValueError('Original Mali mapper ABI differs: '+path+' '+repr(sorted(s for s in exports if 'mali_gralloc_lock'in s)))
   result[arch]=dict(path='/vendor'+path,sha256=hashlib.sha256(raw).hexdigest(),lock=lock,unlock=unlock)
 return result

def plan():
 all_assets=assets();return dict(profile=active_profile(),selinux_label=LABEL,driver_suffix='meb',original_mappers=original_mapper_abis(),mounts=[dict(architecture=arch,loop=loop,mountpoint='/vendor/'+libdir+'/egl',image='offline-egl-'+arch+'.ext4',paths=['','meb',*sorted(all_assets[arch])])for arch,loop,libdir in LAYOUT])

def validate(value):
 if value!=plan():raise ValueError('Private CPU graphics plan differs')
 return value

def fstab_lines(value):
 validate(value)
 return b''.join(('/dev/block/loop'+str(m['loop'])+' '+m['mountpoint']+' ext4 ro,nosuid,nodev first_stage_mount\n').encode()for m in value['mounts'])

def images():
 from dissect.extfs import ExtFS
 tool=shutil.which('mke2fs')or'/opt/homebrew/opt/e2fsprogs/sbin/mke2fs';items=assets();p=plan();result=[];records=[]
 with tempfile.TemporaryDirectory(prefix='native-nonjit-egl-')as folder:
  for m in p['mounts']:
   tree=Path(folder)/m['architecture'];tree.mkdir()
   for name,raw in items[m['architecture']].items():
    file=tree/name;file.parent.mkdir(parents=True,exist_ok=True);file.write_bytes(raw);file.chmod(0o644)
   target=Path(folder)/m['image']
   size=max(32<<20,((sum(map(len,items[m['architecture']].values()))+(32<<20)-1)//(16<<20))*(16<<20))
   with target.open('wb')as f:f.truncate(size)
   command=[tool,'-q','-t','ext4','-F','-b','4096','-I','256','-m','0','-N','256','-O','^metadata_csum,^64bit','-E','lazy_itable_init=0,lazy_journal_init=0','-d',str(tree),str(target)];proc=subprocess.run(command,capture_output=True,text=True)
   if proc.returncode:raise RuntimeError('Private CPU filesystem failed: '+proc.stderr)
   data=target.read_bytes();fs=ExtFS(io.BytesIO(data))
   for name,raw in items[m['architecture']].items():
    node=fs.get('/'+name)
    if node.open().read()!=raw or node.inode.i_mode&0o777!=0o644:raise ValueError('Private CPU filesystem roundtrip differs')
   result.append((m['image'],data));records.append(dict(architecture=m['architecture'],image_bytes=len(data),image_sha256=hashlib.sha256(data).hexdigest(),files={n:hashlib.sha256(b).hexdigest()for n,b in items[m['architecture']].items()}))
 return result,dict(plan=p,images=records,original_loader_changed=False,original_services_changed=False,original_gralloc_and_hwc_preserved=True,original_security_services_changed=False)
