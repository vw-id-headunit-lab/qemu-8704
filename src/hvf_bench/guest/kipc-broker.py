from pathlib import Path
import errno,json,os,socket,struct,sys,threading

MAX_PAYLOAD=0x6800
MAX_DESTINATIONS=128

def channel_valid(value):return (1<=value<=54 or 1001<=value<=1021)and value!=1016
def requires_native_backend(value):return 55<=value<=63 or value==1016

class Broker:
    def __init__(self,path):
        self.path=Path(path);self.lock=threading.RLock();self.next_id=1;self.entries={};self.channels={};self.counts=dict(registered=0,routed=0,unavailable=0,rejected=0)
    def reply(self,sock,error=0,value=0):sock.sendall(struct.pack('<iQ',error,value))
    def remove(self,key):
        with self.lock:
            entry=self.entries.pop(key,None)
            if entry is None:return
            if self.channels.get(entry['channel'])==key:self.channels.pop(entry['channel'],None)
            try:entry['socket'].shutdown(socket.SHUT_RDWR)
            except OSError:pass
            entry['socket'].close()
    def connection(self,sock):
        key=None;data_connection=False
        try:
            credentials=struct.unpack('3i',sock.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12));raw=sock.recv(65536)
            if raw==struct.pack('<I',1):
                with self.lock:
                    if len(self.entries)>=128:self.reply(sock,errno.ENFILE);return
                    key=self.next_id;self.next_id+=1;self.entries[key]=dict(socket=sock,credentials=credentials,channel=0,control=False)
                data_connection=True;self.reply(sock,0,key)
                while sock.recv(1):raise ValueError('Data connection is receive-only')
                return
            if len(raw)!=12 or struct.unpack_from('<I',raw)[0]!=2:raise ValueError('Invalid control binding')
            requested_key=struct.unpack_from('<Q',raw,4)[0]
            with self.lock:
                entry=self.entries.get(requested_key)
                if entry is None or entry['credentials']!=credentials or entry['control']:self.reply(sock,errno.EACCES);return
                key=requested_key;entry['control']=True
            self.reply(sock)
            while True:
                raw=sock.recv(65536)
                if not raw:break
                if len(raw)<4:raise ValueError('Truncated operation')
                operation=struct.unpack_from('<I',raw)[0]
                with self.lock:
                    entry=self.entries.get(key)
                    if entry is None:self.reply(sock,errno.EBADF);continue
                    if operation==3 and len(raw)==6:
                        channel=struct.unpack_from('<H',raw,4)[0]
                        if requires_native_backend(channel):self.reply(sock,errno.EOPNOTSUPP);continue
                        if not channel_valid(channel):self.reply(sock,errno.EINVAL);continue
                        if entry['channel']not in(0,channel):self.reply(sock,errno.EALREADY);continue
                        if channel in self.channels and self.channels[channel]!=key:self.reply(sock,errno.EADDRINUSE);continue
                        if not entry['channel']:self.counts['registered']+=1
                        entry['channel']=channel;self.channels[channel]=key;self.reply(sock,0,channel);continue
                    if operation!=4 or len(raw)<12:raise ValueError('Unsupported operation')
                    source,count,length=struct.unpack_from('<HHI',raw,4)
                    if not entry['channel']or source!=entry['channel']or not 1<=count<=MAX_DESTINATIONS or length>MAX_PAYLOAD or len(raw)!=12+2*count+length:raise ValueError('Invalid original packet')
                    targets=struct.unpack_from('<'+'H'*count,raw,12)
                    if any(requires_native_backend(target)for target in targets):self.reply(sock,errno.EOPNOTSUPP);continue
                    if any(not channel_valid(target)for target in targets):raise ValueError('Invalid destination')
                    destinations=[self.entries.get(self.channels.get(target))for target in targets]
                    if any(target is None for target in destinations):self.counts['unavailable']+=1;self.reply(sock,errno.ENXIO);continue
                    payload=raw[12+2*count:];failure=0
                    for target,destination in zip(targets,destinations):
                        packet=struct.pack('<HHH',source,target,length)+b'\0'*8+payload
                        try:
                            sent=destination['socket'].send(packet,socket.MSG_DONTWAIT|socket.MSG_NOSIGNAL)
                            if sent!=len(packet):failure=errno.EIO;break
                            self.counts['routed']+=1
                        except OSError as error:failure=error.errno;break
                    self.reply(sock,failure,0 if failure else length)
        except(OSError,ValueError,struct.error):
            with self.lock:self.counts['rejected']+=1
        finally:
            if key is not None:self.remove(key)
            if not data_connection:sock.close()
    def run(self):
        if self.path.exists()or self.path.is_symlink():raise ValueError('Socket path already exists')
        server=socket.socket(socket.AF_UNIX,socket.SOCK_SEQPACKET)
        try:
            server.bind(str(self.path));self.path.chmod(0o660);server.listen(32);print(json.dumps(dict(event='listening',pid=os.getpid(),socket=str(self.path),payload_generation=False)),flush=True)
            while True:
                connection,_=server.accept();threading.Thread(target=self.connection,args=(connection,),daemon=True).start()
        finally:
            server.close();self.path.unlink(missing_ok=True)

if __name__=='__main__':
    if len(sys.argv)!=2:raise SystemExit('usage: kipc-broker.py SOCKET_PATH')
    Broker(sys.argv[1]).run()
