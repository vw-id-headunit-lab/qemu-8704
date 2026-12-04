from pathlib import Path
import hashlib,io,json,re,subprocess,sys,ssl,urllib.request,zipfile

ROOT=Path(__file__).resolve().parents[1]
URL='https://dl.google.com/android/repository/android-ndk-r26d-linux.zip'
TLS=ssl.create_default_context(cafile='/etc/ssl/cert.pem')if Path('/etc/ssl/cert.pem').exists()else ssl.create_default_context()

class RemoteZip(io.RawIOBase):
 def __init__(self):
  response=urllib.request.urlopen(urllib.request.Request(URL,headers={'Range':'bytes=-65536'}),timeout=30,context=TLS)
  with response:
   match=re.fullmatch(r'bytes (\d+)-(\d+)/(\d+)',response.headers.get('Content-Range',''))
   if response.status!=206 or not match:raise ValueError('NDK range response differs')
   self.size=int(match[3]);self.position=0;self.cache={}
 def seekable(self):return True
 def readable(self):return True
 def tell(self):return self.position
 def seek(self,offset,whence=0):
  self.position=offset if whence==0 else self.position+offset if whence==1 else self.size+offset
  if not 0<=self.position<=self.size:raise ValueError('NDK range seek differs')
  return self.position
 def read(self,count=-1):
  count=self.size-self.position if count<0 else min(count,self.size-self.position);out=bytearray()
  while count:
   block=self.position//1048576;start=block*1048576;end=min(start+1048576,self.size)-1
   if block not in self.cache:
    with urllib.request.urlopen(urllib.request.Request(URL,headers={'Range':f'bytes={start}-{end}'}),timeout=40,context=TLS)as response:
     if response.status!=206 or response.headers.get('Content-Range')!=f'bytes {start}-{end}/{self.size}':raise ValueError('NDK block range differs')
     data=response.read()
     if len(data)!=end-start+1:raise ValueError('Short NDK block')
     self.cache[block]=data
   offset=self.position-start;n=min(count,len(self.cache[block])-offset);out.extend(self.cache[block][offset:offset+n]);count-=n;self.position+=n
  return bytes(out)

def dependencies():
 target=ROOT/'.local/deps/android-ndk-r26d-sysroot';receipt=target/'RANGE_SOURCES.json'
 if receipt.exists():
  records=json.loads(receipt.read_text());groups={}
  for row in records['files']:groups.setdefault(row['path'].casefold(),[]).append(row)
  aliases=[rows for rows in groups.values()if len({row['path']for row in rows})>1]
  for rows in aliases:
   for row in rows:(target/row['path']).unlink(missing_ok=True)
  if aliases:
   records['case_fold_headers_excluded']=[row['path']for rows in aliases for row in rows];records['files']=[rows[0]for rows in groups.values()if len(rows)==1];receipt.write_text(json.dumps(records,indent=2)+'\n')
  if records['source']!=URL:raise ValueError('NDK source differs')
  for row in records['files']:
   if hashlib.sha256((target/row['path']).read_bytes()).hexdigest()!=row['sha256']:raise ValueError('NDK header or link input changed')
  return target
 target.mkdir(parents=True,exist_ok=True);records=[];archive=zipfile.ZipFile(RemoteZip());prefix='android-ndk-r26d/toolchains/llvm/prebuilt/linux-x86_64/sysroot/'
 members=archive.infolist();folded={}
 for item in members:folded.setdefault(item.filename.casefold(),set()).add(item.filename)
 for item in members:
  if not item.filename.startswith(prefix)or item.is_dir()or len(folded[item.filename.casefold()])>1:continue
  name=item.filename[len(prefix):]
  selected=name.startswith('usr/include/')or any(name==f'usr/lib/{arch}/30/{lib}'for arch in ('aarch64-linux-android','arm-linux-androideabi')for lib in ('libc.so','libdl.so','libm.so'))
  if not selected:continue
  relative=Path(name)
  if relative.is_absolute()or '..'in relative.parts:raise ValueError('NDK member path differs')
  data=archive.read(item);out=target/relative;out.parent.mkdir(parents=True,exist_ok=True);out.write_bytes(data);records.append(dict(path=name,bytes=len(data),crc32=item.CRC,sha256=hashlib.sha256(data).hexdigest()))
 archive.close();receipt.write_text(json.dumps(dict(source=URL,range_download=True,member_crc_verified=True,files=records),indent=2)+'\n');print('NDK_INPUTS '+str(len(records)),flush=True);return target

def build(output):
 sysroot=dependencies();output=Path(output).resolve();output.mkdir(parents=True,exist_ok=True);zig=ROOT/'.local/deps/zig-aarch64-macos-0.15.2/zig';records=[]
 for arch,target,triple in [('aarch64','aarch64-linux-android','aarch64-linux-android'),('armv7','arm-linux-androideabi','arm-linux-androideabi')]:
  folder=output/arch;folder.mkdir(exist_ok=True)
  common=[str(zig),'cc','-target',target,'-fPIC','-shared','-O2','-g0','-nostdlib','-fno-stack-protector','-ftls-model=global-dynamic','-Wl,-z,defs','-Wl,-Bsymbolic','-Wl,--hash-style=both','-Wl,-z,max-page-size=4096','-isystem',str(sysroot/'usr/include'),'-isystem',str(sysroot/'usr/include'/triple),'-L'+str(sysroot/'usr/lib'/triple/'30')]
  if arch=='aarch64':common+=['-mno-outline-atomics']
  jobs=[('libGLES_meb.so',ROOT/'src/emu/android-softpipe/native-egl.c',['-I'+str(ROOT/'src/emu/android-softpipe/include'),'-Wl,-rpath,$ORIGIN/meb'])]
  if arch=='aarch64':jobs.append(('mbforward.so',ROOT/'src/emu/gl-forward/gles-client.c',['-DGL_FORWARD_ANDROID_SHARED_RAM']))
  for name,source,extra in jobs:
   command=common+extra+['-Wl,-soname,'+name,str(source),*[str(sysroot/'usr/lib'/triple/'30'/lib)for lib in ('libc.so','libdl.so','libm.so')],'-o',str(folder/name)];result=subprocess.run(command,cwd=ROOT,capture_output=True,text=True);record=dict(command=command,stdout=result.stdout,stderr=result.stderr,exit=result.returncode);records.append(record);print(json.dumps(record),flush=True)
   if result.returncode:raise RuntimeError('Android graphics build failed: '+name)
 return records

if __name__=='__main__':build(sys.argv[1]if len(sys.argv)>1 else ROOT/'.local/build/android-pixel-copy')
