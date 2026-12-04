from pathlib import Path
import json,subprocess,sys

root=Path(sys.argv[1]).resolve()if len(sys.argv)>1 else Path(__file__).resolve().parents[1]
script=(root/'tools/native_center_client.js').read_text()
harness=r'''
const vm=require('node:vm'),assert=require('node:assert/strict'),nodes=new Map();
function node(id){if(!nodes.has(id))nodes.set(id,{style:{},hidden:true,addEventListener(){},removeAttribute(){},decode:async()=>{},hasPointerCapture(){return false}});return nodes.get(id)}
let socket;class WS{static OPEN=1;constructor(){socket=this;this.readyState=1}send(){}close(){}}
const context={token:'fixture',displayEnabled:{center:true},document:{getElementById:node},window:{addEventListener(){}},WebSocket:WS,location:{protocol:'http:',host:'fixture'},Image:class{async decode(){}},Blob,DataView,TextDecoder,Uint8Array,URL:{createObjectURL(){return'blob:fixture'},revokeObjectURL(){}},performance:{now(){return 1}},setTimeout(){},clearTimeout(){},refreshConsoleToken:async()=>'fixture'};
vm.createContext(context);vm.runInContext(SCRIPT,context);
async function message(value){await socket.onmessage({data:JSON.stringify(value)})}
async function frame(epoch){const meta={epoch,source:'original_ILM_native_HWC_and_authenticated_HMI',width:1920,height:1080,mime:'image/jpeg',id:1,guest_pid:19};const header=Buffer.from(JSON.stringify(meta));const packet=Buffer.alloc(4+header.length+1);packet.writeUInt32BE(header.length);header.copy(packet,4);await socket.onmessage({data:packet.buffer.slice(packet.byteOffset,packet.byteOffset+packet.byteLength)})}
(async()=>{
 await message({type:'ready',epoch:'one'});await frame('one');assert.equal(vm.runInContext('centerReady',context),true);
 await message({type:'frame-error',error:'source changed while copying'});assert.equal(vm.runInContext('centerReady',context),false);
 const metrics={type:'metrics',epoch:'one',changed_fps:0,source_changed_fps:{linux:0,android_main:0,avatar:0}};
 await message(metrics);assert.equal(vm.runInContext('centerReady',context),true,'unchanged valid frame must regain input');
 await message({type:'ready',epoch:'two'});await message({...metrics,epoch:'two'});assert.equal(vm.runInContext('centerReady',context),false,'old displayed epoch must not enable input');
 await frame('two');await message({...metrics,epoch:'two'});assert.equal(vm.runInContext('centerReady',context),true);
 console.log('NATIVE_INPUT_RECOVERY_PASS transient-source-error=recovers no-duplicate-frame-needed old-epoch=disabled');
})().catch(error=>{console.error('NATIVE_INPUT_RECOVERY_FAIL '+error.message);process.exitCode=2});
'''.replace('SCRIPT',json.dumps(script))
result=subprocess.run(['node','-e',harness],capture_output=True,text=True);print(result.stdout,end='');print(result.stderr,end='',file=sys.stderr);raise SystemExit(result.returncode)
