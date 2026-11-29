"""Workspace-scoped Gmsh/GetDP cross-check of the 3D coax-return wire.

The translationally invariant physical problem admits A=(0,0,Az). GetDP
discretizes this scalar reduction on its own 3D tetrahedra, independently of
NGSolve's mixed A-v edge-element implementation. No external runtime download
or installation occurs in a validation job.
"""
from __future__ import annotations
import hashlib
import json
import math
import os
import re
from pathlib import Path
import subprocess
import time
import numpy as np


def _run(command, directory, name):
    flags=getattr(subprocess,'CREATE_NO_WINDOW',0)
    result=subprocess.run([str(x) for x in command],cwd=directory,text=True,
        stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=120,creationflags=flags,
        env={**os.environ,'OMP_NUM_THREADS':'1','OPENBLAS_NUM_THREADS':'1','MKL_NUM_THREADS':'1'})
    (directory/(name+'.log')).write_text(result.stdout,encoding='utf-8')
    if result.returncode or 'Error   :' in result.stdout:
        raise RuntimeError(f'{name} failed: '+result.stdout[-2500:])
    return result.stdout


def solve_getdp_wire(output_dir, *,radius_m=.0001,length_m=.0004,outer_radius_m=.0004,
                     frequency_hz=2e6,sigma_S_m=58e6,maxh_m=.00005):
    root=Path(os.environ.get('RF_WORKSPACE_ROOT',Path(__file__).resolve().parents[2]))
    base=root/'tools'/'rf_external'
    gmsh=base/'gmsh-4.15.2-Windows64'/'gmsh.exe'
    getdp=base/'getdp-3.5.0-Windows64'/'getdp.exe'
    for exe in (gmsh,getdp):
        if not exe.is_file(): raise FileNotFoundError(f'Independent reference tool missing: {exe}')
    manifest=json.loads((base/'provenance.json').read_text(encoding='utf-8'))
    for package in manifest['packages']:
        exe=base/package['executable']
        if hashlib.sha256(exe.read_bytes()).hexdigest()!=package['executable_sha256']:
            raise ValueError('Independent reference executable hash differs from recorded provenance: '+exe.name)
    out=Path(output_dir);out.mkdir(parents=True,exist_ok=True)
    a,b,L,h=radius_m,outer_radius_m,length_m,maxh_m;start=time.monotonic()
    geo=f'''SetFactory("OpenCASCADE");
a={a:.16g}; b={b:.16g}; L={L:.16g}; h={h:.16g}; e=1e-9;
Cylinder(1)={{0,0,0,0,0,L,a}};
Cylinder(2)={{0,0,0,0,0,L,b}};
air[]=BooleanDifference{{Volume{{2}}; Delete;}}{{Volume{{1}};}};
surfaces[]=Boundary{{Volume{{air[]}};}};
outer[]={{}};
For i In {{0:#surfaces[]-1}}
 tag=Abs(surfaces[i]); box[]=BoundingBox Surface{{tag}};
 If(box[0]<-0.9*b && box[3]>0.9*b && box[2]<0.1*L && box[5]>0.9*L)
  outer[]+={{tag}};
 EndIf
EndFor
Physical Volume(1)={{1}}; Physical Volume(2)={{air[]}};
Physical Surface(3)={{outer[]}};
Mesh.MeshSizeMin=h; Mesh.MeshSizeMax=h;
Mesh.MeshSizeFromCurvature=24; Mesh.MshFileVersion=2.2;
General.NumThreads=1;
'''
    (out/'wire.geo').write_text(geo,encoding='ascii')
    _run([gmsh,'wire.geo','-3','-format','msh2','-o','wire.msh','-nt','1','-v','3'],out,'gmsh')
    pro='''Group { Wire=Region[1]; Air=Region[2]; Outer=Region[3]; Dom=Region[{Wire,Air}]; }
Function { nu[]=1/(4e-7*Pi); sigma[]=SIGMA; drive[]=DRIVE; }
Constraint { { Name bc; Type Assign; Case { { Region Outer; Value 0; } } } }
Jacobian { { Name Vol; Case { { Region All; Jacobian Vol; } } } }
Integration { { Name Int; Case { { Type Gauss; Case { { GeoElement Tetrahedron; NumberOfPoints 4; } } } } } }
FunctionSpace { { Name H; Type Form0;
 BasisFunction { { Name s; NameOfCoef an; Function BF_Node; Support Dom; Entity NodesOf[All]; } }
 Constraint { { NameOfCoef an; EntityType NodesOf; NameOfConstraint bc; } }
} }
Formulation { { Name WireF; Type FemEquation;
 Quantity { { Name a; Type Local; NameOfSpace H; } }
 Equation {
 Integral { [nu[]*Dof{d a},{d a}]; In Dom; Jacobian Vol; Integration Int; }
 Integral { DtDof [sigma[]*Dof{a},{a}]; In Wire; Jacobian Vol; Integration Int; }
 Integral { [-sigma[]*drive[],{a}]; In Wire; Jacobian Vol; Integration Int; }
 } } }
Resolution { { Name Solve; System { { Name Sys; NameOfFormulation WireF; Type ComplexValue; Frequency FREQ; } }
 Operation { Generate[Sys]; Solve[Sys]; SaveSolution[Sys]; } } }
PostProcessing { { Name Post; NameOfFormulation WireF; PostQuantity {
 { Name Current; Value { Integral { [sigma[]*(drive[]-Dt[{a}])/LEN]; In Wire; Jacobian Vol; Integration Int; } } }
 { Name Loss; Value { Integral { [sigma[]*SquNorm[drive[]-Dt[{a}]]]; In Wire; Jacobian Vol; Integration Int; } } }
 } } }
PostOperation { { Name Values; NameOfPostProcessing Post; Operation {
 Print[Current[Wire], OnGlobal, Format Table, File "current.txt"];
 Print[Loss[Wire], OnGlobal, Format Table, File "loss.txt"];
 } } }
'''
    for key,val in {'SIGMA':sigma_S_m,'DRIVE':1/L,'FREQ':frequency_hz,'LEN':L}.items():pro=pro.replace(key,format(val,'.17g'))
    (out/'wire.pro').write_text(pro,encoding='ascii')
    log=_run([getdp,'wire.pro','-msh','wire.msh','-solve','Solve','-pos','Values','-v','4'],out,'getdp')
    norms=[float(x) for x in re.findall(r'KSP Residual norm ([0-9.eE+-]+)',log)]
    ndof=re.search(r'System 1/1: (\d+) Dofs',log)
    residual=norms[-1]/max(norms[0],1e-300) if len(norms)>1 else None
    if residual is None or residual>1e-8:raise ValueError('Independent GetDP solve did not converge')
    current=np.loadtxt(out/'current.txt').reshape(-1)
    loss=np.loadtxt(out/'loss.txt').reshape(-1)
    # Global complex Table rows contain abscissa then real/imaginary values.
    I=complex(current[-2],current[-1]);Z=1/I;p=float(loss[-2])
    balance=abs(I.real-p)/max(abs(I.real),abs(p),1e-300)
    report=dict(engine='Gmsh 4.15.2 + GetDP 3.5.0',formulation='3D tetrahedral scalar Az reduction of uniform coax-return wire',
        impedance_ohm=dict(real=Z.real,imag=Z.imag),port_current_A=dict(real=I.real,imag=I.imag),
        loss_W=p,power_balance_relative=balance,elapsed_seconds=time.monotonic()-start,
        maxh_m=h,frequency_hz=frequency_hz,phasor='RMS exp(+j omega t)',
        solver_reported_relative_residual=residual,
        residual_definition='GetDP KSP final/initial residual norm from solver log; not independently recomputed',
        ndof=int(ndof.group(1)) if ndof else None,
        executable_sha256={x.name:hashlib.sha256(x.read_bytes()).hexdigest() for x in (gmsh,getdp)},new_FEM_solves=1)
    (out/'independent_report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    return report
