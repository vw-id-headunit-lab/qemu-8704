from pathlib import Path
import importlib.util,json,subprocess,sys,tempfile,hashlib,random

R=Path(sys.argv[1]).resolve()if len(sys.argv)>1 else Path.cwd();source=R/'tools/mcu_spi_codec.py'
if not source.is_file():print('MCU_SPI_CODEC_TOOL_ABSENT');raise SystemExit(2)
spec=importlib.util.spec_from_file_location('original_mcu_codec_under_test',source);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
firmware=R/'var/inputs/packages/ICAS3CN_MCU.MCU_2025121-0317/31/mcu_image.bin';raw=firmware.read_bytes();assert hashlib.sha256(raw).hexdigest()==m.FIRMWARE_SHA256
with tempfile.TemporaryDirectory(prefix='meb-mcu-codec-unit-')as directory:
 output=Path(directory)/'run';command=[sys.executable,'-B',str(source),'--firmware',str(firmware),'--output',str(output)];p=subprocess.run(command,capture_output=True,text=True,timeout=30);assert p.returncode==0 and not p.stderr,(p.stdout,p.stderr,p.returncode)
 result=json.loads((output/'result.json').read_text());frame=(output/'unit-frame.bin').read_bytes();assert len(frame)==512
 expected=bytearray((i*17+3)&255 for i in range(512));expected[496:498]=bytes.fromhex('1234');expected[498:500]=bytes.fromhex('4321');expected[510:512]=(sum(expected[:510])&65535).to_bytes(2,'big');assert frame==expected
 assert result['decode']['length']==480 and result['decode']['result']['stopped']=='returned';assert result['original_firmware_unchanged']and not result['original_hardware_or_application_MCU_ready']
 assert result['corrupt_frame']['result']['pc']=='0x10718c8'and result['corrupt_frame']['result']['stopped']=='declared_boundary'
 assert result['unprovided_hardware']['message']=='Unprovided memory read: 0xfbfa4000/4'and result['unprovided_hardware']['last_PC']=='0x10a3c9c'
 stream=result['stream'];rows={r['label']:r for r in stream['rows']};assert stream['synthetic_transport_unit_only']and not stream['MCU_boot_or_business_ready']
 assert rows['cold_first_unescaped_packet']['error']=='Uninitialized mapped memory read: 0x400536a9/1'and rows['cold_first_unescaped_packet']['last_PC']=='0x10c8c5e'
 assert rows['partial_stream_first5bytes']['result']['return_r3']==0 and rows['original_stream_packet']['packet_exact']
 assert rows['original_modern_header']['header']==dict(source=4,packet_type=0,count=1,destination=56)
 assert rows['original_body_info']['info']==dict(length=13,type=1,opcode=17,flags=34)
 dispatch=rows['actual_destination56_dispatch_boundary'];assert dispatch['result']['pc']=='0x10571e8'and dispatch['no_business_handler_executed'];assert dispatch['descriptor']['source']==4 and dispatch['descriptor']['destination']==56
 queue=rows['actual_consumer_queue_state_boundary'];assert queue['error']=='Uninitialized mapped memory read: 0x4003c95c/2'and queue['last_PC']=='0x1057134'and queue['no_queue_counter_or_business_value_supplied']
 packet=(output/'stream-packet.bin').read_bytes();wire=(output/'stream-wire.bin').read_bytes();frame=(output/'stream-frame.bin').read_bytes();assert len(packet)==26 and sum(packet[:-1])&255==packet[-1]
 oracle=b'.'+b''.join({0x2d:b'-]',0x2e:b'-^',0x3d:b'=]',0x3e:b'=^'}.get(b,bytes([b]))for b in packet)+b'>';assert wire==oracle and len(frame)==512 and frame[:len(wire)]==wire
 assert int.from_bytes(frame[510:512],'big')==sum(frame[:510])&65535
 strict=m.Machine(raw);strict.map(0x50000000,4,initialized=False)
 try:strict.read(0x50000000,1)
 except m.ExecutionBoundary:pass
 else:raise AssertionError('Uninitialized mapped RAM supplied as zero')
 strict.write(0x50000000,b'\x12\x34');assert strict.read(0x50000000,2)==b'\x12\x34'
 try:strict.read(0x50000000,4)
 except m.ExecutionBoundary as e:assert '0x50000002'in str(e)
 else:raise AssertionError('Partially initialized mapped RAM silently completed')
 rng=random.Random(20261128)
 for _ in range(32):
  length=rng.randrange(511);data=bytes(rng.randrange(256)for _ in range(length));cpu=m.Machine(raw);cpu.map(0x50000000,0x1000);cpu.write(0x50000000,data);r=cpu.execute(0x10bed60,[0x50000000,length]);assert r['stopped']=='returned'and r['return_r3']==sum(data)&65535
 changed=bytearray(raw);changed[0x10bed60]^=1
 try:m.Machine(bytes(changed))
 except ValueError:pass
 else:raise AssertionError('Unpinned original firmware accepted')
 assert hashlib.sha256(firmware.read_bytes()).hexdigest()==m.FIRMWARE_SHA256
 print('ORIGINAL_MCU_SPI_CODEC_PASS original_VLE_checksum32vectors=exact construct512bytes=exact parse480bytes=returned corrupt_checksum=original_logging_boundary unknown_MMIO=stopped original_firmware=unchanged stream_SPI_to_destination56=original_dispatch_boundary cold_escape_state=not_supplied receive_queue_state=not_supplied no_MCU_application_ready_claim')
