#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Read only public counters. Optional on-device log counts. No root, writes, remote files or input injection."""
import argparse,subprocess as sp,time,sys
COUNTERS={
 'camera':'nezha_crm_listeners nezha_crm_starts nezha_crm_closes',
 'mi_cam':'crm_frames lease_active manual_enables lease_timeouts',
 'sched_walt':'nezha_cam_samples nezha_cam_adjusted',
}
FIELDS=[(key,'/sys/module/'+mod+'/parameters/'+key) for mod,line in COUNTERS.items() for key in line.split()]
FIELDS.extend([(key,'/sys/class/backlight/panel0-backlight/'+key)
               for key in ('brightness','actual_brightness')])
# All paths are constants, including the panel name. Ignore inaccessible values.
READ='\n'.join('v=$(cat '+path+' 2>/dev/null) || v=-; printf "%s " "$v"' for _,path in FIELDS)
def parse(s):
    values=s.split()
    if len(values)!=len(FIELDS):raise ValueError('unexpected adb reply')
    return {k:int(x) if x.isascii() and x.isdigit() and len(x)<=20 else None
            for (k,p),x in zip(FIELDS,values)}
def summary(rows):
    def delta(k):
        vals=[r[k] for r in rows if r[k] is not None]
        if len(vals)<2 or any(b<a for a,b in zip(vals,vals[1:])):return '?'
        return str(vals[-1]-vals[0])
    print('Counter changes',' '.join(k+'='+delta(k) for k in
        ('nezha_crm_starts','nezha_crm_closes','crm_frames','manual_enables',
         'lease_timeouts','nezha_cam_samples','nezha_cam_adjusted')))
    print('Listeners',rows[-1]['nezha_crm_listeners'],'lease observed',
          any(row['lease_active']==1 for row in rows),'final',rows[-1]['lease_active'])
    if not any(r['crm_frames'] is not None for r in rows):
        print('CRM counters not readable. Module state and access restrictions must be distinguished.')
    print('One-second readings cannot verify the first displayed frame or photo processing.')
def palette_summary(shell):
    # The device returns aggregate counts only. Do not collect raw log lines.
    markers=['showDetailLayout: skip, PictureStyle not supported for mode=',
             'setPictureTypeTone:','setPictureTypeVibrance:','saveCurrentItemValueIfChanged:',
             'applyMIVIRenderType:','Add Lut failed, skip this filter']
    version=shell('getprop camera.feature.styleVersion')
    print('Explicit camera style property',version if version.isdigit() else 'absent or unreadable')
    prog=' '.join('index($0,"'+s+'") {n['+str(i)+']++}' for i,s in enumerate(markers))
    prog+=' END {for (i=0;i<6;i++) printf "%d ",n[i]+0}'
    text=shell("logcat -d -b main -v raw -t 4000 2>/dev/null | awk '"+prog+"'")
    counts=text.split()
    if len(counts)!=len(markers) or not all(s.isdigit() for s in counts):
        print('No log counts available.')
        return
    print('Last 4000 main log lines, including earlier actions if retained. Zero can mean logging was suppressed.')
    for name,x in zip(('unsupported','tone','vibrance','save','render','lut_failure'),counts):
        print(name,x)
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--serial')
    ap.add_argument('--palette',action='store_true',help='also count six filter log markers on the phone')
    ap.add_argument('--seconds',type=int,default=45)
    a=ap.parse_args()
    if not 5<=a.seconds<=180:ap.error('choose 5 to 180 seconds')
    adb=['adb']+(['-s',a.serial] if a.serial else ['-d'])
    def shell(cmd):
        return sp.run(adb+['shell',cmd],text=True,timeout=8,check=True,stdout=sp.PIPE).stdout.strip()
    if shell('getprop ro.product.vendor.device')!='nezha':sys.exit('Expected nezha')
    if a.palette:print('Sampling. Open normal photo mode, tap an editable filter twice and adjust the palette, then return home.')
    else:print('Sampling. Home 5s, camera preview 15s, home 5s, AOD, wake. No photo required.')
    print('elapsed_s',*(k for k,p in FIELDS))
    start=time.monotonic()
    rows=[]
    while time.monotonic()-start<a.seconds:
        t=time.monotonic()
        row=parse(shell(READ))
        rows.append(row)
        print('%.2f'%(t-start),*(x if x is not None else '-' for x in row.values()),flush=True)
        time.sleep(max(0,t+1-time.monotonic()))
    summary(rows)
    if a.palette:palette_summary(shell)
if __name__=='__main__':
    try:main()
    except (OSError,sp.SubprocessError,ValueError) as ex:sys.exit('Read stopped. '+str(ex).splitlines()[0][:120])
