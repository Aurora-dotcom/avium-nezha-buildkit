#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Exercise Nezha kernel C callbacks with simulated devices on the host."""
import os
import re
import shutil
import subprocess
import argparse
import tempfile
from pathlib import Path

REL = Path('kernel/xiaomi/sm8850-modules/qcom/opensource/camera-kernel')
PRE = r"""
#define _GNU_SOURCE
#include <stdlib.h>
#include <stdbool.h>
#include <assert.h>
#include <errno.h>
#include <stdio.h>
#include <stdint.h>
#include <pthread.h>
#include <sys/types.h>
#include <sys/ioctl.h>
#include <sys/epoll.h>
#include <string.h>
#define __user
typedef unsigned __poll_t;
typedef int poll_table;
struct file { int id; };
struct inode { int unused; };
struct pid { int refs; };
static struct pid ids[16];
static _Thread_local unsigned which;
static _Thread_local unsigned uid_mock = 1047;
static bool no_alloc;
#define current_uid() (uid_mock)
static _Thread_local unsigned egid_mock = 1047;
#define current_euid() (egid_mock)
#define __kuid_val(v) (v)
#define task_tgid(t) (&ids[which])
static struct pid *get_pid(struct pid *p) { ++p->refs; return p; }
static void put_pid(struct pid *p) { --p->refs; }
#define min_t(t, a, b) (((t)(a) < (t)(b)) ? (t)(a) : (t)(b))
#define DEFINE_MUTEX(m) pthread_mutex_t m = PTHREAD_MUTEX_INITIALIZER
#define mutex_lock(m) assert(!pthread_mutex_lock(m))
#define mutex_unlock(m) assert(!pthread_mutex_unlock(m))
#define DECLARE_WAIT_QUEUE_HEAD(q) int q
#define wake_up_interruptible(q) ((void)(q))
#define poll_wait(f, q, w) ((void)(q))
#define pr_debug_ratelimited(...) ((void)0)
#define IS_ERR(p) ((intptr_t)(p) < 0)
#define PTR_ERR(p) ((intptr_t)(p))
#define GFP_KERNEL 0
#define kvzalloc(n, flags) (no_alloc ? NULL : calloc(1, n))
#define kvfree free
#define kfree free
#define kmemdup(p,n,flags) duplicate(p,n,false)
#define memdup_user_nul(p,n) duplicate(p,n,true)
static void *duplicate(const void *p,size_t n,bool nul) {
    if (!p) return (void *)(intptr_t)-EFAULT;
    if (no_alloc) return nul ? (void *)(intptr_t)-ENOMEM : NULL;
    char *b=calloc(1,n+nul);
    return memcpy(b,p,n);
}
static int ucopy(void *dst,const void *src,size_t n) {
    if (!src || !dst) return n;
    memcpy(dst,src,n);
    return 0;
}
#define copy_from_user ucopy
static struct file *copy_rx;
static void (*hook)(void);
static int copy_to_user(void *p,const void *q,size_t n) {
    void (*run)(void)=hook;
    hook=NULL;
    if(run) run();
    return ucopy(p,q,n);
}
static const void *memchr_inv(const void *p, int v, size_t n) {
    const unsigned char *s=p;
    for (size_t j=0; j<n; j++) if(s[j] != v) return s+j;
    return NULL;
}
static size_t strscpy(char *dst, const char *src, size_t n) {
    size_t len=strlen(src);
    assert(len<n); memcpy(dst, src, len+1); return len;
}
typedef uint64_t u64;
#define current NULL
#define __init
#define __exit
#define THIS_MODULE NULL
#define module_init(x)
#define module_exit(x)
#define MODULE_DESCRIPTION(x)
#define MODULE_LICENSE(x)
#define MISC_DYNAMIC_MINOR 255
#define NSEC_PER_SEC 1000000000ULL
#define NOTIFY_DONE 0
#define NOTIFY_OK 1
#define READ_ONCE(x) __atomic_load_n(&(x),__ATOMIC_RELAXED)
#define WRITE_ONCE(x,v) __atomic_store_n(&(x),(v),__ATOMIC_RELAXED)
#define task_pid_nr(x) (int)(200+which)
#define task_tgid_nr(x) (int)(100+which)
#define PIDTYPE_TGID 1
#define atomic_read(p) (*(p))
#define rcu_read_lock() (++in_rcu)
#define rcu_read_unlock() (--in_rcu)
static _Thread_local int in_rcu;
static u64 clock_ns;
static unsigned clock_reads;
static u64 ktime_get_ns(void) {
    ++clock_reads;
    return clock_ns;
}
struct signal_stub { int live; };
struct task_struct { struct signal_stub *signal; };
static struct signal_stub live_groups[16];
static struct task_struct owners[16];
static struct task_struct *pid_task(struct pid *p,int kind) {
    assert(in_rcu==1 && kind==PIDTYPE_TGID && p->refs>0);
    struct task_struct *owner=&owners[p-ids];
    return owner->signal ? owner : NULL;
}
struct notifier_block {
    int (*notifier_call)(struct notifier_block *,unsigned long,void *);
};
struct file_operations {
    void *owner;
    int (*open)(struct inode *,struct file *);
    __poll_t (*poll)(struct file *,poll_table *);
    ssize_t (*read)(struct file *,char *,size_t,loff_t *);
    ssize_t (*write)(struct file *,const char *,size_t,loff_t *);
    int (*release)(struct inode *,struct file *);
};
struct miscdevice { int minor; const char *name; const struct file_operations *fops; };
static struct notifier_block *registered;
static struct miscdevice *visible;
static int fail_noti,fail_misc;
int nezha_cam_register(struct notifier_block *n) {
    assert(!registered && !visible);
    if (fail_noti) return -EBUSY;
    registered=n;
    return 0;
}
void nezha_cam_unregister(struct notifier_block *n) {
    assert(registered==n && !visible);
    registered=NULL;
}
static int misc_register(struct miscdevice *d) {
    assert(registered && !visible && !strcmp(d->name,"cam_msger"));
    if(fail_misc) return -EIO;
    visible=d;
    return 0;
}
static void misc_deregister(struct miscdevice *d) {
    assert(registered && visible==d);
    visible=NULL;
}
"""
POST = r"""
static void *writer(void *opaque) {
    unsigned long index=(unsigned long)opaque;
    struct file f={};
    which=index;
    char tmp[48];
    for(int i=0;i<500;i++){
        int n=snprintf(tmp,sizeof(tmp),"snd|target|%lu|%d",index,i);
        assert(cam_ipc_write(&f,tmp,n,NULL)==n);
        assert(camlog_write(&f,tmp,n,NULL)==n);
    }
    return NULL;
}
#define W(f,s) cam_ipc_write(&(f),s,strlen(s),NULL)
#define R(f) cam_ipc_read(&(f),out,sizeof(out),NULL)
#define EVENT(e,f) registered->notifier_call(registered,(e),&(f))
#define SESS(f) W(f,"reg|nezha.session")
static void during_copy(void) {
    struct file tx={1};
    char tmp[48],out[2100];
    assert(!cam_ipc_poll(copy_rx,NULL));
    assert(cam_ipc_read(copy_rx,out,sizeof(out),NULL)==CAM_EMPTY);
    for(int i=0;i<16;i++){
        snprintf(tmp,sizeof(tmp),"snd|target|tag|%02d",i);
        assert(W(tx,tmp)==(ssize_t)strlen(tmp));
    }
}
static void *crm_worker(void *ptr) {
    struct file *src=ptr;
    for(unsigned i=0;i<20000;i++){
        EVENT(NEZHA_CAM_FRAME,*src);
        if(i%4==0) EVENT(NEZHA_CAM_CLOSE,*src);
    }
    return NULL;
}
static void check_event(struct file *f,const char *event,unsigned seq,unsigned dropped) {
    char expect[128],out[2100];
    int n=snprintf(expect,sizeof(expect),
        "nezha.session|{\"event\":\"%s\",\"seq\":%u,\"dropped\":%u}",event,seq,dropped);
    assert(cam_ipc_poll(f,NULL)==(EPOLLIN|EPOLLRDNORM));
    assert(cam_ipc_read(f,out,sizeof(out),NULL)==n && !strcmp(out,expect));
}
static void v38_checks(void) {
    struct file rx={},src={},newsrc={},tx={},monitor={},other={};
    char out[2100],tmp[80];
    unsigned blocked[]={0,1000,1013,2000,10035};
    which=0;
    for(size_t n=0;n<sizeof(blocked)/sizeof(blocked[0]);n++){
        uid_mock=egid_mock=blocked[n];
        assert(cam_ipc_open(NULL,&rx)==-EACCES);
        assert(cam_ipc_poll(&rx,NULL)==EPOLLERR);
        assert(R(rx)==CAM_DENIED && SESS(rx)==CAM_DENIED);
    }
    uid_mock=1047;
    assert(cam_ipc_open(NULL,&rx)==-EACCES);
    egid_mock=1047;
    assert(!cam_ipc_open(NULL,&rx));
    assert(W(rx,"reg|bad\"name")==CAM_FORMAT);
    assert(W(rx,"reg|bad\\name")==CAM_FORMAT);
    assert(W(rx,"reg|bad\nname")==CAM_FORMAT);
    assert(W(rx,"reg|1015")==CAM_FORMAT);
    assert(W(rx,"mm|3|123")==CAM_UNSUPPORTED);
    assert(W(rx,"ctl|1|987")==CAM_UNSUPPORTED);
    assert(W(rx,"swh|1")==CAM_UNSUPPORTED);
    assert(W(rx,"reg|target")==10);
    assert(W(rx,"snd|target|1015|fake")==CAM_DENIED);
    assert(W(rx,"snd|target|nezha.session|fake")==CAM_DENIED);
    assert(W(rx,"snd|nezha.session|target|X")==CAM_DENIED);
    assert(W(tx,"snd|target|tag|keep")==19);
    assert(cam_ipc_read(&rx,NULL,sizeof(out),NULL)==-EFAULT);
    assert(R(rx)==8 && !strcmp(out,"tag|keep"));
    assert(W(tx,"snd|target|tag|old")==18);
    copy_rx=&rx;hook=during_copy;
    assert(R(rx)==7 && !strcmp(out,"tag|old"));
    for(int i=1;i<16;i++){
        snprintf(tmp,sizeof(tmp),"tag|%02d",i);
        assert(R(rx)==6 && !strcmp(out,tmp));
    }
    assert(R(rx)==CAM_EMPTY);
    which=1;
    assert(!cam_ipc_poll(&rx,NULL));
    assert(W(rx,"snd|target|tag|X")==CAM_DENIED);
    assert(W(tx,"snd|target|target|spoof")==CAM_DENIED);
    assert(W(tx,"reg|com.xiaomi.cameramind")==25);
    assert(W(tx,"snd|target|com.xiaomi.cameramind|a|b")>0);
    which=0;
    assert(R(rx)>0 && !strcmp(out,"com.xiaomi.cameramind|a|b"));
    clock_ns=17;
    assert(!cam_ipc_release(NULL,&tx));
    assert(R(rx)==CAM_EMPTY);
    which=1;
    assert(W(tx,"reg|cameraserver")==16);
    live_groups[1].live=0;
    which=0;
    assert(!cam_ipc_release(NULL,&tx));
    assert(R(rx)>0 && !strcmp(out,
        "1015|{\"id\":5,\"what\":1015,\"time\":17,\"replay\":0,\"data\":{\"tid\":201,\"pid\":101,\"name\":\"cameraserver\"}}"));
    assert(!cam_ipc_release(NULL,&tx) && R(rx)==CAM_EMPTY);
    live_groups[1].live=1;
    clock_reads=0;
    assert(EVENT(NEZHA_CAM_FRAME,src)==NOTIFY_DONE && !clock_reads);
    assert(SESS(rx)==CAM_DUPLICATE);
    assert(SESS(monitor)>0);
    assert(SESS(other)==CAM_DUPLICATE);
    assert(W(monitor,"snd|target|fake|X")==CAM_DENIED);
    assert(EVENT(99,src)==NOTIFY_DONE);
    assert(registered->notifier_call(registered,NEZHA_CAM_FRAME,NULL)==NOTIFY_DONE);
    EVENT(NEZHA_CAM_CLOSE,src);
    assert(R(monitor)==CAM_EMPTY);
    assert(EVENT(NEZHA_CAM_FRAME,src)==NOTIFY_OK);
    which=1;
    assert(R(monitor)==CAM_EMPTY);
    assert(W(other,"reg|provider")==12);
    owners[1].signal=NULL;
    assert(!cam_ipc_release(NULL,&other));
    owners[1].signal=&live_groups[1];
    which=0;
    assert(R(rx)>0 && strstr(out,"1015|")==out);
    check_event(&monitor,"start",1,0);
    clock_ns+=NSEC_PER_SEC-1;
    for(int i=0;i<500;i++) EVENT(NEZHA_CAM_FRAME,src);
    EVENT(NEZHA_CAM_CLOSE,newsrc);
    assert(R(monitor)==CAM_EMPTY);
    ++clock_ns;
    EVENT(NEZHA_CAM_FRAME,src);
    check_event(&monitor,"heartbeat",2,0);
    which=3; uid_mock=egid_mock=2000;
    EVENT(NEZHA_CAM_CLOSE,src);
    EVENT(NEZHA_CAM_CLOSE,src);
    uid_mock=egid_mock=1047; which=0;
    check_event(&monitor,"end",3,0);
    assert(R(monitor)==CAM_EMPTY && R(rx)==CAM_EMPTY);
    EVENT(NEZHA_CAM_FRAME,src);
    EVENT(NEZHA_CAM_FRAME,newsrc);
    EVENT(NEZHA_CAM_CLOSE,src);
    EVENT(NEZHA_CAM_CLOSE,newsrc);
    check_event(&monitor,"start",4,0);
    check_event(&monitor,"start",6,1);
    check_event(&monitor,"end",7,1);
    assert(!cam_ipc_release(NULL,&monitor));
    assert(SESS(monitor)>0);
    EVENT(NEZHA_CAM_FRAME,src);
    for(unsigned i=1;i<=20;i++){
        clock_ns+=NSEC_PER_SEC;
        EVENT(NEZHA_CAM_FRAME,src);
    }
    EVENT(NEZHA_CAM_CLOSE,src);
    check_event(&monitor,"start",1,0);
    for(unsigned i=2;i<=14;i++) check_event(&monitor,"heartbeat",i,0);
    check_event(&monitor,"end",22,7);
    assert(R(monitor)==CAM_EMPTY);
    for(int i=0;i<10;i++){
        EVENT(NEZHA_CAM_FRAME,src);
        EVENT(NEZHA_CAM_CLOSE,src);
    }
    for(unsigned i=6;i<=20;i++)
        check_event(&monitor,i%2?"start":"end",22+i,7+(i>15?i-15:0));
    assert(R(monitor)==CAM_EMPTY);
    EVENT(NEZHA_CAM_FRAME,src);
    assert(!cam_ipc_release(NULL,&monitor));
    assert(SESS(monitor)>0);
    EVENT(NEZHA_CAM_CLOSE,src);
    assert(R(monitor)==CAM_EMPTY);
    assert(!cam_ipc_release(NULL,&monitor));
    pthread_t worker;
    assert(!pthread_create(&worker,NULL,crm_worker,&src));
    for(int i=0;i<1000;i++){
        assert(SESS(monitor)>0);
        assert(!cam_ipc_release(NULL,&monitor));
    }
    assert(!pthread_join(worker,NULL));
    assert(R(rx)==CAM_EMPTY && !in_rcu);
    assert(!cam_ipc_release(NULL,&rx));
    for(unsigned i=0;i<16;i++) assert(!ids[i].refs);
}

int main(void) {
    fail_noti=1; assert(cam_ipc_init()==-EBUSY && !registered && !visible);
    fail_noti=0; fail_misc=1;
    assert(cam_ipc_init()==-EIO && !registered && !visible);
    fail_misc=0; assert(!cam_ipc_init() && registered && visible);
    for(unsigned i=0;i<16;i++){
        live_groups[i].live=1;
        owners[i].signal=&live_groups[i];
    }
    struct file rx={0},tx={1},other[8]={};
    unsigned long n;
    char out[2100]={},big[2200],name[65]="reg|",pkt[65];
    int bytes=0;
    memset(big,'X',sizeof(big));
    assert(camlog_write(&tx,NULL,10,NULL)==-EFAULT);
    assert(camlog_read(&rx,out,1,NULL)==0);
    assert(!camlog_poll(&rx,NULL));
    assert(camlog_write(&tx,big,sizeof(big),NULL)==1023);
    assert(camlog_poll(&rx,NULL) & EPOLLIN);
    assert(camlog_read(&rx,out,1022,NULL)==-EMSGSIZE);
    assert(camlog_read(&rx,out,1023,NULL)==1023);
    assert(!memcmp(out,big,1023));
    assert(camlog_write(&tx,"z",1,NULL)==1);
    memset(out,0x7f,sizeof(out));
    assert(!camlog_ioctl(&rx,CAMLOG_LAST_MESSAGE,(unsigned long)out));
    assert(out[0]=='z' && out[1]==0 && out[2]==0x7f);
    for (int i=0;i<10;i++) {
        char msg='0'+i;
        assert(camlog_write(&tx,&msg,1,NULL)==1);
    }
    assert(!camlog_ioctl(&rx,CAMLOG_QUEUED_BYTES,(unsigned long)&bytes));
    assert(bytes==7*1032);
    for (int i=3;i<10;i++) {
        assert(camlog_read(&rx,out,1,NULL)==1 && out[0]=='0'+i);
    }
    assert(!camlog_poll(&rx,NULL));
    assert(camlog_ioctl(&rx,99,0)==-ENOTTY);
    assert(camlog_ioctl(&rx,CAMLOG_LAST_MESSAGE,0)==-EFAULT);
    uid_mock=2000;
    egid_mock=2000;
    assert(camlog_poll(&rx,NULL)==EPOLLERR);
    assert(camlog_ioctl(&rx,CAMLOG_LAST_MESSAGE,(unsigned long)out)==-EACCES);
    uid_mock=10035;
    egid_mock=10035;
    assert(camlog_write(&rx,"hello",5,NULL)==-EACCES);
    assert(W(rx,"reg|target")==CAM_DENIED);
    uid_mock=1047;
    assert(W(rx,"reg|target")==CAM_DENIED);
    egid_mock=1047;
    assert(cam_ipc_write(&rx,big,2049,NULL)==CAM_SIZE);
    assert(cam_ipc_write(&rx,NULL,5,NULL)==-EFAULT);
    assert(cam_ipc_write(&rx,"reg|x\0y",7,NULL)==CAM_FORMAT);
    memset(name+4,'x',60);
    assert(W(rx,name)==CAM_LONG_NAME);
    assert(W(rx,"reg|bad|id")==CAM_FORMAT);
    assert(W(rx,"swh|7")==CAM_UNSUPPORTED);
    no_alloc=true;
    assert(W(rx,"reg|target")==-ENOMEM);
    no_alloc=false;
    assert(cam_ipc_write(&rx,"reg|target\0\0",12,NULL)==12);
    assert(W(rx,"reg|again")==CAM_DUPLICATE);
    assert(R(rx)==CAM_EMPTY);
    assert(!cam_ipc_poll(&rx,NULL));
    which=1;
    assert(W(tx,"reg|target")==CAM_DUPLICATE);
    assert(W(tx,"snd|none|T|msg")==CAM_NO_READER);
    assert(W(tx,"snd|target||msg")==CAM_FORMAT);
    assert(W(tx,"snd|target|T|a|b")==16);
    assert(R(rx)==CAM_EMPTY);
    which=0;
    assert(cam_ipc_poll(&rx,NULL) & EPOLLIN);
    assert(cam_ipc_read(&rx,out,4,NULL)==-EMSGSIZE);
    no_alloc=true; assert(R(rx)==-ENOMEM); no_alloc=false;
    assert(R(rx)==5 && !strcmp(out,"T|a|b"));
    memcpy(big,"snd|target|T|",13);
    assert(cam_ipc_write(&tx,big,2048,NULL)==2048);
    assert(R(rx)==2037 && out[2037]=='\0');
    for (int i=0;i<20;i++) {
        snprintf(pkt,sizeof(pkt),"snd|target|K|%02d",i);
        assert(W(tx,pkt)==(ssize_t)strlen(pkt));
    }
    for (int i=5;i<20;i++) {
        snprintf(pkt,sizeof(pkt),"K|%02d",i);
        assert(R(rx)==4 && !strcmp(out,pkt));
    }
    assert(R(rx)==CAM_EMPTY);
    pthread_t threads[4];
    for(n=0;n<4;n++) assert(!pthread_create(&threads[n],NULL,writer,(void *)(n+1)));
    for(n=0;n<4;n++) assert(!pthread_join(threads[n],NULL));
    for(n=0;n<15;n++) {
        assert(R(rx)>0); assert(out[1]=='|');
    }
    assert(R(rx)==CAM_EMPTY);
    for(n=1;n<7;n++){
        which=n;snprintf(pkt,sizeof(pkt),"reg|peer%lu",n);
        assert(W(other[n],pkt)>0);
    }
    which=7; assert(W(other[7],"reg|extra")==CAM_NO_SLOT);
    assert(SESS(tx)>0);
    assert(!cam_ipc_release(NULL,&tx));
    cam_ipc_release(NULL,&rx);
    assert(W(other[7],"reg|target")==10);
    assert(R(other[7])==CAM_EMPTY);
    for(n=1;n<8;n++) cam_ipc_release(NULL,&other[n]);
    for(n=0;n<16;n++) assert(!ids[n].refs);
    v38_checks();
    cam_ipc_exit();
    assert(!visible && !registered);
    puts("PASS Nezha V38 registration rollback, 1047 gate, IPC exit, retry, CRM timing, overflow and 1000 subscriptions");
    puts("PASS Nezha camlog + cam_msger, queue bounds, caller checks, errors, release, 4 x 500 concurrent writes");
}
"""

