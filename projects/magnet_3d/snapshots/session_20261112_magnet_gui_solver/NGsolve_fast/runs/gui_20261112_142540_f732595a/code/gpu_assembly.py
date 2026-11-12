"""FP64 GPU tangents for affine and curved H1 tetrahedra.

The reference basis, quadrature and geometry come from this NGSolve build.  Only
24 vertex-orientation classes are stored, so no per-element basis tensor is kept.
The existing steel inverse-Hermite interpolation is evaluated without a change
of material law or integration order.  Original residuals remain available.
"""
import time
from pathlib import Path
import numpy as np
import ngsolve as ng
import ngsolve.gpu as gpu
import gpu_assembly_ext as ext
from material_inverse import InverseSteel,MU0

KERNELS=r'''
#define ND @ND@
#define NQ @NQ@
KERNEL(tensor, GLOBAL_IN(double, phi), GLOBAL_IN(int, dofs), GLOBAL_IN(int, orient),
       GLOBAL_IN(int, offsets), GLOBAL_IN(int, curved),
       GLOBAL_IN(double, jac), GLOBAL_IN(double, measure), GLOBAL_IN(double, grad),
       GLOBAL_IN(double, weights), GLOBAL_IN(double, permeability),
       GLOBAL_IN(double, knots), GLOBAL_IN(double, coeff), GLOBAL(double, D),
       VALUE(int, knots_n), VALUE(int, first), VALUE(int, start), VALUE(int, count)) {
  int eq=GLOBAL_ID_X;if(eq>=count*NQ)return;
  int le=eq/NQ,q=eq%NQ,e=start+le;
  double mu=permeability[e],beta=0.0;
  if(mu>=0.0&&!first)return;
  int geom=offsets[e]+(curved[e]?q:0);
  double a[9];for(int k=0;k<9;k++)a[k]=jac[geom*9+k];
  double hvec[3]={0,0,0};
  if(mu<0.0){
    double gr[3]={0,0,0};int base=(orient[e]*NQ+q)*3*ND;
    for(int i=0;i<ND;i++){
      int dof=dofs[e*ND+i];double p=dof>=0?phi[dof]:0.0;
      for(int d=0;d<3;d++)gr[d]+=p*grad[base+d*ND+i];
    }
    for(int d=0;d<3;d++)for(int k=0;k<3;k++)hvec[d]+=gr[k]*a[k*3+d];
    double h=sqrt(hvec[0]*hvec[0]+hvec[1]*hvec[1]+hvec[2]*hvec[2]+1e-16),b,db;
    if(h>knots[knots_n-1]){b=4.0+@MU0@*(h-knots[knots_n-1]);db=@MU0@;}
    else{
      int lo=0,hi=knots_n-1;
      while(hi-lo>1){int mid=(hi+lo)/2;if(h>=knots[mid])lo=mid;else hi=mid;}
      double x=h-knots[lo];const double* c=coeff+lo*4;
      b=((c[0]*x+c[1])*x+c[2])*x+c[3];db=(3*c[0]*x+2*c[1])*x+c[2];
    }
    mu=b/(@MU0@*h);beta=(db*h-b)/(@MU0@*h*h*h);
  }
  double v[3]={0,0,0};for(int i=0;i<3;i++)for(int k=0;k<3;k++)v[i]+=a[i*3+k]*hvec[k];
  double scale=measure[geom]*weights[q];
  for(int i=0;i<3;i++)for(int j=0;j<3;j++){
    double g=0;for(int k=0;k<3;k++)g+=a[i*3+k]*a[j*3+k];
    D[(le*NQ+q)*9+i*3+j]=scale*(mu*g+beta*v[i]*v[j]);
  }
}
KERNEL(integrate, GLOBAL_IN(int, orient), GLOBAL_IN(double, grad), GLOBAL_IN(double, D),
       GLOBAL_IN(double, permeability), GLOBAL(double, mats),
       VALUE(int, first), VALUE(int, start), VALUE(int, count)) {
  int le=GROUP_ID_X;if(le>=count)return;int e=start+le;
  if(permeability[e]>=0.0&&!first)return;
  for(int ij=LOCAL_ID_X;ij<ND*ND;ij+=GROUP_SIZE_X){
    int i=ij/ND,j=ij%ND;if(j>i)continue;
    double sum=0;
    for(int q=0;q<NQ;q++){
      int gb=(orient[e]*NQ+q)*3*ND;int db=(le*NQ+q)*9;
      double gi[3],gj[3];for(int k=0;k<3;k++){gi[k]=grad[gb+k*ND+i];gj[k]=grad[gb+k*ND+j];}
      double val=0;
      for(int d=0;d<3;d++){double dg=0;for(int k=0;k<3;k++)dg+=D[db+d*3+k]*gj[k];val+=gi[d]*dg;}
      sum+=val;
    }
    mats[e*ND*ND+ij]=sum;mats[e*ND*ND+j*ND+i]=sum;
  }
}
KERNEL(zero_values, GLOBAL(double, values), VALUE(int, n)) {
  int i=GLOBAL_ID_X;if(i<n)values[i]=0.0;
}
KERNEL(scatter, GLOBAL_IN(double, mats), GLOBAL_IN(int, map), GLOBAL_ATOMIC(double, values), VALUE(int, n)) {
  int i=GLOBAL_ID_X;if(i<n){int j=map[i];if(j>=0)ATOMIC_ADD(&values[j],mats[i]);}
}
KERNEL(zero_resident, VALUE(unsigned long long, address), VALUE(int, n)) {
  double* values=reinterpret_cast<double*>(address);
  int i=GLOBAL_ID_X;if(i<n)values[i]=0.0;
}
KERNEL(scatter_resident, GLOBAL_IN(double, mats), GLOBAL_IN(int, map), VALUE(unsigned long long, address), VALUE(int, n)) {
  double* values=reinterpret_cast<double*>(address);
  int i=GLOBAL_ID_X;if(i<n){int j=map[i];if(j>=0)atomicAdd(&values[j],mats[i]);}
}
'''


