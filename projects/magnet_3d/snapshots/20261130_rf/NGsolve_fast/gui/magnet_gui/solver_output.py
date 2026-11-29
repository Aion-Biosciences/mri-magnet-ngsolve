"""Export converged native fields and small viewer grids; never solve a PDE.

mesh.vol contains Netgen's curvedelements archive. Reload it as-is: calling
Curve() or remeshing would change the discretization. The scalar H1 potential,
its exact configuration, and material metadata retain the full 3D solution;
the three 2D grids are only convenient views of that solution.
"""
from __future__ import annotations

import contextlib
import copy
import csv
import hashlib
import importlib
import json
import math
from pathlib import Path
import sys
import tempfile

import numpy as np

from .geometry import geometry_bounds
from .solver_adapter import roi_points

PLANES={"xz":(0,2,1),"yz":(1,2,0),"xy":(0,1,2)}
EXPORT_FILES=("full_field.npz","roi_sections.npz","roi_samples.npz","center_axis.csv","final_metrics.json","field_state","field_manifest.json")
WORKSPACE=Path(__file__).resolve().parents[2]


def _plain(value):
    if isinstance(value,np.ndarray):
        return value.tolist()
    if isinstance(value,np.generic):
        return value.item()
    if isinstance(value,dict):
        return {k:_plain(v) for k,v in value.items()}
    if isinstance(value,(list,tuple)):
        return [_plain(v) for v in value]
    return value


