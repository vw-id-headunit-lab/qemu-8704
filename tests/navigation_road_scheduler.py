from pathlib import Path
import importlib.util,json,sys,tempfile,struct,hashlib
from unittest.mock import patch
root=Path(__file__).resolve().parents[1]
source=Path(sys.argv[1]).resolve()if len(sys.argv)>1 else root/'src/hvf_bench/guest/navigation-motion.py'
route_source=Path(sys.argv[2]).resolve()if len(sys.argv)>2 else root/'var/hvf/navigation-simulation.json'
spec=importlib.util.spec_from_file_location('road_clock_under_test',source);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
route_spec=json.loads(route_source.read_bytes());route=module.RoadLoop(route_spec)
class Clock:
    def __init__(self):self.now=0.0;self.sleeps=0
    def monotonic(self):return self.now
    def time(self):return 1700000000.0+self.now
    def sleep(self,duration):
        assert duration>0
        self.now+=duration;self.sleeps+=1
        if self.sleeps==5:self.now+=1.5
clock=Clock();samples=[];handlers={};original=module.atomic_write
with tempfile.TemporaryDirectory(prefix='road-clock-check-')as temporary:
    directory=Path(temporary);config=directory/'route.json';config.write_text(json.dumps(route_spec));frame=directory/'gnss.bin';packet=bytearray(847);packet[32]=1;struct.pack_into('<I',packet,33,3);frame.write_bytes(packet)
    def write(path,data):
        original(path,data)
        if str(path).endswith('simulation-state.json'):
            item=json.loads(data)
            if item.get('running'):
                packet=frame.read_bytes();latitude,longitude=struct.unpack_from('<ii',packet,37)
                assert latitude==round(item['latitude']*1e7)and longitude==round(item['longitude']*1e7)
                assert struct.unpack_from('<I',packet,53)[0]==round(route.speed*100)
                item['tick_s']=struct.unpack_from('<Q',packet)[0]/1e9;samples.append(item)
                if len(samples)==15:handlers[module.signal.SIGTERM](module.signal.SIGTERM,None)
    def signal(number,handler):handlers[number]=handler
    with patch.object(module,'time',clock),patch.object(module,'atomic_write',write),patch.object(module.signal,'signal',signal),patch.object(module.sys,'argv',[str(source),str(config),str(frame)]):module.main()
    packet=frame.read_bytes();assert len(packet)==847 and struct.unpack_from('<I',packet,53)[0]==0 and struct.unpack_from('<Q',packet)[0]==0
    assert not(directory/'motion.lock').exists()
progress=[x.get('travelled_m',x['lap']*route.length+x['distance_m'])for x in samples];expected=[route.speed*(x['tick_s']-samples[0]['tick_s'])for x in samples];errors=[(v-progress[0])-e for v,e in zip(progress,expected)];backwards=[b-a for a,b in zip(progress,progress[1:])if b<a-.001]
report=dict(input='same original847-byte virtual GNSS frame, retained WGS84 road,5Hz and10m/s; inject1.5s scheduler stall at fifth sleep',source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),source=str(source),samples=len(samples),maximum_trajectory_clock_error_m=max(abs(x)for x in errors),backwards_steps_m=backwards,source_coordinate_system=route_spec['coordinate_system'],scope='actual publisher main with deterministic monotonic clock; native live recovery verified separately')
print('ROAD_CLOCK_CONTRACT '+json.dumps(report,ensure_ascii=False));raise SystemExit(0 if report['maximum_trajectory_clock_error_m']<.01 and not backwards else 2)
