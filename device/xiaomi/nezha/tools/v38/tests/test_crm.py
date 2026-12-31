#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Link CRM ioctl cases, cam_msger and mi_cam in three host translation units."""
from pathlib import Path
import argparse, os, runpy, shutil, subprocess, tempfile

HERE = Path(__file__).resolve().parent

MSG = r'''
static struct file observer;
int msg_up(void) { return cam_ipc_init(); }
void msg_down(void) {
    cam_ipc_exit();
    assert(!visible && !subscribed && !ids[0].refs);
}
void subscribe(void) {
    char name[]="reg|nezha.session";
    assert(!cam_ipc_open(NULL,&observer));
    assert(cam_ipc_write(&observer,name,strlen(name),NULL)==(ssize_t)strlen(name));
}
void unsubscribe(void) { assert(!cam_ipc_release(NULL,&observer)); }
void msg_time(unsigned long long n) { clock_ns=n; }
void no_reader_cost(void) { assert(!clock_reads); }
void expect_msg(const char *kind, unsigned seq) {
    char out[256], expect[256];
    if(!kind) {
        assert(!cam_ipc_poll(&observer,NULL));
        return;
    }
    int n=snprintf(expect,sizeof(expect),
        "nezha.session|{\"event\":\"%s\",\"seq\":%u,\"dropped\":0}",kind,seq);
    assert(cam_ipc_poll(&observer,NULL)&EPOLLIN);
    assert(cam_ipc_read(&observer,out,sizeof(out),NULL)==n);
    assert(!strcmp(out,expect));
}
'''
MI = r'''
int mi_up(void) { return micam_init(); }
void mi_down(void) {
    micam_exit();
    assert(!misc_up && !lease_sweep.pending && !nezha_cam_live);
    for(unsigned i=0;i<ARRAY_SIZE(ids);i++) assert(!ids[i].refs);
}
void mi_time(unsigned long long n) { clock_ns=n; }
void mi_caller(unsigned r,unsigned e) { uid=r; euid=e; }
void sweep(void) { micam_sweep(NULL); }
void expect_mi(unsigned frames,int active,unsigned timeouts) {
    assert(crm_frames==frames && lease_timeouts==timeouts);
    assert(!!leases[CRM_SLOT].owner==active && !!nezha_cam_live==active);
    if(active)assert(lease_sweep.pending && ids[0].refs==1);
    else assert(!ids[0].refs);
}
'''
BUS = r'''
#include <assert.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <errno.h>
#include <stdatomic.h>
#include <string.h>
#include <stdint.h>
#define IS_ENABLED(n) (n)
#define CONFIG_TARGET_PRODUCT_NEZHA 1
struct file { int id; };
struct notifier_block { int (*notifier_call)(struct notifier_block *,unsigned long,void *); };
struct chain { pthread_rwlock_t lock; struct notifier_block *slots[2]; };
#define BLOCKING_NOTIFIER_HEAD(name) struct chain name={PTHREAD_RWLOCK_INITIALIZER,{0}}
static int blocking_notifier_chain_register(struct chain *c,struct notifier_block *n){
    assert(!pthread_rwlock_wrlock(&c->lock));
    int free=-1;
    for(int i=0;i<2;i++){
        assert(c->slots[i]!=n);
        if(!c->slots[i])free=i;
    }
    if(free>=0)c->slots[free]=n;
    assert(!pthread_rwlock_unlock(&c->lock));
    return free<0?-ENOSPC:0;
}
static int blocking_notifier_chain_unregister(struct chain *c,struct notifier_block *n){
    assert(!pthread_rwlock_wrlock(&c->lock));
    int found=0;
    for(int i=0;i<2;i++)if(c->slots[i]==n){c->slots[i]=NULL;found++;}
    assert(found==1);
    assert(!pthread_rwlock_unlock(&c->lock));
    return 0;
}
static void blocking_notifier_call_chain(struct chain *c,unsigned long event,void *data){
    assert(!pthread_rwlock_rdlock(&c->lock));
    for(int i=0;i<2;i++)if(c->slots[i]){
        int rc=c->slots[i]->notifier_call(c->slots[i],event,data);
        assert(rc==0 || rc==1);
    }
    assert(!pthread_rwlock_unlock(&c->lock));
}
typedef atomic_int atomic_t;
#define ATOMIC_INIT(v) (v)
#define atomic_read(a) atomic_load(a)
#define atomic_inc(a) atomic_fetch_add(a,1)
#define atomic_dec(a) atomic_fetch_sub(a,1)
#define atomic_xchg atomic_exchange
static int atomic_cmpxchg(atomic_t *a,int old,int val){
    atomic_compare_exchange_strong(a,&old,val);
    return old;
}
struct kernel_param {void *arg;};
struct kernel_param_ops {int (*get)(char *,const struct kernel_param *);};
#define module_param_cb(name,ops,ptr,mode) _Static_assert(mode==0444,"read-only")
#define sysfs_emit sprintf
#define EXPORT_SYMBOL_GPL(n)
static _Thread_local unsigned real=1047,effective=1047;
#define __kuid_val(x) (x)
#define current_uid() real
#define current_euid() effective
extern int msg_up(void),mi_up(void);
extern void msg_down(void),mi_down(void),subscribe(void),unsubscribe(void),sweep(void),no_reader_cost(void);
extern void expect_mi(unsigned,int,unsigned),expect_msg(const char *,unsigned),mi_caller(unsigned,unsigned);
extern void msg_time(unsigned long long),mi_time(unsigned long long);
static void tick(unsigned long long ns){ msg_time(ns);mi_time(ns); }
static void identity(unsigned r,unsigned e){ real=r;effective=e;mi_caller(r,e); }
enum { CAM_REQ_MGR_SCHED_REQ=1,CAM_REQ_MGR_SCHED_REQ_V2,CAM_REQ_MGR_SCHED_REQ_V3 };
struct cam_req_mgr_sched_request { int x; };
struct cam_req_mgr_sched_request_v2 { int x; };
struct cam_req_mgr_sched_request_v3 { int num_links; };
#define MAXIMUM_LINKS_PER_SESSION 4
#define CAM_MEM_ZALLOC(n,flags) calloc(1,n)
#define CAM_MEM_FREE free
#define CAM_ERR(...)
#define u64_to_user_ptr(x) (x)
static int copy_from_user(void *dst,const void *src,size_t n) {
    if(!src)return 1;
    memcpy(dst,src,n);
    return 0;
}
#define cam_req_mgr_schedule_request(req) (assert(version==1),result)
#define cam_req_mgr_schedule_request_v2(req) (assert(version==2),result)
#define cam_req_mgr_schedule_request_v3(req) (assert(version==3),result)
'''
MAIN = r'''
static struct file crm;
static void counts(int listeners,int starts,int closes) {
    assert(atomic_read(&nezha_crm_listeners)==listeners);
    assert(atomic_read(&nezha_crm_starts)==starts);
    assert(atomic_read(&nezha_crm_closes)==closes);
    char s[32];
    struct kernel_param kp={&nezha_crm_listeners};
    assert(nezha_crm_count_ops.get(s,&kp)>0 && atoi(s)==listeners);
}
#define submit(v,rc) assert(dispatch(&crm,v,rc,0)==(rc))
static void *traffic(void *p){
    for(int i=0;i<1000;i++)submit((int)(uintptr_t)p,0);
    return NULL;
}
int main(void){
    counts(0,0,0);
    assert(!msg_up() && !mi_up());
    counts(2,0,0);
    tick(100);
    for(int v=1;v<=3;v++){
        submit(v,-EIO);
        assert(dispatch(&crm,v,0,1)==-EINVAL);
        assert(dispatch(&crm,v,0,2)==-EFAULT);
        identity(1000,1047);submit(v,0);
        identity(1047,1000);submit(v,0);
        identity(0,0);submit(v,0);
        identity(1047,1047);
    }
    counts(2,0,0);expect_mi(0,0,0);
    submit(1,0);counts(2,1,0);expect_mi(1,1,0);no_reader_cost();
    close_crm(&crm);counts(2,1,1);expect_mi(1,0,0);
    subscribe();
    for(int v=1;v<=3;v++){
        submit(v,-EIO);expect_msg(NULL,0);
        submit(v,0);expect_msg("start",3*v-2);
        tick(100+1000000000ULL*v);
        submit(v,0);expect_msg("heartbeat",3*v-1);
        expect_mi(1+2*v,1,v);
        identity(2000,2000);close_crm(&crm);close_crm(&crm);
        identity(1047,1047);
        expect_msg("end",3*v);expect_msg(NULL,0);
        counts(2,1+v,1+v);expect_mi(1+2*v,0,v);
    }
    pthread_t jobs[3];
    for(int i=0;i<3;i++)assert(!pthread_create(&jobs[i],NULL,traffic,(void *)(uintptr_t)(i+1)));
    for(int i=0;i<3;i++)assert(!pthread_join(jobs[i],NULL));
    counts(2,5,4);expect_msg("start",10);expect_msg(NULL,0);expect_mi(3007,1,3);
    tick(3750000100ULL);sweep();expect_mi(3007,0,4);
    submit(2,0);expect_mi(3008,1,4);
    mi_down();counts(1,5,4);
    tick(4000000100ULL);submit(3,0);expect_msg("heartbeat",11);
    close_crm(&crm);expect_msg("end",12);unsubscribe();
    msg_down();counts(0,5,5);
    submit(1,0);close_crm(&crm);counts(0,6,6);
    puts("PASS CRM v1/v2/v3 -> cam_msger + mi_cam, errors, UID pairs, timeout, 3000 concurrent requests, unload");
}
'''

