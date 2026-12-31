#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Nezha Recovery R1. Local, read-only checks. Temporary host binaries only."""
from pathlib import Path as P
import argparse,hashlib,subprocess as sp,sys,tempfile,shutil
HERE=P(__file__).resolve().parent
FILES=['init/first_stage_init.cpp','libmodprobe/libmodprobe_ext.cpp','libmodprobe/libmodprobe.cpp']
SOURCES={
 'init/first_stage_init.cpp':{'f1045d8930850423b66c8a34c909bb2441bb6587c47b46ebe984e7d7810f19ef','a85d1b96ee42a670310dad86a3e121a81b55d3a11a9caeed80f420f0b694f41b'},
 'libmodprobe/libmodprobe_ext.cpp':{'0a22849293ac23f4e50c74c1a55b2100fb8ef0b571521c75b1fa578d5f75f497','2bbbd8a6ce0091b0bdb4a8f7f365d58bb1c3547daeae486ec1b5cefd75886444'},
 'libmodprobe/libmodprobe.cpp':{'1f431041d013d1a0c0a498a4249143516a07462c132499de68d04d049cae9c9b'}}
def command(args,wd):
    sp.run(args,cwd=wd,check=True,timeout=60)
def harness(tmp,source):
    # Only use a known upstream loader body. No hardware calls or real modules.
    body=source[source.index('bool Modprobe::LoadModulesParallel('):source.index('bool Modprobe::Remove(')]
    code=(HERE/'model.cpp.in').read_text().replace('// INSERT_SOURCE',body)
    (tmp/'model.cpp').write_text(code)
    command(['g++','-std=c++20','-pthread','-O2','-o','model','model.cpp'],tmp)
    for workers in (1,8):
        for variant in ('parallel','serial'):
            for fail in (0,1):
                out=[]
                for _ in range(5):
                    try:
                        res=sp.run([str(tmp/'model'),str(workers),variant,str(fail)],timeout=1,capture_output=True)
                        out.append({0:'ok',1:'error'}.get(res.returncode,'unexpected'))
                    except sp.TimeoutExpired:
                        out.append('timeout')
                print('SIMULATION',workers,'workers',variant,'injected error',fail,dict((s,out.count(s)) for s in sorted(set(out))),flush=True)
    print('This host exercise uses a stub loader. A reproduced timeout does not identify the failure on the phone.')
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--root',type=P,default=P.cwd(),help='Android tree, defaults to current folder')
    ap.add_argument('--proof',action='store_true',help='also run the known-loader host model, needs g++')
    args=ap.parse_args()
    root=args.root.resolve()
    core=root/'system/core'
    if not all((core/x).is_file() for x in FILES):
        sys.exit('Missing system/core inputs. Run from ~/evo in WSL.')
    observed={}
    for path in FILES:
        h=hashlib.sha256((core/path).read_bytes()).hexdigest()
        observed[path]=h in SOURCES[path]
        print('Reference match' if observed[path] else 'Local variant',h,path)
    p=root/'out_nezha_oss/target/product/nezha'
    for s in ('ramdisk/init','recovery/root/system/bin/init','vendor_ramdisk/first_stage_ramdisk/system/bin/init'):
        f=p/s
        if f.is_file() and not f.is_symlink():
            b=f.read_bytes()
            print('staged',s,'first stage string',b'init first stage started!' in b,
                  'NZREC1',b'NZREC1 start' in b,'trace hook',b'NZREC1 begin' in b)
    with tempfile.TemporaryDirectory(prefix='nezha-rec-') as folder:
        tmp=P(folder)
        for v in ('trace','serial'):
            wd=tmp/v
            for path in FILES[:2]:
                (wd/path).parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(core/path,wd/path)
            command(['git','init','-q'],wd)
            patch=HERE/(v+'.patch')
            command(['git','apply','--check',str(patch)],wd)
            command(['git','apply',str(patch)],wd)
            if 'variant='+v not in (wd/FILES[0]).read_text() or 'NZREC1 begin' not in (wd/FILES[1]).read_text():
                sys.exit('Patch did not match')
            command(['git','apply','-R',str(patch)],wd)
            if any((wd/x).read_bytes()!=(core/x).read_bytes() for x in FILES[:2]):
                sys.exit('Round trip failed')
            print('PASS',v,'patch round-trip on temporary copies',flush=True)
        if args.proof:
            raw=(core/FILES[-1]).read_bytes()
            if hashlib.sha256(raw).hexdigest() not in SOURCES[FILES[-1]]:
                sys.exit('Different local loader. Skipping model until source differences are reviewed.')
            harness(tmp,raw.decode())
    print('No checkout edits, device commands, image builds, or flashes.')
if __name__=='__main__':
    try:main()
    except (OSError,sp.SubprocessError) as e:sys.exit(str(e))
