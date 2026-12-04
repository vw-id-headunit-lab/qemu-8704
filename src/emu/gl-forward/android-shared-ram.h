#include <stddef.h>
#include <stdatomic.h>
#include <sys/mman.h>
#include <time.h>
#define MEB_ANDROID_WIRE_MAGIC UINT64_C(0x315249574247454d)
#ifndef MEB_ANDROID_WIRE_CAPACITY
#define MEB_ANDROID_WIRE_CAPACITY 65536u
#endif
struct MebAndroidWire {
 uint64_t magic;
 uint32_t version,bytes,owner_pid,capacity;
 _Atomic uint32_t ready,closed,tx_head,tx_tail,rx_head,rx_tail;
 uint32_t reserved[4];
 unsigned char tx[MEB_ANDROID_WIRE_CAPACITY],rx[MEB_ANDROID_WIRE_CAPACITY];
};
_Static_assert(offsetof(struct MebAndroidWire,tx)==64,"Android graphics queue header ABI");
__attribute__((visibility("default"))) struct MebAndroidWire *meb_android_gl_wire;
static void meb_wire_reset(void){
 if(meb_android_gl_wire)munmap(meb_android_gl_wire,sizeof(*meb_android_gl_wire));
 meb_android_gl_wire=NULL;
}
static void meb_wire_connect(void){
 struct MebAndroidWire *q=mmap(NULL,sizeof(*q),PROT_READ|PROT_WRITE,MAP_SHARED|MAP_ANONYMOUS|MAP_POPULATE,-1,0);
 if(q==MAP_FAILED)abort();
 q->magic=MEB_ANDROID_WIRE_MAGIC;q->version=1;q->bytes=sizeof(*q);q->owner_pid=(uint32_t)getpid();q->capacity=MEB_ANDROID_WIRE_CAPACITY;
 atomic_thread_fence(memory_order_release);meb_android_gl_wire=q;
 while(!atomic_load_explicit(&q->ready,memory_order_acquire)){if(atomic_load_explicit(&q->closed,memory_order_acquire))abort();usleep(1000);}
}
static long meb_wire_send(const void *data,unsigned long length){
 struct MebAndroidWire *q=meb_android_gl_wire;if(!q||q->owner_pid!=(uint32_t)getpid()||atomic_load_explicit(&q->closed,memory_order_acquire)){errno=EPIPE;return -1;}
 uint32_t head=atomic_load_explicit(&q->tx_head,memory_order_relaxed),tail=atomic_load_explicit(&q->tx_tail,memory_order_acquire),used=head-tail;
 if(used>MEB_ANDROID_WIRE_CAPACITY){errno=EPROTO;return -1;}
 if(used==MEB_ANDROID_WIRE_CAPACITY){usleep(1000);errno=EINTR;return -1;}
 unsigned n=length<MEB_ANDROID_WIRE_CAPACITY-used?length:MEB_ANDROID_WIRE_CAPACITY-used,at=head&(MEB_ANDROID_WIRE_CAPACITY-1);
 if(n>MEB_ANDROID_WIRE_CAPACITY-at)n=MEB_ANDROID_WIRE_CAPACITY-at;
 memcpy(q->tx+at,data,n);atomic_store_explicit(&q->tx_head,head+n,memory_order_release);return n;
}
static long meb_wire_recv(void *data,unsigned long length){
 struct MebAndroidWire *q=meb_android_gl_wire;if(!q||q->owner_pid!=(uint32_t)getpid()){errno=EPIPE;return -1;}
 uint32_t head=atomic_load_explicit(&q->rx_head,memory_order_acquire),tail=atomic_load_explicit(&q->rx_tail,memory_order_relaxed),used=head-tail;
 if(used>MEB_ANDROID_WIRE_CAPACITY){errno=EPROTO;return -1;}
 if(!used){if(atomic_load_explicit(&q->closed,memory_order_acquire)){errno=EPIPE;return -1;}usleep(1000);errno=EINTR;return -1;}
 unsigned n=length<used?length:used,at=tail&(MEB_ANDROID_WIRE_CAPACITY-1);if(n>MEB_ANDROID_WIRE_CAPACITY-at)n=MEB_ANDROID_WIRE_CAPACITY-at;
 memcpy(data,q->rx+at,n);atomic_store_explicit(&q->rx_tail,tail+n,memory_order_release);return n;
}

__attribute__((visibility("default"))) const char *meb_android_graphics_backend(void){return "host-Metal-owned-shared-RAM-v1";}
