#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Host regression for P1 AOD exit. Use --top for Android sources and --dtbo for optional raw images."""
from collections import Counter
import argparse
import os
from pathlib import Path
import struct
import subprocess
import tempfile

args = argparse.ArgumentParser(description=__doc__)
args.add_argument("--top", type=Path, default=Path.cwd())
args.add_argument("--dtbo", action="append", type=Path, default=[])
opts = args.parse_args()
dsi = opts.top / "kernel/xiaomi/sm8850-modules/qcom/opensource/display-drivers/msm/dsi"
display = (dsi / "dsi_display.c").read_text()
panel = (dsi / "dsi_panel.c").read_text()


def extract(source, start):
    i = source.index(start)
    return source[i:source.index("\n}", i) + 2] + "\n"


def check_dtbo(path):
    """Read P1 timing properties without mounting or executing anything."""
    buf = path.read_bytes()
    be = lambda b, off: struct.unpack_from(">I", b, off)[0]
    assert be(buf, 0) == 0xd7b7ab1e
    tally = Counter()
    for i in range(be(buf, 16)):
        p = be(buf, 20) + be(buf, 12) * i
        offset = be(buf, p + 4)
        dt = buf[offset:offset + be(buf, p)]
        assert be(dt, 0) == 0xd00dfeed
        strings = be(dt, 12)
        off = be(dt, 8)
        nodes = []
        while off < len(dt):
            kind = be(dt, off)
            off += 4
            if kind == 1:
                off = (dt.index(0, off) + 4) & ~3
                nodes.append({})
            elif kind == 2:
                attrs = nodes.pop()
                key = "qcom,mdss-dsi-nolp-command"
                if key not in attrs:
                    continue
                panel_attrs = next((n for n in reversed(nodes) if "mi,panel-id" in n), {})
                pid = int.from_bytes(panel_attrs.get("mi,panel-id", b""), "big")
                if pid not in (0x50310042020a, 0x503100420d0b):
                    continue
                assert be(panel_attrs["mi,max-brightness-normal"], 0) == (
                    5460 if pid == 0x50310042020a else 8191)
                assert "qcom,mdss-dsi-bl-inverted-dbv" in panel_attrs
                assert attrs[key + "-state"] == b"dsi_hs_mode\0"
                assert attrs[key] in (b"", bytes.fromhex("39000000000003510023"))
                if not attrs[key]:
                    status = "empty"
                elif key + "-update" in attrs:
                    assert attrs[key + "-update"] == struct.pack(">III", 0x51, 0, 2)
                    status = "annotated"
                else:
                    status = "fixed"
                if status != "empty":
                    assert status == ("fixed" if pid == 0x50310042020a else "annotated")
                tally[f"{pid:x} {status}"] += 1
            elif kind == 3:
                size, name = struct.unpack_from(">II", dt, off)
                off += 8
                name += strings
                label = dt[name:dt.index(0, name)].decode("ascii")
                nodes[-1][label] = dt[off:off + size]
                off = (off + size + 3) & ~3
            elif kind == 9:
                break
            else:
                assert kind == 4
    assert tally
    print("P1 timings", path, dict(tally), flush=True)


for image in opts.dtbo:
    check_dtbo(image)
