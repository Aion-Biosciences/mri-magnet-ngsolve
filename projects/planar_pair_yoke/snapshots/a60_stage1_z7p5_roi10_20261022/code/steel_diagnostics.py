"""Diagnostic sampling only; never alters the B-H constitutive law or the PDE."""
import numpy as np
def quantified_steel_statistics(mesh,field,table_max):
    bary=np.array([[1/3,1/3,1/3],[.8,.1,.1],[.1,.8,.1],[.1,.1,.8],
                   [.05,.475,.475],[.475,.05,.475],[.475,.475,.05]])
    vertices=[np.array([mesh[v].point for v in el.vertices]) for el in mesh.Elements() if el.mat=='steel']
    vertices=np.asarray(vertices);assert vertices.shape[1:]==(3,2)
    points=np.einsum('ij,kjl->kil',bary,vertices).reshape(-1,2)
    magnitude=np.linalg.norm(np.asarray(field(mesh(points[:,0],points[:,1]))),axis=1)
    assert np.all(np.isfinite(magnitude))
    above=magnitude>table_max;idx=int(np.argmax(magnitude));counts=int(above.sum())
    return dict(max_sampled_B_T=float(magnitude[idx]),max_sample_position_reference_m=points[idx].tolist(),
        samples=len(magnitude),samples_above_table_endpoint=counts,
        fraction_samples_above_table_endpoint=float(above.mean()),table_endpoint_B_T=float(table_max),
        steel_triangles=len(vertices),triangles_with_any_sample_above_table=int(above.reshape(-1,7).any(axis=1).sum()),
        percentiles_T=dict(zip(['50','95','99'],map(float,np.percentile(magnitude,[50,95,99])))),
        sampling='Seven fixed interior barycentric samples per straight 2D steel triangle; fraction is a sample-count fraction, not an area fraction.',
        maximum_is_sampled_not_certified=True,corner_maximum_is_mesh_dependent=True,
        sample_fraction_is_area_fraction=False)
