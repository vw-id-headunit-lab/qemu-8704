from pathlib import Path
import hashlib,importlib.util,json,math,struct,sys,tempfile
from unittest.mock import patch
root=Path(__file__).resolve().parents[1]
source=Path(sys.argv[1]) if len(sys.argv)>1 else root/'src/hvf_bench/guest/navigation-motion.py'
config=Path(sys.argv[2]) if len(sys.argv)>2 else root/'var/hvf/navigation-simulation.json'
try:
 spec=json.loads(config.read_bytes());assert spec['mode']=='virtual-road-shuttle'and spec['city']=='南京'and spec['source']['ref']=='G42'
 assert spec['source']['roads']==['沪蓉高速'] and len(spec['points'])>=20 and spec['points'][0]!=spec['points'][-1]
 load=importlib.util.spec_from_file_location('shuttle',source);mod=importlib.util.module_from_spec(load);load.loader.exec_module(mod);route=mod.RoadLoop(spec);assert route.shuttle and 7000<route.length<9000 and route.hz==5 and route.speed==10
 L=route.length
 for frac in [0,.001,.1,.5,.999,1]:
  a=route.sample(frac*L/route.speed);b=route.sample((2-frac)*L/route.speed)
  assert route.distance((a['longitude'],a['latitude']),(b['longitude'],b['latitude']))<1e-5
  if 0<frac<1:assert abs((b['heading_deg']-a['heading_deg'])%360-180)<1e-5
 for t in [0,L/route.speed,2*L/route.speed,3*L/route.speed,4*L/route.speed]:
  a,b=route.sample(max(0,t-.01)),route.sample(t+.01)
  assert route.distance((a['longitude'],a['latitude']),(b['longitude'],b['latitude']))<=route.speed*.02+.001
  assert math.isfinite(b['heading_deg']) and b['reflection_is_virtual']
 for i in range(20000):
  t=i*.2;a,b=route.sample(t),route.sample(t+.2)
  assert route.distance((a['longitude'],a['latitude']),(b['longitude'],b['latitude']))<=2.001
  assert b['travelled_m']>=a['travelled_m'] and 0<=b['distance_m']<=L and 0<=b['heading_deg']<360
 class Clock:
  now=0.;sleeps=0
  def monotonic(self):return self.now
  def time(self):return 1700000000+self.now
  def sleep(self,dt):
   assert dt>0;self.now+=dt;self.sleeps+=1
   if self.sleeps==3:self.now=L/route.speed+.2
   if self.sleeps==6:self.now=2*L/route.speed+.2
 clock=Clock();samples=[];handlers={};original=mod.atomic_write
 with tempfile.TemporaryDirectory(prefix='g42-shuttle-check-')as tmp:
  d=Path(tmp);cfg=d/'route.json';cfg.write_bytes(config.read_bytes());frame=d/'gnss.bin';frame.write_bytes(bytes(847))
  def write(path,data):
   original(path,data)
   if str(path).endswith('simulation-state.json'):
    x=json.loads(data)
    if x['running']:
     packet=frame.read_bytes();assert len(packet)==847
     lat,lon,alt,heading,speed=struct.unpack_from('<iiiiI',packet,37)
     assert (lat,lon,heading,speed)==(round(x['latitude']*1e7),round(x['longitude']*1e7),round(x['heading_deg']*1000),1000)
     assert x['mode']=='virtual-road-shuttle';samples.append(x)
     if len(samples)==9:handlers[mod.signal.SIGTERM](mod.signal.SIGTERM,None)
  with patch.object(mod,'time',clock),patch.object(mod,'atomic_write',write),patch.object(mod.signal,'signal',lambda n,h:handlers.update({n:h})),patch.object(mod.sys,'argv',[str(source),str(cfg),str(frame)]):mod.main()
  assert {x['direction']for x in samples}=={'outbound','inbound'} and samples[-1]['lap']==1
  assert not(d/'motion.lock').exists() and struct.unpack_from('<Q',frame.read_bytes())[0]==0
 print('G42_SHUTTLE_PASS '+json.dumps(dict(one_way_m=L,round_trip_m=2*L,geometry_points=len(route.points),hz=route.hz,speed_mps=route.speed,wire_bytes=847,directions=['outbound','inbound'],endpoint_continuity=True,stall_skips_no_clock_reset=True,source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),scope='virtual reflection on captured G42 geometry; not native road matching or legal U-turn'),ensure_ascii=False));exit_code=0
except Exception as e:print('G42_SHUTTLE_FAIL '+type(e).__name__+': '+str(e));exit_code=2
raise SystemExit(exit_code)
