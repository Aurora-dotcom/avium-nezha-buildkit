#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Read one console-ramoops file locally. Never dump the complete command line."""
import errno,re,sys
from pathlib import Path
def read(b):
    s=b.decode('utf-16' if b.startswith((b'\xff\xfe',b'\xfe\xff')) else 'utf-8-sig',errors='replace')
    pending,failures={},[]
    begin=end=done=errors=duplicate=0
    for line in s.splitlines():
        if 'NZREC1 ' not in line:continue
        event=line.split('NZREC1 ',1)[1]
        if event.startswith('start '):
            print(event[:90])
            begin=end=done=errors=duplicate=0
            pending.clear()
            failures.clear()
        elif event.startswith('end '):
            end+=1
            print(event[:70])
        elif 'load failed' in event:
            print('Explicit failure returned to init')
            errors+=1
        else:
            m=re.match(r'(begin|done) tid=(\d+) mod=([A-Za-z0-9._+-]+)(?: errno=(-?\d+))?',event)
            if not m:continue
            kind,tid,name,rc=m.groups()
            key=(tid,name)
            if kind=='begin':
                begin+=1
                pending[key]=pending.get(key,0)+1
            else:
                done+=1
                if pending.get(key,0):pending[key]-=1
                else:print('Unpaired completion',tid,name)
                if rc is None:print('Damaged errno',tid,name)
                elif abs(int(rc))==errno.EEXIST:duplicate+=1
                elif int(rc):failures.append((tid,name,int(rc)))
    print('Attempts',begin,'returns',done,'EEXIST',duplicate,'end markers',end,'failed phases',errors)
    for t,n,rc in failures:print('Error',t,n,rc)
    for (t,n),count in pending.items():
        if count:print('No matching return in retained log',t,n,count)
    if not begin:print('No module tracing found. Check ramdisk, boot mode and log retention.')
    if not end:print('No completion marker. Missing or corrupt records alone cannot prove a hang.')
if __name__=='__main__':
    if len(sys.argv)!=2:sys.exit('Usage: python3 read_trace.py console-ramoops-0')
    read(Path(sys.argv[1]).read_bytes())
