from pathlib import Path
import hashlib,io,json,os,shutil,subprocess,tempfile
from functools import lru_cache
import original_8704_vm as vm

PROFILE='swiftshader-arm64-v1'
FILES={
 'libEGL_swiftshader.so':'bff96edc9965e7889db7cd770fc2305e6f8f2d3b46f9c527825e04be4c9d8760',
 'libGLESv1_CM_swiftshader.so':'fc4e2ced2010f4fb7b5125e701ed11fadaaa85e275f34438cac2b0d1f8e6c2b3',
 'libGLESv2_swiftshader.so':'e415dd4b2c5a9a3075078645c243c6eafe3dee59998e30060a503bef62768e8d'}
SOURCE='https://dl.google.com/android/repository/sys-img/android/arm64-v8a-29_r08.zip'
LABEL='u:object_r:same_process_hal_file:s0'
FSTAB_LINE=b'/dev/block/loop1 /vendor/lib64/egl ext4 ro,nosuid,nodev first_stage_mount\n'

@lru_cache(maxsize=1)
def original_label():
 from offline_android_backend import RawView
 from android_sparse import PartitionView,partitions
 from dissect.extfs import ExtFS
 base=vm.ROOT/'var/inputs/support/abox-dsp-native/virtual-lun0-dsp/ufs-lun0.raw'
 manifest=json.loads(base.with_suffix('.json').read_bytes());row=next(p for p in manifest['partitions']if p['slot']==48)
 with base.open('rb')as f:
  view=RawView(f,row['first']*4096,row['payload']['bytes']);fs=ExtFS(PartitionView(view,next(p for p in partitions(view)if p['name']=='vendor_a')))
  node=fs.get('/lib64/egl/libGLES_mali.so');raw=node.open().read();contexts=[x.value for x in node.xattr if x.name=='security.selinux']
  if hashlib.sha256(raw).hexdigest()!='56df634f31f63c16e2fd99a0f84771f1738c33c6e02c03b11d9520e8b08a3a46'or contexts!=[(LABEL+'\0').encode()]:raise ValueError('Original graphics code label differs')
 return LABEL

def selected(environ=None):
 env=os.environ if environ is None else environ;value=env.get('MEB_NATIVE_ANDROID_GRAPHICS','')
 if value and (value not in (PROFILE,'mesa-cpu-dualabi-v2','native-metal-owned-ram-v1') or env.get('OEM_8704_OFFLINE_DEVELOPMENT')!='android-private-unencrypted-v1'):
  raise ValueError('Native Android graphics requires explicit private SwiftShader profile')
 return bool(value)

def assets():
 from elftools.elf.elffile import ELFFile
 root=vm.ROOT/'src/hvf_android/runtime/renderer';manifest=json.loads((root/'provenance.json').read_bytes())
 if manifest['source_archive']!=SOURCE or manifest['source_entry']!='arm64-v8a/vendor.img':raise ValueError('Graphics library provenance differs')
 result={}
 for name,digest in FILES.items():
  p=root/name;raw=p.read_bytes();e=ELFFile(io.BytesIO(raw))
  if p.is_symlink()or hashlib.sha256(raw).hexdigest()!=digest or manifest['files'][name]!={'bytes':len(raw),'sha256':digest}:
   raise ValueError('Pinned graphics library differs: '+name)
  if e['e_machine']!='EM_AARCH64'or e['e_type']!='ET_DYN':raise ValueError('Graphics ABI differs')
  result[name]=raw
 return result

def validate(plan):
 if plan.get('profile')in('mesa-cpu-dualabi-v2','native-metal-owned-ram-v1'):
  from offline_android_softpipe import validate as softpipe_validate
  return softpipe_validate(plan)
 if plan!={'profile':PROFILE,'files':FILES,'source_archive':SOURCE,'bitness':64,'loop':1,'mountpoint':'/vendor/lib64/egl','selinux_label':LABEL}:
  raise ValueError('Private Android graphics plan differs')
 return plan

def plan():
 from offline_android_softpipe import selected as softpipe_selected,plan as softpipe_plan
 if softpipe_selected():return softpipe_plan()
 assets();original_label();return validate(dict(profile=PROFILE,files=FILES,source_archive=SOURCE,bitness=64,loop=1,mountpoint='/vendor/lib64/egl',selinux_label=LABEL))

BRIDGE='libmeb-mapper4.so'
BRIDGE_PATH='/vendor/lib64/egl/'+BRIDGE
MAPPER_SONAME='/vendor/lib64/hw/android.hardware.graphics.mapper@4.0-impl.so'
MAPPER_IMPORTS={'_Z17mali_gralloc_lockPK13native_handlemiiiiPPv','_Z19mali_gralloc_unlockPK13native_handle'}

