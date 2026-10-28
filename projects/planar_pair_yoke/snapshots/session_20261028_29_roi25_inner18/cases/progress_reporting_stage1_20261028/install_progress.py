"""Install telemetry into a NEW case copy only; refuse completed cases/unknown source."""
from pathlib import Path
import argparse,ast,hashlib,json,shutil
HERE=Path(__file__).resolve().parent
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
class RemoveTelemetry(ast.NodeTransformer):
    def visit_ImportFrom(self,n):return None if n.module=='progress_events' else n
    def visit_Expr(self,n):
        if isinstance(n.value,ast.Call) and isinstance(n.value.func,ast.Name) and n.value.func.id in ['progress_notice','progress_evaluation']:return None
        return self.generic_visit(n)
def numerical_ast(text):return ast.dump(RemoveTelemetry().visit(ast.parse(text)),include_attributes=False)
def transform(name,text):
    source=text
    if name=='engine42.py':
        text=text.replace('import os\n','import os\nfrom progress_events import notice as progress_notice\n',1)
        anchor="            history.append(dict(iteration=iteration,relative_residual=relative,absolute_scaled_residual=norm))"
        assert text.count(anchor)==1
        text=text.replace(anchor,anchor+"\n            progress_notice('solver_iteration',phase=self.phase,evaluation=self.objective_evaluations,Newton_iteration=iteration,relative_residual=relative)")
        for anchor,stage in [("            tick=time.perf_counter();self.form.AssembleLinearization(self.g.vec);timers['Jacobian_assembly_s']",'Jacobian_assembly'),("            tick=time.perf_counter();inverse=self.form.mat.Inverse",'factorization'),("            tick=time.perf_counter();self.delta.data=inverse*self.res",'linear_solve'),("            tick=time.perf_counter();old=self.g.vec.FV().NumPy().copy();alpha=1.",'line_search')]:
            assert text.count(anchor)==1
            text=text.replace(anchor,"            progress_notice('solver_stage',phase=self.phase,evaluation=self.objective_evaluations,Newton_iteration=iteration,substage='"+stage+"')\n"+anchor)
    elif name=='homogeneity_engine.py':
        text=text.replace('import json,time,os\n','import json,time,os\nfrom progress_events import notice as progress_notice,evaluation as progress_evaluation\n',1)
        a='        self.sequence+=1;self.objective_evaluations+=1';assert text.count(a)==1
        text=text.replace(a,a+"\n        progress_notice('evaluation_started',phase=self.phase,evaluation=self.objective_evaluations,cold_start=cold)")
        a="        emit('uniformity_evaluation_ready',";assert text.count(a)==1
        text=text.replace(a,"        progress_evaluation(record,self.best['record'] if self.best else None,lower,evaluation_count=self.objective_evaluations)\n"+a)
        a="            return cached['J'],cached.get('gradient'),cached['record']";assert text.count(a)==1
        text=text.replace(a,"            progress_evaluation(cached['record'],self.best['record'] if self.best else None,self.opt['mean_field_lower_bound_T'],cached=True,evaluation_count=self.objective_evaluations)\n"+a)
    else:raise ValueError(name)
    assert numerical_ast(source)==numerical_ast(text),'Numerical AST changed'
    return text
def install(case):
    case=Path(case).resolve()
    if (case/'results/optimizer_result.json').exists() or (case/'delivery/completion.json').exists():raise RuntimeError('Refusing to change a completed result case; create a separate fresh case copy')
    files=['engine42.py','homogeneity_engine.py'];manifest=json.loads((HERE/'source_manifest.json').read_text())
    prepared=[]
    for name in files:
        p=case/'code'/name
        if sha(p)!=manifest[name]['sha256']:raise RuntimeError('Unknown or already modified source: '+str(p))
        prepared.append((p,transform(name,p.read_text(encoding='utf8'))))
    for p,text in prepared:p.write_text(text,encoding='utf8')
    shutil.copy2(HERE/'progress_events.py',case/'code/progress_events.py')
    for name in ['monitor.py','run_with_progress.py']:shutil.copy2(HERE/name,case/name)
    result=dict(case=str(case),numerical_AST_unchanged=True,modified_files=[str(p) for p,t in prepared],added_files=[str(case/'code/progress_events.py'),str(case/'monitor.py'),str(case/'run_with_progress.py')])
    (case/'progress_install.json').write_text(json.dumps(result,indent=2));return result
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--case',required=True);a=p.parse_args();print(json.dumps(install(a.case)))
