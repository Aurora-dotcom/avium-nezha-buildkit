#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Compile the live Nezha lease, AMU guard, WALT arithmetic and callbacks on the host."""
import os
import re
import shutil
import subprocess
import argparse
import tempfile
from pathlib import Path

CAM = Path("kernel/xiaomi/sm8850-modules/qcom/opensource/camera-kernel")
WALT = Path("kernel/xiaomi/sm8850/kernel/sched/walt")
TOPO = Path("kernel/xiaomi/sm8850/arch/arm64/kernel/topology.c")

PRE = r"""
#include <stdlib.h>
#include <stdbool.h>
#include <assert.h>
#include <errno.h>
#include <stdio.h>
#include <stdint.h>
#include <pthread.h>
#include <sys/types.h>
#include <sys/ioctl.h>
#include <string.h>
#define CONFIG_TARGET_PRODUCT_NEZHA 1
#define CONFIG_ARM64_AMU_EXTN 1
typedef unsigned long long u64;
struct file { int tag; };
struct inode { int unused; };
struct pid { int refs; };
static struct pid ids[10];
struct task_struct { int tid, process; };
static _Thread_local struct task_struct task={11,0};
#define current (&task)
#define task_pid_nr(t) ((t)->tid)
#define task_tgid(t) (&ids[(t)->process])
static struct pid *get_pid(struct pid *p) { ++p->refs; return p; }
static void put_pid(struct pid *p) { assert(p->refs>0); --p->refs; }
static _Thread_local unsigned uid=1047, euid=1047;
#define current_uid() uid
#define current_euid() euid
#define __kuid_val(x) (x)
static u64 clock_ns=500;
#define ktime_get_boottime_ns() clock_ns
#define NSEC_PER_SEC 1000000000ULL
#define NSEC_PER_MSEC 1000000ULL
#define msecs_to_jiffies(t) (t)
#define ARRAY_SIZE(a) (sizeof(a)/sizeof((a)[0]))
#define min_t(t,a,b) (((t)(a)<(t)(b))?(t)(a):(t)(b))
#define DEFINE_MUTEX(n) pthread_mutex_t n=PTHREAD_MUTEX_INITIALIZER
#define mutex_lock(x) assert(!pthread_mutex_lock(x))
#define mutex_unlock(x) assert(!pthread_mutex_unlock(x))
#define DEFINE_RAW_SPINLOCK(n) DEFINE_MUTEX(n)
#define raw_spin_lock_irqsave(x,f) do { (f)=0; mutex_lock(x); } while(0)
#define raw_spin_unlock_irqrestore(x,f) do { (void)(f); mutex_unlock(x); } while(0)
typedef unsigned int seqcount_t;
#define SEQCNT_ZERO(n) 0
#define raw_seqcount_begin(p) (*(p)&~1u)
#define read_seqcount_retry(p,s) (*(p)!=(s))
#define raw_write_seqcount_begin(p) (++*(p))
#define raw_write_seqcount_end(p) (++*(p))
#define READ_ONCE(v) (v)
#define WRITE_ONCE(v,x) ((v)=(x))
#define EXPORT_SYMBOL_GPL(s)
#define DEFINE_PER_CPU(t,n) t n
#define this_cpu_ptr(p) (p)
#define per_cpu(x,i) (x)
#define for_each_possible_cpu(i) for(i=0; i<1; ++i)
#define likely(v) (v)
#define unlikely(v) (v)
#define U64_MAX UINT64_MAX
#define div64_u64(n,d) ((n)/(d))
#define mult_frac(a,b,c) ((a)/(c)*(b)+(a)%(c)*(b)/(c))
#define raw_smp_processor_id() 1
#define IS_ENABLED(n) n
static bool CONFIG_GUNYAH_GUEST, CONFIG_QTI_VM;
static bool irqoff=true, feature=true;
static u64 arch_core_cycles_prev=1, arch_const_cycles_prev=1;
static u64 core_count=100, stall_count=10, reads;
#define this_cpu_read(n) (n)
#define cpu_has_amu_feat(cpu) ((cpu)==1 && feature)
#define irqs_disabled() irqoff
#define read_corecnt() (++reads,core_count)
#define read_sysreg_s(s) (++reads,stall_count)
enum { PUT_PREV_TASK, PICK_NEXT_TASK, TASK_UPDATE, IRQ_UPDATE, TASK_WAKE };
struct work_struct {int unused;};
struct delayed_work { bool pending; };
#define DECLARE_DELAYED_WORK(n,fn) struct delayed_work n
#define schedule_delayed_work(w,delay) do { assert((delay)==250); (w)->pending=true; } while(0)
#define cancel_delayed_work_sync(w) ((w)->pending=false)
struct notifier_block { int (*notifier_call)(struct notifier_block *, unsigned long, void *); };
#define NOTIFY_DONE 0
#define NOTIFY_OK 1
#define PAGE_SIZE 4096
#define scnprintf snprintf
struct kernel_param { void *arg; };
struct kernel_param_ops { int (*get)(char *, const struct kernel_param *); };
#define module_param_cb(name, ops, ptr, mode) _Static_assert(mode==0444,"read-only")
#define THIS_MODULE 1
#define MISC_DYNAMIC_MINOR 255
struct file_operations { int owner; int (*release)(struct inode *,struct file *);
    long (*unlocked_ioctl)(struct file *,unsigned int,unsigned long); };
struct miscdevice {int minor; const char *name; const struct file_operations *fops;};
static bool registered, misc_up;
static int fail_reg, fail_misc;
static struct file crm={1}, manual={2}, stray={3};
int nezha_cam_register(struct notifier_block *nb){
    if(fail_reg) return -EIO;
    assert(!registered); registered=true;
    if(fail_misc) nb->notifier_call(nb,1,&crm);
    return 0;
}
void nezha_cam_unregister(struct notifier_block *nb){assert(registered); registered=false;}
static int misc_register(struct miscdevice *d){
    assert(!strcmp(d->name,"mi_cam_sched")); assert(d->fops->owner==THIS_MODULE);
    if(fail_misc) return -EBUSY;
    misc_up=true; return 0;
}
static void misc_deregister(struct miscdevice *d){assert(misc_up);misc_up=false;}
#define __init
#define __exit
#define module_init(fn)
#define module_exit(fn)
#define MODULE_LICENSE(x)
#define MODULE_DESCRIPTION(x)
"""

