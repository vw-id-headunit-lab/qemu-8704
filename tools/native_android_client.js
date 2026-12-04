const nativeFrame=document.getElementById('android-frame');
let androidPointer=null,androidInputReady=false,androidTouchId=0,androidInFlight=null,androidQueue=[],androidHeldTimer=null;
let androidDisplay='main',androidFrameDisplay=null,androidFrameUrl=null,androidFrameEpoch=null,androidGeneration=0,androidSocket=null,androidRetry=null;
function clearAndroidFrame(){androidFrameEpoch=null;androidFrameDisplay=null;nativeFrame.hidden=true;nativeFrame.removeAttribute('src');if(androidFrameUrl)URL.revokeObjectURL(androidFrameUrl);androidFrameUrl=null}
function resetAndroidTouch(){
 androidInputReady=false;androidPointer=null;androidQueue=[];androidInFlight=null;if(androidHeldTimer!==null)clearInterval(androidHeldTimer);androidHeldTimer=null;
 if(androidTouchBusy)setAndroidControlsBusy(false);
}
function stopAndroidLive(){
 resetAndroidTouch();
 if(androidRetry!==null)clearTimeout(androidRetry);androidRetry=null;
 const socket=androidSocket;androidSocket=null;if(socket)socket.close();androidFrameEpoch=null;
}
async function refreshFrame(){
 if(!displayEnabled.android||androidSocket)return;
 const generation=androidGeneration,display=androidDisplay,socket=new WebSocket((location.protocol==='https:'?'wss:':'ws:')+'//'+location.host+'/api/android-live?display='+encodeURIComponent(display));
 androidSocket=socket;socket.binaryType='arraybuffer';let epoch=null;
 socket.onopen=()=>socket.send(JSON.stringify({type:'auth',token}));
 socket.onmessage=async event=>{
  if(socket!==androidSocket||generation!==androidGeneration)return;
  if(typeof event.data==='string'){
   const message=JSON.parse(event.data);
   if(message.type==='ready'){clearAndroidFrame();epoch=message.epoch;androidInputReady=false;}
   else if(message.type==='metrics'&&message.epoch===epoch){androidInputReady=message.input_ready===true;drainAndroidTouch();}
   else if(message.type==='touch-ack'&&androidInFlight&&message.id===androidInFlight.id){const up=androidInFlight.event[0]==='up';androidInFlight=null;if(up&&!androidPointer&&!androidQueue.length)setAndroidControlsBusy(false);drainAndroidTouch();}
   else if(message.type==='touch-error'){document.getElementById('android-output').textContent='安卓触控：'+message.error;socket.close();}
   else if(message.type==='frame-error')document.getElementById('android-output').textContent=message.error;
   return;
  }
  let url=null;
  try{
   const view=new DataView(event.data),length=view.getUint32(0);
   if(length<=0||length>8192||4+length>=event.data.byteLength)throw Error('Android 原生帧封装错误');
   const meta=JSON.parse(new TextDecoder().decode(new Uint8Array(event.data,4,length)));
   if(meta.epoch!==epoch||meta.source!==(display==='main'?'original_android_HVF_HWC_client_target/main':'original_android_native_HWC_client_target/'+display)||meta.width!==1920||meta.height!==1080||meta.mime!=='image/jpeg')throw Error('Android 原生帧来源不匹配');
   url=URL.createObjectURL(new Blob([event.data.slice(4+length)],{type:meta.mime}));const probe=new Image();probe.src=url;await probe.decode();
   if(socket!==androidSocket||generation!==androidGeneration||display!==androidDisplay||!displayEnabled.android)return;
   const previous=androidFrameUrl;androidFrameUrl=url;nativeFrame.src=url;url=null;await nativeFrame.decode();if(previous)URL.revokeObjectURL(previous);nativeFrame.hidden=false;await new Promise(requestAnimationFrame);
   if(socket!==androidSocket||generation!==androidGeneration)return;
   androidFrameEpoch=epoch;androidFrameDisplay=display;
   socket.send(JSON.stringify({type:'frame-ack',id:meta.id}));
  }catch(error){document.getElementById('android-output').textContent='安卓画面：'+error.message;socket.close();}
  finally{if(url)URL.revokeObjectURL(url);}
 };
 socket.onclose=async event=>{
  if(socket!==androidSocket)return;resetAndroidTouch();androidSocket=null;androidFrameEpoch=null;
  if(event.code===1008){try{await refreshConsoleToken();}catch(error){document.getElementById('android-output').textContent=error.message;}}
  if(displayEnabled.android)androidRetry=setTimeout(()=>{androidRetry=null;refreshFrame();},300);
 };
 socket.onerror=()=>socket.close();
}
function androidPoint(event,rect){return[Math.max(0,Math.min(1919,Math.floor((event.clientX-rect.left)*1920/rect.width))),Math.max(0,Math.min(1079,Math.floor((event.clientY-rect.top)*1080/rect.height)))]}
function drainAndroidTouch(){
 if(androidInFlight||!androidQueue.length||!androidInputReady||!androidFrameEpoch||!androidSocket||androidSocket.readyState!==WebSocket.OPEN)return;
 const item=androidQueue.shift();androidInFlight={id:++androidTouchId,event:item.event};
 androidSocket.send(JSON.stringify({type:'touch',id:androidInFlight.id,epoch:item.epoch,events:[item.event]}));
}
function queueAndroidTouch(event,epoch){
 const last=androidQueue[androidQueue.length-1];
 if(event[0]==='move'&&last&&last.event[0]==='move'&&last.epoch===epoch)last.event=event;else androidQueue.push({event,epoch});
 drainAndroidTouch();
}
function finishAndroidPointer(event){
 if(!androidPointer||(event&&event.pointerId!==androidPointer.id))return;
 const pointer=androidPointer;androidPointer=null;
 if(androidHeldTimer!==null)clearInterval(androidHeldTimer);androidHeldTimer=null;
 const point=event&&event.type==='pointerup'?androidPoint(event,pointer.rect):pointer.last;
 queueAndroidTouch(['up',...point],pointer.epoch);
 if(nativeFrame.hasPointerCapture(pointer.id))nativeFrame.releasePointerCapture(pointer.id);
}
nativeFrame.addEventListener('dragstart',event=>event.preventDefault());nativeFrame.addEventListener('contextmenu',event=>event.preventDefault());
nativeFrame.addEventListener('pointerdown',event=>{
 if(!event.isPrimary||event.button!==0||androidPointer||androidTouchBusy||!androidInputReady||!androidFrameEpoch||androidFrameDisplay!==androidDisplay||nativeFrame.hidden)return;
 event.preventDefault();const rect=nativeFrame.getBoundingClientRect(),point=androidPoint(event,rect);
 androidPointer={id:event.pointerId,epoch:androidFrameEpoch,rect,last:point};nativeFrame.setPointerCapture(event.pointerId);setAndroidControlsBusy(true);queueAndroidTouch(['down',...point],androidFrameEpoch);
 androidHeldTimer=setInterval(()=>{if(androidPointer)queueAndroidTouch(['move',...androidPointer.last],androidPointer.epoch)},500);
});
nativeFrame.addEventListener('pointermove',event=>{
 if(!androidPointer||event.pointerId!==androidPointer.id)return;
 event.preventDefault();const point=androidPoint(event,androidPointer.rect);if(point[0]===androidPointer.last[0]&&point[1]===androidPointer.last[1])return;
 androidPointer.last=point;queueAndroidTouch(['move',...point],androidPointer.epoch);
});
nativeFrame.addEventListener('pointerup',event=>{event.preventDefault();finishAndroidPointer(event)});
nativeFrame.addEventListener('pointercancel',finishAndroidPointer);nativeFrame.addEventListener('lostpointercapture',finishAndroidPointer);
window.addEventListener('blur',()=>finishAndroidPointer());
window.addEventListener('pagehide',stopAndroidLive,{once:true});
