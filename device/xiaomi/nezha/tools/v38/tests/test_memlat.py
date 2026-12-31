#!/usr/bin/env python3
"""Compile real min/max stores and PM callbacks with a host notifier/SCMI harness."""
import argparse
import hashlib
import os
import pathlib
import shutil
import subprocess
import tempfile

PATH = pathlib.Path("kernel/xiaomi/sm8850/drivers/soc/qcom/dcvs/memlat.c")
ORIGINAL = "8895eb422095becbeacd70a6f5585089bd36bc4d8366c7c61acf433718133fa5"
START = "#ifdef CONFIG_TARGET_PRODUCT_NEZHA"
END = "#ifndef CONFIG_TARGET_PRODUCT_NEZHA"


def without_nezha(text):
    # All guards added by this patch are nonnested. Reject ambiguous sources.
    out, enabled, guarded = [], True, False
    for line in text.splitlines(keepends=True):
        code = line.strip()
        if code in (START, END):
            assert not guarded
            guarded, enabled = True, code == END
        elif guarded and code == "#else":
            enabled = not enabled
        elif guarded and code == "#endif":
            guarded, enabled = False, True
        elif guarded and code.startswith("#if"):
            raise ValueError("nested Nezha guard")
        elif enabled:
            out.append(line)
    assert not guarded
    return "".join(out)


