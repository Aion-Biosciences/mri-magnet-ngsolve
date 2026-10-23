"""Limited follow-up: whole-domain Compile is not automatically faster with material branches."""
import argparse,time,json
import numpy as np
import ngsolve as ng
from benchmark import Benchmark,dump
args=argparse.Namespace(model='depth60_boundary480_p4',tag='production_compile_followup_8',threads=8,mode='compile_followup')
ng.SetNumThreads(8);b=Benchmark(args)
try:
    with ng.TaskManager():
        b.setup();plain=b.form('original',False);r=b.phi.vec.CreateVector();d=r.CreateVector();d.data=.01*b.phi.vec
        records={};residuals={};actions={}
        for name,a in [('original_uncompiled',plain),('split_compiled',b.split)]:
            ts=[]
            for k in range(3):
                with b.timed(name+'_residual'):
                    t=time.perf_counter();a.Apply(b.phi.vec,r);ts.append(time.perf_counter()-t)
            residuals[name]=r.FV().NumPy().copy();records[name]={'residual_samples_s':ts,'residual_median_s':float(np.median(ts))}
            ts=[]
            for k in range(2):
                with b.timed(name+'_assembly'):
                    t=time.perf_counter();a.AssembleLinearization(b.phi.vec);ts.append(time.perf_counter()-t)
            r.data=a.mat*d;actions[name]=r.FV().NumPy().copy();records[name]['assembly_first_s']=ts[0];records[name]['assembly_repeat_s']=ts[1]
            b.emit('variant_complete',variant=name,**records[name])
        zero=r.CreateVector();zero[:]=0;plain.Apply(zero,r);sn=np.linalg.norm(r.FV().NumPy()[b.free])
        records['residual_difference_scaled_by_source']=float(np.linalg.norm((residuals['original_uncompiled']-residuals['split_compiled'])[b.free])/sn)
        records['global_Kd_relative_difference']=float(np.linalg.norm((actions['original_uncompiled']-actions['split_compiled'])[b.free])/np.linalg.norm(actions['original_uncompiled'][b.free]))
        assert records['residual_difference_scaled_by_source']<1e-12 and records['global_Kd_relative_difference']<1e-12
        records['purpose']='Follow-up because small uncompiled form outperformed globally compiled MaterialCF. Same physical/integration definitions. Native realcompile not tested.'
        dump(b.out/'result.json',records);b.emit('complete',global_Kd_relative_difference=records['global_Kd_relative_difference'])
finally:b.stop.set();b.watchthread.join()
