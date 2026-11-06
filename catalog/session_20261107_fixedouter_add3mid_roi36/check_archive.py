"""Read-only checks of the curated snapshot; no NGSolve import or field solve."""
from pathlib import Path
import ast, datetime, hashlib, importlib.util, itertools, json, re, sys
import numpy as np

def read(p): return json.loads(p.read_text(encoding='utf8'))
def sha(p):
    with p.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()

def check(root):
    session='session_20261107_fixedouter_add3mid_roi36'
    run_id='opt_seg5_shear13_add3mid_depth70_roi36_cpu4_20261107_v1'
    cat=root/'catalog'/session
    snap=root/'projects/magnet_3d/snapshots'/session
    run=snap/'NGsolve_fast/runs'/run_id
    copies=read(cat/'source_copies.json')
    assert all(sha(root/x['repository_path'])==x['SHA256'] for x in copies)
    syntax=[]
    for p in list(snap.rglob('*.py'))+list(cat.glob('*.py')):
        ast.parse(p.read_text(encoding='utf8'),filename=str(p));syntax.append(str(p.relative_to(root)))
    summary=read(run/'output/FINAL_SUMMARY.json');best=read(run/'best_feasible.json')
    assert summary['selected']==best['label']=='eval_0032' and best['feasible']
    assert summary['physical_magnet_count']==82 and summary['variable_count']==24
    assert summary['optimization']['iterations']==30 and not summary['optimization']['success']
    assert summary['optimization']['stop_reason']=='iteration_limit'
    assert summary['numerical_validation_complete'] and not summary['visual_QA_pending']
    assert read(run/'output/visual_QA.json')['passed']
    assert read(run/'output/visual_QA.json')['all_PDF_pages_inspected']
    assert all(v['passed'] for v in summary['validation'].values())
    assert summary['ROI']['center_xyz_mm']==[0.,0.,36.]
    assert summary['ROI']['full_dimensions_xyz_mm']==[15.,15.,3.]
    assert summary['constraint_margins']['gap_mm']>=0 and summary['constraint_margins']['steel_mm']>=0
    module_spec=importlib.util.spec_from_file_location('archive_model24',run/'code/model24.py')
    model=importlib.util.module_from_spec(module_spec);module_spec.loader.exec_module(model)
    q=np.linspace(-1.,1.,24);h=1e-6;cfg=model.build(q)
    assert len(cfg['magnets'])==82 and len(cfg['design_variables'])==24
    assert len(cfg['outer_variable_indices'])==0
    assert all(m['strength']==1. for m in cfg['magnets'].values())
    initial=model.build()
    assert all(m['Br_xyz_T']==[-model.BR_INNER,0.,0.] for m in initial['magnets'].values() if m['material']=='N40')
    reconstructed=model.build(np.array(best['q']))
    saved=read(run/'results/eval_0032/case3d.json')
    assert {k:v for k,v in reconstructed.items() if k!='magnets'}=={k:v for k,v in saved.items() if k!='magnets'}
    reconstruction_errors=[]
    for n,m in reconstructed['magnets'].items():
        old=saved['magnets'][n]
        assert {k:v for k,v in m.items() if k!='Br_xyz_T'}=={k:v for k,v in old.items() if k!='Br_xyz_T'}
        error=float(np.max(abs(np.array(m['Br_xyz_T'])-old['Br_xyz_T'])))
        reconstruction_errors.append(error)
        # Windows and WSL libm sine/cosine may differ in the final FP64 bit.
        assert error<5e-15
    magnetic_errors=[];shape_errors=[];counts=[]
    for j in range(24):
        qp=q.copy();qm=q.copy();qp[j]+=h;qm[j]-=h
        cp,cm=model.build(qp),model.build(qm)
        deriv=model.br_derivative(cfg,j)
        errs=[]
        for n,m in cfg['magnets'].items():
            fd=(np.array(cp['magnets'][n]['Br_xyz_T'])-cm['magnets'][n]['Br_xyz_T'])/(2*h)
            errs.append(float(np.max(abs(fd-np.array(deriv.get(n,[0,0,0]))))))
        magnetic_errors.append(max(errs));assert max(errs)<1e-8
        plus={v['name']:v for v in cp['layout']['solids']};minus={v['name']:v for v in cm['layout']['solids']}
        errors=[];affected=0
        for v in cfg['layout']['solids']:
            if not v['name'].startswith('inner'): continue
            p=np.array(v['vertices_mm']);d=p-np.array(v['center_xz_mm'])
            expected=v['rotation_sign']*np.c_[-d[:,1],d[:,0]] if v['angle_variable']==j else np.zeros_like(d)
            fd=(np.array(plus[v['name']]['vertices_mm'])-minus[v['name']]['vertices_mm'])/(2*h)
            errors.append(float(np.max(abs(fd-expected))))
            affected+=int(v['angle_variable']==j)
        shape_errors.append(max(errors));counts.append(affected)
        assert max(errors)<1e-7 and affected==(2 if j%3==0 else 4)
        for n in ('steel','outer_L','outer_R'):assert plus[n]==minus[n]
    inners=[v for v in initial['layout']['solids'] if v['name'].startswith('inner')]
    gaps=[]
    for a,b in itertools.combinations(inners,2):
        planar=max(0.,np.linalg.norm(np.array(a['center_xz_mm'])-b['center_xz_mm'])-(a['section_side_mm']+b['section_side_mm'])/np.sqrt(2))
        ga,gb=a['y_interval_mm'],b['y_interval_mm'];yg=max(ga[0]-gb[1],gb[0]-ga[1],0.)
        gaps.append(float(np.hypot(planar,yg)))
    assert min(gaps)>=.5 and 4.05-5/np.sqrt(2)>=.5
    residuals={}
    for name in ('eval_0032','final_cold','final_p5','final_outer'):
        result=read(run/'results'/name/'result.json')
        assert result['complete'] and result['nonlinear_relative_residual']<1e-12
        assert read(run/'results'/name/'case3d.json')['design_variables']==best['q']
        m=result['metrics'];j=m['residual_variance_normalized']+4.562227340614752e-5*m['gradient_norm_T_m']**2
        assert abs(j-m['J'])<1e-16 and m['mean_mT']>=28.
        residuals[name]=result['nonlinear_relative_residual']
    for row in read(run/'source/bootstrap.json')['unchanged_solver_files']:
        assert sha(run/'code'/row['name'])==row['sha256']
    import pymupdf
    pdf=run/'output/pdf/fixed_outer_add3_middle_top_ROI36_report.pdf'
    with pymupdf.open(pdf) as document:
        assert len(document)==13
        pdf_text='\n'.join(page.get_text() for page in document)
        assert '82' in pdf_text and '24' in pdf_text and 'eval_0032' in pdf_text
    patterns={
      'private_key':r'-----BEGIN (?:RSA |EC |DSA |OPENSSH |ENCRYPTED )?PRIVATE KEY-----',
      'credential_token':r'\b(?:AKIA|ASIA)[A-Z0-9]{16}\b|\bgh[pousr]_[A-Za-z0-9]{30,}|\bgithub_pat_[A-Za-z0-9_]{40,}|\bsk-(?:proj-)?[A-Za-z0-9_-]{30,}|\bxox[baprs]-[A-Za-z0-9-]{20,}',
      'URL_credentials':r'https?://[^\s/@:]+:[^\s/@]+@',
      'signed_transfer':r'(?i)[?&](?:X-Amz-Signature|X-Goog-Signature|sig)=[a-zA-Z0-9%+/]{8,}',
      'Library_identity':r'libfile_[a-zA-Z0-9]{8,}|file-service://[a-zA-Z0-9]',
      'literal_credential':r'''(?i)(?:api[_-]?key|access[_-]?token|auth[_-]?token|password|client[_-]?secret|aws_secret_access_key)\s*[:=]\s*["'][^"'\s]{12,}["']''',
    }
    found=[];scanned=0
    for p in list(snap.rglob('*'))+list(cat.rglob('*')):
        if not p.is_file():continue
        assert p.suffix not in ('.pem','.key','.so','.pyc','.vol','.sol','.npz','.npy','.brep')
        limit=(10 if p.suffix.lower() in ('.pdf','.png') else 2)*1024**2
        assert p.stat().st_size<=limit,p
        if p.suffix=='.png':continue
        text=pdf_text if p.suffix=='.pdf' else p.read_text(encoding='utf8')
        scanned+=1
        # Source inventory intentionally records excluded filenames. No raw content.
        for label,pattern in patterns.items():
            for match in re.finditer(pattern,text):
                found.append(dict(file=str(p.relative_to(root)),line=text.count('\n',0,match.start())+1,kind=label))
    assert not found,found
    links=re.findall(r'\]\(([^)]+)\)',(snap/'README.md').read_text(encoding='utf8'))
    assert all((snap/link).is_file() for link in links)
    return dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),passed=True,
      scope='New archive checks only; historical numerical and visual validation read, not rerun',
      new_FEM_solves=0,syntax_files=len(syntax),payload_hashes_verified=len(copies),
      model_variables=24,magnet_count=82,Windows_vs_saved_WSL_maximum_Br_delta_T=max(reconstruction_errors),
      maximum_Br_FD_error_T_per_rad=max(magnetic_errors),
      maximum_shape_FD_error_mm_per_rad=max(shape_errors),affected_magnet_counts=counts,
      inner_all_rotation_gap_bound_mm=min(gaps),fixed_outer_and_yoke_verified=True,
      saved_field_residuals=residuals,PDF_pages=13,README_links=len(links),
      secret_scan_text_files=scanned,secret_pattern_hits=0,optimization_converged=False,
      stop_reason='iteration_limit',selected='eval_0032')

if __name__=='__main__':
    print(json.dumps(check(Path(sys.argv[1]).resolve()),ensure_ascii=False,indent=2))