def run(root):
    msg = runpy.run_path(str(HERE / 'test_camera.py'))
    mic = runpy.run_path(str(HERE / 'test_micam.py'))
    strip = mic['strip_includes']
    d = root / msg['REL'] / 'drivers'
    hdr = strip((d/'nezha_cam_events.h').read_text())
    gate = strip((d/'nezha_cam_access.h').read_text())
    ipc_pre = msg['PRE'].split('static struct notifier_block *registered;')[0]
    ipc = ipc_pre + hdr + gate + r"""
static struct miscdevice *visible;
static int misc_register(struct miscdevice *d){assert(!visible);visible=d;return 0;}
static void misc_deregister(struct miscdevice *d){assert(visible==d);visible=NULL;}
""" + msg['callbacks'](d/'cam_msger/cam_msger.c') + MSG
    mi_pre = mic['PRE'].split('int nezha_cam_register(')[0]
    mi_pre += 'static int misc_register('+mic['PRE'].split('static int misc_register(')[1]
    topo = (root / mic['TOPO']).read_text()
    gate = topo[topo.index('bool nezha_camera_amu_local('):topo.index('EXPORT_SYMBOL_GPL(nezha_camera_amu_local)')]
    mi = (mi_pre + gate + strip((root/mic['WALT']/'nezha_cam_walt.h').read_text()) +
          hdr + strip((d/'mi_cam/mi_cam.c').read_text()) + MI)
    s = (d/'cam_req_mgr/cam_req_mgr_dev.c').read_text()
    first = '#if IS_ENABLED(CONFIG_TARGET_PRODUCT_NEZHA)'
    addition = s[s.index(first):s.index('#define CAM_REQ_MGR_EVENT_MAX')]
    cases = s[s.index('case CAM_REQ_MGR_SCHED_REQ:'):s.index('case CAM_REQ_MGR_FLUSH_REQ:')]
    i = s.index('nezha_crm_close(filep);')
    release = s[s.rindex(first,0,i):s.index('#endif',i)+6]
    assert cases.count('nezha_crm_frame(file, rc);') == 3
    assert s.count('nezha_crm_close(filep);') == 1
    crm = BUS + hdr + strip(addition) + r"""
static int dispatch(struct file *file,int version,int result,int bad){
    int rc=0,req[2]={version==3,0};
    struct { int size; void *handle; } ctl={
        bad==1?0:(int)sizeof(int)*(1+(version==3)),bad==2?NULL:req
    },*k_ioctl=&ctl;
    switch(version){
""" + cases + r"""
    default:abort();
    }
    return rc;
}
static void close_crm(struct file *filep){
""" + release + '\n}\n' + MAIN
    cc = os.environ.get('CC_FOR_BUILD') or shutil.which('cc') or shutil.which('clang')
    opts=['-O2','-std=gnu11','-pthread','-Wall','-Werror','-Wno-unused-function',
          '-Wno-unused-variable','-Wno-unused-const-variable']
    if os.environ.get('CAM_SANITIZE'):
        opts += ['-fsanitize=address,undefined','-no-pie']
    with tempfile.TemporaryDirectory() as tmp:
        for name,text in [('ipc.c',ipc),('mi.c',mi),('bus.c',crm)]:
            (Path(tmp)/name).write_text(text)
        subprocess.run([cc,*opts,'ipc.c','mi.c','bus.c','-o','crm'],cwd=tmp,check=True)
        subprocess.run([str(Path(tmp)/'crm')],cwd=tmp,check=True,timeout=20)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--top", type=Path, default=Path.cwd())
    run(parser.parse_args().top.resolve())
