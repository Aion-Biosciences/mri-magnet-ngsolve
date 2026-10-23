from common import *
data={'status':'running','scope':'test-only finite 3D uniform permanent magnets; no production depth assumed'}
try:
    # Independent magnetic surface-charge integration, not a Radia formula call.
    def surface_field(points,size,M,n=24):
        x,w=np.polynomial.legendre.leggauss(n)
        out=np.zeros_like(points,dtype=float)
        for axis in range(3):
            ij=[k for k in range(3) if k!=axis]
            uv=np.stack(np.meshgrid(x*size[ij[0]]/2,x*size[ij[1]]/2,indexing='ij'),axis=-1).reshape(-1,2)
            ww=np.outer(w,w).ravel()*size[ij[0]]*size[ij[1]]/4
            for sign in [-1,1]:
                src=np.zeros((n*n,3));src[:,axis]=sign*size[axis]/2;src[:,ij]=uv
                d=points[:,None,:]-src[None,:,:]
                out+=MU0/(4*np.pi)*sign*M[axis]*np.sum(d*(ww[None,:]/np.linalg.norm(d,axis=2)**3)[:,:,None],axis=1)
        return out
    def field(size,M,pts,rotation=None,shift=None):
        rad.UtiDelAll()
        obj=rad.ObjRecMag([0,0,0],size,M)
        if rotation is not None:rad.TrfOrnt(obj,rad.TrfRot([0,0,0],[0,1,0],rotation))
        if shift is not None:rad.TrfOrnt(obj,rad.TrfTrsl(shift))
        return np.array([rad.Fld(obj,'b',p) for p in pts])
    size=np.array([.01,.008,.006]);M=np.array([.23,-.17,1.2])/MU0
    pts=np.array([[0,0,.02],[.013,.004,.017],[-.011,.015,-.02],[.021,-.014,.008],[0,0,-.02]])
    inp={'geometry_m':size,'magnetization_A_m':M,'points_m':pts,'quadrature_orders':[16,32]}
    save('analytic.json',inp,'inputs')
    b=field(size,M,pts);q16=surface_field(pts,size,M,16);q32=surface_field(pts,size,M,32)
    data['surface_reference']={'max_abs_T':np.max(np.abs(b-q32)),'max_relative_vector_error':np.max(np.linalg.norm(b-q32,axis=1)/np.linalg.norm(q32,axis=1)),
        'reference_16_to_32_max_abs_T':np.max(np.abs(q16-q32)),'B_radia_T':b,'B_independent_T':q32}
    a=.005;z=.02;c=.005
    axial=1.2/np.pi*(np.arctan(a*a/((z-c)*np.sqrt((z-c)**2+2*a*a)))-np.arctan(a*a/((z+c)*np.sqrt((z+c)**2+2*a*a))))
    official=field(np.full(3,.01),np.array([0,0,1.2/MU0]),np.array([[0,0,z]]))[0]
    data['official']={'B_T':official,'axis_closed_form_T':axial,'abs_error_T':abs(official[2]-axial)}
    data['linearity_max_abs_T']=np.max(np.abs(field(size,2*M,pts)-2*b))
    data['reversal_max_abs_T']=np.max(np.abs(field(size,-M,pts)+b))
    data['scale_invariance_max_abs_T']=np.max(np.abs(field(size*3,M,pts*3)-b))
    shift=np.array([.004,-.007,.009]);theta=.61
    R=np.array([[np.cos(theta),0,np.sin(theta)],[0,1,0],[-np.sin(theta),0,np.cos(theta)]])
    data['translation_max_abs_T']=np.max(np.abs(field(size,M,pts+shift,shift=shift)-b))
    data['rotation_max_abs_T']=np.max(np.abs(field(size,M,pts@R.T,rotation=theta)-b@R.T))
    distances=np.array([.05,.1,.2,.4]);farpts=np.c_[np.zeros((4,2)),distances]
    f=field(size,M,farpts);moment=np.prod(size)*M
    dip=MU0/(4*np.pi)*(3*np.array([0,0,1])*moment[2]-moment)/distances[:,None]**3
    data['far_field']={'distance_m':distances,'relative_dipole_error':np.linalg.norm(f-dip,axis=1)/np.linalg.norm(dip,axis=1),'B_T':f,'dipole_B_T':dip}
    # Derivative consistency for both shape+magnetization rotation and translation, at fixed probes.
    def eval_params(t,x):return field(size,M,pts,rotation=t,shift=[x,0,0]).ravel()
    derivatives=[]
    for h in [1e-3,3e-4,1e-4,3e-5]:
        dt=(eval_params(.3+h,.001)-eval_params(.3-h,.001))/(2*h)
        dx=(eval_params(.3,.001+h*.01)-eval_params(.3,.001-h*.01))/(2*h*.01)
        derivatives.append({'angular_step_rad':h,'position_step_m':h*.01,'dB_dtheta':dt,'dB_dx':dx})
    data['finite_difference']=derivatives
    data['fd_theta_last_relative_change']=np.linalg.norm(derivatives[-1]['dB_dtheta']-derivatives[-2]['dB_dtheta'])/np.linalg.norm(derivatives[-1]['dB_dtheta'])
    data['fd_x_last_relative_change']=np.linalg.norm(derivatives[-1]['dB_dx']-derivatives[-2]['dB_dx'])/np.linalg.norm(derivatives[-1]['dB_dx'])
    np.savetxt(ROOT/'results'/'analytic_points.csv',np.c_[pts,b,q32],delimiter=',',header='x_m,y_m,z_m,Bx_radia,By_radia,Bz_radia,Bx_ref,By_ref,Bz_ref',comments='')
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    zz=np.linspace(.008,.06,100);pp=np.c_[np.zeros((100,2)),zz]
    ff=field(np.full(3,.01),np.array([0,0,1.2/MU0]),pp)[:,2]
    ref=surface_field(pp,np.full(3,.01),np.array([0,0,1.2/MU0]),40)[:,2]
    fig,ax=plt.subplots(1,2,figsize=(9,3.5));ax[0].plot(zz*1e3,ff*1e3,label='Radia');ax[0].plot(zz[::5]*1e3,ref[::5]*1e3,'.',label='Independent quadrature');ax[0].set(xlabel='z [mm]',ylabel='Bz [mT]',title='10 mm cube, Br=1.2 T');ax[0].legend()
    ax[1].loglog(distances,np.linalg.norm(f-dip,axis=1)/np.linalg.norm(dip,axis=1),'o-');ax[1].set(xlabel='Distance [m]',ylabel='Relative dipole difference',title='Finite size tends to dipole limit');fig.tight_layout();fig.savefig(ROOT/'results'/'analytic_validation.png',dpi=170);plt.close(fig)
    data['status']='pass' if data['surface_reference']['max_relative_vector_error']<1e-7 and data['rotation_max_abs_T']<1e-9 else 'failed'
except Exception:data['status']='failed';data['error']=traceback.format_exc()
finally:
    rad.UtiDelAll();finish('analytic',data)
