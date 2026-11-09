"""Validate archive bytes and copied GUI in an isolated temporary workspace.

No FEM or mesh generation. Original source and frozen snapshot stay read-only.
"""
from pathlib import Path
import ast, datetime, json, os, shutil, subprocess, sys, tempfile, time
from prepare_archive import ROOT, SOURCE, CAT, SNAP, sha, scan, dump

def main():
    sys.stdout.reconfigure(encoding='utf8')
    records=json.loads((CAT/'source_copies.json').read_text(encoding='utf8'))
    for row in records:
        for p in [ROOT/row['repository_path'], Path(row['source'])]:
            assert p.stat().st_size==row['bytes'] and sha(p)==row['SHA256'], str(p)
        assert Path(row['source']).stat().st_mtime_ns==row['mtime_ns'], row['source']
    env=os.environ.copy()
    env.update(PYTHONDONTWRITEBYTECODE='1',PYTHONUTF8='1',OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1')
    node=shutil.which('node')
    assert node
    logs={}
    checks=[]
    work=Path(tempfile.mkdtemp(prefix='ngsolve_gui_verify_'))
    dest=work/'NGsolve_fast'
    shutil.copytree(SNAP/'NGsolve_fast',dest)
    shutil.copytree(SOURCE/'gui/node_modules/three',dest/'gui/node_modules/three')
    commands=[
        ('python_tests',[sys.executable,'-B','-m','pytest','tests','-q','-p','no:cacheprovider']),
        ('frontend_tests',[node,'--test','tests/frontend.test.js']),
        ('catalog_audit',[sys.executable,'-B','validate_catalog.py']),
        *[(f'syntax_{name}',[node,'--check',f'web/{name}.js']) for name in ('app','charts','scene')],
    ]
    for name,cmd in commands:
        start=time.monotonic()
        r=subprocess.run(cmd,cwd=dest/'gui',env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding='utf8',errors='replace',timeout=120,
            creationflags=getattr(subprocess,'BELOW_NORMAL_PRIORITY_CLASS',0))
        (CAT/(name+'.log')).write_text(r.stdout,encoding='utf8')
        checks.append(dict(check=name,command=cmd,exit_code=r.returncode,elapsed_s=time.monotonic()-start))
        print(name,r.returncode,r.stdout[-1200:],flush=True)
        assert r.returncode==0,name
    audit=json.loads((dest/'gui/validation/catalog_audit.json').read_text(encoding='utf8'))
    assert len(audit['cases'])==18 and audit['all_source_files_unchanged'] and audit['all_schemas_valid']
    assert all(r['geometry_status']=='passed' for r in audit['cases'])
    dump(CAT/'catalog_audit_new.json',audit)
    images=0;py=0;js=0;texts=0
    from PIL import Image
    for row in records:
        p=ROOT/row['repository_path']
        assert sha(p)==row['SHA256'] and sha(Path(row['source']))==row['SHA256']
        assert Path(row['source']).stat().st_mtime_ns==row['mtime_ns']
        scan(p)
        if p.suffix.lower() in ('.png','.jpg'):
            with Image.open(p) as im: im.verify()
            images+=1
        else: texts+=1
        py+=p.suffix=='.py'
        js+=p.suffix=='.js'
    saved=json.loads((SNAP/'NGsolve_fast/gui/validation/catalog_audit.json').read_text(encoding='utf8'))
    assert {r['id'] for r in saved['cases']}=={r['id'] for r in audit['cases']}
    probe=subprocess.run([sys.executable,'-B','-c','import json,sys,importlib.metadata as m; print(json.dumps({"python":sys.version,"packages":{n:m.version(n) for n in ["numpy","ngsolve","netgen-mesher","pytest"]}}))'],env=env,capture_output=True,text=True,encoding='utf8')
    assert probe.returncode==0,probe.stderr
    result=dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),passed=True,new_FEM_solves=0,new_meshes=0,
        isolated_workspace=str(work),checks=checks,archive_and_original_hashes_verified=len(records),original_timestamps_unchanged=True,
        image_integrity_checked=images,Python_syntax_files=py,JavaScript_files=js,secret_scan_text_files=texts,secret_pattern_hits=0,
        registered_cases=18,all_CAD_checks_passed=True,environment=json.loads(probe.stdout),node_version=subprocess.check_output([node,'--version'],text=True).strip(),
        notes='New automated checks only. Saved acceptance/browser screenshots are prior evidence, not newly repeated UI tests. Field numerical validations and optimization were not rerun.')
    dump(CAT/'archive_checks.json',result)
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
