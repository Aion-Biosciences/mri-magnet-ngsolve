"""Reproducible small CPU RF acceptance suite (no device-Q prediction).

Each case reports its physical model, reference, domain and numerical errors.
The reference suite never silently substitutes a skipped independent solver.
"""
from __future__ import annotations
import datetime as dt
import json
import math
from pathlib import Path
import time
import traceback
import numpy as np
from .rf_analytic import (MU0,SOURCES,skin_depth,round_wire_impedance,
    rectangular_coil_inductance,rectangular_coil_axis_field,
    slab_surface_impedance,coil_halfspace_delta_impedance)


def _z(value): return complex(value['real'],value['imag'])
def _pair(value): return dict(real=float(complex(value).real),imag=float(complex(value).imag))
def _relative(value, reference): return float(abs(value-reference)/max(abs(reference),1e-300))
def _check(label,value,limit): return dict(label=label,value=float(value),limit=float(limit),passed=bool(np.isfinite(value) and value<=limit))


def run_validation(output_dir, suite='reference', progress=None, cancel=None):
    """Run smoke (wire + reload) or all B2 cases, single CPU/BLAS thread.

    The caller prepares the unique run and snapshots the implementation.
    ``cancel`` must raise InterruptedError; callbacks receive stage dictionaries.
    """
    if suite not in ('smoke','reference'): raise ValueError('Unknown RF validation suite')
    from .rf_solver import solve_round_wire,solve_circular_loop,load_rf_state
    from .rf_validation_models import solve_axisymmetric_coil_plate,solve_slab
    from .rf_independent import solve_getdp_wire
    import ngsolve as ng
    ng.SetNumThreads(1)
    out=Path(output_dir);out.mkdir(parents=True,exist_ok=True)
    start=time.monotonic(); cache={}; solved=0; attempted=0; total=2 if suite=='smoke' else 6
    current_case=None; residuals=[]; reported_residuals=[]; balances=[]; dofs=[]
    report=dict(format='magnet-rf-validation/1.0',suite=suite,status='running',
        created_utc=dt.datetime.now(dt.timezone.utc).isoformat(),cases=[],summary={},sources=SOURCES,
        execution=dict(worker_count=1,ngsolve_threads=1,BLAS_threads=1,device='CPU'),
        scope='Small benchmark models; PCB/Litz/steel device Q and measurement validation are later chapters',
        phasor='RMS exp(+j omega t)',measurement_verification='not_verified')
    def emit(stage,message,**extra):
        if cancel:cancel()
        payload=dict(stage=stage,message=message,case_id=current_case,completed_cases=len(report['cases']),
                     total_cases=total,new_FEM_solves=solved,attempted_FEM_models=attempted)
        payload.update(extra)
        if progress:progress(payload)
    def write():
        report['summary'].update(completed_cases=len(report['cases']),total_cases=total,new_FEM_solves=solved,
            attempted_FEM_models=attempted,failed_FEM_models=attempted-solved,
            FEM_count_convention='new_FEM_solves counts successfully returned solves; rejected/errored attempts are separate',
            linear_residual=max(residuals) if residuals else None,power_balance=max(balances) if balances else None,
            linear_residual_definition='NGSolve free-DOF residual independently recomputed from assembled matrix',
            solver_reported_relative_residual=max(reported_residuals) if reported_residuals else None,
            solver_reported_residual_definition='GetDP KSP final/initial norm from solver log',
            max_complex_dofs=max(dofs) if dofs else None,
            elapsed_seconds=time.monotonic()-start)
        p=out/'validation_report.json';tmp=out/'validation_report.tmp'
        tmp.write_text(json.dumps(report,indent=2,ensure_ascii=False,allow_nan=False),encoding='utf-8');tmp.replace(p)
    def solve(fn,label,**kw):
        nonlocal solved,attempted
        emit('solving',label)
        attempted+=1
        result=fn(**kw);solved+=1
        r=result.report if hasattr(result,'report') else result
        if r.get('true_relative_residual') is not None:residuals.append(r['true_relative_residual'])
        if r.get('solver_reported_relative_residual') is not None:reported_residuals.append(r['solver_reported_relative_residual'])
        if r.get('power_balance_relative') is not None:balances.append(r['power_balance_relative'])
        if r.get('complex_dofs',r.get('ndof')) is not None:dofs.append(r.get('complex_dofs',r.get('ndof')))
        emit('solved',label,linear_residual=r.get('true_relative_residual'),power_balance=r.get('power_balance_relative'),
             solver_reported_relative_residual=r.get('solver_reported_relative_residual'))
        return result
    def wire(h,p):
        state=solve(solve_round_wire,f'3D round wire h={h*1e6:g} um / p={p}',maxh_m=h,order=p,
                    check_stop=cancel)
        angles=np.arange(64)*2*math.pi/64
        points=np.array([.00025*np.cos(angles),.00025*np.sin(angles),0*angles+.0002]).T
        tangents=np.array([-np.sin(angles),np.cos(angles),0*angles]).T
        B=complex(np.mean(np.sum(state.sample(points)['B_T']*tangents,axis=1)))/_z(state.report['port_current_A'])
        row={**state.report,'maxh_m':h,'mean_tangential_B_per_A_T':_pair(B),
             'field_observation':'64 equally spaced points r=250 µm, z=200 µm; mean tangential B / terminal I'}
        return state,row
    def b201():
        exact=round_wire_impedance(.0001,2e6,length_m=.0004,outer_radius_m=.0004)
        exact_internal=round_wire_impedance(.0001,2e6,length_m=.0004)
        external=exact-exact_internal
        rows=[]
        for h,p in ([(.00012,2)] if suite=='smoke' else [(.00012,1),(.00012,2),(.00008,2)]):
            state,row=wire(h,p);Z=_z(row['impedance_ohm'])
            row['internal_impedance_ohm']=_pair(Z-external)
            row['errors_relative']=dict(R=_relative(Z.real,exact.real),X=_relative(Z.imag,exact.imag),
                X_internal=_relative((Z-external).imag,exact_internal.imag),
                Q=_relative(Z.imag/Z.real,exact.imag/exact.real),B_per_A=_relative(_z(row['mean_tangential_B_per_A_T']),MU0/(2*math.pi*.00025)))
            rows.append(row)
        cache.update(wire_state=state,wire_rows=rows,wire_exact=exact)
        err=rows[-1]['errors_relative']
        checks=[_check(name+' exact relative error',value,.01) for name,value in err.items()]
        checks.extend([_check('power balance',rows[-1]['power_balance_relative'],1e-4),_check('true residual',rows[-1]['true_relative_residual'],1e-8)])
        return dict(model='3D straight copper wire; perfect coax-return boundary; translation-invariant ends',
            parameters=dict(radius_m=.0001,length_m=.0004,outer_radius_m=.0004,frequency_hz=2e6,sigma_S_m=58e6),
            reference='Exact modified-Bessel internal impedance plus lossless coax external flux',
            metrics=dict(exact_impedance_ohm=_pair(exact),exact_internal_impedance_ohm=_pair(exact_internal),
                exact_external_impedance_ohm=_pair(external),skin_depth_m=skin_depth(2e6,58e6),meshes=rows),checks=checks)
    def b202():
        rows=[]
        for radius,h,ch in [(.03,.0015,.00025),(.05,.0015,.00025),(.07,.0015,.00025)]:
            rows.append(solve(solve_axisymmetric_coil_plate,'Vacuum annular coil domain convergence',with_plate=False,
                outer_radius_m=radius,air_height_m=radius,plate_depth_m=radius/2,maxh_m=h,coil_h_m=ch,order=3,
                output_dir=out/('coil_vacuum_'+str(int(radius*1000)))))
        refL=rectangular_coil_inductance(.0045,.0055,.001,96)
        refL64=rectangular_coil_inductance(.0045,.0055,.001,64)
        refB=rectangular_coil_axis_field(.0045,.0055,.002,.003)
        checks=[_check('vacuum L versus Maxwell integral',_relative(rows[-1]['inductance_H'],refL),.01),
            _check('vacuum axis B versus Biot-Savart',_relative(_z(rows[-1]['axis_Bz_T']),refB),.01),
            _check('Maxwell quadrature change 64→96',_relative(refL64,refL),.001)]
        cache.update(coil_rows=rows,coil_L_ref=refL,coil_B_ref=refB)
        # A real conducting 3D ring additionally exercises the same A-v core.
        loop_rows=[]
        for h,local in [(.0018,None),(.0012,.000125)]:
            options={} if local is None else dict(observation_maxh_m=local)
            loop=solve(solve_circular_loop,'3D conducting circular loop refinement',radius_m=.001,radial_width_m=.0004,
                       thickness_m=.0004,outer_radius_m=.006,maxh_m=h,
                       order=2,frequency_hz=100,check_stop=cancel,**options)
            field=complex(loop.sample([[0,0,0]])['B_T'][0,2])/_z(loop.report['port_current_A'])
            loop_rows.append({**loop.report,'maxh_m':h,'observation_maxh_m':local,'B_per_A_T':_pair(field)})
        I=_z(loop.report['port_current_A']);B=complex(loop.sample([[0,0,0]])['B_T'][0,2])/I
        Lref=rectangular_coil_inductance(.0008,.0012,.0004,96,radial_current='inverse_radius')
        Bref=rectangular_coil_axis_field(.0008,.0012,-.0002,.0002,radial_current='inverse_radius')
        Rref=2*math.pi/(58e6*.0004*math.log(1.5))
        errors=dict(R=_relative(loop.report['resistance_ohm'],Rref),L=_relative(loop.report['inductance_H'],Lref),
                    Q=_relative(loop.report['q_coil'],2*math.pi*100*Lref/Rref),B_per_A=_relative(B,Bref))
        checks.extend(_check('3D loop '+name+' versus low-frequency reference',value,.01) for name,value in errors.items())
        checks.append(_check('3D loop power balance',loop.report['power_balance_relative'],1e-4))
        cache.update(coil_rows=rows,coil_L_ref=refL,coil_B_ref=refB,loop_report=loop.report,loop_rows=loop_rows)
        return dict(model='Uniform-current axisymmetric coil and conducting 3D ring with distributed azimuthal EMF',
            reference='Biot-Savart / Maxwell mutual-inductance quadrature; conducting ring low-frequency J∝1/r',
            limitations=['Distributed EMF closes the ring circuit; PCB feed/return leads are not represented.',
                        '100 Hz suppresses current redistribution for the low-frequency ring comparison.'],
            metrics=dict(vacuum_domains=rows,exact_L_H=refL,exact_axis_B_T=refB,
                loop_meshes=loop_rows,loop={**loop.report,'B_per_A_T':_pair(B),'exact_L_H':Lref,'exact_B_per_A_T':Bref,'exact_Rdc_ohm':Rref,'errors_relative':errors}),checks=checks)
    def b203():
        vacuum=next(row for row in cache['coil_rows'] if row['outer_radius_m']==.05)
        zvac=_z(vacuum['impedance_ohm']); rows=[];checks=[]
        for label,sigma,layer,ph in [('copper_halfspace',58e6,None,.0003),('copper_layer_on_conductor',1e6,(.00015,58e6,1.),.0008)]:
            ref=coil_halfspace_delta_impedance(.0045,.0055,.002,.003,1e4,sigma_S_m=sigma,top_layer=layer)
            result=solve(solve_axisymmetric_coil_plate,'Dodd-Deeds '+label,outer_radius_m=.05,air_height_m=.05,
                plate_depth_m=.025,maxh_m=.0015,coil_h_m=.00025,plate_h_m=ph,sigma_S_m=sigma,
                top_layer=layer,output_dir=out/label)
            delta=_z(result['impedance_ohm'])-zvac;exact=ref['delta_Z_ohm']
            errs=dict(delta_R=_relative(delta.real,exact.real),delta_X=_relative(delta.imag,exact.imag))
            checks.extend(_check(label+' '+k,v,.01) for k,v in errs.items())
            checks.append(_check(label+' power balance',result['power_balance_relative'],1e-6))
            rows.append(dict(label=label,substrate_sigma_S_m=sigma,top_layer=layer,reference_delta_Z_ohm=_pair(exact),
                reference_quadrature_error_ohm=ref['quadrature_error_ohm'],computed_delta_Z_ohm=_pair(delta),errors_relative=errs,FEM=result))
        return dict(model='Finite-section annular coil above homogeneous or two-layer conducting halfspace',
            reference='Dodd–Deeds Hankel integral with exact layer admittance recursion',
            domain=dict(radius_m=.05,air_height_m=.05,substrate_depth_m=.025),
            limitations=['Prescribed uniform coil current; nonmagnetic isotropic layers; finite FEM domain compared to infinite analytic domain.'],
            metrics=dict(models=rows),checks=checks)
    def b204():
        rows=[];exact=cache['wire_exact'];checks=[]
        for h in (.000020,.000015):
            row=solve(solve_getdp_wire,'Independent Gmsh + GetDP 3D wire',output_dir=out/('getdp_wire_'+str(int(h*1e6))),maxh_m=h)
            Z=_z(row['impedance_ohm']);row['errors_relative']=dict(R=_relative(Z.real,exact.real),X=_relative(Z.imag,exact.imag));rows.append(row)
        zng=_z(cache['wire_rows'][-1]['impedance_ohm']);zg=_z(rows[-1]['impedance_ohm']);zc=_z(rows[-2]['impedance_ohm'])
        checks.extend(_check('GetDP exact '+name,val,.01) for name,val in rows[-1]['errors_relative'].items())
        checks.extend([_check('NGSolve/GetDP R difference',_relative(zg.real,zng.real),.01),
                       _check('NGSolve/GetDP X difference',_relative(zg.imag,zng.imag),.01),
                       _check('GetDP R mesh change',_relative(zc.real,zg.real),.01),
                       _check('GetDP power balance',rows[-1]['power_balance_relative'],1e-6)])
        return dict(model='Same 3D coax-return wire, independent meshes and engines',
            reference='NGSolve mixed HCurl A-v versus GetDP scalar Az reduction on 3D tetrahedra',
            metrics=dict(independent_meshes=rows,ngsolve_impedance_ohm=_pair(zng)),checks=checks)
    def b205():
        wr=cache['wire_rows'];a,b=wr[-2:]; cr=cache['coil_rows']; checks=[]
        changes=dict(R=_relative(a['resistance_ohm'],b['resistance_ohm']),Q=_relative(a['q_coil'],b['q_coil']),
            loss=_relative(a['losses_W']['total'],b['losses_W']['total']),
            B_per_A=_relative(_z(a['mean_tangential_B_per_A_T']),_z(b['mean_tangential_B_per_A_T'])),
            domain_L=_relative(cr[-2]['inductance_H'],cr[-1]['inductance_H']),
            domain_B=_relative(_z(cr[-2]['axis_Bz_T']),_z(cr[-1]['axis_Bz_T'])))
        la,lb=cache['loop_rows']
        changes.update(loop_R=_relative(la['resistance_ohm'],lb['resistance_ohm']),
            loop_Q=_relative(la['q_coil'],lb['q_coil']),loop_loss=_relative(la['losses_W']['total'],lb['losses_W']['total']),
            loop_B_per_A=_relative(_z(la['B_per_A_T']),_z(lb['B_per_A_T'])))
        checks.extend(_check('final refinement '+name,value,.01) for name,value in changes.items())
        exact=slab_surface_impedance(.0002,2e6);slabs=[]
        for h in (.00005,.000035,.000025):
            row=solve(solve_slab,'Surface diffusion / skin-depth refinement',maxh_m=h,order=2,
                output_dir=out/('slab_'+str(int(h*1e6))))
            row['h_over_skin_depth']=h/skin_depth(2e6,58e6)
            row['surface_impedance_relative_error']=_relative(_z(row['surface_impedance_ohm']),exact);slabs.append(row)
            checks.append(_check('slab power balance h='+str(h),row['power_balance_relative'],1e-6))
            checks.append(_check('slab true residual h='+str(h),row['true_relative_residual'],1e-8))
        checks.extend([_check('resolved slab exact surface impedance',slabs[-1]['surface_impedance_relative_error'],.01),
            _check('slab final R change',_relative(_z(slabs[-2]['surface_impedance_ohm']).real,_z(slabs[-1]['surface_impedance_ohm']).real),.01),
            _check('wire p-refinement reduces R error',wr[1]['errors_relative']['R']/wr[0]['errors_relative']['R'],1),
            _check('slab refinement reduces error',slabs[1]['surface_impedance_relative_error']/slabs[0]['surface_impedance_relative_error'],1)])
        return dict(model='h/p wire, open-domain coil and resolved skin-layer slab convergence',
            metrics=dict(final_relative_changes=changes,wire_meshes=wr,coil_domains=cr,slab_meshes=slabs,
                exact_slab_surface_impedance_ohm=_pair(exact)),checks=checks)
    def b206():
        state=cache['wire_state'];path=out/'native_wire_state';state.save(path)
        emit('reloading','Reloading checksum-verified complex RF field')
        loaded=load_rf_state(path)
        points=np.array([[.00002,0,.0002],[.00007,.00001,.00016],[.00025,0,.0002],[0,.00025,.0002]])
        original=state.sample(points);again=loaded.sample(points);errs={};checks=[]
        for key in ('B_T','E_V_m','J_A_m2'):
            valid=np.isfinite(original[key]);delta=again[key][valid]-original[key][valid]
            errs[key]=float(np.linalg.norm(delta)/max(np.linalg.norm(original[key][valid]),1e-300))
            checks.append(_check(key+' native reload',errs[key],1e-12))
            if not np.array_equal(np.isnan(original[key]),np.isnan(again[key])):raise ValueError('Field-domain masks changed on reload')
        report_equal=loaded.report==state.report;checks.append(_check('terminal/loss metadata preserved',0 if report_equal else 1,0))
        np.savez_compressed(out/'reload_observations.npz',points_m=points,**original)
        return dict(model='Native complex A-v state with mesh, coefficients, material/solver metadata and SHA256',
            metrics=dict(relative_field_errors=errs,report_equal=report_equal,files=json.loads((path/'metadata.json').read_text())['files'],
                         native_directory='native_wire_state',observation_file='reload_observations.npz'),checks=checks)
    cases=[('B2-01','円形導体・解析解',b201)]
    if suite=='reference':cases += [('B2-02','円形コイル・場とL',b202),('B2-03','平板・二層平板',b203),
        ('B2-04','独立Gmsh/GetDP比較',b204),('B2-05','h/p・領域・表皮層収束',b205)]
    cases.append(('B2-06','複素場の保存・再読込',b206))
    for case_id,label,fn in cases:
        current_case=case_id
        emit('case_start',label,case_id=case_id);stamp=time.monotonic()
        try:
            case=fn();case.update(id=case_id,label=label,status='passed' if all(c['passed'] for c in case['checks']) else 'failed')
        except InterruptedError:
            report['status']='cancelled';write();raise
        except Exception as exc:
            case=dict(id=case_id,label=label,status='failed',checks=[],error=type(exc).__name__+': '+str(exc),traceback=traceback.format_exc())
        case['elapsed_seconds']=time.monotonic()-stamp;report['cases'].append(case);write()
        emit('case_complete',label,case_id=case_id)
    report['status']='passed' if all(c['status']=='passed' for c in report['cases']) else 'failed'
    report['summary'].update(passed_cases=sum(c['status']=='passed' for c in report['cases']),
        failed_cases=sum(c['status']=='failed' for c in report['cases']),
        complete_reference_suite=(suite=='reference' and report['status']=='passed'))
    write();emit('complete','RF validation '+report['status']);return report
