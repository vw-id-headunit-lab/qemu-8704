from pathlib import Path
import sys,hashlib,json,struct,traceback
R=Path(__file__).resolve().parents[1]
DEPENDENCY=R/'.local/tools/pypcode-3.3.3'
if DEPENDENCY.is_dir():sys.path.insert(0,str(DEPENDENCY))
import pypcode
if pypcode.__version__!='3.3.3':raise RuntimeError('This codec execution tool requires pypcode3.3.3')
FIRMWARE_SHA256='9ded0fc2ca4d187add68ea21a1a02f7290c31729d40a83ea57d4d03844f4bc7a'

class ExecutionBoundary(RuntimeError):pass

class Machine:
 def __init__(self,firmware):
  if hashlib.sha256(firmware).hexdigest()!=FIRMWARE_SHA256:raise ValueError('Original MCU firmware hash differs')
  self.firmware=firmware;self.context=pypcode.Context('PowerPC:BE:32:e200');self.register=bytearray(0x10000);self.memory=[];self.initialized={};self.stack_mapped=False;self.executed=[];self.ram_reads=[];self.ram_writes=[];self.calls=[]
 def map(self,address,size,initialized=True):
  assert size>0 and all(address+size<=a or a+len(b)<=address for a,b in self.memory);self.memory.append((address,bytearray(size)));self.initialized[address]=bytearray([int(initialized)])*size
 def read(self,address,size):
  for a,data in self.memory:
   if a<=address and address+size<=a+len(data):
    known=self.initialized[a][address-a:address-a+size]
    if not all(known):raise ExecutionBoundary('Uninitialized mapped memory read: '+hex(address+known.index(0))+'/'+str(size))
    return bytes(data[address-a:address-a+size])
  if 0x1000000<=address and address+size<=len(self.firmware):return self.firmware[address:address+size]
  raise ExecutionBoundary('Unprovided memory read: '+hex(address)+'/'+str(size))
 def write(self,address,data):
  for a,b in self.memory:
   if a<=address and address+len(data)<=a+len(b):b[address-a:address-a+len(data)]=data;self.initialized[a][address-a:address-a+len(data)]=bytes([1])*len(data);return
  raise ExecutionBoundary('Unprovided memory write: '+hex(address)+'/'+str(len(data)))
 def setreg(self,name,value):
  v=self.context.registers[name];self.register[v.offset:v.offset+v.size]=(value&((1<<(8*v.size))-1)).to_bytes(v.size,'big')
 def reg(self,name):
  v=self.context.registers[name];return int.from_bytes(self.register[v.offset:v.offset+v.size],'big')
 @staticmethod
 def signed(value,size):
  return value-(1<<(8*size))if value&(1<<(8*size-1))else value
 def execute(self,start,args,limit=20000,stop_at=()):
  if not self.stack_mapped:self.map(0x50010000,0x10000);self.stack_mapped=True
  begin=len(self.executed);self.setreg('r1',0x50018000);self.setreg('LR',0xdeadbeec)
  for n,value in enumerate(args,3):self.setreg('r'+str(n),value)
  pc=start
  for _ in range(limit):
   if pc==0xdeadbeec:return dict(stopped='returned',return_r3=self.reg('r3'),instructions=len(self.executed)-begin)
   if pc in stop_at:return dict(stopped='declared_boundary',pc=hex(pc),return_r3_not_a_return=self.reg('r3'),instructions=len(self.executed)-begin)
   if not 0x1000000<=pc<len(self.firmware)-16:raise ExecutionBoundary('Unprovided instruction address: '+hex(pc))
   tx=self.context.translate(self.firmware[pc:pc+16],pc,max_instructions=1);ops=tx.ops;assert ops and ops[0].opcode.name=='IMARK';next_pc=pc+ops[0].inputs[0].size;unique={};index=0;self.executed.append(pc)
   def value(node):
    name=node.space.name
    if name=='const':return node.offset
    if name=='register':return int.from_bytes(self.register[node.offset:node.offset+node.size],'big')
    if name=='unique':return int.from_bytes(bytes(unique[node.offset+i]for i in range(node.size)),'big')
    raise ExecutionBoundary('Unsupported value space: '+name)
   def put(node,v):
    b=(v&((1<<(node.size*8))-1)).to_bytes(node.size,'big')
    if node.space.name=='register':self.register[node.offset:node.offset+node.size]=b
    elif node.space.name=='unique':unique.update({node.offset+i:x for i,x in enumerate(b)})
    else:raise ExecutionBoundary('Unsupported write space: '+node.space.name)
   while index<len(ops):
    op=ops[index];name=op.opcode.name;nodes=op.inputs
    if name=='IMARK':index+=1;continue
    if name in ['BRANCH','CBRANCH','CALL','BRANCHIND','CALLIND','RETURN']:
     if name=='CBRANCH'and not value(nodes[1]):index+=1;continue
     target=nodes[0]
     if target.space.name=='const':index+=self.signed(target.offset,target.size);continue
     next_pc=target.offset if target.space.name=='ram'else value(target)
     if name.startswith('CALL'):self.calls.append(dict(site=hex(pc),target=hex(next_pc)))
     break
    if name=='LOAD':
     assert nodes[0].getSpaceFromConst().name=='ram';address=value(nodes[1]);put(op.output,int.from_bytes(self.read(address,op.output.size),'big'));self.ram_reads.append((address,op.output.size));index+=1;continue
    if name=='STORE':
     assert nodes[0].getSpaceFromConst().name=='ram';address=value(nodes[1]);self.write(address,value(nodes[2]).to_bytes(nodes[2].size,'big'));self.ram_writes.append((address,nodes[2].size));index+=1;continue
    v=[value(n)for n in nodes];sv=[self.signed(a,n.size)for a,n in zip(v,nodes)]
    if name in ['COPY','INT_ZEXT']:result=v[0]
    elif name=='INT_SEXT':result=sv[0]
    elif name=='INT_ADD':result=v[0]+v[1]
    elif name=='INT_SUB':result=v[0]-v[1]
    elif name=='INT_MULT':result=v[0]*v[1]
    elif name=='INT_AND':result=v[0]&v[1]
    elif name=='INT_OR':result=v[0]|v[1]
    elif name=='INT_XOR':result=v[0]^v[1]
    elif name=='INT_LEFT':result=v[0]<<v[1]
    elif name=='INT_RIGHT':result=v[0]>>v[1]
    elif name=='INT_SRIGHT':result=sv[0]>>v[1]
    elif name=='INT_EQUAL':result=int(v[0]==v[1])
    elif name=='INT_NOTEQUAL':result=int(v[0]!=v[1])
    elif name=='INT_LESS':result=int(v[0]<v[1])
    elif name=='INT_LESSEQUAL':result=int(v[0]<=v[1])
    elif name=='INT_SLESS':result=int(sv[0]<sv[1])
    elif name=='INT_SLESSEQUAL':result=int(sv[0]<=sv[1])
    elif name=='INT_CARRY':result=int(v[0]+v[1]>=(1<<(nodes[0].size*8)))
    elif name=='INT_SCARRY':result=int(not-(1<<(nodes[0].size*8-1))<=sv[0]+sv[1]<(1<<(nodes[0].size*8-1)))
    elif name=='INT_SBORROW':result=int(not-(1<<(nodes[0].size*8-1))<=sv[0]-sv[1]<(1<<(nodes[0].size*8-1)))
    elif name=='BOOL_NEGATE':result=int(not v[0])
    elif name=='BOOL_AND':result=int(bool(v[0])and bool(v[1]))
    elif name=='BOOL_OR':result=int(bool(v[0])or bool(v[1]))
    elif name=='BOOL_XOR':result=int(bool(v[0])!=bool(v[1]))
    elif name=='SUBPIECE':result=v[0]>>(8*v[1])
    elif name=='PIECE':result=(v[0]<<(8*nodes[1].size))|v[1]
    elif name=='INT_NEGATE':result=~v[0]
    elif name=='INT_2COMP':result=-v[0]
    else:raise ExecutionBoundary('Unsupported p-code operation: '+name+' at '+hex(pc))
    put(op.output,result);index+=1
   pc=next_pc
  raise ExecutionBoundary('Instruction limit reached')