@lru_cache(maxsize=1)
def original_mapper_exports():
 from offline_android_backend import RawView
 from android_sparse import PartitionView,partitions
 from dissect.extfs import ExtFS
 from elftools.elf.elffile import ELFFile
 base=vm.ROOT/'var/inputs/support/abox-dsp-native/virtual-lun0-dsp/ufs-lun0.raw';manifest=json.loads(base.with_suffix('.json').read_bytes());row=next(p for p in manifest['partitions']if p['slot']==48)
 with base.open('rb')as f:
  view=RawView(f,row['first']*4096,row['payload']['bytes']);fs=ExtFS(PartitionView(view,next(p for p in partitions(view)if p['name']=='vendor_a')));raw=fs.get('/lib64/hw/android.hardware.graphics.mapper@4.0-impl.so').open().read()
 if hashlib.sha256(raw).hexdigest()!='a49eb226d2332c7d9df546242e3ff2383aafd73d16caac5623b529561d1f7ccf':raise ValueError('Original Mapper4 API library differs')
 elf=ELFFile(io.BytesIO(raw));exports={s.name for s in elf.get_section_by_name('.dynsym').iter_symbols()if s['st_shndx']!='SHN_UNDEF'}
 if not MAPPER_IMPORTS<=exports:raise ValueError('Original Mapper4 methods are absent')
 return dict(original_mapper4_sha256=hashlib.sha256(raw).hexdigest(),methods=sorted(MAPPER_IMPORTS))

def bridge():
 from elftools.elf.elffile import ELFFile
 zig=vm.ROOT/'.local/deps/zig-aarch64-macos-0.15.2/zig';source=vm.ROOT/'src/emu/android-mapper4-bridge.c';records=[]
 api=original_mapper_exports()
 flags=[str(zig),'cc','-target','aarch64-linux-gnu','-nostdlib','-ffreestanding','-fPIC','-O2','-g0','-fno-stack-protector','-mno-outline-atomics','-shared','-Wl,--hash-style=sysv','-Wl,-z,max-page-size=4096']
 def run(argv):
  env=dict(os.environ,ZIG_GLOBAL_CACHE_DIR=str(vm.ROOT/'.local/cache/zig-global'),ZIG_LOCAL_CACHE_DIR=str(vm.ROOT/'.local/cache/zig-local'))
  p=subprocess.run(argv,capture_output=True,text=True,env=env);records.append(dict(argv=argv,stdout=p.stdout,stderr=p.stderr,exit=p.returncode))
  if p.returncode:raise RuntimeError('Original Mapper4 adapter build failed: '+json.dumps(records))
 with tempfile.TemporaryDirectory(prefix='native-mapper4-build-')as temp:
  folder=Path(temp);links=[]
  for soname,names in {MAPPER_SONAME:MAPPER_IMPORTS,'libhardware.so':{'hw_get_module'},'liblog.so':{'__android_log_print'}}.items():
   stub=folder/(Path(soname).name+'.c');stub.write_text('\n'.join('void s'+str(i)+'(void) __asm__("'+n+'"); void s'+str(i)+'(void){}'for i,n in enumerate(sorted(names))))
   lib=folder/Path(soname).name;run(flags+['-Wl,-soname,'+soname,str(stub),'-o',str(lib)]);links.append(str(lib))
  target=folder/BRIDGE;run(flags+['-Wl,-z,defs','-Wl,-Bsymbolic','-Wl,-soname,'+BRIDGE,str(source),*links,'-o',str(target)])
  raw=target.read_bytes();elf=ELFFile(io.BytesIO(raw));undefined={s.name for s in elf.get_section_by_name('.dynsym').iter_symbols()if s.name and s['st_shndx']=='SHN_UNDEF'}
  if undefined!=MAPPER_IMPORTS|{'hw_get_module','__android_log_print'}or elf['e_machine']!='EM_AARCH64':raise ValueError('Mapper4 adapter imports differ')
  return raw,dict(original_mapper_api=api,source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),sha256=hashlib.sha256(raw).hexdigest(),original_imports=sorted(undefined),link_stubs_shipped=False,records=records)

