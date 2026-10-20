"""Read the final native solution at all original quadrature grids, no new solve."""
import subprocess,time,json,sys
import numpy as np
import axisym as a
O=a.BASE/'candidate_femm';src=O/'femm_steel_iabc_L192_h0.125_n7_H25_air1_roi0.015625';dest=O/'quadrature';dest.mkdir(exist_ok=True);start=time.monotonic()
if (dest/'result.json').exists() and '--refresh' not in sys.argv:
    print('Cached native quadrature readback; use --refresh with the local ANS to read again.');print((dest/'result.json').read_text());raise SystemExit(0)
while not (src/'result.json').exists():
    if time.monotonic()-start>1200:raise TimeoutError('Final native solve unavailable; no readback launched')
    time.sleep(2)
lines=[f'open("{(src/"model.ans").as_posix()}")','mo_smooth("on")']
for n in [24,96,192]:
    d=np.genfromtxt(a.BASE/f'inputs/D80_H25_adjoint_candidate/femm_{n}.csv',names=True,delimiter=',');np.savetxt(dest/f'points_{n}.txt',np.c_[d['r_mm'],d['z_mm']],fmt='%.17g')
    lines += [f'fi=openfile("{(dest/f"points_{n}.txt").as_posix()}","r")',f'fo=openfile("{(dest/f"field_{n}.csv").as_posix()}","w")','write(fo,"Br_T,Bz_T\\n")',f'for k=1,{len(d)} do','r=read(fi,"*n");z=read(fi,"*n")','aa,br,bz=mo_getpointvalues(r,z)','write(fo,format("%.17g,%.17g\\n",br,bz))','end','closefile(fi);closefile(fo)']
lines += [f'fo=openfile("{(dest/"center.csv").as_posix()}","w")','aa,br,bz=mo_getpointvalues(0,25)','write(fo,format("%.17g,%.17g\\n",br,bz))','closefile(fo)','mo_close()','quit()']
lua=dest/'readback_only.lua';lua.write_text('\n'.join(lines));si=subprocess.STARTUPINFO();si.dwFlags|=subprocess.STARTF_USESHOWWINDOW;si.wShowWindow=0;ts=time.perf_counter()
p=subprocess.Popen([r'C:\femm42\bin\femm.exe','-lua-script='+lua.as_posix(),'-windowhide'],cwd=dest,startupinfo=si,creationflags=subprocess.BELOW_NORMAL_PRIORITY_CLASS);p.wait(timeout=180);assert p.returncode==0
C=float(np.linalg.norm(np.loadtxt(dest/'center.csv',delimiter=',')));results={}
for n in [24,96,192]:
    d=np.genfromtxt(a.BASE/f'inputs/D80_H25_adjoint_candidate/femm_{n}.csv',names=True,delimiter=',');f=np.genfromtxt(dest/f'field_{n}.csv',names=True,delimiter=',');met,res=a.fit_metrics(d,f['Br_T'],f['Bz_T'],C,25);results[str(n)]=met
    np.savez_compressed(dest/f'field_{n}.npz',r_mm=d['r_mm'],z_mm=d['z_mm'],weight_mm3=d['weight_mm3'],Br_T=f['Br_T'],Bz_T=f['Bz_T'],Bmag_T=np.hypot(f['Br_T'],f['Bz_T']),residual_ppm=res)
old=np.load(src/'field.npz');new=np.load(dest/'field_192.npz');assert np.array_equal(old['Br_T'],new['Br_T']) and np.array_equal(old['Bz_T'],new['Bz_T'])
out={'operation':'Dedicated read-only native ANS postprocessing; no COM, no new solve','pid':p.pid,'wall_s':time.perf_counter()-ts,'native192_repeat_bit_exact':True,'metrics':results,'n24_minus_n192_ppm':results['24']['rms_ppm']-results['192']['rms_ppm'],'n96_minus_n192_ppm':results['96']['rms_ppm']-results['192']['rms_ppm']};(dest/'result.json').write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2))