def callbacks(path):
    text = path.read_text()
    if 'register_trace_' in text or 'find_vpid(' in text:
        raise ValueError(path)
    if path.name=='cam_log.c':
        text = text[:text.index('static const struct file_operations')]
    return re.sub('^#include .*$','',text,flags=re.M)

def run(root):
    root = Path(root).resolve() / REL
    gate = re.sub('^#include .*$', '', (root/'drivers/nezha_cam_access.h').read_text(), flags=re.M)
    events = re.sub('^#include .*$', '', (root/'drivers/nezha_cam_events.h').read_text(), flags=re.M)
    source = PRE + gate + events + callbacks(root/'drivers/cam_log/cam_log.c') + callbacks(root/'drivers/cam_msger/cam_msger.c') + POST
    cc = os.environ.get('CC_FOR_BUILD') or shutil.which('cc') or shutil.which('clang') or shutil.which('gcc')
    if not cc:
        raise RuntimeError('Missing host C compiler')
    with tempfile.TemporaryDirectory() as directory:
        d=Path(directory)
        shutil.copyfile(root / 'Kbuild.canoe', d / 'Kbuild.canoe')
        for flag in ['y', 'n', '']:
            args=['make', '--no-print-directory', '-s', '-f', '-', 'show', 'CONFIG_TARGET_PRODUCT_NEZHA='+flag, 'src=.']
            make='include $(src)/Kbuild.canoe\nshow:\n\t@echo $(obj-m)\n'
            objs=subprocess.check_output(args,input=make,text=True,cwd=d).split()
            assert objs.count('camera.o')==1
            assert all(objs.count(x)==int(flag=='y') for x in ['cameralog.o','cameramsger.o'])
        (d/'test.c').write_text(source)
        opts=['-O2','-std=gnu11','-Wall','-Werror','-pthread']
        if os.environ.get('CAM_SANITIZE'):
            opts+=['-fsanitize=address,undefined','-no-pie']
        subprocess.run([cc,*opts,'test.c','-o','test'],cwd=d,check=True)
        subprocess.run([str(d/'test')],cwd=d,check=True,timeout=30)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--top", type=Path, default=Path.cwd())
    run(parser.parse_args().top.resolve())