def bind_mapper4(raw):
 import lief
 from elftools.elf.elffile import ELFFile
 before=ELFFile(io.BytesIO(raw));binary=lief.ELF.parse(raw);symbol=binary.get_dynamic_symbol('hw_get_module')
 if symbol is None or symbol.value!=0 or binary.has_library(BRIDGE_PATH):raise ValueError('Graphics gralloc import differs or already bound')
 symbol.name='mb_get_module'
 if not binary.relocate_phdr_table(lief.ELF.Binary.PHDR_RELOC.BSS_END):raise ValueError('Graphics metadata placement failed')
 binary.add_library(BRIDGE_PATH);result=bytes(binary.write_to_bytes());after=ELFFile(io.BytesIO(result))
 metadata={'.dynamic','.dynstr','.dynsym','.gnu.hash','.hash','.gnu.version','.gnu.version_r','.rela.dyn','.rela.plt'};unchanged=[]
 for section in before.iter_sections():
  if section['sh_flags']&2 and section.name not in metadata:
   other=after.get_section_by_name(section.name)
   if other is None or section['sh_addr']!=other['sh_addr']or section.data()!=other.data():raise ValueError('Original renderer section differs: '+section.name)
   unchanged.append(section.name)
 def exports(elf):return {s.name:(s['st_value'],s['st_size'])for s in elf.get_section_by_name('.dynsym').iter_symbols()if s['st_shndx']!='SHN_UNDEF'}
 if exports(before)!=exports(after):raise ValueError('Renderer exports changed')
 def relocations(elf):
  result=[]
  for name in ['.rela.dyn','.rela.plt']:
   section=elf.get_section_by_name(name)
   if section is None:continue
   symbols=elf.get_section(section['sh_link'])
   for relocation in section.iter_relocations():
    symbol=symbols.get_symbol(relocation['r_info_sym']).name if relocation['r_info_sym']else''
    if symbol=='hw_get_module':symbol='mb_get_module'
    result.append((name,relocation['r_offset'],relocation['r_info_type'],symbol,relocation['r_addend']))
  return sorted(result)
 if relocations(before)!=relocations(after):raise ValueError('Original renderer relocation semantics differ')
 old=[t.needed for t in before.get_section_by_name('.dynamic').iter_tags()if t.entry.d_tag=='DT_NEEDED'];new=[t.needed for t in after.get_section_by_name('.dynamic').iter_tags()if t.entry.d_tag=='DT_NEEDED']
 if new!=[BRIDGE_PATH,*old]:raise ValueError('Renderer dependencies differ')
 return result,dict(original_sha256=hashlib.sha256(raw).hexdigest(),derived_sha256=hashlib.sha256(result).hexdigest(),changed_import='hw_get_module -> mb_get_module (gralloc only)',original_code_and_data_sections_unchanged=unchanged,original_exports_unchanged=True)

def driver_assets():
 raw=assets();bound={};proof={}
 for name,value in raw.items():bound[name],proof[name]=bind_mapper4(value)
 bound[BRIDGE],adapter=bridge()
 return bound,dict(renderer_bindings=proof,mapper4_bridge=adapter)

def image():
 from dissect.extfs import ExtFS
 raw,binding=driver_assets();tool=shutil.which('mke2fs')
 if tool is None:
  p=Path('/opt/homebrew/opt/e2fsprogs/sbin/mke2fs');tool=str(p)if p.is_file()else None
 if not tool:raise FileNotFoundError('mke2fs is required for the private graphics filesystem')
 with tempfile.TemporaryDirectory(prefix='native-android-egl-')as folder:
  root=Path(folder);tree=root/'tree';libs=tree;libs.mkdir(parents=True)
  for n,b in raw.items():(libs/n).write_bytes(b);(libs/n).chmod(0o644)
  target=root/'odm.ext4';target.touch();target.chmod(0o600)
  with target.open('r+b')as f:f.truncate(64<<20)
  command=[tool,'-q','-t','ext4','-F','-b','4096','-I','256','-m','0','-N','256','-O','^metadata_csum,^64bit','-E','lazy_itable_init=0,lazy_journal_init=0','-d',str(tree),str(target)]
  p=subprocess.run(command,capture_output=True,text=True)
  if p.returncode:raise RuntimeError('Private graphics mke2fs failed: '+p.stderr)
  data=target.read_bytes();fs=ExtFS(io.BytesIO(data))
  for n,b in raw.items():
   node=fs.get('/'+n)
   if node.open().read()!=b or node.inode.i_mode&0o777!=0o644:raise ValueError('Private graphics filesystem roundtrip differs')
  return data,dict(plan(),binding=binding,image_sha256=hashlib.sha256(data).hexdigest(),image_bytes=len(data),original_loader_changed=False,original_services_changed=False,original_kernel_changed=False,original_security_services_changed=False,original_gralloc_and_hwc_preserved=True)

def fstab_lines(value):
 if value.get("profile")in("mesa-cpu-dualabi-v2","native-metal-owned-ram-v1"):
  from offline_android_softpipe import fstab_lines as softpipe_lines
  return softpipe_lines(value)
 validate(value);return FSTAB_LINE
