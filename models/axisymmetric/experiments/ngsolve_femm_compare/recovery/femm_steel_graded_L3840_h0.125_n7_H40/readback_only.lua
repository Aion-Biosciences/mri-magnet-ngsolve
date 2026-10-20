open("C:/dev/ngsolve_femm_compare/diagnosis/femm_steel_graded_L3840_h0.125_n7_H40/model.ans")
mo_smooth("on")
fi=openfile("C:/dev/ngsolve_femm_compare/diagnosis/femm_steel_graded_L3840_h0.125_n7_H40/points.txt","r")
fo=openfile("C:/dev/ngsolve_femm_compare/recovery/femm_steel_graded_L3840_h0.125_n7_H40/native_smooth_on.csv","w")
write(fo,"psi_Wb,Br_T,Bz_T\n")
for k=1,36864 do
r=read(fi,"*n");z=read(fi,"*n")
aa,br,bz=mo_getpointvalues(r,z)
write(fo,format("%.17g,%.17g,%.17g\n",aa,br,bz))
end
closefile(fi);closefile(fo)
mo_smooth("off")
fi=openfile("C:/dev/ngsolve_femm_compare/diagnosis/femm_steel_graded_L3840_h0.125_n7_H40/points.txt","r")
fo=openfile("C:/dev/ngsolve_femm_compare/recovery/femm_steel_graded_L3840_h0.125_n7_H40/native_smooth_off.csv","w")
write(fo,"psi_Wb,Br_T,Bz_T\n")
for k=1,36864 do
r=read(fi,"*n");z=read(fi,"*n")
aa,br,bz=mo_getpointvalues(r,z)
write(fo,format("%.17g,%.17g,%.17g\n",aa,br,bz))
end
closefile(fi);closefile(fo)
mo_close()
quit()