class GpuElementAssembler:
    def __init__(self,fes,cfg,inverse=None,batch_elements=2048,resident_matrix=True):
        if gpu.backend!='cuda' or not gpu.GetGPUDevice().has_float64:
            raise RuntimeError('Requires real FP64 CUDA; no fallback')
        start=time.time_ns();self.fes=fes;self.cfg=cfg;self.inverse=inverse or InverseSteel()
        self.data=ext.extract_affine_h1(fes)
        self.mesh_timestamp=ext.mesh_timestamp(fes);self.global_ndof=fes.ndof
        self.ne=self.data['elements'];self.nd=self.data['local_dofs'];self.nq=self.data['quadrature_points']
        self.batch=min(batch_elements,self.ne);self.first=True
        self.device=gpu.GetGPUDevice();self.queue=self.device.DefaultQueue()
        self.buffers={}
        for name in ('dofs','orientation','geometry_offsets','geometry_curved','inverse_jacobian','measure','reference_gradients','weights'):
            self.buffers[name]=self.upload(self.data[name])
        materials=fes.mesh.GetMaterials()
        mur=np.array([-1. if name=='steel' else cfg['mur'] if name in cfg['magnets'] else 1. for name in materials])
        indexes=np.asarray(self.data['materials'])
        assert indexes.min()>=0 and indexes.max()<len(materials),indexes
        self.buffers['permeability']=self.upload(mur[indexes])
        self.buffers['knots']=self.upload(self.inverse.h)
        self.buffers['coeff']=self.upload(np.ascontiguousarray(self.inverse.curve.c.T))
        self.phi=self.device.NewBuffer(fes.ndof,np.float64,gpu.MemType.Device)
        self.tensor=self.device.NewBuffer(self.batch*self.nq*9,np.float64,gpu.MemType.Device)
        self.mats=self.device.NewBuffer(self.ne*self.nd*self.nd,np.float64,gpu.MemType.Device)
        source=KERNELS.replace('@ND@',str(self.nd)).replace('@NQ@',str(self.nq)).replace('@MU0@',repr(MU0))
        self.library=self.device.CompileSource(gpu.GPUKernelPrelude+source)
        self.kernels={name:self.library.GetKernel(name) for name in ('tensor','integrate','zero_values','scatter','zero_resident','scatter_resident')}
        self.bfi=ext.ElementMatrixBFI(self.ne,self.nd)
        self.map=None;self.values=None;self.device_matrix=None
        self.resident_enabled=bool(resident_matrix);self.values_generation=0;self.matrix_mirror_download_bytes=0
        self.queue.Finish()
        self.preparation_s=(time.time_ns()-start)*1e-9
        self.metadata=dict(elements=self.ne,local_dofs=self.nd,quadrature_points=self.nq,
            quadrature_order=self.data['quadrature_order'],orientation_classes=self.data['reference_gradients'].shape[0],
            geometry='exact mapped quadrature Jacobians on curved tetrahedra; affine compression only where NGSolve certifies affine',curved_elements=self.data['curved_elements'],precision='float64',preparation_s=self.preparation_s,
            basis_bytes=sum(np.asarray(self.data[n]).nbytes for n in ('dofs','orientation','inverse_jacobian','measure','reference_gradients','weights')),
            estimated_device_bytes=sum(b.nbytes for b in self.buffers.values())+self.phi.nbytes+self.tensor.nbytes+self.mats.nbytes,
            material='Same inverse cubic Hermite segments and exact derivative; unchanged vacuum tail',
            constant_linear_tangents_cached=True,
            repeated_update_scope='Steel tangents recomputed on GPU; unchanged air/magnet element tangents retained from first GPU integration',
            resident_matrix_enabled=self.resident_enabled,
            clock='Linux CLOCK_REALTIME on Deer WSL; Windows host stage timestamps independently record elapsed wall time')

    def upload(self,array):
        return self.device.NewBuffer(np.ascontiguousarray(array).ravel(),gpu.MemType.Device)

    def element_matrices(self,phi,download=True):
        if self.fes.ndof!=self.global_ndof or ext.mesh_timestamp(self.fes)!=self.mesh_timestamp:
            raise RuntimeError('Mesh/FES changed; construct a new GPU element assembler')
        start=time.time_ns();self.phi.H2D(phi.FV().NumPy() if hasattr(phi,'FV') else np.asarray(phi))
        b=self.buffers
        for begin in range(0,self.ne,self.batch):
            count=min(self.batch,self.ne-begin)
            self.queue.Launch(self.kernels['tensor'],[(count*self.nq+255)//256],[256],
                [self.phi,b['dofs'],b['orientation'],b['geometry_offsets'],b['geometry_curved'],b['inverse_jacobian'],b['measure'],b['reference_gradients'],b['weights'],b['permeability'],b['knots'],b['coeff'],self.tensor,len(self.inverse.h),int(self.first),begin,count])
            self.queue.Launch(self.kernels['integrate'],[count],[256],
                [b['orientation'],b['reference_gradients'],self.tensor,b['permeability'],self.mats,int(self.first),begin,count])
        self.queue.Finish();self.first=False
        timing={'gpu_integrate_s':(time.time_ns()-start)*1e-9}
        values=None
        if download:
            start=time.time_ns();values=self.mats.D2H().reshape(self.ne,self.nd,self.nd)
            timing['element_download_s']=(time.time_ns()-start)*1e-9
        return values,timing

    def attach_sparse_graph(self,mat):
        if self.map is not None:
            raise RuntimeError('Sparse graph already attached; create a new assembler for a new graph')
        start=time.time_ns();mapping=ext.scatter_map(mat,self.data['dofs'])
        self.map=self.upload(mapping)
        n=mat.AsVector().FV().NumPy().size
        self.values_n=n;self.values_bytes=n*np.dtype(np.float64).itemsize
        if self.resident_enabled:
            import gpu_resident_csr
            self.device_matrix=gpu_resident_csr.from_host_graph(mat)
            self.values_pointer=np.uint64(self.device_matrix.values_pointer)
        else:self.values=self.device.NewBuffer(n,np.float64,gpu.MemType.Device)
        self.sparse_preparation_s=(time.time_ns()-start)*1e-9
        self.metadata.update(sparse_preparation_s=self.sparse_preparation_s,
                             scatter_map_bytes=self.map.nbytes,sparse_values_bytes=self.values_bytes)

    def scatter_to_host_matrix(self,mat):
        if self.map is None:self.attach_sparse_graph(mat)
        start=time.time_ns();n=self.values_n
        resident=self.device_matrix is not None
        values=self.values_pointer if resident else self.values
        self.queue.Launch(self.kernels['zero_resident' if resident else 'zero_values'],[(n+255)//256],[256],[values,n])
        size=self.ne*self.nd*self.nd
        self.queue.Launch(self.kernels['scatter_resident' if resident else 'scatter'],[(size+255)//256],[256],[self.mats,self.map,values,size])
        self.queue.Finish();timing={'gpu_scatter_s':(time.time_ns()-start)*1e-9}
        start=time.time_ns()
        if resident:self.device_matrix.download_host_mirror()
        else:mat.AsVector().FV().NumPy()[:]=self.values.D2H()
        timing['matrix_download_s']=(time.time_ns()-start)*1e-9
        self.values_generation+=1;self.matrix_mirror_download_bytes+=self.values_bytes
        if self.device_matrix is not None:
            self.device_matrix.updated(self.values_generation,int(self.values_pointer))
        timing['resident_matrix_generation']=self.values_generation if self.device_matrix is not None else None
        timing['matrix_values_reupload_bytes']=0 if self.device_matrix is not None else None
        return timing

    def build_preconditioner(self,pre,mat,element_matrices):
        ext.build_preconditioner(self.fes,pre,mat,np.ascontiguousarray(element_matrices))

    def info(self):
        return {**self.metadata,'numeric_generations':self.values_generation,
                'matrix_mirror_downloads':self.values_generation,
                'matrix_mirror_download_bytes':self.matrix_mirror_download_bytes,
                'gpu_values_allocation_count':int(self.values is not None or self.device_matrix is not None),
                'resident_matrix':self.device_matrix.stats() if self.device_matrix is not None else None}

