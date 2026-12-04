import ctypes
import os
import threading
from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=1)
def process_api():
    lib=ctypes.CDLL('/usr/lib/libproc.dylib')
    lib.proc_pidpath.argtypes=[ctypes.c_int,ctypes.c_void_p,ctypes.c_uint32]
    lib.proc_pidpath.restype=ctypes.c_int
    return lib


@lru_cache(maxsize=1)
def argument_api():
    lib=ctypes.CDLL(None,use_errno=True)
    call=lib.sysctl
    call.argtypes=[ctypes.POINTER(ctypes.c_int),ctypes.c_uint,ctypes.c_void_p,ctypes.POINTER(ctypes.c_size_t),ctypes.c_void_p,ctypes.c_size_t]
    call.restype=ctypes.c_int
    return call


_argument_storage=threading.local()


def executable(pid):
    lib=process_api()
    buf=ctypes.create_string_buffer(4096)
    if lib.proc_pidpath(pid,buf,len(buf))<=0:raise ProcessLookupError(pid)
    return Path(os.fsdecode(buf.value)).resolve(strict=True)


def alive(pid):
    try:os.kill(pid,0);return True
    except ProcessLookupError:return False


def arguments(pid):
    import struct
    if type(pid)is not int or pid<=1:raise ValueError('Invalid process identity')
    call=argument_api()
    buf=getattr(_argument_storage,'buffer',None)
    if buf is None:
        buf=ctypes.create_string_buffer(1<<20)
        _argument_storage.buffer=buf
    mib=(ctypes.c_int*3)(1,49,pid);size=ctypes.c_size_t(len(buf))
    if call(mib,3,buf,ctypes.byref(size),None,0):raise ProcessLookupError(pid,os.strerror(ctypes.get_errno()))
    raw=buf.raw[:size.value];argc=struct.unpack_from('i',raw)[0]
    if not 0<argc<65536:raise ValueError('Native process argument count differs')
    at=raw.index(b'\0',4)+1
    while at<len(raw)and raw[at]==0:at+=1
    values=raw[at:].split(b'\0')[:argc]
    if len(values)!=argc or not values[0]:raise ValueError('Native process arguments incomplete')
    return [os.fsdecode(x)for x in values]
