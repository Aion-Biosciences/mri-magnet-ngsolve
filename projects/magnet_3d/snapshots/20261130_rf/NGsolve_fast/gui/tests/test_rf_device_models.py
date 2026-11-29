"""Regression gates for device source vectors and disconnected potential gauges."""
import pytest
import numpy as np


def test_json_source_direction_is_vector_not_domainwise_scalar():
    ng=pytest.importorskip('ngsolve')
    from netgen.occ import Box,Pnt,OCCGeometry
    from magnet_gui.rf_device_solver import _coefficients
    shape=Box(Pnt(0,0,0),Pnt(.001,.001,.001)).mat('sourcefeed')
    mesh=ng.Mesh(OCCGeometry(shape).GenerateMesh(maxh=.001))
    config=dict(kind='pcb',frequency_hz=1e6,source_direction=[0.,0.,-1.],source_gap_m=.001,
                include_sample=False,copper_sigma_S_m=58e6)
    source,*_=_coefficients(mesh,config)
    assert source.dim==3
    assert np.allclose(source(mesh(.0005,.0005,.0005)),[0.,0.,-1000.])


def test_disconnected_volume_potential_components_get_distinct_vertex_pins():
    ng=pytest.importorskip('ngsolve')
    from netgen.occ import Box,Pnt,Glue,OCCGeometry
    from magnet_gui.rf_device_solver import _pin_components
    left=Box(Pnt(0,0,0),Pnt(.001,.001,.001)).mat('coil')
    right=Box(Pnt(.002,0,0),Pnt(.003,.001,.001)).mat('sample')
    outer=Box(Pnt(-.001,-.001,-.001),Pnt(.004,.002,.002))
    air=(outer-left-right).mat('air')
    mesh=ng.Mesh(OCCGeometry(Glue([left,right,air])).GenerateMesh(maxh=.002))
    space=ng.Compress(ng.H1(mesh,order=2,complex=True,definedon=mesh.Materials('coil|sample')))
    pins=_pin_components(space,mesh,ng.VOL,'coil|sample')
    assert len(pins)==2
    constant=ng.GridFunction(space);constant.Set(1.,definedon=mesh.Materials('coil|sample'))
    assert np.allclose(constant.vec.FV().NumPy()[pins],1.)


def test_pure_dielectric_sample_does_not_create_zero_conduction_space():
    ng=pytest.importorskip('ngsolve')
    from netgen.occ import Box,Pnt,OCCGeometry
    from magnet_gui.rf_device_solver import _spaces
    shape=Box(Pnt(0,0,0),Pnt(.001,.001,.001)).mat('sample');shape.faces.name='outer'
    mesh=ng.Mesh(OCCGeometry(shape).GenerateMesh(maxh=.001))
    config=dict(kind='litz',order=1,include_sample=True,water_sigma_S_m=0.,bodies=[])
    _,indices,volumes=_spaces(mesh,config)
    assert 'v' not in indices
    assert volumes==''


def test_litz_pipe_profile_matches_exact_spline_tangent():
    occ=pytest.importorskip('netgen.occ')
    from magnet_gui.rf_device_geometry import _conductor_solid
    theta=np.linspace(0.,2*np.pi,129)
    radius=1.15+.8*theta/(2*np.pi)
    path=np.column_stack((radius*np.cos(theta),radius*np.sin(theta),np.full_like(theta,5.75)))
    spiral=_conductor_solid(dict(path_m=path.tolist(),section=dict(kind='circle',diameter_m=.3)),occ)
    riser=occ.Cylinder(occ.Pnt(1.15,0.,5.15),occ.Vec(0,0,1),.15,.6)
    # A chord-normal profile produces an invalid sweep and zero intersection
    # at this real winding/riser junction; exact endpoint tangent fixes it.
    assert (spiral*riser).mass>1e-5
    assert len((spiral+riser).solids)==1


def test_water_volume_rejects_fr4_overlap_but_allows_touching_surface():
    occ=pytest.importorskip('netgen.occ')
    from magnet_gui.rf_device_geometry import _validate_water_volume
    conductor=occ.Box(occ.Pnt(.01,0,0),occ.Pnt(.011,.001,.001))
    board=occ.Box(occ.Pnt(0,0,0),occ.Pnt(.004,.004,.001))
    overlapping=occ.Box(occ.Pnt(.001,.001,.0005),occ.Pnt(.003,.003,.002))
    touching=occ.Box(occ.Pnt(.001,.001,.001),occ.Pnt(.003,.003,.002))
    with pytest.raises(ValueError,match='FR4 substrate'):
        _validate_water_volume(overlapping,conductor,None,[board])
    _validate_water_volume(touching,conductor,None,[board])


def test_spherical_water_roi_keeps_exact_volume_and_mesh_material_mask():
    ng=pytest.importorskip('ngsolve')
    occ=pytest.importorskip('netgen.occ')
    from magnet_gui.rf_device_geometry import _water_roi_solid
    roi=dict(shape='ellipsoid',center_mm=[0.,0.,10.],full_dimensions_mm=[1.,1.,1.])
    sphere=_water_roi_solid(roi,occ).Scale(occ.Pnt(0,0,0),.001)
    assert sphere.mass==pytest.approx(4*np.pi*(.0005**3)/3,rel=1e-12)
    sample=sphere.mat('sample');sample.faces.name='sample_interface'
    outer=occ.Box(occ.Pnt(-.001,-.001,.009),occ.Pnt(.001,.001,.011))
    air=(outer-sphere).mat('air')
    mesh=ng.Mesh(occ.OCCGeometry(occ.Glue([air,sample])).GenerateMesh(maxh=.0005))
    mask=mesh.MaterialCF({'sample':1},default=0)
    assert mask(mesh(0.,0.,.01))==pytest.approx(1.)
    assert mask(mesh(.0008,0.,.01))==pytest.approx(0.)


def test_finished_coating_cannot_be_truncated_by_small_outer_domain():
    occ=pytest.importorskip('netgen.occ')
    from magnet_gui.rf_device_geometry import _validate_domain_enclosure
    base_lower=np.array([-.003,-.003,0.]);base_upper=np.array([.003,.003,.006])
    def finished(thickness):
        return occ.Box(occ.Pnt(*(base_lower-thickness)),occ.Pnt(*(base_upper+thickness)))
    with pytest.raises(ValueError,match='does not enclose finished geometry'):
        _validate_domain_enclosure([('2mm_Cu',finished(.002))],base_lower-.00001,base_upper+.00001)
    _validate_domain_enclosure([('20um_Cu',finished(.00002))],base_lower-.009,base_upper+.009)
