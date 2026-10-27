"""Light tests of interval clipping, thin-band capture, and sphere volume."""
from sphere_volume import *
def main():
    z=np.array([27.,37.,47.,57.,67.])
    # A 0.029 mm band captured even when no sampled vertex is in the band.
    center=42.;cb=.2;slope=.016
    b=(cb+slope*(z-center))[None,:]
    v,geom,_,_,_=integrate_profiles(b,z,np.array([1.]),np.array([10.]),center,cb,27.)
    expected=2*HALF_B_T/slope
    assert abs(v-expected)<1e-12,(v,expected)
    # Opposite slope must give the same result.
    v2,*_=integrate_profiles((cb-slope*(z-center))[None,:],z,np.array([1.]),np.array([10.]),center,cb,27.)
    assert abs(v2-expected)<1e-12
    # Constant zero field in a finite clipped sphere is finite, never infinity.
    x,y,w,h=area_rays(96,288);zz=np.linspace(27,92,131);b=np.zeros((len(x),len(zz)))
    errors=[]
    for height in (8,10,12,14,16,50):
        v,g,*_=integrate_profiles(b,zz,w,h,27+height,0.,27)
        exact=geometric_volume(height);errors.append(abs(v-exact)/exact)
        assert abs(v-exact)/exact<.00015,(height,v,exact)
    dump(ROOT/'validation/integration_unit_tests.json',{'thin_band_width_mm':expected,'thin_band_no_vertex_inside':True,'opposite_slopes_consistent':True,'zero_field_finite_sphere':True,'sphere_geometry_max_relative_error':max(errors),'tests_passed':True})
    print('PASS: thin bands, both slopes, zero-field finite domain, sphere clipping')
if __name__=='__main__':main()
