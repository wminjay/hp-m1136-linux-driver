#define _DEFAULT_SOURCE 1
#define _DARWIN_C_SOURCE 1
#include "scanner_mapped_owner.h"
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <stdatomic.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/socket.h>
#include <sys/wait.h>
#include <unistd.h>
#define MAGIC 0x4d4d0001u
#define COMMAND 0x4d4d4301u
#define REPLY 0x4d4d5201u
struct mm_shared { _Atomic uint32_t published; unsigned char bytes[MM_BYTES]; };
/* One live owner per executable prevents a second worker inheriting another
 * owner's maps/endpoints. The surrounding executable must also avoid unrelated
 * fork/threads while opening. This is not a sandbox or a ctypes-safe factory. */
static _Atomic(mm_owner *) active_owner;
static uint64_t lease_serial;
struct message { uint32_t magic, sequence, value, held; };
_Static_assert(sizeof(struct message)==16,"local IPC layout");

static int controller(const mm_owner *o) {
    return o && o->magic==MAGIC && getpid()==o->controller && pthread_equal(pthread_self(),o->thread);
}
unsigned mm_lease_count(const mm_owner *o) {
    unsigned n=0;
    if (!controller(o)) return MM_LEASES;
    for (unsigned i=0;i<MM_LEASES;i++) n+=o->leases[i]!=0;
    return n;
}
static int close_one(mm_owner *o,unsigned i) {
    unsigned bit=1u<<i;
    if (o->fd[i]<0) return MM_OK;
    if (o->close_attempted&bit) return MM_STATE;
    o->close_attempted|=bit;
    if (close(o->fd[i])!=0) { o->close_unknown|=bit; o->failed=1; return MM_SYSTEM; }
    o->fd[i]=-1; return MM_OK;
}
static ssize_t send_once(int fd,const void *data,size_t size) {
#ifdef MSG_NOSIGNAL
    return send(fd,data,size,MSG_NOSIGNAL);
#else
    return send(fd,data,size,0); /* SO_NOSIGPIPE installed before fork on Darwin. */
#endif
}
static int receive_full(int fd,void *data,size_t size) {
    size_t offset=0;
    while (offset<size) {
        ssize_t n=recv(fd,(unsigned char *)data+offset,size-offset,0);
        if (n==0) return 0;
        if (n<0) return -1; /* No automatic EINTR retry or invented command. */
        offset+=(size_t)n;
    }
    return 1;
}
static void child_main(mm_owner *o) {
    /* The child must not keep the parent's endpoints alive (EOF lifetime). */
    if (close(o->fd[1]) || close(o->fd[2]) || close(o->fd[5])) _exit(120);
    uint32_t expected=1;
    for (;;) {
        struct message m;
        int rc=receive_full(o->fd[0],&m,sizeof(m));
        if (!rc) _exit(0);
        if (rc<0 || m.magic!=COMMAND || m.sequence!=expected || m.value>255 || m.held>1) _exit(121);
        if (m.held) {
            unsigned char gate;
            rc=receive_full(o->fd[4],&gate,1);
            if (!rc) _exit(0); /* Explicit EOF stops, never performs held fill. */
            if (rc<0 || gate!='G') _exit(122);
        }
        memset(o->map->bytes,(int)m.value,MM_BYTES);
        atomic_store_explicit(&o->map->published,m.sequence,memory_order_release);
        m.magic=REPLY;
        if (send_once(o->fd[3],&m,sizeof(m))!=(ssize_t)sizeof(m)) _exit(123);
        expected++;
        if (!expected) _exit(124);
    }
}
int mm_open(mm_owner *o) {
    if (!o || o->magic) return MM_ARGUMENT;
    mm_owner *empty=NULL;
    if (!atomic_compare_exchange_strong(&active_owner,&empty,o)) return MM_STATE;
    o->magic=MAGIC; o->controller=getpid(); o->thread=pthread_self(); o->child=-1;
    for (unsigned i=0;i<6;i++) o->fd[i]=-1;
    o->map=mmap(NULL,sizeof(*o->map),PROT_READ|PROT_WRITE,MAP_SHARED|MAP_ANONYMOUS,-1,0);
    if (o->map==MAP_FAILED) { o->map=NULL; o->failed=1; return MM_SYSTEM; }
    memset(o->map,0,sizeof(*o->map)); atomic_init(&o->map->published,0);
    if (!atomic_is_lock_free(&o->map->published)) { o->failed=1; return MM_SYSTEM; }
    for (unsigned i=0;i<6;i+=2) {
        if (socketpair(AF_UNIX,SOCK_STREAM,0,&o->fd[i])) { o->failed=1; return MM_SYSTEM; }
        for (unsigned j=i;j<i+2;j++) {
            if (fcntl(o->fd[j],F_SETFD,FD_CLOEXEC)<0) { o->failed=1; return MM_SYSTEM; }
#ifdef SO_NOSIGPIPE
            int yes=1;
            if (setsockopt(o->fd[j],SOL_SOCKET,SO_NOSIGPIPE,&yes,sizeof(yes))) { o->failed=1; return MM_SYSTEM; }
#endif
        }
    }
    o->child=fork();
    if (o->child<0) { o->failed=1; return MM_SYSTEM; }
    if (!o->child) child_main(o);
    /* Changes affect only the parent's VMA/endpoint descriptions. */
    if (mprotect(o->map,sizeof(*o->map),PROT_READ)) { o->failed=1; return MM_SYSTEM; }
    o->readonly=1;
    const unsigned used[]={1,2,5},unused[]={0,3,4};
    for (unsigned i=0;i<3;i++) {
        if (fcntl(o->fd[used[i]],F_SETFL,O_NONBLOCK)<0 || close_one(o,unused[i])!=MM_OK) {
            o->failed=1; return MM_SYSTEM;
        }
    }
    o->opened=1; return MM_OK;
}
int mm_fill(mm_owner *o,unsigned value,int held) {
    if (!controller(o) || !o->opened || o->disposed || o->failed || o->pending || o->stop_attempted || o->reaped || mm_lease_count(o)) return MM_STATE;
    if (value>255 || (held!=0 && held!=1) || o->sequence==UINT32_MAX) return MM_ARGUMENT;
    o->sequence++; o->pending=1; o->acknowledged=0; o->held=(unsigned)held; o->value=value;
    o->gate_attempted=0; o->ack_bytes=0; memset(o->ack,0,sizeof(o->ack));
    struct message m={COMMAND,o->sequence,value,(uint32_t)held};
    if (send_once(o->fd[1],&m,sizeof(m))!=(ssize_t)sizeof(m)) { o->failed=1; return MM_SYSTEM; }
    return MM_OK;
}
int mm_observe(mm_owner *o,unsigned wait_ms) {
    if (!controller(o) || o->disposed || !o->pending || o->failed || wait_ms>50) return MM_STATE;
    struct pollfd p={o->fd[2],POLLIN,0};
    int rc=poll(&p,1,(int)wait_ms);
    if (!rc) return MM_PENDING;
    if (rc<0) { o->failed=1; return MM_SYSTEM; }
    ssize_t n=recv(o->fd[2],o->ack+o->ack_bytes,sizeof(o->ack)-o->ack_bytes,0);
    if (n<0 && (errno==EAGAIN || errno==EWOULDBLOCK)) return MM_PENDING;
    if (n<=0) { o->failed=1; return MM_SYSTEM; }
    o->ack_bytes+=(size_t)n;
    if (o->ack_bytes<sizeof(o->ack)) return MM_PENDING;
    struct message m; memcpy(&m,o->ack,sizeof(m));
    if (m.magic!=REPLY || m.sequence!=o->sequence || m.value!=o->value || m.held!=o->held ||
        atomic_load_explicit(&o->map->published,memory_order_acquire)!=m.sequence) { o->failed=1; return MM_PROTOCOL; }
    o->acknowledged=1; o->pending=0; return MM_OK;
}
int mm_release_test_gate(mm_owner *o) {
    if (!controller(o) || o->failed || o->disposed || !o->pending || !o->held || o->gate_attempted || o->stop_attempted) return MM_STATE;
    o->gate_attempted=1;
    const unsigned char gate='G';
    if (send_once(o->fd[5],&gate,1)!=1) { o->failed=1; return MM_SYSTEM; }
    return MM_OK;
}
int mm_borrow(mm_owner *o,uint64_t *lease) {
    if (!controller(o) || !lease || o->disposed || o->failed || !o->acknowledged || o->pending || o->stop_attempted || o->reaped) return MM_STATE;
    if (o->next_lease==UINT64_MAX || lease_serial==UINT64_MAX) return MM_STATE;
    for (unsigned i=0;i<MM_LEASES;i++) if (!o->leases[i]) {
        o->next_lease=++lease_serial;
        o->leases[i]=o->next_lease; *lease=o->leases[i]; return MM_OK;
    }
    return MM_STATE;
}
static int has_lease(const mm_owner *o,uint64_t lease) {
    if (!lease) return 0;
    for (unsigned i=0;i<MM_LEASES;i++) if (o->leases[i]==lease) return 1;
    return 0;
}
int mm_copy(mm_owner *o,uint64_t lease,size_t offset,void *out,size_t count) {
    if (!controller(o) || o->disposed || !has_lease(o,lease)) return MM_STATE;
    if (!out || offset>MM_BYTES || count>MM_BYTES-offset) return MM_ARGUMENT;
    memcpy(out,o->map->bytes+offset,count); return MM_OK;
}
int mm_return(mm_owner *o,uint64_t lease) {
    if (!controller(o) || o->disposed || !lease) return MM_STATE;
    for (unsigned i=0;i<MM_LEASES;i++) if (o->leases[i]==lease) { o->leases[i]=0; return MM_OK; }
    return MM_STATE;
}
int mm_request_stop(mm_owner *o) {
    if (!controller(o) || o->disposed || o->stop_attempted || o->child<=0) return MM_STATE;
    o->stop_attempted=1;
    /* An explicit shutdown, not a gate release, and not a termination proof. */
    int a=shutdown(o->fd[1],SHUT_WR),b=shutdown(o->fd[5],SHUT_WR);
    if (a || b) { o->failed=1; return MM_SYSTEM; }
    o->stop_returned=1; return MM_OK;
}
int mm_reap(mm_owner *o) {
    if (!controller(o) || o->disposed || o->child<=0) return MM_STATE;
    if (o->reaped) return MM_OK;
    int status=0; pid_t pid=waitpid(o->child,&status,WNOHANG);
    if (!pid) return MM_PENDING;
    if (pid!=o->child) { o->failed=1; return MM_SYSTEM; } /* ECHILD is NOT a receipt. */
    o->wait_status=status; o->status_known=1; o->reaped=1;
    if (!WIFEXITED(status) || WEXITSTATUS(status)!=0 || o->pending) o->failed=1;
    return MM_OK;
}
int mm_dispose(mm_owner *o) {
    if (!controller(o)) return MM_STATE;
    if (o->disposed) return MM_OK;
    if ((o->child>0 && !o->reaped) || mm_lease_count(o)) return MM_STATE;
    if (o->map) {
        if (o->unmap_attempted) return MM_STATE;
        o->unmap_attempted=1;
        if (munmap(o->map,sizeof(*o->map))) { o->unmap_unknown=1; o->failed=1; return MM_SYSTEM; }
        o->map=NULL;
    }
    for (unsigned i=0;i<6;i++) {
        int rc=close_one(o,i);
        if (rc!=MM_OK) return rc; /* Preserve refusal vs a new syscall failure. */
    }
    o->disposed=1;
    atomic_store_explicit(&active_owner,NULL,memory_order_release);
    return MM_OK;
}
