const centerFrame=document.getElementById('center-frame'),centerNote=document.getElementById('center-note');
let centerEpoch=null,centerGeneration=0,centerPointer=null,centerPageActive=true,centerSocket=null,centerRetry=null,centerReady=false,centerUrl=null,centerTouchId=0,centerInFlight=null,centerQueue=[],centerTimes=[],centerToken=token,centerDisplayedEpoch=null;
centerFrame.style.touchAction='none';centerFrame.style.userSelect='none';centerFrame.style.webkitUserDrag='none';
function centerPoint(event,rect){return[Math.max(0,Math.min(1919,Math.floor((event.clientX-rect.left)*1920/rect.width))),Math.max(0,Math.min(1079,Math.floor((event.clientY-rect.top)*1080/rect.height)))]}
function drainCenterTouch(){
 if(centerInFlight||!centerQueue.length||!centerEpoch||!centerSocket||centerSocket.readyState!==WebSocket.OPEN)return;
 const item=centerQueue.shift();centerInFlight=++centerTouchId;
 centerSocket.send(JSON.stringify({type:'touch',id:centerInFlight,epoch:item.epoch,events:[item.event]}));
}
function queueCenterTouch(event,epoch){
 const last=centerQueue[centerQueue.length-1];
 if(event[0]==='move'&&last&&last.event[0]==='move'&&last.epoch===epoch)last.event=event;else centerQueue.push({event,epoch});
 drainCenterTouch();
}
function stopCenter(){
 if(centerRetry!==null)clearTimeout(centerRetry);centerRetry=null;centerReady=false;centerPointer=null;centerEpoch=null;centerDisplayedEpoch=null;centerQueue=[];centerInFlight=null;
 const socket=centerSocket;centerSocket=null;if(socket)socket.close();
}
function refreshCenter(){
 if(!centerPageActive||!displayEnabled.center||centerSocket)return;
 const socket=new WebSocket((location.protocol==='https:'?'wss:':'ws:')+'//'+location.host+'/api/native-live');centerSocket=socket;socket.binaryType='arraybuffer';
 socket.onopen=()=>socket.send(JSON.stringify({type:'auth',token:centerToken}));
 socket.onmessage=async event=>{
  if(socket!==centerSocket)return;
  if(typeof event.data==='string'){
   const message=JSON.parse(event.data);
   if(message.type==='ready'){centerEpoch=message.epoch;centerDisplayedEpoch=null;centerReady=false;centerTimes=[];}
   else if(message.type==='metrics'&&message.epoch===centerEpoch){if(centerDisplayedEpoch===centerEpoch&&!centerFrame.hidden){centerReady=true;drainCenterTouch();}const rates=message.source_changed_fps;centerNote.textContent=message.view_mode==='rem'?'原厂工程模式 · 触控可用':'新画面 '+message.changed_fps.toFixed(1)+' FPS · Linux '+rates.linux.toFixed(1)+' · 安卓主屏 '+rates.android_main.toFixed(1)+' · Avatar '+rates.avatar.toFixed(1)+' · 实时触控';}
   else if(message.type==='touch-ack'){if(message.id===centerInFlight){centerInFlight=null;drainCenterTouch();}}
   else if(message.type==='touch-error'){centerNote.textContent='触控：'+message.error;socket.close();}
   else if(message.type==='frame-error'){centerReady=false;centerNote.textContent='主控取帧：'+message.error;}
   return;
  }
  let url=null;
  try{
   const view=new DataView(event.data),length=view.getUint32(0);
   if(length<=0||length>8192||4+length>=event.data.byteLength)throw Error('原生帧封装错误');
   const meta=JSON.parse(new TextDecoder().decode(new Uint8Array(event.data,4,length)));
   if(meta.epoch!==centerEpoch||!['original_HVF_HMI_RFB','original_ILM_native_HWC_and_authenticated_HMI'].includes(meta.source)||meta.width!==1920||meta.height!==1080)throw Error('原生帧来源不匹配');
   url=URL.createObjectURL(new Blob([event.data.slice(4+length)],{type:meta.mime}));
   const probe=new Image();probe.src=url;await probe.decode();
   if(socket!==centerSocket||!displayEnabled.center)return;
   const previous=centerUrl;centerUrl=url;centerFrame.src=url;url=null;await centerFrame.decode();if(previous)URL.revokeObjectURL(previous);
   centerFrame.hidden=false;centerDisplayedEpoch=meta.epoch;centerReady=true;
   socket.send(JSON.stringify({type:'frame-ack',id:meta.id}));
   drainCenterTouch();
  }catch(error){centerReady=false;centerNote.textContent='主控：'+error.message;socket.close();}
  finally{if(url)URL.revokeObjectURL(url);}
 };
 socket.onclose=async event=>{
  if(centerSocket!==socket)return;centerSocket=null;centerReady=false;centerEpoch=null;centerDisplayedEpoch=null;centerPointer=null;centerQueue=[];centerInFlight=null;centerTimes=[];centerNote.textContent='正在重新连接主控…';
  if(event.code===1008){try{centerToken=await refreshConsoleToken();}catch(error){centerNote.textContent='主控连接：'+error.message;}}
  if(centerPageActive&&displayEnabled.center)centerRetry=setTimeout(()=>{centerRetry=null;refreshCenter();},300);
 };
 socket.onerror=()=>socket.close();
}
function setCenterDisplay(enabled){
 centerGeneration++;stopCenter();
 if(enabled)refreshCenter();else{centerFrame.hidden=true;centerFrame.removeAttribute('src');if(centerUrl)URL.revokeObjectURL(centerUrl);centerUrl=null;centerNote.textContent='主控画面已关闭';}
}
function finishCenterPointer(event){
 if(!centerPointer||(event&&event.pointerId!==centerPointer.id))return;
 const pointer=centerPointer;centerPointer=null;
 const point=event&&event.type==='pointerup'?centerPoint(event,pointer.rect):pointer.last;
 queueCenterTouch(['up',...point],pointer.epoch);
 if(centerFrame.hasPointerCapture(pointer.id))centerFrame.releasePointerCapture(pointer.id);
}
centerFrame.addEventListener('dragstart',event=>event.preventDefault());centerFrame.addEventListener('contextmenu',event=>event.preventDefault());
centerFrame.addEventListener('pointerdown',event=>{
 if(!event.isPrimary||event.button!==0||centerPointer||!centerReady||!centerEpoch||centerFrame.hidden)return;
 event.preventDefault();const rect=centerFrame.getBoundingClientRect(),point=centerPoint(event,rect);
 centerPointer={id:event.pointerId,epoch:centerEpoch,rect,last:point};centerFrame.setPointerCapture(event.pointerId);queueCenterTouch(['down',...point],centerEpoch);
});
centerFrame.addEventListener('pointermove',event=>{
 if(!centerPointer||event.pointerId!==centerPointer.id)return;
 event.preventDefault();const point=centerPoint(event,centerPointer.rect);if(point[0]===centerPointer.last[0]&&point[1]===centerPointer.last[1])return;
 centerPointer.last=point;queueCenterTouch(['move',...point],centerPointer.epoch);
});
centerFrame.addEventListener('pointerup',event=>{event.preventDefault();finishCenterPointer(event);});
centerFrame.addEventListener('pointercancel',finishCenterPointer);centerFrame.addEventListener('lostpointercapture',finishCenterPointer);
window.addEventListener('blur',()=>finishCenterPointer());
window.addEventListener('pagehide',()=>{centerPageActive=false;stopCenter();},{once:true});
refreshCenter();
