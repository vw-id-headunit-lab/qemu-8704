from pathlib import Path
import ast,struct,sys,types
root=Path(sys.argv[1]).resolve()if len(sys.argv)>1 else Path(__file__).resolve().parents[1]
repo=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(repo/'src/emu'))
from vlm_platform import walk_user_4k
try:
 tree=ast.parse((root/'tools/native_android_gl_shared_ram.py').read_text());cls=next(n for n in tree.body if isinstance(n,ast.ClassDef)and n.name=='NativeMemory')
 method=next(n for n in cls.body if isinstance(n,ast.FunctionDef)and n.name=='user_raster');walks=[0]
 def walk(*args):walks[0]+=1;return walk_user_4k(*args)
 env=dict(struct=struct,walk_user_4k=walk);exec(compile(ast.fix_missing_locations(ast.Module(body=[method],type_ignores=[])),'raster-cache','exec'),env)
 data=bytearray(0x20000)
 def put(at,value):struct.pack_into('<Q',data,at,value)
 put(0x1000,0x2003);put(0x2000,0x3003)
 for i,page in enumerate((0x8000,0x9000,0xc000,0xe000)):
  put(0x3000+(4+i)*8,page|0x43);data[page:page+4096]=bytes([i+17])*4096
 reads=[]
 def physical(at,n):reads.append((at,n));return bytes(data[at:at+n])
 m=types.SimpleNamespace(tcr=25,kernel=lambda x:x,read=lambda x:0x1000,physical=physical)
 call=lambda:env['user_raster'](m,1,0x4123,13000)
 expected=b''.join(bytes([i+17])*4096 for i in range(4))[0x123:0x123+13000]
 assert call()==expected;first=walks[0];reads.clear();assert call()==expected
 warm=walks[0]-first;print('raster_warm_page_walks='+str(warm),flush=True)
 assert warm==0,'warm raster repeats page-table walks'
 assert (0x8123,8192-0x123)in reads,'contiguous physical pages not coalesced'
 data[0x8123]=99;assert call()[0]==99,'pixel content cached instead of mapping'
 put(0x3020,0xa043)
 try:call();raise AssertionError('remap not rejected')
 except BlockingIOError:pass
 assert call()[0]==0,'remap cache not rebuilt'
 put(0x3020,0x8003)
 try:call();raise AssertionError('permission change not rejected')
 except BlockingIOError:pass
 try:call();raise AssertionError('non-EL0 page accepted')
 except ValueError:pass
 print('NATIVE_RASTER_CACHE_PASS warm_walks=0 contiguous=coalesced pixels=live remap=rejected_then_rebuilt EL0=preserved')
except Exception as e:print('NATIVE_RASTER_CACHE_FAIL '+str(e));raise SystemExit(2)