def exercise_stream(firmware,output):
 raw=firmware;rows=[];output=Path(output)
 def machine():
  c=Machine(raw);c.map(0x50000000,0x10000);c.map(0x400536a8,0x10,initialized=False);c.map(0x4008b75b,0x209a,initialized=False);c.map(0x4008d7f5,0x209d,initialized=False);r=c.execute(0x10c8b48,[]);rows.append(dict(label='original_stream_init',result=r));return c
 def encode(c,payload):
  c.write(0x50000000,payload);c.write(0x50000200,len(payload).to_bytes(4,'big'));r=c.execute(0x10c8ccc,[0,0x50000000,0x50000200]);n=int.from_bytes(c.read(0x50000200,4),'big');return r,c.read(r['return_r3'],n)
 def feed(c,data):
  c.write(0x50001000,data);c.write(0x50000300,(0x50001000).to_bytes(4,'big'));c.write(0x50000304,len(data).to_bytes(4,'big'));r=c.execute(0x10c8b7a,[0x50000300,0x50000304,0x50000308]);return r
 app_data=b'UNIT_ONLY.>-=';body=bytes([1,0x11,0x22])+app_data;inner=struct.pack('>HHH',4,56,len(body))+body;packet=bytes([0xaa])+len(inner).to_bytes(2,'big')+inner;packet+=bytes([sum(packet)&255]);cold=machine();_,coldwire=encode(cold,packet)
 try:feed(cold,coldwire)
 except ExecutionBoundary as e:rows.append(dict(label='cold_first_unescaped_packet',error=str(e),last_PC=hex(cold.executed[-1])));assert '0x400536a9'in str(e)
 else:raise AssertionError('Uninitialized escape state was silently supplied')
 cpu=machine()
 try:
  warmup=bytes.fromhex('2d2e3d3e00112233445566');r,wire=encode(cpu,warmup);r=feed(cpu,wire);assert cpu.read(r['return_r3'],int.from_bytes(cpu.read(0x50000308,4),'big'))==warmup;rows.append(dict(label='explicit_escaped_transport_warmup',input_hex=warmup.hex(),result=r,not_production_boot_input=True))
  r,wire=encode(cpu,packet);oracle=b'.'+b''.join({0x2d:b'-]',0x2e:b'-^',0x3d:b'=]',0x3e:b'=^'}.get(b,bytes([b]))for b in packet)+b'>';assert wire==oracle;rows.append(dict(label='original_wire_encoder',result=r,wire_hex=wire.hex(),packet_hex=packet.hex()))
  cpu.write(0x50002000,wire+bytes(512-len(wire)));r=cpu.execute(0x10bed78,[0x50002000,0x50000310,0x1234,0x4321]);frame=cpu.read(0x50002000,512);cpu.write(0x50000310,(512).to_bytes(4,'big'));r=cpu.execute(0x10bed98,[0x50002000,0x50000310,0x50000314,0x50000316]);assert int.from_bytes(cpu.read(0x50000310,4),'big')==480;frame_data=cpu.read(r['return_r3'],480);rows.append(dict(label='original_SPI_to_stream',result=r,wire_bytes=512,returned_bytes=480))
  r=feed(cpu,frame_data[:5]);assert r['return_r3']==0;rows.append(dict(label='partial_stream_first5bytes',result=r))
  r=feed(cpu,frame_data[5:]);assert r['return_r3']!=0;packet_ptr=r['return_r3'];packet_length=int.from_bytes(cpu.read(0x50000308,4),'big');assert cpu.read(packet_ptr,packet_length)==packet;rows.append(dict(label='original_stream_packet',result=r,length=packet_length,packet_exact=True,remaining_padding=int.from_bytes(cpu.read(0x50000304,4),'big')))
  remainder=cpu.execute(0x10c8b7a,[0x50000300,0x50000304,0x50000308]);assert remainder['return_r3']==0 and int.from_bytes(cpu.read(0x50000304,4),'big')==0
  cpu.write(0x50000320,packet_length.to_bytes(4,'big'));r=cpu.execute(0x10c86f0,[0x50000400,packet_ptr,0x50000320]);body_ptr=r['return_r3'];assert body_ptr==packet_ptr+9;header=dict(source=int.from_bytes(cpu.read(0x50000400,2),'big'),packet_type=cpu.read(0x50000402,1)[0],count=int.from_bytes(cpu.read(0x50000404,2),'big'),destination=int.from_bytes(cpu.read(0x50000406,2),'big'));assert header==dict(source=4,packet_type=0,count=1,destination=56);rows.append(dict(label='original_modern_header',result=r,header=header))
  length=int.from_bytes(cpu.read(0x50000320,4),'big');r=cpu.execute(0x10c8ad6,[body_ptr,0x50000480,length]);data_ptr=r['return_r3'];assert cpu.read(data_ptr,len(app_data))==app_data;info=dict(length=int.from_bytes(cpu.read(0x50000480,2),'big'),type=cpu.read(0x50000482,1)[0],opcode=cpu.read(0x50000483,1)[0],flags=cpu.read(0x50000484,1)[0]);assert info==dict(length=len(app_data),type=1,opcode=0x11,flags=0x22);rows.append(dict(label='original_body_info',result=r,info=info))
  cpu.map(0x4005fbe8,1,initialized=False);cpu.write(0x4005fbe8,b'\1');r=cpu.execute(0x103ca7c,[0x50000400,0x50000480,data_ptr],stop_at=[0x10571e8]);assert r['stopped']=='declared_boundary';descriptor=cpu.reg('r3');actual=dict(source=int.from_bytes(cpu.read(descriptor,2),'big'),destination=int.from_bytes(cpu.read(descriptor+2,2),'big'),length=int.from_bytes(cpu.read(descriptor+4,2),'big'),type=cpu.read(descriptor+6,1)[0],opcode=cpu.read(descriptor+7,1)[0],flags=cpu.read(descriptor+8,1)[0],data_pointer=hex(int.from_bytes(cpu.read(descriptor+12,4),'big')));assert actual==dict(source=4,destination=56,length=len(app_data),type=1,opcode=0x11,flags=0x22,data_pointer=hex(data_ptr));assert 0x103ca32 in cpu.executed and 0x103b9c8 in cpu.executed;rows.append(dict(label='actual_destination56_dispatch_boundary',result=r,descriptor=actual,wire_mode_fixture=dict(address='0x4005fbe8',value=1,meaning='Explicit wire-format mode15 parser unit parameter; not hardware readiness'),no_business_handler_executed=True))
  cpu.write(0x50000600,cpu.read(descriptor,16));cpu.map(0x4003c95a,4,initialized=False);before_queue=len(cpu.executed)
  try:cpu.execute(0x10571e8,[0x50000600])
  except ExecutionBoundary as e:
   error=str(e);assert error=='Uninitialized mapped memory read: 0x4003c95c/2';assert cpu.executed[-1]==0x1057134
   rows.append(dict(label='actual_consumer_queue_state_boundary',error=error,last_PC=hex(cpu.executed[-1]),instructions=len(cpu.executed)-before_queue,descriptor_copy='Exact original parsed descriptor copied out of prior unit call stack',no_queue_counter_or_business_value_supplied=True))
  else:raise AssertionError('Unknown original receive-queue state silently initialized')
  status=0
 except BaseException as e:rows.append(dict(label='concrete_execution_error',error=str(e),type=type(e).__name__,last_PC=hex(cpu.executed[-1]),traceback=traceback.format_exc()));status=1
 out=dict(source_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),rows=rows,frame_sha256=hashlib.sha256(frame).hexdigest()if'frame'in locals()else None,existing_original_firmware_unchanged=hashlib.sha256(raw).hexdigest()==FIRMWARE_SHA256,synthetic_transport_unit_only=True,MCU_boot_or_business_ready=False)
 out['original_function_spans']={hex(a):dict(bytes=z,sha256=hashlib.sha256(raw[a:a+z]).hexdigest())for a,z in [(0x10c8b48,0x32),(0x10c8ccc,0x78),(0x10c8b7a,0x152),(0x10c86f0,0x146),(0x10c8ad6,0x72),(0x103ca7c,0x9e),(0x103c9f4,0x88),(0x103b9c8,0x66),(0x10571e8,0x66),(0x1057116,0xd0)]}
 out['conditions']='Original initializer executed over uninitialized mapped globals; first escaped transport-only fixture makes escape byte known through original instructions. Wire-mode15 is a declared parser input. This does not initialize or start a production MCU.'
 (output/'stream-result.json').write_text(json.dumps(out,indent=2)+'\n')
 if status:raise ExecutionBoundary('Original stream fixture failed: '+rows[-1].get('error','unknown'))
 (output/'stream-frame.bin').write_bytes(frame);(output/'stream-wire.bin').write_bytes(wire);(output/'stream-packet.bin').write_bytes(packet)
 return out

