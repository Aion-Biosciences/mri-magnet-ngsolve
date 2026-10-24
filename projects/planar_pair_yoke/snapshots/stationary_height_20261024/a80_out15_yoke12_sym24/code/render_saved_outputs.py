"""Sequential saved-state figures only; never invoke a nonlinear solve."""
from pathlib import Path
import json,shutil,hashlib,time,subprocess,sys
R=Path(__file__).resolve().parents[1]
def main():
    assert all((R/f'results/final_validation_{n}.json').is_file() for n in ['base','mesh_refined','boundary_expanded'])
    draft=R/'qa_drafts/pre_label_layout';draft.mkdir(parents=True,exist_ok=False)
    manifests=[]
    for name in ['geometry_precheck.png','initial_geometry.png']:
        a=R/'figures'/name;b=draft/name;shutil.copy2(a,b)
        assert a.read_bytes()==b.read_bytes()
        manifests.append({'path':name,'sha256':hashlib.sha256(b.read_bytes()).hexdigest()})
    (draft/'preservation.json').write_text(json.dumps(manifests,indent=2))
    (R/'qa_drafts/README.md').write_text('Earlier draft label placements are retained here. The current deliverable figures are in ../figures; this folder is not the latest report.\n')
    start=time.perf_counter()
    from prepare_initial import plot_layout
    from case_spec import read_case,layout
    c=read_case();p=layout(c);z=json.loads((R/'results/initial_diagnosis.json').read_text())['initial']['z_mm']
    plot_layout(c,p,None,'geometry_precheck.png');plot_layout(c,p,z,'initial_geometry.png')
    (R/'results/geometry_label_plot_timing.json').write_text(json.dumps({'elapsed_s':time.perf_counter()-start,'no_FEM_solve':True}))
    for script in ['make_trial_report.py','plot_local_profiles.py','plot_previous_comparison.py','audit_saved_branch.py','render_pdf_review.py']:
        subprocess.run([sys.executable,'-B','-X','utf8',str(R/'code'/script)],cwd=R,check=True)
    print(json.dumps({'event':'saved_output_rendering_complete'}),flush=True)
if __name__=='__main__':main()
