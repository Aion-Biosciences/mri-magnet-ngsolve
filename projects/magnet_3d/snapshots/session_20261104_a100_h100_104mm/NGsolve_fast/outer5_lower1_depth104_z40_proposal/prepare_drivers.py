"""Adapt the existing validated workflow to the approved 104 mm/30-variable run."""
import ast,json
from pathlib import Path
P=Path(__file__).resolve().parents[1];S=P/'outer2_lower1_depth62_z40_design';D=P/'outer5_lower1_depth104_z40_a100_design';D.mkdir(exist_ok=True)
R=P/'runs/opt_outer5_lower1_depth104_z40_a100_20261103_v1'
v=(S/'run_study.py').read_text()
v=v.replace("(R/'validation/segmented_configuration.json').exists()","(R/'validation/proposal_geometry_proposal.json').exists()")
v=v.replace("worker(folder,'field',spec)","seconds,peak=worker(folder,'field',spec)")
v=v.replace("row['initial_mean_feasible']=row['mean_mT']>=28.","row.update(initial_mean_feasible=row['mean_mT']>=28.,wall_s=seconds,peak_RSS_bytes=peak)\n    save(folder/'fit_result.json',row)")
v=v.replace('from gpu_search import GPUSearch','from observed_search import ObservedSearch')
v=v.replace("assert read(R/'validation/boundary_method_provenance.json')['passed']","assert read(R/'validation/a100_preflight.json')['passed']")
v=v.replace('s=GPUSearch()','s=ObservedSearch()').replace('gpu-adjoint-segmented29','gpu-adjoint-segmented30-A100')
(D/'run_study.py').write_text(v,encoding='utf8')
v=(S/'validate_gradient.py').read_text()
v=v.replace('design3d_full30','design3d_full32').replace('np.eye(30)','np.eye(32)').replace('np.eye(29)','np.eye(30)').replace('normal(size=29)','normal(size=30)')
start=v.index('        d=np.eye(30)[27];vs=motion.make(direction=d)')
end=v.index('        residual_checks=[]',start)
v=v[:start]+'''        sum_checks=[]
        for reduced,physical_indices in ((27,(27,31)),(28,(28,30)),(29,(29,))):
            d=np.eye(30)[reduced];vs=motion.make(direction=d)
            shared=residual_shape(mesh,fes,cfg,inv,phi,vs,motion.dbr(d)).FV().NumPy().copy()
            pieces=[]
            for jfull in physical_indices:
                df=np.eye(32)[jfull];vf=full_motion.make(direction=df)
                pieces.append(residual_shape(mesh,fes,full_motion.cfg,inv,phi,vf,full_motion.dbr(df)).FV().NumPy().copy())
            error=float(np.linalg.norm((shared-np.sum(pieces,axis=0))[free])/np.linalg.norm(shared[free]))
            sum_checks.append(dict(reduced=reduced,physical_indices=physical_indices,relative_error=error))
            assert error<1e-12,sum_checks[-1]
            emit('shared_outer_residual_sum_passed',**sum_checks[-1])
'''+v[end:]
v=v.replace('for j in (0,27,28):','for j in (0,27,28,29):')
v=v.replace('directions=[np.eye(30)[27],np.eye(30)[28],mixed]','directions=[np.eye(30)[27],np.eye(30)[28],np.eye(30)[29],mixed]')
v=v.replace('shared_outer_residual_equals_front_plus_back_relative_error=sum_error','shared_outer_physical_residual_sum_checks=sum_checks')
v=v.replace('variables=29','variables=30').replace('Lowered row and ROI z40;29 variables; independent outer shared-end,central,and mixed Taylor directions; three residual derivatives; original precision preserved.','Depth104 lower1 ROI40;30 variables; independent outer endpair/nearpair/center and mixed Taylor directions; four residual derivatives; original precision preserved.')
v=v.replace('dump(root,report)',"dump(root,report)\n        dump(R/'validation/initial_gradient_validation.json',report)",1)
(D/'validate_gradient.py').write_text(v,encoding='utf8')
v=(S/'finalize.py').read_text().replace('peak>24*2**30','peak>64*2**30').replace('available<6*2**30','available<24*2**30').replace('started>1800','started>7200')
v=v.replace("(-25.4,-12.7,0,12.7,25.4)","(-42,-21,0,21,42)")
v=v.replace("('front_back_shared','center')[j-27]","('endpair','nearpair','center')[j-27]")
(D/'finalize.py').write_text(v,encoding='utf8')
for f in D.glob('*.py'):ast.parse(f.read_text())
print(json.dumps({'drivers_prepared':[x.name for x in D.glob('*.py')],'new_solves':0}))
