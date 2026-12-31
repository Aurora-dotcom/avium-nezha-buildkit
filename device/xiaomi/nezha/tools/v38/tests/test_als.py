#!/usr/bin/env python3
"""Run the real alsd loop against local backlight descriptors and fake Android services."""
from pathlib import Path
import argparse
import os
import subprocess
import tempfile

SOURCE = Path("device/xiaomi/sm8850-common/alsd/alsd.cpp")
HEADERS = ("aidl/vendor/xiaomi/sensor/citsensorservice/ICitSensorService.h",
           "android/binder_manager.h", "log/log.h", "sys/system_properties.h")
CASES = ("stale", "transient", "bad-number", "overflow", "wake", "arm-race", "idle",
         "no-notify", "poll-error", "duplicate-event", "secondary", "myron", "unknown",
         "binder", "binder-dump", "service-late", "boot-late", "equal-after-wake")

HARNESS = r"""
#include <algorithm>
#include <cassert>
#include <cerrno>
#include <climits>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <fcntl.h>
#include <memory>
#include <poll.h>
#include <set>
#include <string>
#include <unistd.h>

using namespace std;
static string scenario;
static int opens, reads, events, sets, dumps, connects, sleeps, notifyOpen;
static set<int> live;
static bool alternate;
static int marker = -1;

static void put(const char* name, const char* value) {
    auto f = fopen(name,"w");
    assert(f && fputs(value,f)>=0 && fclose(f)==0);
}
static void done() { exit(0); }
static int fakeOpen(const char* path,int flags) {
    assert(flags == (O_RDONLY | O_CLOEXEC));
    bool secondary = strstr(path, "panel1-");
    bool notify = strstr(path, "/actual_brightness");
    assert(secondary || strstr(path, "panel0-"));
    if (!notify && !secondary) ++opens;
    if (secondary && !alternate) { errno=ENOENT; return -1; }
    if (notify) {
        ++notifyOpen;
        if (scenario == "no-notify") { errno=EACCES; return -1; }
    }
    int fd = open(notify ? "actual" : (secondary ? "panel1" : "panel0"),flags);
    if (fd>=0) {
        assert(live.insert(fd).second);
        if (notify && !secondary) marker=fd;
    }
    return fd;
}
static int fakeClose(int fd) {
    assert(live.erase(fd)==1);
    if(fd==marker) marker=-1;
    return close(fd);
}
static ssize_t fakeRead(int fd,void* buf,size_t n,off_t offset) {
    assert(live.count(fd)==1 && ++reads<150);
    if(scenario=="arm-race" && fd==marker) put("panel0","491\n");
    if(scenario=="transient" && reads==1) {errno=EIO; return -1;}
    return pread(fd,buf,n,offset);
}
static int fakePoll(pollfd* p,nfds_t nfds, int timeout) {
    assert(nfds==2 && timeout==1500 && p[0].events==POLLPRI && p[0].fd==marker);
    assert(++events<25);
    if(scenario=="idle") {
        assert(opens==1 && !sets && !dumps);
        if(events==20) done();
        return 0;
    }
    if(scenario=="poll-error") { errno=EIO; return -1; }
    assert(scenario=="wake" || scenario=="duplicate-event" || scenario=="equal-after-wake");
    if (scenario!="duplicate-event") put("panel0","491\n");
    p[0].revents=POLLPRI|POLLERR;
    return 1;
}
static int fakeSleep(const timespec* ts, timespec*) {
    long ms=ts->tv_sec*1000+ts->tv_nsec/1000000;
    assert(++sleeps<=20);
    if(scenario=="myron" || scenario=="unknown") {
        assert(ms==1500 && notifyOpen==0 && opens==1 && !sets && !events);
        if(sleeps==20) done();
        return 0;
    }
    if(scenario=="service-late" || scenario=="boot-late") {
        if(sleeps==1) {
            assert(ms==1500 && live.empty());
            put("panel0","491\n");
            return 0;
        }
        assert(opens==2 && ms==300 && sets==1 && dumps==1);
        done();
    }
    if(scenario=="binder" || scenario=="binder-dump") {
        assert(live.empty() && ms==(1500L<<(sleeps-1)));
        if(sleeps==4) { assert(opens==4 && sets==4); done(); }
        return 0;
    }
    if(scenario=="stale" || scenario=="bad-number" || scenario=="overflow") {
        assert(ms==300);
        if (sleeps==1) {
            put("replacement","491\n");
            assert(rename("replacement","panel0")==0);
            assert(!sets && live.size()==2);
        } else if(sleeps==2) {
            assert(!sets && live.empty());
        } else {
            assert(opens==2 && sets==1 && dumps==1);
            done();
        }
        return 0;
    }
    if (scenario=="transient" && sleeps==1) {
        assert(ms==300 && !sets && opens==1);return 0;
    }
    if (scenario=="equal-after-wake" && sleeps==1) {
        assert(ms==300 && sets==1 && dumps==1); put("panel0","0\n");return 0;
    }
    if (scenario=="no-notify" || scenario=="poll-error" || scenario=="duplicate-event") {
        assert(ms==(scenario=="duplicate-event" ? 300 : 1500) && !sets && !dumps);
        assert(events==(scenario=="no-notify" ? 0 : 1));
        done();
    }
    int expected=scenario=="equal-after-wake" ? 2 : 1;
    assert(ms==300 && opens==1 && sets==expected && dumps==expected);
    assert(events==int(scenario=="wake" || scenario=="equal-after-wake"));
    done();
    return 0;
}

#define PROP_VALUE_MAX 92
int __system_property_get(const char* key, char* out) {
    assert(strcmp(key,"ro.product.vendor.device")==0);
    strcpy(out,scenario=="myron" ? "myron" : scenario=="unknown" ? "" : "nezha");
    return int(strlen(out));
}
#define ALOGI(...) ((void)0)
#define ALOGW(...) ((void)0)
#define ALOGE(...) ((void)0)
int AServiceManager_checkService(const char*) { return ++connects; }
namespace ndk { struct SpAIBinder { explicit SpAIBinder(int) {} }; }
namespace aidl::vendor::xiaomi::sensor::citsensorservice {
struct Status { bool ok; bool isOk() const {return ok;} string getDescription()const{return "";} };
struct ICitSensorService {
    static shared_ptr<ICitSensorService> fromBinder(ndk::SpAIBinder) {
        if (scenario=="service-late" && connects==1) return {};
        return make_shared<ICitSensorService>();
    }
    Status setBrightness(int value,int32_t*) {
        assert(value==491);++sets;
        return {scenario!="binder"};
    }
    Status triggerCwbDump(int display,int mode,bool enable,int32_t*) {
        assert(display==int(alternate) && mode==0 && enable);++dumps;
        return {scenario!="binder-dump"};
    }
};
}
#define open fakeOpen
#define close fakeClose
#define pread fakeRead
#define nanosleep fakeSleep
#define poll fakePoll
#define main daemonLoop
#include "alsd.cpp"
#undef main
int main(int argc,char** argv) {
    assert(argc==2); scenario=argv[1];
    alternate=scenario=="secondary";
    put("actual","0\n");
    if (scenario=="boot-late") unlink("panel0");
    else if (scenario=="stale" || scenario=="myron" || scenario=="unknown" || alternate)
        put("panel0","");
    else if (scenario=="bad-number") put("panel0","491x\n");
    else if (scenario=="overflow") put("panel0","4294967787\n");
    else if (scenario=="wake" || scenario=="arm-race" || scenario=="idle" || scenario=="no-notify"
             || scenario=="poll-error" || scenario=="duplicate-event") put("panel0","0\n");
    else put("panel0","491\n");
    if (alternate) put("panel1","491\n");
    daemonLoop();
    return 1;
}
"""

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--top", type=Path, default=Path.cwd())
    path = parser.parse_args().top / SOURCE
    with tempfile.TemporaryDirectory(prefix="nezha-alsd-") as tmp:
        d = Path(tmp)
        for h in HEADERS:
            (d / h).parent.mkdir(parents=True, exist_ok=True)
            (d / h).touch()
        (d / "alsd.cpp").write_bytes(path.read_bytes())
        (d / "check.cpp").write_text(HARNESS)
        subprocess.run([os.environ.get("HOST_CXX", "c++"), "-std=c++17", "-Wall",
                        "-Wextra", "-Werror", "-O2", "-I.", "check.cpp", "-o", "check"],
                       cwd=d, check=True)
        for name in CASES:
            subprocess.run([str(d / "check"), name], cwd=d, check=True, timeout=5)
        print(f"PASS alsd host loop ({len(CASES)} cases, simulated Binder, poll and clock)")

if __name__ == "__main__":
    main()