POST = r"""
#define CMD(f,n) micam_ioctl(&(f),MI_CAM_SCHED_##n,0)
#define EVENT(e,f) micam_event(NULL,NEZHA_CAM_##e,&(f))
#define STEP(e,s) nezha_cam_percent(current,1,(e),(s),(s)+10,0)
static void assert_clean(void){
    assert(!nezha_cam_live && !leases[0].owner && !leases[1].owner);
    for(unsigned i=0;i<ARRAY_SIZE(ids);i++)assert(!ids[i].refs);
}
static void *traffic(void *id){
    int p=(int)(uintptr_t)id;
    task.process=p;
    for(int i=0;i<1000;i++) {
        if(p<4)assert(EVENT(FRAME,crm)==NOTIFY_OK);
        else if(p==4){ assert(!CMD(manual,ENABLE));assert(!CMD(manual,DISABLE)); }
        else if(p==5)assert(EVENT(CLOSE,crm)==NOTIFY_OK);
        else micam_sweep(NULL);
    }
    return NULL;
}
int main(void) {
    assert(MI_CAM_SCHED_ENABLE==0xf000 && MI_CAM_SCHED_DISABLE==0xf001 &&
           MI_CAM_SCHED_SET_WDOG==0xf004);
    fail_reg=1;
    assert(micam_init()==-EIO && !registered && !misc_up);
    fail_reg=0; fail_misc=1;
    assert(micam_init()==-EBUSY && !registered && !misc_up && !lease_sweep.pending);
    assert_clean(); fail_misc=0;
    assert(micam_init()==0 && registered && misc_up);
    assert(!STEP(TASK_UPDATE,1) && !reads);
    uid=1000; assert(CMD(manual,ENABLE)==-EACCES && EVENT(FRAME,crm)==NOTIFY_DONE);
    uid=1047;euid=10123;assert(EVENT(FRAME,crm)==NOTIFY_DONE && CMD(manual,ENABLE)==-EACCES);
    euid=1047;
    assert(CMD(manual,SET_WDOG)==-ETIMEDOUT);
    assert(micam_ioctl(&manual,_IO(240,2),0)==-ENOTTY);
    assert(!CMD(manual,ENABLE));
    assert(leases[1].expires==clock_ns+5000000000ULL);
    assert(CMD(stray,SET_WDOG)==-EBUSY);
    assert(CMD(stray,DISABLE)==-EPERM);
    task.process=1;
    assert(CMD(manual,DISABLE)==-EPERM);
    assert(CMD(manual,ENABLE)==-EBUSY);
    assert(EVENT(FRAME,crm)==NOTIFY_OK && leases[0].expires==clock_ns+750000000ULL);
    assert(ids[1].refs==1 && ids[0].refs==1);
    struct task_struct next={23,1}, stranger={99,4};
    assert(!nezha_cam_percent(&next,1,TASK_UPDATE,1,10,0));
    assert(!nezha_cam_percent(current,2,TASK_UPDATE,1,10,0));
    assert(!nezha_cam_percent(current,1,PUT_PREV_TASK,1,10,7));
    assert(!nezha_cam_percent(&stranger,1,PICK_NEXT_TASK,1,10,0));
    assert(!STEP(IRQ_UPDATE,1) && !STEP(TASK_WAKE,1));
    CONFIG_QTI_VM=true; assert(!STEP(TASK_UPDATE,1)); CONFIG_QTI_VM=false;
    CONFIG_GUNYAH_GUEST=true; assert(!STEP(TASK_UPDATE,1)); CONFIG_GUNYAH_GUEST=false;
    feature=false; assert(!STEP(TASK_UPDATE,1)); feature=true;
    irqoff=false;assert(!STEP(TASK_UPDATE,1));irqoff=true;
    arch_core_cycles_prev=0;assert(!STEP(TASK_UPDATE,1));arch_core_cycles_prev=1;
    arch_const_cycles_prev=0;assert(!STEP(TASK_UPDATE,1));arch_const_cycles_prev=1;
    raw_write_seqcount_begin(&nezha_cam_seq);assert(!STEP(TASK_UPDATE,1));
    raw_write_seqcount_end(&nezha_cam_seq);
    assert(!reads);
    assert(!nezha_cam_percent(&next,1,PICK_NEXT_TASK,3,10,0));
    task=next;
    core_count+=100; stall_count+=7;
    assert(STEP(TASK_UPDATE,10)==7);
    assert(EVENT(FRAME,crm)==NOTIFY_OK);
    core_count+=100;stall_count+=86;
    assert(STEP(PUT_PREV_TASK,20)==10 && nezha_cam_cpu_data.adjusted==2);
    core_count+=100;stall_count+=5;assert(!STEP(TASK_UPDATE,30));
    ++task.tid;core_count+=100;stall_count+=3;assert(!STEP(TASK_UPDATE,40));
    core_count+=100;stall_count+=5;assert(!STEP(TASK_UPDATE,51));
    assert(EVENT(CLOSE,stray)==NOTIFY_OK && ids[1].refs==1);
    task.process=2;assert(EVENT(FRAME,crm)==NOTIFY_OK && !ids[1].refs && ids[2].refs==1);
    clock_ns=leases[0].expires;
    u64 count=reads;
    assert(!STEP(TASK_UPDATE,61) && reads==count);
    micam_sweep(NULL);
    assert(!ids[2].refs && ids[0].refs && lease_timeouts==1 && lease_sweep.pending);
    task.process=0; assert(!CMD(manual,SET_WDOG));
    clock_ns=leases[1].expires;
    assert(CMD(manual,SET_WDOG)==-ETIMEDOUT && lease_timeouts==2);
    assert_clean();
    assert(!CMD(manual,ENABLE) && EVENT(FRAME,crm)==NOTIFY_OK && ids[0].refs==2);
    task.process=1;
    assert(!micam_release(NULL,&manual) && ids[0].refs==1);
    assert(EVENT(CLOSE,crm)==NOTIFY_OK);assert_clean();

    struct nezha_cam_sample a={1,10,10,10,1}, b={1,20,10,10,1};
    for (u64 c=0;c<=256;c++)for(u64 s=0;s<=256;s++) {
        b.cycles=c+10;b.stalls=s+10;
        unsigned pct=(!c || s>=c)?0:(s*100/c);
        if(pct>10)pct=10;
        assert(nezha_cam_ratio(&a,&b,10)==pct);
        assert(walt_camera_demand(1000,pct)==1000-10*pct);
        assert(walt_camera_demand(U64_MAX,pct)>=U64_MAX-U64_MAX/10);
    }
    b.cycles=U64_MAX;b.stalls=U64_MAX/100+20;
    assert(!nezha_cam_ratio(&a,&b,10));
    unsigned long before=crm_frames;
    pthread_t workers[6];
    for(int i=0;i<6;i++)assert(!pthread_create(workers+i,NULL,traffic,(void *)(uintptr_t)(i+1)));
    for(int i=0;i<6;i++)assert(!pthread_join(workers[i],NULL));
    assert(crm_frames==before+3000);
    assert(EVENT(FRAME,crm)==NOTIFY_OK);
    char out[PAGE_SIZE];struct kernel_param param={0};
    assert(micam_get(out,&param)>0 && !strcmp(out,"1\n"));
    param.arg=&nezha_cam_live;
    assert(nezha_cam_count(out,&param)>0 && !strcmp(out,"2\n"));
    micam_exit();
    assert(!registered && !misc_up && !lease_sweep.pending);assert_clean();
    puts("PASS Nezha mi_cam, CRM/permission/expiry/unload, 6 x 1000 concurrent operations, 66049 AMU pairs");
}
"""

