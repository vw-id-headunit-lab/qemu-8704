from pathlib import Path
import ast,hashlib,io,runpy,struct,sys,tempfile,types
from PIL import Image

root=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else Path(__file__).resolve().parents[1]
project=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(project/'tools'),str(project/'src/emu')]
try:
 tree=ast.parse((root/'tools/native_android_gl_shared_ram.py').read_text())
 cls=next(n for n in tree.body if isinstance(n,ast.ClassDef)and n.name=='NativeMemory')
 methods=[n for n in cls.body if isinstance(n,ast.FunctionDef)and n.name in ('user','user_page','user_raster')]
 assert any(n.name=='user_raster'for n in methods),'bulk raster reader absent'
 env=dict(struct=struct,walk_user_4k=runpy.run_path(str(project/'src/emu/vlm_platform.py'))['walk_user_4k'])
 exec(compile(ast.fix_missing_locations(ast.Module(body=methods,type_ignores=[])),'raster-methods','exec'),env)
 memory=bytearray(0x20000)
 def put(at,value):struct.pack_into('<Q',memory,at,value)
 put(0x1000,0x2003);put(0x2000,0x3003)
 for index,page in enumerate((0x8000,0xa000,0xc000,0xe000)):
  put(0x3000+(4+index)*8,page|0x43);memory[page:page+4096]=bytes([index+17])*4096
 fixture=types.SimpleNamespace(tcr=25,kernel=lambda x:x,read=lambda x:0x1000,word=lambda x:struct.unpack_from('<Q',memory,x)[0],physical=lambda x,n:bytes(memory[x:x+n]))
 fixture.user_page=types.MethodType(env['user_page'],fixture)
 expected=env['user'](fixture,1,0x4123,13000)
 actual=env['user_raster'](fixture,1,0x4123,13000);assert actual==expected
 original=fixture.physical;reads={}
 def changing(at,count):
  data=original(at,count)
  if at==0x3000 and count==4096:
   reads[at]=reads.get(at,0)+1
   if reads[at]>1:return bytes([data[0]^1])+data[1:]
  return data
 fixture.physical=changing
 try:env['user_raster'](fixture,1,0x4123,13000);raise AssertionError('mapping change accepted')
 except BlockingIOError:pass
 fixture.physical=original;put(0x3000+4*8,0x8003)
 try:env['user_raster'](fixture,1,0x4123,13000);raise AssertionError('non-EL0 mapping accepted')
 except ValueError:pass
 Scanout=runpy.run_path(str(root/'tools/native_hmi_scanout.py'))['Scanout']
 with tempfile.TemporaryDirectory()as folder:
  path=Path(folder)/'gl-forward-frame.ppm.pam'
  hmi=Image.new('RGBA',(1920,1080),(8,12,16,80))
  def save_hmi():path.write_bytes(b'P7\nWIDTH 1920\nHEIGHT 1080\nDEPTH 4\nMAXVAL 255\nTUPLTYPE RGB_ALPHA\nENDHDR\n'+hmi.tobytes())
  save_hmi();reader=Scanout(types.SimpleNamespace(session=Path(folder),check_live=lambda:None))
  scene=[dict(id=36,source=[0,0,1888,840],destination=[16,112,1888,840],opacity=1,attributes=0,orientation=0),dict(id=108,source=[0,0,508,872],destination=[0,96,508,872],opacity=.7,attributes=0,orientation=0),dict(id=16,source=[0,0,1920,1080],destination=[0,0,1920,1080],opacity=1,attributes=0,orientation=0)]
  planes={0:Image.new('RGBA',(1920,1080),(30,50,70,255)),1:Image.new('RGBA',(1920,1080),(90,110,130,150))}
  reader.scene=lambda:scene;reader.current_targets=lambda:{0:0,1:1};reader.pixels=lambda body,display:(planes[display],dict(display=display))
  for iteration in range(3):
   if iteration==1:planes[0]=Image.new('RGBA',(1920,1080),(170,20,60,255))
   if iteration==2:hmi=Image.new('RGBA',(1920,1080),(3,7,11,40));save_hmi()
   expected=Image.new('RGB',(1920,1080))
   for layer in scene[:2]:
    dx,dy,dw,dh=layer['destination'];region=planes[0 if layer['id']==36 else 1].crop((dx,dy,dx+dw,dy+dh))
    if layer['opacity']!=1:region.putalpha(region.getchannel('A').point(lambda a:round(a*layer['opacity'])))
    full=Image.new('RGBA',expected.size);full.paste(region,(dx,dy));expected=Image.alpha_composite(expected.convert('RGBA'),full).convert('RGB')
   from PIL import ImageChops
   inv=ImageChops.invert(hmi.getchannel('A'));expected=Image.merge('RGB',tuple(ImageChops.add(src,ImageChops.multiply(dst,inv))for src,dst in zip(hmi.split()[:3],expected.split())))
   png,proof=reader.sample({},image_format='PNG');assert Image.open(io.BytesIO(png)).tobytes()==expected.tobytes()
   assert proof['pixel_buffer_sha256']==hashlib.sha256(expected.tobytes('raw','BGRX')).hexdigest()
  reader.scene=lambda:scene[2:]
  png,proof=reader.sample({},image_format='PNG');assert Image.open(io.BytesIO(png)).tobytes()==hmi.convert('RGB').tobytes()
 print('NATIVE_SCANOUT_RASTER_PASS fragmented-pages=exact mapping-change=rejected EL0=preserved clipped-alpha=exact frame-change=visible HMI-change=visible')
except Exception as error:
 print('NATIVE_SCANOUT_RASTER_FAIL '+str(error));raise SystemExit(2)