assert "dsi_panel_p1_parse_nolp(priv_info, utils);" in panel
assert "panel->p1_reapply_dbv = 0;" in extract(panel, "int dsi_panel_disable(")
assert "u32 p1_reapply_dbv;" in (dsi / "dsi_panel.h").read_text()
assert "bool p1_nolp_fixed;" in (dsi / "dsi_defs.h").read_text()
assert "panel->p1_last_dbv = 0;" in extract(panel, "int dsi_panel_disable(")
assert "u32 p1_last_dbv;" in (dsi / "dsi_panel.h").read_text()
assert "bool p1_nolp_update;" in (dsi / "dsi_defs.h").read_text()
code = r"""
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <pthread.h>
#include <sched.h>
typedef uint8_t u8;
typedef uint32_t u32;
typedef uint64_t u64;
#define ARRAY_SIZE(t) (sizeof(t)/sizeof((t)[0]))
#define READ_ONCE(t) (t)
#define IS_ENABLED(t) (t)
#define MIPI_DCS_SET_DISPLAY_BRIGHTNESS 0x51
#define MIPI_DSI_DCS_LONG_WRITE 0x39
#define MAX_BL_SCALE_LEVEL 1024
#define MAX_SV_BL_SCALE_LEVEL 65535
#define DSI_CMD_SET_NOLP 0
#define DSI_CMD_SET_STATE_HS 1
#define SDE_MODE_DPMS_ON 0
#define SDE_MODE_DPMS_LP1 1
#define SDE_MODE_DPMS_LP2 2
#define SDE_MODE_DPMS_OFF 3
#define DSI_CMD_SET_OFF 1
#define DSI_WARN(...) ((void)0)
#define SDE_EVT32(...) ((void)0)
#define pr_warn_ratelimited(...) ((void)0)
#define dsi_display_set_lp2_load(display,enable) (0)
#define dsi_panel_set_lp1(panel) (0)
#define dsi_panel_set_lp2(panel) (0)
#define is_sim_panel(d) ((d)->sim)
#define DSI_BACKLIGHT_DCS 2
#define MSM_DISP_OP_HWIO 1
#define DSI_OP_CMD_MODE 1
#define FB_BLANK_UNBLANK 0
#define REGULATOR_MODE_NORMAL 0
#define CONNECTOR_PROP_LP 0
#define CONNECTOR_PROP_BRIGHTNESS 1
#define sde_connector_get_property(st,idx) ((st)[idx])
#define DSI_ERR(...) ((void)0)
#define DSI_DEBUG(...) ((void)0)
#define pr_info_ratelimited(...) do {if (0) printf(__VA_ARGS__);} while (0)
#define atomic_read(a) (*(a))
#define dsi_panel_initialized(p) ((p)->panel_initialized)
#define dsi_panel_is_type_oled(p) ((p)->oled)
#define dsi_pwr_panel_regulator_mode_set(...) ((void)0)
#define is_skip_op_required(d) ((d)->skip)
#define to_dsi_display(h) (h)
#define to_sde_connector(c) ((struct sde_connector *)(c))
static _Thread_local int held;
#define mutex_lock(m) do {assert(!held && !pthread_mutex_lock(m)); held=1;} while (0)
#define mutex_unlock(m) do {assert(held); held=0; assert(!pthread_mutex_unlock(m));} while (0)
#define lockdep_assert_held(m) assert(held)
struct dsi_parser_utils {
    void *data;
    void *(*find_property)(void *,const char *,int *);
    int (*count_u32_elems)(void *,const char *);
    int (*read_u32_array)(void *,const char *,u32 *,size_t);
};
struct dsi_cmd_desc {
    struct {int type, channel, flags, rx_len; size_t tx_len; const u8 *tx_buf;} msg;
    int ctrl, post_wait_ms, last_command, ctrl_flags;
};
struct dsi_panel_cmd_set {struct dsi_cmd_desc *cmds; int count,state;};
struct dsi_display_mode_priv_info {struct dsi_panel_cmd_set cmd_sets[1]; bool p1_nolp_update,p1_nolp_fixed;};
struct drm_connector {u32 *state;};
struct backlight_device {struct {int brightness,power; u32 state;} props;};
struct sde_connector {
    struct drm_connector base;
    void *display;
    struct backlight_device *bl_device;
    bool panel_dead,allow_bl_update,unset_bl_level_valid,bl_dirty_change,bl_scale_dirty;
    struct {bool video_psr_support;} vrr_caps;
    u32 num_bl_frames,bl_dirty_value,thermal_max_brightness;
};
struct dsi_display {struct dsi_panel *panel; struct drm_connector *drm_conn; bool skip,poms_pending,sim;};
struct dsi_backlight_config {
    u32 brightness,bl_level,bl_scale,bl_scale_sv,brightness_max_level,bl_max_level,bl_min_level;
    struct lut {u32 length,mapped_bl[1];} *dimming_bl_lut;
    int type; bool bl_inverted_dbv,lp_mode,bl_dcs_subtype;
};
struct node {u64 id; u32 normal; int err;};
struct mode {struct dsi_display_mode_priv_info *priv_info;};
struct dsi_panel {
    struct dsi_display *host;
    struct dsi_backlight_config bl_config;
    struct {bool ext_bridge_mode;} host_config;
    struct mode *cur_mode;
    struct node *panel_of_node;
    const char *type;
    bool panel_initialized,oled;
    int disp_op,panel_mode,power_mode,esd_recovery_pending;
    pthread_mutex_t panel_lock;
#if CONFIG_TARGET_PRODUCT_NEZHA
    u32 p1_last_dbv,p1_reapply_dbv;
#endif
};
static struct dsi_panel p = {.panel_lock=PTHREAD_MUTEX_INITIALIZER};
static struct dsi_display d;
static struct sde_connector s;
static struct backlight_device bd;
static struct node n;
static struct dsi_display_mode_priv_info priv;
static struct mode mode;
static struct dsi_cmd_desc cmd;
static u8 orig[3] = {0x51,0,35};
static u32 state[2];
static int original_count, replacement_count, tx_err, set_err;
static u32 sent, rechecked;
static int checks, post_change;
static int dsi_panel_set_backlight(struct dsi_panel *panel, u32 level) {
    assert(held && panel==&p && level<=16383);
    return set_err;
}
static int dsi_panel_tx_cmd_set(struct dsi_panel *panel,int type,bool flush) {
    assert(held && panel==&p && !flush);
    if (type==DSI_CMD_SET_OFF) return 0;
    assert(type==DSI_CMD_SET_NOLP);
    ++original_count;
    return tx_err;
}
#if CONFIG_TARGET_PRODUCT_NEZHA
static int of_property_read_u64(struct node *a,const char *key,u64 *v) {
    assert(!strcmp(key,"mi,panel-id")); *v=a->id; return a->err;
}
static int of_property_read_u32(struct node *a,const char *key,u32 *v) {
    assert(!strcmp(key,"mi,max-brightness-normal")); *v=a->normal; return a->err;
}
static int dsi_host_transfer_sub(struct dsi_display *host,struct dsi_cmd_desc *c,bool flush) {
    assert(held && host==&d && c!=&cmd && c->msg.tx_buf!=orig && !flush);
    assert(!c->ctrl_flags && c->msg.tx_len==3 && c->msg.tx_buf[0]==0x51);
    sent=(u32)c->msg.tx_buf[1]*256+c->msg.tx_buf[2];
    ++replacement_count;
    c->ctrl_flags=0x7a;
    return tx_err;
}
static int words=3, read_err, prop_size=12;
static void *find_prop(void *a,const char *key,int *len) {
    assert(len && !strcmp(key,"qcom,mdss-dsi-nolp-command-update"));
    if (prop_size<0) return NULL;
    *len=prop_size;
    return a;
}
static int count_u32(void *a, const char *key) {
    (void)a; assert(!strcmp(key,"qcom,mdss-dsi-nolp-command-update")); return words;
}
static int read_u32(void *a,const char *key,u32 *out,size_t size) {
    assert(size==3 && count_u32(a,key)==3); memcpy(out,a,12); return read_err;
}
"""
code += extract(panel, "static void dsi_panel_p1_parse_nolp(")
code += extract(display, "u32 dsi_display_p1_nolp_dbv_locked(")
code += extract(panel, "static int dsi_panel_p1_tx_nolp_locked(")
code += "#endif\n"
code += extract(display, "int dsi_display_set_backlight(")
code += extract(panel, "int dsi_panel_set_nolp(")
code += extract(panel, "int dsi_panel_disable(")
code += r"""
#if CONFIG_TARGET_PRODUCT_NEZHA
/* Model the core's fresh read and the SDE blanking / thermal limits.
 * Force a property change after revalidation but before that read. */
static int backlight_update_status(struct backlight_device *b) {
    assert(!held && b==&bd && p.power_mode==SDE_MODE_DPMS_ON && p.panel_initialized);
    ++checks;
    if (post_change==1) b->props.brightness=0;
    if (post_change==2) s.thermal_max_brightness=200;
    if (post_change==3) b->props.state=1;
    if (post_change==4) b->props.brightness=100;
    rechecked=b->props.state || b->props.power ? 0 : (u32)b->props.brightness;
    if (rechecked>s.thermal_max_brightness) rechecked=s.thermal_max_brightness;
    p.bl_config.brightness=rechecked;
    return dsi_display_set_backlight(&s.base,&d,rechecked);
}
"""
code += extract(display, "static void dsi_display_p1_complete_nolp(")
code += "#endif\n"
code += extract(display, "int dsi_display_set_power(")
code += r"""
static void prepare(u32 level) {
    tx_err=set_err=post_change=0;
    state[0]=SDE_MODE_DPMS_ON; state[1]=level;
    bd=(struct backlight_device){.props.brightness=level};
    s=(struct sde_connector){.base.state=state,.display=&d,.bl_device=&bd,
        .allow_bl_update=true,.thermal_max_brightness=16383};
    d=(struct dsi_display){.panel=&p,.drm_conn=&s.base};
    n=(struct node){.id=0x503100420d0bULL,.normal=8191};
    cmd=(struct dsi_cmd_desc){.msg.type=0x39,.msg.tx_buf=orig,.msg.tx_len=3,
        .last_command=true,.ctrl_flags=18};
    priv=(struct dsi_display_mode_priv_info){.p1_nolp_update=true,.cmd_sets={{&cmd,1,1}}};
    mode.priv_info=&priv; p.cur_mode=&mode;
    p.panel_of_node=&n; p.host=&d; p.panel_initialized=p.oled=true;
    p.disp_op=MSM_DISP_OP_HWIO; p.panel_mode=DSI_OP_CMD_MODE;
    p.power_mode=SDE_MODE_DPMS_ON; p.esd_recovery_pending=0;
    p.type="primary"; p.host_config.ext_bridge_mode=false;
    p.bl_config=(struct dsi_backlight_config){.type=DSI_BACKLIGHT_DCS,
        .bl_inverted_dbv=true,.brightness=level,.bl_min_level=7,.bl_max_level=16383,
        .brightness_max_level=16383,.bl_scale=1024,.bl_scale_sv=65535};
    assert(!dsi_display_set_backlight(&s.base,&d,level));
    p.power_mode=SDE_MODE_DPMS_LP1;
}
static int cases;
static void resume(bool dynamic) {
    int before=original_count, changed=replacement_count;
    struct dsi_cmd_desc copy=cmd;
    assert(dsi_panel_set_nolp(&p)==tx_err);
    assert(!memcmp(&copy,&cmd,sizeof(cmd)) && !memcmp(orig,"\x51\x00\x23",3));
    if (dynamic && CONFIG_TARGET_PRODUCT_NEZHA) {
        assert(sent==state[1] && replacement_count==changed+1 && original_count==before);
    } else {
        assert(original_count==before+1 && replacement_count==changed);
    }
    ++cases;
}
#define REJECT(change) do { prepare(1234); change; resume(false); } while (0)
static void fixed_panel(void) {
    n.id=0x50310042020aULL; n.normal=5460;
    priv.p1_nolp_fixed=true; priv.p1_nolp_update=false;
}
static void resume_power(bool dynamic, bool reapply) {
    int orig_count=original_count, changes=replacement_count, prior=checks;
    struct dsi_cmd_desc copy=cmd;
    int rc=dsi_display_set_power(&s.base,SDE_MODE_DPMS_ON,&d);
    assert(rc==tx_err);
    assert(!memcmp(&copy,&cmd,sizeof(cmd)) && !memcmp(orig,"\x51\x00\x23",3));
    assert(original_count==orig_count+!(dynamic && CONFIG_TARGET_PRODUCT_NEZHA));
    assert(replacement_count==changes+(dynamic && CONFIG_TARGET_PRODUCT_NEZHA));
    if (dynamic && CONFIG_TARGET_PRODUCT_NEZHA) assert(sent==state[1]);
    if (reapply && CONFIG_TARGET_PRODUCT_NEZHA) {
        assert(checks==prior+1);
        if (!post_change) assert(rechecked==state[1]);
    } else assert(checks==prior);
    if (!rc) assert(p.power_mode==SDE_MODE_DPMS_ON);
    else assert(p.power_mode!=SDE_MODE_DPMS_ON);
    ++cases;
}
#define FIXED_REJECT(change) do {prepare(1234); fixed_panel(); change; resume_power(false,false);} while (0)
static void *race(void *unused) {
    (void)unused;
    for (int i=0;i<2000;i++) {
        assert(!dsi_display_set_backlight(&s.base,&d,0));
        if (!(i%64)) sched_yield();
    }
    return NULL;
}
int main(void) {
#if CONFIG_TARGET_PRODUCT_NEZHA
    u32 update[3]={0x51,0,2};
    struct dsi_parser_utils u={update,find_prop,count_u32,read_u32};
    dsi_panel_p1_parse_nolp(&priv,&u);
    assert(priv.p1_nolp_update && !priv.p1_nolp_fixed);
    for (int i=0;i<3;i++) {
        update[i]++; dsi_panel_p1_parse_nolp(&priv,&u); update[i]--;
        assert(!priv.p1_nolp_update && !priv.p1_nolp_fixed);
    }
    for (prop_size=-1;prop_size<=16;prop_size++) {
        dsi_panel_p1_parse_nolp(&priv,&u);
        assert(priv.p1_nolp_fixed==(prop_size<0));
        assert(priv.p1_nolp_update==(prop_size==12));
    }
    prop_size=12;
    for (words=-1;words<=5;words++) {
        dsi_panel_p1_parse_nolp(&priv,&u);
        assert(priv.p1_nolp_update==(words==3) && !priv.p1_nolp_fixed);
    }
    words=3; read_err=-1; dsi_panel_p1_parse_nolp(&priv,&u);
    assert(!priv.p1_nolp_update && !priv.p1_nolp_fixed);
#endif
    for (int variant=0;variant<2;variant++) {
        for (int lp=1;lp<=2;lp++) {
            for (u32 level=0;level<=16383;level++) {
                prepare(level);
                p.power_mode=lp;
                if (variant) fixed_panel();
                bool normal=level>=7 && level<=n.normal;
                resume_power(!variant && normal,variant && normal && level!=35);
            }
        }
    }
    REJECT(n.id=0x50310042020aULL; n.normal=5460; priv.p1_nolp_update=false);
    REJECT(n.id=123); REJECT(n.normal=16383); REJECT(n.err=-1);
    REJECT(p.panel_of_node=NULL); REJECT(p.type="secondary"); REJECT(p.oled=false);
    REJECT(p.power_mode=0); REJECT(p.power_mode=3); REJECT(p.disp_op=9);
    REJECT(p.panel_mode=0); REJECT(p.esd_recovery_pending=1);
    REJECT(p.host_config.ext_bridge_mode=true); REJECT(p.bl_config.bl_inverted_dbv=false);
    REJECT(p.bl_config.bl_dcs_subtype=true); REJECT(p.bl_config.type=0);
    REJECT(p.bl_config.lp_mode=true); REJECT(priv.p1_nolp_update=false);
    REJECT(priv.cmd_sets[0].count=0); REJECT(priv.cmd_sets[0].state=0);
    REJECT(priv.cmd_sets[0].count=2); REJECT(cmd.msg.tx_len=2);
    REJECT(cmd.msg.tx_buf=(const u8 *)"\x51\x00\x55");
    REJECT(cmd.msg.type=0x15); REJECT(cmd.msg.rx_len=1);
    REJECT(cmd.msg.flags=0x40); REJECT(cmd.msg.channel=1);
    REJECT(cmd.ctrl=1); REJECT(cmd.post_wait_ms=1); REJECT(cmd.last_command=false);
    REJECT(d.skip=true); REJECT(d.poms_pending=true); REJECT(d.drm_conn=NULL);
    REJECT(s.panel_dead=true); REJECT(s.allow_bl_update=false); REJECT(s.bl_device=NULL);
    REJECT(s.unset_bl_level_valid=true); REJECT(s.bl_dirty_change=true);
    REJECT(s.bl_scale_dirty=true); REJECT(s.vrr_caps.video_psr_support=true);
    REJECT(s.num_bl_frames=3); REJECT(bd.props.power=1); REJECT(bd.props.state=2);
    REJECT(bd.props.brightness=0); REJECT(s.thermal_max_brightness=1233);
    REJECT(p.bl_config.brightness=0); REJECT(p.bl_config.bl_level=0);
    REJECT(p.bl_config.brightness_max_level=8191); REJECT(p.bl_config.bl_scale=512);
    REJECT(p.bl_config.bl_scale_sv=123); REJECT(p.bl_config.dimming_bl_lut=&(struct lut){0});
    REJECT(state[0]=1); REJECT(state[1]=0); REJECT(state[1]=8192);
    REJECT(s.base.state=NULL);
    REJECT(assert(!dsi_display_set_backlight(&s.base,&d,412)));
    REJECT(d.sim=true);
    REJECT(n.id=0x50310042020aULL; n.normal=5460);
    REJECT(priv.p1_nolp_fixed=true);
    FIXED_REJECT(priv.cmd_sets[0].count=0);
    FIXED_REJECT(priv.cmd_sets[0].state=0);
    FIXED_REJECT(priv.p1_nolp_update=true);
    FIXED_REJECT(priv.p1_nolp_fixed=false);
    FIXED_REJECT(n.id=0x503100420d0bULL; n.normal=8191);
    FIXED_REJECT(n.id=0x50310042020bULL);
    FIXED_REJECT(n.normal=8191);
    FIXED_REJECT(tx_err=-EIO);
    FIXED_REJECT(cmd.msg.tx_buf=(const u8 *)"\x51\x00\x2d");
    FIXED_REJECT(cmd.msg.flags=0x40);
    FIXED_REJECT(p.type="secondary");
    FIXED_REJECT(s.thermal_max_brightness=100);
    FIXED_REJECT(s.unset_bl_level_valid=true);
    FIXED_REJECT(s.bl_dirty_change=true);
    FIXED_REJECT(s.bl_scale_dirty=true);
    FIXED_REJECT(s.allow_bl_update=false);
    FIXED_REJECT(p.esd_recovery_pending=1);
    FIXED_REJECT(d.skip=true);
    FIXED_REJECT(d.poms_pending=true);
    FIXED_REJECT(d.sim=true);
    FIXED_REJECT(bd.props.brightness=0);
    FIXED_REJECT(bd.props.power=1);
    FIXED_REJECT(bd.props.state=2);
    FIXED_REJECT(state[1]=0);
    FIXED_REJECT(assert(!dsi_display_set_backlight(&s.base,&d,0)));
    FIXED_REJECT(assert(!dsi_display_set_backlight(&s.base,&d,412)));
    FIXED_REJECT(set_err=-EIO; assert(dsi_display_set_backlight(&s.base,&d,1234)==-EIO));
    for (int variant=0; variant<2; variant++) {
        prepare(1234); if (variant) fixed_panel();
        assert(!dsi_display_set_backlight(&s.base,&d,412));
        assert(!dsi_display_set_backlight(&s.base,&d,1234));
        resume_power(!variant,variant);
        prepare(1234); if (variant) fixed_panel();
        assert(!dsi_display_set_backlight(&s.base,&d,0));
        assert(!dsi_display_set_backlight(&s.base,&d,1234));
        resume_power(false,false);
        prepare(1234); if (variant) fixed_panel();
        assert(!dsi_display_set_backlight(&s.base,&d,412));
        bd.props.brightness=412; state[1]=412; p.bl_config.brightness=412;
        resume_power(false,false);
    }
#if CONFIG_TARGET_PRODUCT_NEZHA
    for (int i=0;i<8;i++) {
        prepare(1234); fixed_panel();
        assert(!dsi_panel_set_nolp(&p) && p.p1_reapply_dbv==1234);
        int before=checks;
        switch (i) {
        case 0: s.thermal_max_brightness=34; break;
        case 1: p.esd_recovery_pending=1; break;
        case 2: assert(!dsi_panel_disable(&p)); break;
        case 3: bd.props.brightness=0; break;
        case 4: s.unset_bl_level_valid=true; break;
        case 5: assert(!dsi_display_set_backlight(&s.base,&d,0)); break;
        case 6: state[1]=0; break;
        case 7: assert(!dsi_display_set_backlight(&s.base,&d,1234)); break;
        }
        dsi_display_p1_complete_nolp(&d);
        assert(!p.p1_reapply_dbv && checks==before);
        if (i==2) assert(!p.p1_last_dbv && p.power_mode==SDE_MODE_DPMS_OFF);
        ++cases;
    }
    const u32 expected[]={0,0,200,0,100};
    for (int i=1;i<=4;i++) {
        prepare(1234); fixed_panel(); post_change=i;
        resume_power(false,true);
        assert(rechecked==expected[i] && p.p1_last_dbv==expected[i]);
        int before=checks;
        dsi_display_p1_complete_nolp(&d);
        assert(checks==before);
    }
    prepare(1234); fixed_panel(); set_err=-EIO;
    resume_power(false,true); assert(!p.p1_last_dbv && !p.p1_reapply_dbv);
#endif
    REJECT(s.bl_dirty_change=true; assert(!dsi_display_set_backlight(&s.base,&d,1234)); s.bl_dirty_change=false);
    REJECT(set_err=-EIO; assert(dsi_display_set_backlight(&s.base,&d,1234)==-EIO));
    prepare(1234); tx_err=-EIO; resume(true); tx_err=0; resume(false);
    prepare(1234); p.panel_initialized=false;
    int a=original_count+replacement_count;
    assert(!dsi_panel_set_nolp(&p) && a==original_count+replacement_count);
    prepare(1234);
    pthread_t writer;
    assert(!pthread_create(&writer,NULL,race,NULL));
    for (int i=0;i<2000;i++) assert(!dsi_panel_set_nolp(&p));
    assert(!pthread_join(writer,NULL)); resume(false);
    assert(!pthread_mutex_destroy(&p.panel_lock));
    printf("PASS %s %d AOD cases, 2000 concurrent zero-write iterations\n",
           CONFIG_TARGET_PRODUCT_NEZHA ? "nezha" : "myron",cases);
    return 0;
}
"""
with tempfile.TemporaryDirectory(prefix="p1-nolp-") as tmp:
    c = Path(tmp) / "test.c"
    c.write_text(code)
    exe = Path(tmp) / "test"
    for nezha in ("1", "0"):
        subprocess.run([os.getenv("CC", "cc"), "-std=gnu11", "-Wall", "-Werror", "-pthread",
                        "-O2", "-DCONFIG_TARGET_PRODUCT_NEZHA=" + nezha, str(c), "-o", str(exe)],
                       check=True)
        subprocess.run([str(exe)], check=True)