def exercise(firmware,output):
 firmware=Path(firmware).resolve();raw=firmware.read_bytes()
 if hashlib.sha256(raw).hexdigest()!=FIRMWARE_SHA256:raise ValueError('Original MCU firmware hash differs')
 output=Path(output).resolve();output.mkdir(parents=True)
 checksum=[];payload=bytes((i*17+3)&255 for i in range(512))
 for length in [0,1,17,480,496,510]:
  m=Machine(raw);m.map(0x50000000,0x1000);m.write(0x50000000,payload);r=m.execute(0x10bed60,[0x50000000,length]);assert r['return_r3']==sum(payload[:length])&65535;checksum.append(dict(length=length,observed=r['return_r3'],oracle=sum(payload[:length])&65535,instructions=r['instructions']))
 m=Machine(raw);m.map(0x50000000,0x1000);m.write(0x50000000,payload);construct=m.execute(0x10bed78,[0x50000000,0x50000400,0x1234,0x4321]);frame=m.read(0x50000000,512);wire_length=int.from_bytes(m.read(0x50000400,4),'big');assert wire_length==512 and int.from_bytes(frame[496:498],'big')==0x1234 and int.from_bytes(frame[498:500],'big')==0x4321 and int.from_bytes(frame[510:512],'big')==sum(frame[:510])&65535
 n=Machine(raw);n.map(0x50000000,0x1000);n.write(0x50000000,frame);n.write(0x50000400,(512).to_bytes(4,'big'));decode=n.execute(0x10bed98,[0x50000000,0x50000400,0x50000404,0x50000406]);assert decode['return_r3']==0x50000000;assert int.from_bytes(n.read(0x50000400,4),'big')==480;assert n.read(0x50000404,2)==bytes.fromhex('1234')and n.read(0x50000406,2)==bytes.fromhex('4321')
 bad=bytearray(frame);bad[20]^=1;n=Machine(raw);n.map(0x50000000,0x1000);n.write(0x50000000,bad);n.write(0x50000400,(512).to_bytes(4,'big'));rejected=n.execute(0x10bed98,[0x50000000,0x50000400,0x50000404,0x50000406],stop_at=[0x10718c8]);assert rejected['stopped']=='declared_boundary'and rejected['pc']=='0x10718c8'
 hardware=Machine(raw)
 try:hardware.execute(0x10a3c8e,[])
 except ExecutionBoundary as e:boundary=dict(message=str(e),last_PC=hex(hardware.executed[-1]),instructions=len(hardware.executed));assert '0xfbfa4000'in str(e)
 else:raise AssertionError('Unknown peripheral read accepted')
 result=dict(original_firmware=str(firmware),sha256=hashlib.sha256(raw).hexdigest(),source_machine_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),engine='Original e200 VLE instructions translated by pinned SLEIGH and executed by explicit bounded P-code interpreter',initial_state='All CPU register bytes and mapped fixture RAM declared zero; synthetic transport-only payload, sequence0x1234/ack0x4321; no live MCU state or business values',checksum=checksum,construct=dict(result=construct,wire_bytes=wire_length,sequence=0x1234,acknowledgement=0x4321,checksum=int.from_bytes(frame[510:512],'big'),original_call_targets=m.calls),decode=dict(result=decode,returned_pointer='0x50000000',length=480,sequence=0x1234,acknowledgement=0x4321),corrupt_frame=dict(result=rejected,boundary='Original checksum mismatch branch reached logging function. Stopped before executing logger; no return value or successful rejection completion fabricated.'),unprovided_hardware=boundary,original_firmware_unchanged=hashlib.sha256(firmware.read_bytes()).hexdigest()==hashlib.sha256(raw).hexdigest(),original_hardware_or_application_MCU_ready=False)
 result['source_functions']={hex(a):dict(bytes=z,sha256=hashlib.sha256(raw[a:a+z]).hexdigest())for a,z in [(0x10bed60,0x18),(0x10bed78,0x20),(0x10bed98,0x50),(0x10cbab6,0x1a),(0x10cba9c,0x1a)]}
 result['pypcode_version']=pypcode.__version__;result['pypcode_language']='PowerPC:BE:32:e200'
 result['stream']=exercise_stream(raw,output)
 (output/'unit-frame.bin').write_bytes(frame);(output/'result.json').write_text(json.dumps(result,indent=2)+'\n')
 return result

def main():
 import argparse
 parser=argparse.ArgumentParser(description='Execute pinned original MCU SPI codec instructions in bounded fixture RAM')
 parser.add_argument('--firmware',type=Path,default=R/'var/inputs/packages/ICAS3CN_MCU.MCU_2025121-0317/31/mcu_image.bin')
 parser.add_argument('--output',type=Path,required=True)
 args=parser.parse_args();r=exercise(args.firmware,args.output)
 print(json.dumps(dict(output=str(args.output.resolve()),checksum_cases=len(r['checksum']),wire_bytes=r['construct']['wire_bytes'],decode_length=r['decode']['length'],unprovided_hardware=r['unprovided_hardware'],original_firmware_unchanged=r['original_firmware_unchanged'],MCU_application_ready=False,stream_dispatch_boundary='0x10571e8',cold_escape_state='uninitialized_not_supplied')))

if __name__=='__main__':main()