PRE = r"""
#include <assert.h>
#include <errno.h>
#include <pthread.h>
#include <stddef.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <sys/types.h>

typedef uint32_t u32;
#define max(a,b) ((a) > (b) ? (a) : (b))
#define min(a,b) ((a) < (b) ? (a) : (b))
#define clamp(v,a,b) min(max((v),(a)),(b))
#define container_of(p,t,m) ((t *)((char *)(p) - offsetof(t,m)))
#define mutex_lock(m) assert(pthread_mutex_lock(m)==0)
#define mutex_unlock(m) assert(pthread_mutex_unlock(m)==0)
#define pr_err(...) ((void)0)
#define dev_err_ratelimited(...) ((void)++warnings)
#define to_memlat_mon(k) container_of(k, struct memlat_mon, kobj)
#define CPUCP_MON 4
#define MEMLAT_SET_MIN_FREQ 1
#define MEMLAT_SET_MAX_FREQ 2
#define MEMLAT_ALGO_STR 0x4d454d4c4154ULL
#define PM_SUSPEND_PREPARE 3
#define PM_POST_SUSPEND 4
#define NOTIFY_OK 1
#define NOTIFY_DONE 0
struct attribute { int unused; };
struct kobject { int unused; };
struct device { void (*release)(void *); void *arg; };
struct scalar_param_msg { u32 hw_type, mon_idx, val; };
struct notifier_block {
    int (*notifier_call)(struct notifier_block *, unsigned long, void *);
    bool registered;
};
struct work_struct { void (*fn)(struct work_struct *); bool queued; };
static int reg_error, action_error, warnings, scmi_error;
#define INIT_WORK(w,f) ((w)->fn=(f))
static bool queue_work(void *wq, struct work_struct *w) {
    assert(wq != NULL && w->fn);
    bool already = w->queued;
    w->queued = true;
    return !already;
}
static void cancel_work_sync(struct work_struct *w) { w->queued = false; }
static int register_pm_notifier(struct notifier_block *n) {
    assert(n->notifier_call && !n->registered);
    if (!reg_error) n->registered = true;
    return reg_error;
}
static void unregister_pm_notifier(struct notifier_block *n) {
    assert(n->registered);
    n->registered = false;
}
static int devm_add_action_or_reset(struct device *d, void (*f)(void *), void *arg) {
    if (action_error) { f(arg); return action_error; }
    d->release = f; d->arg = arg;
    return 0;
}
static int kstrtouint(const char *s, int base, unsigned int *o) {
    char *p;
    if (!*s || s[0]=='-') return -EINVAL;
    unsigned long v = strtoul(s, &p, base);
    if (*p || v > UINT32_MAX) return -EINVAL;
    *o = v; return 0;
}
static pthread_mutex_t memlat_lock = PTHREAD_MUTEX_INITIALIZER;
static unsigned int calls[3], sent[3], last_op[3];
static int marker;
static int set_param(void *ph, struct scalar_param_msg *msg, uint64_t algo,
                     int cmd, size_t n) {
    unsigned i = msg->mon_idx;
    assert(ph == &marker && algo == MEMLAT_ALGO_STR && n == sizeof(*msg));
    assert(i < 3 && msg->hw_type == 7 && msg->val >= 100 && msg->val <= 900);
    ++calls[i]; last_op[i] = cmd; sent[i] = msg->val;
    return scmi_error;
}
struct qcom_scmi_vendor_ops {
    int (*set_param)(void *, struct scalar_param_msg *, uint64_t, int, size_t);
};
static const struct qcom_scmi_vendor_ops real_ops = {set_param};
static struct fake_data {
    const struct qcom_scmi_vendor_ops *ops;
    void *ph, *memlat_wq;
} fake_data = {&real_ops, &marker, &marker}, *memlat_data = &fake_data;
struct memlat_group { u32 hw_min_freq, hw_max_freq, hw_type; };
struct memlat_mon {
    struct kobject kobj;
    struct device *dev;
    struct memlat_group *memlat_grp;
    u32 min_freq, max_freq, type, index;
    pthread_mutex_t sysfs_lock;
"""
POST = r"""
#define floor_write(m, s) store_min_freq(&(m)->kobj, NULL, s, sizeof(s)-1)
#define ceil_write(m, s) store_max_freq(&(m)->kobj, NULL, s, sizeof(s)-1)
static void event(struct memlat_mon *m, unsigned long ev) {
    struct notifier_block *n = &m->min_freq_pm;
    assert(n->registered);
    unsigned before = calls[m->index];
    assert(n->notifier_call(n, ev, NULL) == (ev == 77 ? NOTIFY_DONE : NOTIFY_OK));
    assert(calls[m->index] == before);
}
static void flush(struct memlat_mon *m) {
    struct work_struct *w = &m->min_freq_work;
    if (w->queued) { w->queued = false; w->fn(w); }
}
static void *worker(void *arg) { flush(arg); return NULL; }
static void *writer(void *arg) {
    struct memlat_mon *m = arg;
    assert(floor_write(m, "570") == 3);
    return NULL;
}
int main(void) {
    struct memlat_group grp = {100, 900, 7};
    struct device dev[3] = {0};
    struct memlat_mon mons[3] = {0};
    struct memlat_mon *a = &mons[0], *b = &mons[1], *c = &mons[2];
    for (int i=0; i<3; ++i) {
        struct memlat_mon *m = &mons[i];
        m->dev = &dev[i]; m->memlat_grp = &grp; m->index = i;
        m->min_freq = 100; m->max_freq = 900;
        m->type = i==2 ? 1 : CPUCP_MON;
        assert(!pthread_mutex_init(&m->sysfs_lock, NULL));
    }
    reg_error = -EBUSY;
    assert(nezha_min_freq_register(b) == reg_error);
    assert(!b->min_freq_pm.registered);
    assert(floor_write(b, "300") == 3 && b->min_freq == 300);
    reg_error = 0; action_error = -ENOMEM;
    assert(nezha_min_freq_register(b) == action_error);
    assert(!b->min_freq_pm.registered && !dev[1].release);
    action_error = 0;
    assert(!nezha_min_freq_register(a) && !nezha_min_freq_register(b));
    assert(floor_write(c, "720") == 3 && c->min_freq == 720 && !calls[2]);
    assert(floor_write(a, "4294967295") == 10 && a->min_freq==900);
    assert(floor_write(a, "0") == 1 && a->min_freq==100);
    scmi_error = -EIO;
    assert(floor_write(a, "200") == -EIO && a->min_freq == 100);
    scmi_error = 0;
    unsigned cnt = calls[0];
    event(a, PM_SUSPEND_PREPARE); event(b, PM_SUSPEND_PREPARE);
    event(a, 77);
    assert(floor_write(a, "222") == 3 && floor_write(a, "830") == 3);
    assert(floor_write(a, "-9") < 0 && floor_write(a, "x") < 0);
    assert(floor_write(b, "620") == 3);
    assert(calls[0]==cnt && a->min_freq==100 && b->min_freq==300);
    event(a, PM_POST_SUSPEND); event(b, PM_POST_SUSPEND);
    event(a, PM_POST_SUSPEND);
    flush(b); assert(b->min_freq==620 && sent[1]==620);
    assert(ceil_write(a, "640")==3 && last_op[0]==MEMLAT_SET_MAX_FREQ);
    flush(a); flush(a);
    assert(calls[0]==cnt+2 && sent[0]==640 && a->min_freq==640);
    assert(last_op[0]==MEMLAT_SET_MIN_FREQ);
    assert(ceil_write(a,"100")==3 && a->max_freq==640);
    event(a, PM_SUSPEND_PREPARE); assert(floor_write(a, "110")==3);
    event(a, PM_POST_SUSPEND);
    event(a, PM_SUSPEND_PREPARE); flush(a);
    assert(a->min_freq==640 && a->min_freq_pending);
    assert(floor_write(a, "320")==3);
    event(a, PM_POST_SUSPEND); flush(a);
    assert(sent[0]==320 && !a->min_freq_pending && a->min_freq==320);
    event(a, PM_SUSPEND_PREPARE); assert(floor_write(a, "300")==3);
    event(a, PM_POST_SUSPEND);
    cnt = calls[0]; assert(floor_write(a, "390")==3); flush(a);
    assert(calls[0]==cnt+1 && sent[0]==390);
    event(a, PM_SUSPEND_PREPARE); assert(floor_write(a, "300")==3);
    event(a, PM_POST_SUSPEND);
    scmi_error = -ETIMEDOUT; flush(a); scmi_error = 0;
    assert(a->min_freq==390 && warnings==1 && !a->min_freq_pending);
    event(a,PM_SUSPEND_PREPARE); assert(floor_write(a,"410")==3);
    event(a,PM_POST_SUSPEND); memlat_data->ops=NULL;
    flush(a); assert(a->min_freq==390 && warnings==2);
    assert(floor_write(a, "501")==3 && a->min_freq==501);
    memlat_data->ops=&real_ops;
    for (int i=0; i<256; ++i) {
        pthread_t t1,t2;
        event(a, PM_SUSPEND_PREPARE); assert(floor_write(a,"250")==3);
        event(a, PM_POST_SUSPEND);
        assert(!pthread_create(&t1,NULL,worker,a));
        assert(!pthread_create(&t2,NULL,writer,a));
        assert(!pthread_join(t1,NULL) && !pthread_join(t2,NULL));
        assert(a->min_freq==570 && sent[0]==570 && !a->min_freq_pending);
    }
    event(b, PM_SUSPEND_PREPARE); assert(floor_write(b,"222")==3);
    event(b, PM_POST_SUSPEND);
    cnt = calls[1]; dev[1].release(dev[1].arg); flush(b);
    assert(!b->min_freq_pm.registered && !b->min_freq_pending && calls[1]==cnt);
    dev[0].release(dev[0].arg);
    puts("PASS MEMLAT PM, bounds, faults, remove, 256 replay/write races");
    return 0;
}
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--top", type=pathlib.Path, default=pathlib.Path.cwd())
    args = ap.parse_args()
    src = (args.top / PATH).read_text(encoding="utf-8")
    if hashlib.sha256(without_nezha(src).encode()).hexdigest() != ORIGINAL:
        raise RuntimeError("Non-Nezha source changed from the reviewed 6.12.123 base")
    mon = src[src.index('struct memlat_mon {'):].split('};',1)[0]
    fields = mon[mon.index(START):]
    body = src[src.index(START,src.index('#define store_grp_attr')):src.index('static ssize_t show_freq_map(')]
    probe = src[src.index('static int memlat_mon_probe('):src.index('static int qcom_memlat_probe(')]
    assert probe.index("mutex_init(&mon->sysfs_lock)") < probe.index("kobject_init_and_add(")
    assert probe.index("nezha_min_freq_register(mon)") > probe.index("kobject_init_and_add(")
    test = PRE + fields + "\n};\n" + body + POST
    cc = shutil.which("cc") or shutil.which("clang") or shutil.which("gcc")
    if not cc:
        raise RuntimeError("host C compiler missing")
    with tempfile.TemporaryDirectory(prefix="nezha-memlat-") as tmp:
        work = pathlib.Path(tmp)
        (work / "case.c").write_text(test)
        subprocess.run([cc, "-std=gnu11", "-O2", "-DCONFIG_TARGET_PRODUCT_NEZHA=1",
                        "-Wall", "-Werror", "-pthread", "case.c", "-o", "case"],
                       check=True, cwd=work)
        subprocess.run([str(work / "case")], check=True, timeout=30)
    print("PASS MEMLAT non-Nezha source matches original byte for byte")


if __name__ == "__main__":
    main()
