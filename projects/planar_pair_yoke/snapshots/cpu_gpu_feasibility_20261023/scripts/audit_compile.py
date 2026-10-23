"""Read/setup-only audit: same Compile() and Diff expressions; no state/gradient solve."""
import os
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'): os.environ[key]='1'
os.environ['PYTHONDONTWRITEBYTECODE']='1'
import ast,inspect,textwrap,time,json,re,shutil,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'case_copy/code'))
import numpy as np
import ngsolve as ng
import shape_adjoint as original
from evaluate_stage2 import resource_policy
events=[]
def audit_diff(expr,param):
    t=time.perf_counter();out=expr.Diff(param)
    events.append({'operation':'symbolic_Diff','seconds':time.perf_counter()-t})
    return out
def audit_compile(expr):
    t=time.perf_counter();out=expr.Compile();elapsed=time.perf_counter()-t
    representation=str(out)
    events.append({'operation':'Compile_default','seconds':elapsed,'compiled_steps':len(re.findall(r'^\s*Step\s+\d+:',representation,re.M))})
    return out
class Replace(ast.NodeTransformer):
    def visit_Call(self,node):
        node=self.generic_visit(node)
        if isinstance(node.func,ast.Attribute) and node.func.attr=='Diff':
            return ast.copy_location(ast.Call(func=ast.Name(id='audit_diff',ctx=ast.Load()),args=[node.func.value]+node.args,keywords=node.keywords),node)
        if isinstance(node.func,ast.Attribute) and node.func.attr=='Compile':
            return ast.copy_location(ast.Call(func=ast.Name(id='audit_compile',ctx=ast.Load()),args=[node.func.value]+node.args,keywords=node.keywords),node)
        return node
source=textwrap.dedent(inspect.getsource(original.ShapeEvaluator._build_form))
tree=ast.fix_missing_locations(Replace().visit(ast.parse(source)))
namespace=dict(original.__dict__,audit_diff=audit_diff,audit_compile=audit_compile)
exec(compile(tree,'audit_wrapped_build_form','exec'),namespace)
class Audited(original.ShapeEvaluator):
    _build_form=namespace['_build_form']
ng.SetNumThreads(1);resource_policy()
mesh=ROOT/'results/benchmark_meshes/coarse_h2p6.vol'
base=np.array(json.loads((ROOT/'results/benchmark_meshes/coarse.json').read_text())['physical_design'])
t=time.perf_counter();ev=Audited(mesh_path=mesh,base_design=base,epoch=901,h_factor=2.6)
comp=[x for x in events if x['operation']=='Compile_default']
diff=[x for x in events if x['operation']=='symbolic_Diff']
result={'scope':'Only evaluator setup on existing coarse mesh; no nonlinear solve, gradient solve or optimization; default Compile unchanged',
        'setup_s':time.perf_counter()-t,'ndof':ev.fes.ndof,'ngsolve_threads':1,'TaskManager':False,
        'symbolic_Diff_count':len(diff),'symbolic_Diff_total_s':sum(x['seconds'] for x in diff),
        'Compile_count':len(comp),'Compile_total_s':sum(x['seconds'] for x in comp),
        'residual_compiled_steps':comp[0]['compiled_steps'],'partial_compiled_steps':[x['compiled_steps'] for x in comp[1:]],
        'events':events,'Compile_doc':ng.CF.Compile.__doc__,
        'toolchain_on_current_PATH':{x:shutil.which(x) for x in ('cl','clang','clang++','g++','cmake','ninja','ngscxx','ngsld')},
        'realcompile_attempted':False,
        'notes':['Compiled-step counts are a structural count, not equally weighted runtime costs.',
                 '12 partials remain separate form applications; Compile does not provide cross-form runtime caching.',
                 'AssembleLinearization uses the original compiled residual; no symbolic Diff(u) tangent form is created in the production code.']}
assert len(diff)==12 and len(comp)==13 and all(x['compiled_steps']>0 for x in comp)
(ROOT/'results/compile_audit.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps({k:v for k,v in result.items() if k not in ('events','Compile_doc')},indent=2))