def _json_bytes(value):
    return json.dumps(_plain(value),sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode("utf-8")


def snapshot_sha256(value):
    """Exact canonical JSON snapshot hash, including the actual physical inputs."""
    return hashlib.sha256(_json_bytes(value)).hexdigest()


def _write_json(path,value):
    path.write_bytes(_json_bytes(value)+b"\n")


def _sha_file(path):
    digest=hashlib.sha256()
    with path.open("rb") as stream:
        for data in iter(lambda:stream.read(1024*1024),b""):
            digest.update(data)
    return digest.hexdigest()


def dense_field_bytes(n,bytes_per_component=8):
    """Uncompressed Cartesian XYZ-B storage only; no coordinates or masks."""
    if isinstance(n,bool) or not isinstance(n,int) or n<2 or bytes_per_component not in (4,8):
        raise ValueError("A grid size >=2 and float32/float64 components are required.")
    return n**3*3*bytes_per_component


def _positive(value,label):
    if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or value<=0:
        raise ValueError(f"{label} must be a positive finite number.")
    return float(value)


def sampling_coordinates(project):
    """Return deterministic physical-mm grids, respecting the FEM domain."""
    roi=project["roi"]
    center=np.asarray(roi["center_mm"],dtype=float)
    size=np.asarray(roi["full_dimensions_mm"],dtype=float)
    if center.shape!=(3,) or size.shape!=(3,) or not np.isfinite(center).all() or not np.isfinite(size).all():
        raise ValueError("ROI coordinates must be finite XYZ values.")
    if roi.get("shape") not in ("ellipsoid","ellipse") or np.any(size[[0,2]]<=0):
        raise ValueError("Unsupported or degenerate ROI.")
    if (roi["shape"]=="ellipsoid" and size[1]<=0) or (roi["shape"]=="ellipse" and size[1]!=0):
        raise ValueError("ROI Y dimension does not match its measure.")
    numerics=project["numerics"]
    extent=_positive(numerics.get("extent_mm",numerics.get("extent")),"domain extent")
    safe_extent=extent-max(1e-6,extent*1e-9)
    radii=size/2
    lower=center-radii
    upper=center+radii
    for body in project["bodies"]:
        bounds=geometry_bounds(body["geometry"])
        lower=np.minimum(lower,np.asarray(bounds[0]))
        upper=np.maximum(upper,np.asarray(bounds[1]))
    pad=np.maximum(10.,.25*(upper-lower))
    view_lo=np.maximum(lower-pad,-safe_extent)
    view_hi=np.minimum(upper+pad,safe_extent)
    if np.any(view_hi<=view_lo) or np.any(np.abs(center)+radii>=safe_extent):
        raise ValueError("The requested field views are outside the finite domain.")
    x=np.linspace(view_lo[0],view_hi[0],301)
    z=np.linspace(view_lo[2],view_hi[2],301)
    xx,zz=np.meshgrid(x,z,indexing="xy")
    full=np.stack([xx,np.zeros_like(xx),zz],axis=-1)
    sections={}
    # A planar ROI has line intersections in XY/YZ. Give those two views
    # nondegenerate context grids, and retain only the actual intersection in
    # their masks; never invent a nonzero ROI volume.
    display_radii=radii.copy()
    if roi["shape"]=="ellipse":
        display_radii[1]=max(radii[0],radii[2])
    for name,(iu,iv,fixed) in PLANES.items():
        u=np.linspace(center[iu]-display_radii[iu],center[iu]+display_radii[iu],101)
        v=np.linspace(center[iv]-display_radii[iv],center[iv]+display_radii[iv],101)
        if np.any(np.abs(u)>=safe_extent) or np.any(np.abs(v)>=safe_extent):
            raise ValueError("ROI section context exceeds the finite domain.")
        uu,vv=np.meshgrid(u,v,indexing="xy")
        points=np.broadcast_to(center,(101,101,3)).copy()
        points[:,:,iu],points[:,:,iv]=uu,vv
        if roi["shape"]=="ellipsoid":
            mask=np.sum(((points-center)/radii)**2,axis=-1)<=1.+1e-12
        else:
            mask=np.sum(((points[:,:,[0,2]]-center[[0,2]])/radii[[0,2]])**2,axis=-1)<=1.+1e-12
            mask &= np.abs(points[:,:,1]-center[1])<=1e-10
        sections[name]=(points,mask)
    axis_z=np.linspace(view_lo[2],view_hi[2],601)
    axis=np.column_stack([np.zeros(601),np.zeros(601),axis_z])
    probes=np.vstack([center,center+np.diag(np.maximum(radii,.001)*.2),center-np.diag(np.maximum(radii,.001)*.2)])
    return dict(x_mm=x,z_mm=z,full_points_mm=full,sections=sections,axis_points_mm=axis,
                probe_points_mm=probes,view_bounds_mm=[view_lo.tolist(),view_hi.tolist()])


@contextlib.contextmanager
def _run_runtime(run):
    """Load this run's copied field law, without borrowing another run's module."""
    code=run/"code"
    if not (code/"forward3d.py").is_file():
        raise ValueError("The run has no copied forward3d.py field evaluator.")
    names=("forward3d","geometry3d","material_inverse","material_law")
    old_modules={name:sys.modules.pop(name,None) for name in names}
    old_path=list(sys.path)
    sys.path.insert(0,str(code))
    try:
        module=importlib.import_module("forward3d")
        if Path(module.__file__).resolve()!=(code/"forward3d.py").resolve():
            raise ValueError("Wrong run field evaluator was imported.")
        yield module
    finally:
        sys.path[:]=old_path
        for name,old in old_modules.items():
            sys.modules.pop(name,None)
            if old is not None:
                sys.modules[name]=old


def _curve_order(mesh):
    getter=getattr(mesh,"GetCurveOrder",None) or getattr(mesh.ngmesh,"GetCurveOrder",None)
    if getter is None:
        raise ValueError("Cannot determine the saved mesh curve order.")
    return int(getter())


def _native_space(phi):
    space=getattr(phi,"space",None)
    if space is None:
        raise ValueError("The native potential must belong to an H1 finite-element space.")
    return space


def _verify_native_state(state,mesh,phi,order,points_mm):
    """Round-trip mesh/DOFs/physical probes, without Curve(), assembly or solve."""
    import ngsolve as ng
    loaded=ng.Mesh(str(state/"mesh.vol"))
    if _curve_order(loaded)!=_curve_order(mesh):
        raise ValueError("Saved mesh lost its high-order curved geometry.")
    if list(loaded.GetMaterials())!=list(mesh.GetMaterials()) or list(loaded.GetBoundaries())!=list(mesh.GetBoundaries()):
        raise ValueError("Saved mesh material or boundary identifiers changed.")
    space=ng.H1(loaded,order=order,dirichlet="outer")
    if space.ndof!=_native_space(phi).ndof:
        raise ValueError("Saved native field reconstructed a different DOF count.")
    restored=ng.GridFunction(space)
    restored.Load(str(state/"potential.sol"))
    if not np.array_equal(np.asarray(restored.vec.FV().NumPy()),np.asarray(phi.vec.FV().NumPy())):
        raise ValueError("Saved native potential coefficients changed on reload.")
    p=np.asarray(points_mm,dtype=float)*.001
    original_points=mesh(p[:,0],p[:,1],p[:,2])
    restored_points=loaded(p[:,0],p[:,1],p[:,2])
    a=np.asarray(phi(original_points),dtype=float)
    b=np.asarray(restored(restored_points),dtype=float)
    ha=np.asarray(ng.grad(phi)(original_points),dtype=float)
    hb=np.asarray(ng.grad(restored)(restored_points),dtype=float)
    if not all(np.isfinite(v).all() for v in (a,b,ha,hb)):
        raise ValueError("Nonfinite values in native field reload probes.")
    if not np.allclose(a,b,rtol=1e-10,atol=1e-10) or not np.allclose(ha,hb,rtol=1e-10,atol=1e-7):
        raise ValueError("Native field reload changed potential/gradient probes.")
    return dict(status="passed",coefficients_exact=True,curve_order=_curve_order(loaded),ndof=int(space.ndof),
                samples=len(p),max_potential_difference=float(np.max(np.abs(a-b))),
                max_gradient_difference_A_m=float(np.max(np.abs(ha-hb))),
                remeshed=False,recurved=False,solved=False)


def _evaluate(evaluator,points):
    shape=points.shape
    values=np.asarray(evaluator(points.reshape(-1,3)),dtype=np.float64)
    if values.shape!=(int(np.prod(shape[:-1])),3) or not np.isfinite(values).all():
        raise ValueError("Field evaluator returned invalid or nonfinite XYZ flux density.")
    return values.reshape(shape)


def roi_quadrature_coordinates(project,cfg):
    """Keep the objective's original ROI integration points and weight units."""
    roi=cfg.get("ROI")
    if not isinstance(roi,dict):
        raise ValueError("The solved configuration must contain its original ROI quadrature.")
    source=project["roi"]
    if roi.get("shape")!=source["shape"]:
        raise ValueError("Solved ROI shape does not match the saved project.")
    for cfg_key,project_key in (("center_xyz_mm","center_mm"),("full_dimensions_xyz_mm","full_dimensions_mm")):
        actual=np.asarray(roi.get(cfg_key),dtype=float)
        expected=np.asarray(source[project_key],dtype=float)
        if actual.shape!=(3,) or not np.array_equal(actual,expected):
            raise ValueError("Solved ROI coordinates do not match the saved project.")
    volume=roi["shape"]=="ellipsoid"
    quadrature=roi.get("volume_quadrature") if volume else roi.get("quadrature")
    if volume:
        resolution=quadrature if isinstance(quadrature,list) and len(quadrature)==3 else []
    else:
        resolution=[quadrature.get(key) for key in ("radial_squared_Gauss","azimuth_uniform")] if isinstance(quadrature,dict) else []
    if not resolution or any(isinstance(v,bool) or not isinstance(v,int) or v<2 for v in resolution):
        raise ValueError("The solved ROI quadrature resolution is missing or invalid.")
    points,weights=roi_points(cfg)
    points=np.asarray(points,dtype=np.float64)
    weights=np.asarray(weights,dtype=np.float64)
    count=math.prod(resolution)
    if (points.shape!=(count,3) or weights.shape!=(count,) or not np.isfinite(points).all()
            or not np.isfinite(weights).all() or np.any(weights<=0)
            or not math.isfinite(float(weights.sum())) or weights.sum()<=0):
        raise ValueError("The solved ROI quadrature contains invalid points or weights.")
    metadata=dict(file="output/roi_samples.npz",shape=roi["shape"],measure="volume" if volume else "area",
        points=count,quadrature=copy.deepcopy(quadrature),coordinate_units="mm",field_units="T",
        weights_units="mm^3" if volume else "1",weights_sum=float(weights.sum()),
        definition="Original objective quadrature; uniform physical volume" if volume else
                   "Original objective quadrature; normalized uniform physical area",
        extrema_note="Sampled values at quadrature points; not certified continuous-domain extrema")
    return points,weights,metadata


def export_result(run,project,mesh,phi,cfg,result,*,field_evaluator=None):
    """Write a new converged result; never overwrite an existing result package.

    Optional field_evaluator(points_mm)->[N,3] is an in-process callback for a
    caller with the exact field law already constructed; it is not a JSON API.
    All sampled flux densities and the native potential remain float64.
    """
    requested_run=Path(run).absolute()
    run=requested_run.resolve()
    # The worker may import this very package from run/gui/magnet_gui. In that
    # case WORKSPACE is the prepared run, rather than its owning workspace.
    workspace=run.parent.parent if WORKSPACE.resolve()==run else WORKSPACE.resolve()
    prepared=run/"prepared.json"
    if (not run.is_dir() or requested_run.is_symlink() or run.parent.name!="runs"
            or run.parent!=(workspace/"runs").resolve() or not prepared.is_file() or prepared.is_symlink()
            or "reference" in (part.lower() for part in run.parts)):
        raise ValueError("A prepared non-reference run directory is required.")
    if not isinstance(json.loads(prepared.read_text(encoding="utf-8")),dict):
        raise ValueError("The prepared-run marker is invalid.")
    output=run/"output"
    if output.resolve().parent!=run or output.is_symlink():
        raise ValueError("Output must be a direct directory of the prepared run.")
    if any((output/name).exists() for name in EXPORT_FILES):
        raise FileExistsError("This run already contains exported field results.")
    tolerance=_positive(project["numerics"].get("numerical_accuracy",{}).get("Newton_relative",1e-12),"Newton tolerance")
    residual=result.get("nonlinear_relative_residual")
    if (result.get("complete") is not True or isinstance(residual,bool) or not isinstance(residual,(int,float))
            or not math.isfinite(residual) or residual<0 or residual>=tolerance):
        raise ValueError("Only a converged field satisfying the project tolerance can be exported.")
    order=result.get("order",project["numerics"].get("order"))
    if isinstance(order,bool) or not isinstance(order,int) or order<1:
        raise ValueError("Native H1 order is missing or invalid.")
    ndof=int(_native_space(phi).ndof)
    if ndof<=0:
        raise ValueError("Native potential contains no degrees of freedom.")
    coordinates=sampling_coordinates(project)
    roi_points_mm,roi_weights,roi_sampling=roi_quadrature_coordinates(project,cfg)
    project_hash,cfg_hash=snapshot_sha256(project),snapshot_sha256(cfg)
    # Runtime imports are unnecessary when the worker supplies its existing B.
    with contextlib.ExitStack() as stack:
        material_metadata=copy.deepcopy(result.get("material_inverse",{}))
        if field_evaluator is None:
            runtime=stack.enter_context(_run_runtime(run))
            inverse=runtime.InverseSteel()
            field=runtime.field(mesh,phi,cfg,inverse)
            field_evaluator=lambda points:runtime.evaluate(field,mesh,points)
            material_metadata=copy.deepcopy(inverse.metadata)
            material_metadata["native_inverse_table"]={"H_A_m":inverse.h.tolist(),"B_T":inverse.b.tolist(),
                                                        "dB_dH":inverse.sl.tolist()}
            material_metadata["original_BH_table"]=_plain(inverse.law.bh)
        full=_evaluate(field_evaluator,coordinates["full_points_mm"])
        sections={}
        for name,(points,mask) in coordinates["sections"].items():
            sections[name+"_points_mm"]=points
            sections[name+"_B_T"]=_evaluate(field_evaluator,points)
            sections[name+"_mask"]=mask
        axis_points=coordinates["axis_points_mm"]
        axis_values=_evaluate(field_evaluator,axis_points)
        roi_values=_evaluate(field_evaluator,roi_points_mm)
        magnitude=np.linalg.norm(axis_values,axis=1)
        gradient=np.gradient(magnitude,axis_points[:,2]*.001,edge_order=2)
        if not np.isfinite(gradient).all():
            raise ValueError("Nonfinite center-axis gradient.")
    output.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".field-export-",dir=run) as temporary:
        stage=Path(temporary).resolve()
        if stage.parent!=run:
            raise ValueError("Export staging escaped its run.")
        state=stage/"field_state"
        state.mkdir()
        mesh.ngmesh.Save(str(state/"mesh.vol"))
        phi.Save(str(state/"potential.sol"))
        verification=_verify_native_state(state,mesh,phi,order,coordinates["probe_points_mm"])
        if verification.get("status")!="passed" or verification.get("ndof")!=ndof:
            raise ValueError("Native field round-trip verification did not pass.")
        _write_json(state/"project.json",project)
        _write_json(state/"case3d.json",cfg)
        _write_json(state/"result.json",result)
        metadata=dict(format="magnet-native-field/1.0",project_sha256=project_hash,cfg_sha256=cfg_hash,
            representation="full_3d_scalar_potential_H1",native_field_complete=True,
            mesh_coordinates="m",display_coordinates="mm",B_units="T",gradient_units="T/m",
            space=dict(type="H1",order=order,dirichlet="outer",ndof=ndof),curve_order=_curve_order(mesh),
            mesh_contains_curvedelements=True,reload_without_Curve=True,
            materials=project.get("materials",[]),material_inverse=material_metadata,
            field_law="B = material_permeability(H) * H + Br; H = -grad(phi)",
            reconstruction="Load mesh.vol, H1(order,dirichlet='outer'), GridFunction.Load(potential.sol); reconstruct B using saved case/material law.",
            verification=verification,numerical_accuracy=project["numerics"].get("numerical_accuracy",{}),
            nonlinear_relative_residual=residual)
        _write_json(state/"metadata.json",metadata)
        np.savez_compressed(stage/"full_field.npz",x_mm=coordinates["x_mm"],z_mm=coordinates["z_mm"],B_T=full)
        np.savez_compressed(stage/"roi_sections.npz",**sections)
        np.savez_compressed(stage/"roi_samples.npz",points_mm=roi_points_mm,B_T=roi_values,weights=roi_weights)
        with (stage/"center_axis.csv").open("w",encoding="utf-8",newline="") as stream:
            writer=csv.writer(stream)
            writer.writerow(["z_mm","Bx_T","By_T","Bz_T","magnitude_T","gradient_T_m"])
            writer.writerows(np.column_stack([axis_points[:,2],axis_values,magnitude,gradient]).tolist())
        _write_json(stage/"final_metrics.json",result.get("metrics",{}))
        files=[dict(path="output/"+p.relative_to(stage).as_posix(),bytes=p.stat().st_size,sha256=_sha_file(p))
               for p in sorted(stage.rglob("*")) if p.is_file()]
        runtime_files=[]
        for rel in ("code/forward3d.py","code/material_inverse.py","inputs_2d/material_law.py"):
            path=run/rel
            if path.is_file():
                runtime_files.append(dict(path=rel,sha256=_sha_file(path)))
        manifest=dict(format="magnet-field-export/1.0",project_sha256=project_hash,cfg_sha256=cfg_hash,
            ndof=ndof,order=order,curve_order=_curve_order(mesh),files=files,runtime_files=runtime_files,
            total_bytes=sum(f["bytes"] for f in files),native_3d_bytes=sum(f["bytes"] for f in files if f["path"].endswith(("mesh.vol","potential.sol"))),
            sampling=dict(full_xz_shape=[301,301,3],roi_section_shape=[101,101,3],axis_points=601,
                          roi_quadrature=roi_sampling,
                          full_xz_fixed_y_mm=0.,axis_x_mm=0.,axis_y_mm=0.,view_bounds_mm=coordinates["view_bounds_mm"],
                          gradient_definition="numpy.gradient(|B| in T, z in metres); centered differences and second-order one-sided endpoints",
                          dense_3d_exported=False,native_full_3d_retained=True),
            verification=verification,complete=True)
        _write_json(stage/"field_manifest.json",manifest)
        # Publish the manifest last, so no incomplete package is advertised.
        for name in EXPORT_FILES:
            if (output/name).exists():
                raise FileExistsError("Export destination changed while preparing results.")
            (stage/name).rename(output/name)
    return manifest
