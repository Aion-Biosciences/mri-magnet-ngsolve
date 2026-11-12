"""Select independently validated tangent/BDDC preparation implementations."""
import os
import ngsolve as ng
from forward3d import form
from phase_markers import NoMarkers


CHOICES = ('stock', 'cached', 'cudss', 'gpu-assembly')


class TangentSetup:
    def __init__(self, mesh, fes, cfg, inverse, kind=None, markers=None, resident_matrix=None):
        self.kind = kind or os.environ.get('NGSOLVE_SETUP_BACKEND', 'stock')
        if self.kind not in CHOICES:
            raise ValueError(f'Unknown setup backend: {self.kind}')
        self.markers = markers or NoMarkers()
        self.resident_matrix = (os.environ.get('NGSOLVE_RESIDENT_CSR','1')!='0') if resident_matrix is None else bool(resident_matrix)
        self.residual_form = form(mesh, fes, cfg, inverse)
        self.other = form(mesh, fes, cfg, inverse)
        self.device_matrix = None
        if self.kind == 'stock':
            self.pre = ng.Preconditioner(self.residual_form, 'bddc')
        elif self.kind in ('cached', 'cudss', 'gpu-assembly'):
            import cache_bddc
            cache_bddc.load()
            if self.kind in ('cudss', 'gpu-assembly'):
                import gpu_coarse
                gpu_coarse.load()
            if self.kind == 'gpu-assembly':
                from gpu_assembly import GpuElementAssembler
                with self.markers.phase('gpu_basis_geometry_preparation'):
                    self.gpu=GpuElementAssembler(fes,cfg,inverse,resident_matrix=self.resident_matrix)
                # No inverse/preconditioner exists yet: zero element matrices
                # allocate only the fixed sparse graph, never a physical field.
                with self.markers.phase('sparse_graph_preparation'):
                    self.storage=ng.BilinearForm(fes,symmetric=True)
                    self.storage+=self.gpu.bfi
                    self.storage.Assemble()
                    self.gpu.attach_sparse_graph(self.storage.mat)
                self.pre=ng.Preconditioner(self.storage,'cache_bddc',inverse='cudss')
                self.has_preconditioner=False
            else:
                self.pre = ng.Preconditioner(self.residual_form, 'cache_bddc',
                                            inverse='cudss' if self.kind == 'cudss' else 'sparsecholesky')
        else:
            raise AssertionError(self.kind)

    def assemble(self, phi, refresh):
        if self.kind!='gpu-assembly':self.device_matrix = None
        with self.markers.phase('tangent_and_bddc' if refresh else 'tangent_only'):
            if self.kind=='gpu-assembly':
                assert refresh or self.has_preconditioner,'First assembly must build the preconditioner'
                with self.markers.phase('gpu_element_integration_and_optional_download'):
                    matrices,self.last_element_timings=self.gpu.element_matrices(phi,download=refresh)
                with self.markers.phase('gpu_sparse_scatter_and_download'):
                    self.last_scatter_timings=self.gpu.scatter_to_host_matrix(self.storage.mat)
                self.device_matrix=self.gpu.device_matrix
                if refresh:
                    with self.markers.phase('bddc_from_gpu_element_matrices'):
                        self.gpu.build_preconditioner(self.pre,self.storage.mat,matrices)
                    self.has_preconditioner=True
                return self.storage.mat,self.pre.mat
            target = self.residual_form if refresh else self.other
            target.AssembleLinearization(phi)
        return target.mat, self.pre.mat

    def set_markers(self, markers):
        self.markers=markers or NoMarkers()

    def info(self):
        result = dict(backend=self.kind)
        if self.kind != 'stock':
            import cache_bddc
            result['cache'] = cache_bddc.stats()
        if self.kind in ('cudss', 'gpu-assembly'):
            import gpu_coarse
            result['gpu_coarse'] = gpu_coarse.stats()
        if self.kind=='gpu-assembly':
            result['assembly']=self.gpu.info()
        return result
