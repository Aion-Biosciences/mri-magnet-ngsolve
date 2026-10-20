"""Native postprocessing ONLY: own CLI sessions, no COM and no analysis call."""
import subprocess,time,json
import numpy as np
import axisym as a
from pathlib import Path

tags=['femm_steel_graded_L3840_h0.125_n7_H40','femm_steel_iabc_L192_h0.25_n7_H25']
for tag in tags:
    src=a.BASE/'diagnosis'/tag;dest=a.BASE/'recovery'/tag;dest.mkdir(parents=True,exist_ok=True)
    H=25 if tag.endswith('H25') else 40;d=np.genfromtxt(a.BASE/f'inputs/D80_H{H}_flat/femm_192.csv',delimiter=',',names=True)
    lines=[f'open("{(src/"model.ans").as_posix()}")']
    for smooth in ['on','off']:
        lines += [f'mo_smooth("{smooth}")',f'fi=openfile("{(src/"points.txt").as_posix()}","r")',f'fo=openfile("{(dest/("native_smooth_"+smooth+".csv")).as_posix()}","w")','write(fo,"psi_Wb,Br_T,Bz_T\\n")',f'for k=1,{len(d)} do','r=read(fi,"*n");z=read(fi,"*n")','aa,br,bz=mo_getpointvalues(r,z)','write(fo,format("%.17g,%.17g,%.17g\\n",aa,br,bz))','end','closefile(fi);closefile(fo)']
    lines+=['mo_close()','quit()'];lua=dest/'readback_only.lua';lua.write_text('\n'.join(lines))
    ts=time.perf_counter();si=subprocess.STARTUPINFO();si.dwFlags|=subprocess.STARTF_USESHOWWINDOW;si.wShowWindow=0
    p=subprocess.Popen([r'C:\femm42\bin\femm.exe','-lua-script='+lua.as_posix(),'-windowhide'],cwd=dest,startupinfo=si,creationflags=subprocess.BELOW_NORMAL_PRIORITY_CLASS);p.wait(timeout=180)
    (dest/'native_readback.json').write_text(json.dumps({'operation':'read-only .ans postprocessing; no mi_analyze or COM','pid':p.pid,'exit_code':p.returncode,'wall_s':time.perf_counter()-ts},indent=2));print(tag,time.perf_counter()-ts,flush=True)