def strip_includes(s):
    return re.sub(r'^#include .*$', '', s, flags=re.M)

def run(root):
    r = root.resolve()
    c=r/CAM
    event=c/'drivers/nezha_cam_events.h'
    wh=(r/WALT/'nezha_cam_walt.h').read_text()
    wc=(r/WALT/'walt.c').read_text()
    topology=(r/TOPO).read_text()
    mi=(c/'drivers/mi_cam/mi_cam.c').read_text()
    assert wc.count('camera_pct = nezha_cam_percent(')==1
    assert wc.count('update_task_demand(p, rq, event, wallclock, camera_pct);')==1
    assert 'update_cpu_busy_time(p, rq, event, wallclock, irqtime);' in wc
    assert 'cycles_delta = nezha_' not in wc and 'read_sysreg' not in wh
    gate=topology[topology.index('bool nezha_camera_amu_local('):topology.index('EXPORT_SYMBOL_GPL(nezha_camera_amu_local)')]
    demand=wc[wc.index('static inline u64 walt_camera_demand('):wc.index('static u64 add_to_task_demand(')]
    source=PRE+gate+strip_includes(wh)+demand+strip_includes(event.read_text())+strip_includes(mi)+POST
    cc=shutil.which("cc") or shutil.which("clang") or shutil.which("gcc")
    with tempfile.TemporaryDirectory() as folder:
        d=Path(folder)
        shutil.copyfile(c / 'Kbuild.canoe', d / 'Kbuild.canoe')
        for target in ['y','']:
            for amu in ['y','']:
                for w in ['y','m','']:
                    command=['make','-s','--no-print-directory','-f','-','show',
                             'CONFIG_TARGET_PRODUCT_NEZHA='+target,'CONFIG_ARM64_AMU_EXTN='+amu,
                             'CONFIG_SCHED_WALT='+w,'src=.']
                    rule='include $(src)/Kbuild.canoe\nshow:\n\t@echo $(obj-m)\n'
                    objs=subprocess.check_output(command,text=True,input=rule,cwd=d).split()
                    assert objs.count('mi_cam.o')==int(bool(target and amu and w))
        (d/'lease.c').write_text(source)
        opts=['-O2','-std=gnu11','-Wall','-Werror','-Wno-unused-const-variable','-pthread']
        if os.environ.get('CAM_SANITIZE'):
            opts+=['-fsanitize=address,undefined','-no-pie']
        subprocess.run([cc,*opts,'lease.c','-o','lease'],cwd=d,check=True)
        subprocess.run([str(d/'lease')],cwd=d,check=True,timeout=30)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--top", type=Path, default=Path.cwd())
    run(parser.parse_args().top.resolve())
